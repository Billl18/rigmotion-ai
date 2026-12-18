#!/usr/bin/env node
/**
 * Render a Rig-Ready SVG to crisp PNG via @resvg/resvg-js, plus an optional
 * Rig Pivot QA image displaying joint crosshairs and <g id> labels.
 */

import fs from 'node:fs';
import path from 'node:path';
import { Resvg } from '@resvg/resvg-js';
import { createCanvas, loadImage } from '@napi-rs/canvas';

function parseArgs(argv) {
  const args = { input: null, out: null, qa: null, width: 0 };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--out') args.out = argv[++i];
    else if (a === '--qa') args.qa = argv[++i];
    else if (a === '--width') args.width = Number(argv[++i] || 0);
    else if (!args.input) args.input = a;
  }
  if (!args.input || !args.out) {
    console.error('Usage: node scripts/svg_to_png.mjs <in.svg> --out <preview.png> [--qa <qa.png>] [--width N]');
    process.exit(1);
  }
  return args;
}

function extractPivotsAndMotionPaths(svgText) {
  const pivots = [];
  const gRegex = /<g\b([^>]*)>/gi;
  let m;
  while ((m = gRegex.exec(svgText)) !== null) {
    const attrs = m[1];
    const idM = /\bid="([^"]+)"/.exec(attrs);
    const pivM = /\bdata-pivot="([^"]+)"/.exec(attrs);
    if (idM && pivM) {
      const nums = pivM[1].split(',').map((s) => Number(s.trim()));
      if (nums.length === 2 && Number.isFinite(nums[0]) && Number.isFinite(nums[1])) {
        pivots.push({ id: idM[1], x: nums[0], y: nums[1] });
      }
    }
  }
  const paths = [];
  const pRegex = /<path\b([^>]*)>/gi;
  while ((m = pRegex.exec(svgText)) !== null) {
    const attrs = m[1];
    if (attrs.includes('data-role="motion-path"')) {
      const idM = /\bid="([^"]+)"/.exec(attrs);
      const dM = /\bd="([^"]+)"/.exec(attrs);
      if (idM && dM) paths.push({ id: idM[1], d: dM[1] });
    }
  }
  const vbM = /viewBox="0 0 ([\d.]+) ([\d.]+)"/.exec(svgText);
  const vw = vbM ? Number(vbM[1]) : 1920;
  const vh = vbM ? Number(vbM[2]) : 1080;
  return { pivots, paths, vw, vh };
}

async function main() {
  const args = parseArgs(process.argv);
  const svgText = fs.readFileSync(args.input, 'utf8');
  const fitTo = args.width > 0 ? { mode: 'width', value: args.width } : { mode: 'original' };
  const resvg = new Resvg(svgText, { fitTo });
  const pngBuffer = resvg.render().asPng();

  fs.mkdirSync(path.dirname(path.resolve(args.out)), { recursive: true });
  fs.writeFileSync(args.out, pngBuffer);
  console.log(`[ok] Preview PNG: ${args.out}`);

  if (args.qa) {
    const { pivots, paths, vw, vh } = extractPivotsAndMotionPaths(svgText);
    const img = await loadImage(pngBuffer);
    const w = img.width;
    const h = img.height;
    const sx = w / vw;
    const sy = h / vh;

    const canvas = createCanvas(w, h);
    const ctx = canvas.getContext('2d');

    // Light checkerboard so transparent cutouts are clearly readable
    const cell = 24;
    for (let y = 0; y < h; y += cell) {
      for (let x = 0; x < w; x += cell) {
        ctx.fillStyle = ((x / cell + y / cell) & 1) ? '#e2e8f0' : '#f8fafc';
        ctx.fillRect(x, y, cell, cell);
      }
    }
    ctx.drawImage(img, 0, 0, w, h);

    // Draw hidden motion paths dashed cyan
    if (paths.length > 0) {
      const { Path2D } = await import('@napi-rs/canvas');
      ctx.save();
      ctx.scale(sx, sy);
      ctx.setLineDash([12, 8]);
      ctx.lineWidth = 4;
      ctx.strokeStyle = 'rgba(14, 165, 233, 0.85)';
      for (const mp of paths) {
        ctx.stroke(new Path2D(mp.d));
      }
      ctx.restore();
    }

    // Draw pivot crosshairs & labels (stagger Y if nearby labels collide)
    ctx.font = 'bold 16px sans-serif';
    const placedLabels = [];
    for (const p of pivots) {
      const px = p.x * sx;
      const py = p.y * sy;
      ctx.save();
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.arc(px, py, 9, 0, Math.PI * 2);
      ctx.stroke();

      ctx.fillStyle = '#ef4444';
      ctx.beginPath();
      ctx.arc(px, py, 6, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = '#ef4444';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(px - 14, py);
      ctx.lineTo(px + 14, py);
      ctx.moveTo(px, py - 14);
      ctx.lineTo(px, py + 14);
      ctx.stroke();

      const label = `${p.id} (${Math.round(p.x)},${Math.round(p.y)})`;
      const tw = ctx.measureText(label).width;
      const lx = Math.min(w - tw - 16, Math.max(8, px + 12));
      let ly = Math.max(26, py - 10);
      while (placedLabels.some((b) => lx < b.x + b.w && lx + tw + 10 > b.x && Math.abs(ly - b.y) < 24)) {
        ly += 25;
      }
      placedLabels.push({ x: lx - 5, y: ly, w: tw + 10 });
      ctx.fillStyle = 'rgba(15, 23, 42, 0.86)';
      ctx.fillRect(lx - 5, ly - 16, tw + 10, 22);
      ctx.fillStyle = '#f8fafc';
      ctx.fillText(label, lx, ly);
      ctx.restore();
    }

    fs.mkdirSync(path.dirname(path.resolve(args.qa)), { recursive: true });
    fs.writeFileSync(args.qa, canvas.toBuffer('image/png'));
    console.log(`[ok] Rig QA PNG (${pivots.length} pivots, ${paths.length} motion paths): ${args.qa}`);
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
