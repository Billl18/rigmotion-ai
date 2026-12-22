#!/usr/bin/env node
/**
 * Single-command Stage 3 renderer:
 *   node scripts/render_anim.mjs scratch/anim_job.js --preview scratch/sheet.png
 *   node scripts/render_anim.mjs scratch/anim_job.js --out output/result.mp4 --fps 60 --width 3840 --height 2160 --target-mb 75
 *
 * Keeps logical scene coordinates aligned with the job's [SIZE] while scaling cleanly
 * to the requested output resolution (e.g. crisp native 4K from 1920x1080 logical rigs).
 */

import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { spawn } from 'node:child_process';
import { createCanvas } from '@napi-rs/canvas';
import { gsap } from 'gsap';
import { AnimScene, bm } from '../engine/rigAnimator.mjs';

function parseArgs(argv) {
  const args = {
    job: null,
    out: null,
    preview: null,
    fps: null,
    width: null,
    height: null,
    duration: null,
    crf: 16,
    targetMb: null,
    bitrateMbps: null,
    preset: null,
  };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--out') args.out = argv[++i];
    else if (a === '--preview') args.preview = argv[++i];
    else if (a === '--fps') args.fps = Number(argv[++i]);
    else if (a === '--width') args.width = Number(argv[++i]);
    else if (a === '--height') args.height = Number(argv[++i]);
    else if (a === '--duration') args.duration = Number(argv[++i]);
    else if (a === '--crf') args.crf = Number(argv[++i] || 16);
    else if (a === '--target-mb') args.targetMb = Number(argv[++i]);
    else if (a === '--bitrate-mbps') args.bitrateMbps = Number(argv[++i]);
    else if (a === '--preset') args.preset = argv[++i];
    else if (!args.job) args.job = a;
  }
  if (!args.job || (!args.out && !args.preview)) {
    console.error('Usage: node scripts/render_anim.mjs <anim_job.js> [--preview sheet.png] [--out out.mp4] [--fps 60] [--width 3840 --height 2160] [--target-mb 75]');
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
    fps: fpsM ? Number(fpsM[1]) : null,
    width: sizeM ? Number(sizeM[1]) : null,
    height: sizeM ? Number(sizeM[2]) : null,
  };
}

function renderContactSheet(scene, tl, outPath, cols = 4, rows = 2) {
  const totalFrames = cols * rows;
  const thumbW = 480;
  const thumbH = Math.round((thumbW * scene.height) / scene.width);
  const pad = 16;
  const hdrH = 26;
  const sheetW = pad * 2 + cols * thumbW + (cols - 1) * pad;
  const sheetH = pad * 2 + rows * (thumbH + hdrH) + (rows - 1) * pad;

  const frameCanvas = createCanvas(scene.width, scene.height);
  const fctx = frameCanvas.getContext('2d');
  const sheet = createCanvas(sheetW, sheetH);
  const sctx = sheet.getContext('2d');

  sctx.fillStyle = '#0f172a';
  sctx.fillRect(0, 0, sheetW, sheetH);
  sctx.font = 'bold 14px sans-serif';

  for (let idx = 0; idx < totalFrames; idx++) {
    const t = totalFrames > 1 ? (idx / (totalFrames - 1)) * Math.max(0.01, scene.duration - 0.02) : 0;
    if (tl) tl.time(t);
    scene.renderFrame(fctx, t);

    const r = Math.floor(idx / cols);
    const c = idx % cols;
    const px = pad + c * (thumbW + pad);
    const py = pad + r * (thumbH + hdrH + pad);

    sctx.fillStyle = '#1e293b';
    sctx.fillRect(px, py, thumbW, hdrH);
    sctx.fillStyle = '#f8fafc';
    sctx.fillText(`Frame ${idx + 1} | t=${t.toFixed(2)}s`, px + 8, py + 18);
    sctx.drawImage(frameCanvas, px, py + hdrH, thumbW, thumbH);
  }

  fs.mkdirSync(path.dirname(path.resolve(outPath)), { recursive: true });
  fs.writeFileSync(outPath, sheet.toBuffer('image/png'));
  console.log(`[ok] Contact sheet (${totalFrames} frames): ${outPath}`);
}

function renderVideoMp4(scene, tl, outPath, { outWidth, outHeight, crf, targetMb, bitrateMbps, preset }) {
  return new Promise((resolve, reject) => {
    fs.mkdirSync(path.dirname(path.resolve(outPath)), { recursive: true });
    const tmpOut = `${outPath}.tmp.mp4`;
    const totalFrames = Math.max(1, Math.round(scene.duration * scene.fps));
    const canvas = createCanvas(outWidth, outHeight);
    const ctx = canvas.getContext('2d');
    const sx = outWidth / scene.width;
    const sy = outHeight / scene.height;

    const useCbr = Boolean(bitrateMbps || targetMb);
    const cbrMbps = useCbr
      ? (bitrateMbps || Math.max(15, Math.min(200, Math.round((targetMb * 8) / Math.max(0.5, scene.duration)))))
      : 0;
    const encPreset = preset || (useCbr ? 'veryfast' : 'medium');

    const ffArgs = [
      '-y',
      '-f', 'rawvideo',
      '-pixel_format', 'rgba',
      '-video_size', `${outWidth}x${outHeight}`,
      '-framerate', String(scene.fps),
      '-i', '-',
      '-an',
      '-c:v', 'libx264',
      '-preset', encPreset,
      '-pix_fmt', 'yuv420p',
    ];
    if (useCbr) {
      ffArgs.push(
        '-profile:v', 'high',
        '-level:v', '5.2',
        '-b:v', `${cbrMbps}M`,
        '-minrate', `${cbrMbps}M`,
        '-maxrate', `${cbrMbps}M`,
        '-bufsize', `${cbrMbps}M`,
        '-x264-params', 'nal-hrd=cbr:force-cfr=1',
      );
      console.log(`[render] ${outWidth}x${outHeight} @ ${scene.fps}fps, ${scene.duration}s (${totalFrames} frames), True-CBR ${cbrMbps}M (target ~${targetMb || 'custom'} MB)`);
    } else {
      ffArgs.push('-crf', String(crf), '-g', String(scene.fps), '-bf', '0');
      console.log(`[render] ${outWidth}x${outHeight} @ ${scene.fps}fps, ${scene.duration}s (${totalFrames} frames), CRF ${crf}`);
    }
    ffArgs.push('-movflags', '+faststart', tmpOut);

    const ff = spawn('ffmpeg', ffArgs, { stdio: ['pipe', 'ignore', 'pipe'] });

    let errTail = '';
    ff.stderr.on('data', (chunk) => {
      errTail = (errTail + chunk.toString('utf8')).slice(-1500);
    });
    ff.on('error', reject);
    ff.on('close', (code) => {
      if (code !== 0) {
        return reject(new Error(`ffmpeg exited with code ${code}:\n${errTail}`));
      }
      fs.renameSync(tmpOut, outPath);
      const mb = (fs.statSync(outPath).size / 1024 / 1024).toFixed(2);
      console.log(`[ok] Rendered MP4 (${outWidth}x${outHeight}, ${totalFrames} frames @ ${scene.fps}fps, ${mb} MB): ${outPath}`);
      resolve();
    });

    let f = 0;
    const writeNext = () => {
      while (f < totalFrames) {
        const t = f / scene.fps;
        if (tl) tl.time(t);
        ctx.resetTransform();
        ctx.save();
        ctx.scale(sx, sy);
        scene.renderFrame(ctx, t);
        ctx.restore();
        const rgba = canvas.data();
        f++;
        if (f % Math.max(1, Math.round(scene.fps)) === 0 || f === totalFrames) {
          console.log(`[progress] ${f}/${totalFrames} frames (${Math.round((f / totalFrames) * 100)}%)`);
        }
        if (!ff.stdin.write(Buffer.from(rgba.buffer, rgba.byteOffset, rgba.byteLength))) {
          ff.stdin.once('drain', writeNext);
          return;
        }
      }
      ff.stdin.end();
    };
    writeNext();
  });
}

async function main() {
  const args = parseArgs(process.argv);
  const job = loadAnimJob(path.resolve(args.job));
  const logicalW = job.width || 1920;
  const logicalH = job.height || 1080;
  const outWidth = args.width || logicalW;
  const outHeight = args.height || logicalH;
  const fps = args.fps || job.fps || 60;
  const duration = args.duration || job.duration;

  const scene = new AnimScene(logicalW, logicalH, fps, duration);
  const tl = gsap.timeline({ paused: true });
  job.animate(scene, gsap, bm, tl);

  if (args.preview) {
    renderContactSheet(scene, tl, args.preview);
  }
  if (args.out) {
    await renderVideoMp4(scene, tl, args.out, {
      outWidth,
      outHeight,
      crf: args.crf,
      targetMb: args.targetMb,
      bitrateMbps: args.bitrateMbps,
      preset: args.preset,
    });
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
