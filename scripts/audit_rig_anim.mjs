#!/usr/bin/env node
/**
 * Optional continuity auditor for RigMotion Stage 3 animation jobs:
 *   node scripts/audit_rig_anim.mjs scratch/anim_job.js [--samples 120] [--loop] [--max-dpos 240] [--max-drot 28] [--report scratch/audit_report.json]
 *
 * Checks across sampled timestamps t in [0, duration]:
 * - Non-finite numbers (NaN / Infinity) on camera & rig parts
 * - Frame-to-frame position jumps (Δpos > max-dpos) on visible parts
 * - Frame-to-frame rotation jumps (Δrot > max-drot) on visible parts
 * - Optional --loop seam check comparing t=0 vs t=duration (< 2 px / < 2 deg)
 */

import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { gsap } from 'gsap';
import { AnimScene, bm, normalizeDeg } from '../engine/rigAnimator.mjs';

function parseArgs(argv) {
  const args = {
    job: null,
    samples: 120,
    loop: false,
    maxDpos: 240,
    maxDrot: 28,
    report: null,
  };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--samples') args.samples = Math.max(8, Number(argv[++i] || 120));
    else if (a === '--loop') args.loop = true;
    else if (a === '--max-dpos') args.maxDpos = Number(argv[++i] || 240);
    else if (a === '--max-drot') args.maxDrot = Number(argv[++i] || 28);
    else if (a === '--report') args.report = argv[++i];
    else if (!args.job) args.job = a;
  }
  if (!args.job) {
    console.error('Usage: node scripts/audit_rig_anim.mjs <anim_job.js> [--samples 120] [--loop] [--max-dpos 240] [--max-drot 28] [--report out.json]');
    process.exit(1);
  }
  return args;
}

function loadAnimJob(jobPath) {
  const code = fs.readFileSync(jobPath, 'utf8');
  const durM = /\/\/\s*\[DURATION:\s*([\d.]+)\]/i.exec(code);
  const fpsM = /\/\/\s*\[FPS:\s*(\d+)\]/i.exec(code);
  const sizeM = /\/\/\s*\[SIZE:\s*(\d+)x(\d+)\]/i.exec(code);

  const sandbox = { console, Math, path, fs, cwd: process.cwd() };
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: jobPath });
  if (typeof sandbox.animate !== 'function') {
    throw new Error(`${jobPath} must define: function animate(scene, gsap, bm, tl) { ... }`);
  }
  return {
    animate: sandbox.animate,
    duration: durM ? Number(durM[1]) : 5.0,
    fps: fpsM ? Number(fpsM[1]) : 60,
    width: sizeM ? Number(sizeM[1]) : 1920,
    height: sizeM ? Number(sizeM[2]) : 1080,
  };
}

function isBadNum(v) {
  return typeof v !== 'number' || !Number.isFinite(v);
}

function main() {
  const args = parseArgs(process.argv);
  const job = loadAnimJob(path.resolve(args.job));
  const scene = new AnimScene(job.width, job.height, job.fps, job.duration);
  const tl = gsap.timeline({ paused: true });
  job.animate(scene, gsap, bm, tl);

  const issues = [];
  let maxDposSeen = 0;
  let maxDrotSeen = 0;
  let prev = null;
  let first = null;
  let last = null;

  for (let i = 0; i <= args.samples; i++) {
    const t = (i / args.samples) * job.duration;
    tl.time(t);
    scene.stepHooks(t);
    const snap = scene.snapshotState();

    // Check camera finiteness
    for (const [k, v] of Object.entries(snap.camera)) {
      if (isBadNum(v)) {
        issues.push({ type: 'NAN', target: 'camera', prop: k, t: Number(t.toFixed(4)), value: String(v) });
      }
    }

    // Check parts finiteness + continuity
    for (const [id, cur] of Object.entries(snap.parts)) {
      for (const k of ['x', 'y', 'rotation', 'scaleX', 'scaleY', 'opacity']) {
        if (isBadNum(cur[k])) {
          issues.push({ type: 'NAN', target: id, prop: k, t: Number(t.toFixed(4)), value: String(cur[k]) });
        }
      }

      if (prev && prev.parts[id]) {
        const p0 = prev.parts[id];
        const visiblePair = (p0.visible && cur.visible) && (p0.opacity > 0.01 && cur.opacity > 0.01);
        if (visiblePair) {
          const dpos = Math.hypot(cur.x - p0.x, cur.y - p0.y);
          const drot = Math.abs(normalizeDeg(cur.rotation - p0.rotation));
          if (dpos > maxDposSeen) maxDposSeen = dpos;
          if (drot > maxDrotSeen) maxDrotSeen = drot;
          if (dpos > args.maxDpos) {
            issues.push({ type: 'POS_SPIKE', target: id, t: Number(t.toFixed(4)), delta: Number(dpos.toFixed(2)), limit: args.maxDpos });
          }
          if (drot > args.maxDrot) {
            issues.push({ type: 'ROT_SPIKE', target: id, t: Number(t.toFixed(4)), delta: Number(drot.toFixed(2)), limit: args.maxDrot });
          }
        }
      }
    }

    if (prev) {
      const cdpos = Math.hypot(snap.camera.x - prev.camera.x, snap.camera.y - prev.camera.y);
      const cdrot = Math.abs(normalizeDeg(snap.camera.rotation - prev.camera.rotation));
      if (cdpos > maxDposSeen) maxDposSeen = cdpos;
      if (cdrot > maxDrotSeen) maxDrotSeen = cdrot;
      if (cdpos > args.maxDpos) {
        issues.push({ type: 'POS_SPIKE', target: 'camera', t: Number(t.toFixed(4)), delta: Number(cdpos.toFixed(2)), limit: args.maxDpos });
      }
      if (cdrot > args.maxDrot) {
        issues.push({ type: 'ROT_SPIKE', target: 'camera', t: Number(t.toFixed(4)), delta: Number(cdrot.toFixed(2)), limit: args.maxDrot });
      }
    }

    if (i === 0) first = snap;
    if (i === args.samples) last = snap;
    prev = snap;
  }

  let loopSeams = [];
  if (args.loop && first && last) {
    const camPos = Math.hypot(last.camera.x - first.camera.x, last.camera.y - first.camera.y);
    const camRot = Math.abs(normalizeDeg(last.camera.rotation - first.camera.rotation));
    const camZoom = Math.abs(last.camera.zoom - first.camera.zoom);
    if (camPos >= 2 || camRot >= 2 || camZoom >= 0.02) {
      const s = { target: 'camera', dpos: Number(camPos.toFixed(2)), drot: Number(camRot.toFixed(2)), dzoom: Number(camZoom.toFixed(4)) };
      loopSeams.push(s);
      issues.push({ type: 'LOOP_SEAM', ...s });
    }
    for (const [id, p0] of Object.entries(first.parts)) {
      const p1 = last.parts[id];
      if (!p1) continue;
      const dpos = Math.hypot(p1.x - p0.x, p1.y - p0.y);
      const drot = Math.abs(normalizeDeg(p1.rotation - p0.rotation));
      const dsc = Math.max(Math.abs(p1.scaleX - p0.scaleX), Math.abs(p1.scaleY - p0.scaleY));
      const dop = Math.abs(p1.opacity - p0.opacity);
      if (dpos >= 2 || drot >= 2 || dsc >= 0.02 || dop >= 0.02) {
        const s = { target: id, dpos: Number(dpos.toFixed(2)), drot: Number(drot.toFixed(2)), dscale: Number(dsc.toFixed(4)), dopacity: Number(dop.toFixed(4)) };
        loopSeams.push(s);
        issues.push({ type: 'LOOP_SEAM', ...s });
      }
    }
  }

  const report = {
    status: issues.length === 0 ? 'PASS' : 'FAIL',
    job: path.basename(args.job),
    duration: job.duration,
    samples: args.samples,
    loopChecked: args.loop,
    maxDposSeen: Number(maxDposSeen.toFixed(2)),
    maxDrotSeen: Number(maxDrotSeen.toFixed(2)),
    limits: { maxDpos: args.maxDpos, maxDrot: args.maxDrot },
    partCount: Object.keys(first ? first.parts : {}).length,
    issueCount: issues.length,
    issues: issues.slice(0, 40),
    loopSeams,
  };

  if (args.report) {
    fs.mkdirSync(path.dirname(path.resolve(args.report)), { recursive: true });
    fs.writeFileSync(args.report, JSON.stringify(report, null, 2));
  }

  console.log(`STATUS: ${report.status}`);
  console.log(`Parts: ${report.partCount} | Samples: ${report.samples} | Max Δpos: ${report.maxDposSeen}px (limit ${args.maxDpos}) | Max Δrot: ${report.maxDrotSeen}° (limit ${args.maxDrot})`);
  if (issues.length > 0) {
    for (const iss of issues.slice(0, 12)) {
      console.log(`  [${iss.type}] ${iss.target}`, JSON.stringify(iss));
    }
    process.exit(1);
  }
}

main();
