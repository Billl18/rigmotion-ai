/**
 * RigMotion Stage 2 Engine:
 * - Parses Rig-Ready SVG (<g id="..." data-pivot="x,y">, <defs>, motion paths)
 * - Rasterizes each drawable <g> via @resvg/resvg-js preserving 100% gradients/clipPaths
 * - Evaluates parent-child After Effects hierarchy, Camera Rig, GSAP timelines,
 *   Arc-Length Follow Path (+ Auto-Orient + Bank), Trim Paths, and analytical loop physics.
 */

import fs from 'node:fs';
import { createCanvas, ImageData, Path2D } from '@napi-rs/canvas';
import { Resvg } from '@resvg/resvg-js';

const DEG2RAD = Math.PI / 180;
const RAD2DEG = 180 / Math.PI;

// ---------- SVG Path Parser & Constant-Speed Arc-Length Sampler ----------

function tokenizePath(d) {
  const tokens = [];
  const re = /([a-zA-Z])|([-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?)/g;
  let m;
  while ((m = re.exec(d)) !== null) {
    tokens.push(m[1] ? m[1] : Number(m[2]));
  }
  return tokens;
}

function cubicAt(p0, p1, p2, p3, t) {
  const u = 1 - t;
  return {
    x: u * u * u * p0.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t * t * t * p3.x,
    y: u * u * u * p0.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t * t * t * p3.y,
  };
}

function quadAt(p0, p1, p2, t) {
  const u = 1 - t;
  return {
    x: u * u * p0.x + 2 * u * t * p1.x + t * t * p2.x,
    y: u * u * p0.y + 2 * u * t * p1.y + t * t * p2.y,
  };
}

export function sampleMotionPath(d, stepsPerCurve = 24) {
  const toks = tokenizePath(String(d || ''));
  const pts = [];
  let i = 0;
  let cmd = 'M';
  let cx = 0;
  let cy = 0;
  let sx = 0;
  let sy = 0;

  const pushPt = (x, y) => {
    if (pts.length === 0 || Math.hypot(x - pts[pts.length - 1].x, y - pts[pts.length - 1].y) > 0.01) {
      pts.push({ x, y });
    }
  };

  while (i < toks.length) {
    if (typeof toks[i] === 'string') {
      cmd = toks[i++];
      if (cmd === 'Z' || cmd === 'z') {
        pushPt(sx, sy);
        cx = sx;
        cy = sy;
        continue;
      }
    }
    const rel = cmd === cmd.toLowerCase();
    const C = cmd.toUpperCase();
    if (C === 'M') {
      const nx = (rel ? cx : 0) + Number(toks[i++]);
      const ny = (rel ? cy : 0) + Number(toks[i++]);
      cx = nx;
      cy = ny;
      sx = nx;
      sy = ny;
      pushPt(cx, cy);
      cmd = rel ? 'l' : 'L';
    } else if (C === 'L') {
      const nx = (rel ? cx : 0) + Number(toks[i++]);
      const ny = (rel ? cy : 0) + Number(toks[i++]);
      const dist = Math.hypot(nx - cx, ny - cy);
      const segs = Math.max(1, Math.ceil(dist / 8));
      for (let k = 1; k <= segs; k++) {
        pushPt(cx + ((nx - cx) * k) / segs, cy + ((ny - cy) * k) / segs);
      }
      cx = nx;
      cy = ny;
    } else if (C === 'H') {
      const nx = (rel ? cx : 0) + Number(toks[i++]);
      pushPt(nx, cy);
      cx = nx;
    } else if (C === 'V') {
      const ny = (rel ? cy : 0) + Number(toks[i++]);
      pushPt(cx, ny);
      cy = ny;
    } else if (C === 'C') {
      const p0 = { x: cx, y: cy };
      const p1 = { x: (rel ? cx : 0) + Number(toks[i++]), y: (rel ? cy : 0) + Number(toks[i++]) };
      const p2 = { x: (rel ? cx : 0) + Number(toks[i++]), y: (rel ? cy : 0) + Number(toks[i++]) };
      const p3 = { x: (rel ? cx : 0) + Number(toks[i++]), y: (rel ? cy : 0) + Number(toks[i++]) };
      for (let k = 1; k <= stepsPerCurve; k++) {
        const pt = cubicAt(p0, p1, p2, p3, k / stepsPerCurve);
        pushPt(pt.x, pt.y);
      }
      cx = p3.x;
      cy = p3.y;
    } else if (C === 'Q') {
      const p0 = { x: cx, y: cy };
      const p1 = { x: (rel ? cx : 0) + Number(toks[i++]), y: (rel ? cy : 0) + Number(toks[i++]) };
      const p2 = { x: (rel ? cx : 0) + Number(toks[i++]), y: (rel ? cy : 0) + Number(toks[i++]) };
      for (let k = 1; k <= stepsPerCurve; k++) {
        const pt = quadAt(p0, p1, p2, k / stepsPerCurve);
        pushPt(pt.x, pt.y);
      }
      cx = p2.x;
      cy = p2.y;
    } else {
      i++;
    }
  }

  const cum = [0];
  let total = 0;
  for (let k = 1; k < pts.length; k++) {
    total += Math.hypot(pts[k].x - pts[k - 1].x, pts[k].y - pts[k - 1].y);
    cum.push(total);
  }
  return { pts, cum, total: Math.max(1e-6, total), d: String(d || '') };
}

export function evalMotionPath(sampled, u) {
  const { pts, cum, total } = sampled;
  if (pts.length === 0) return { x: 0, y: 0, angleDeg: 0 };
  if (pts.length === 1) return { x: pts[0].x, y: pts[0].y, angleDeg: 0 };

  const clU = Math.max(0, Math.min(1, Number(u) || 0));
  const target = clU * total;

  let lo = 0;
  let hi = cum.length - 1;
  while (lo + 1 < hi) {
    const mid = (lo + hi) >> 1;
    if (cum[mid] <= target) lo = mid;
    else hi = mid;
  }

  const segLen = Math.max(1e-6, cum[hi] - cum[lo]);
  const frac = (target - cum[lo]) / segLen;
  const pA = pts[lo];
  const pB = pts[hi];
  const x = pA.x + (pB.x - pA.x) * frac;
  const y = pA.y + (pB.y - pA.y) * frac;

  // Smooth tangent lookahead across nearby samples to reduce discretization flicker
  const pPrev = pts[Math.max(0, lo - 1)];
  const pNext = pts[Math.min(pts.length - 1, hi + 1)];
  const angleDeg = Math.atan2(pNext.y - pPrev.y, pNext.x - pPrev.x) * RAD2DEG;
  return { x, y, angleDeg };
}

// ---------- Lightweight Rig-Ready SVG Tree Parser ----------

function parseAttr(attrText, name) {
  const re = new RegExp(`\\b${name}\\s*=\\s*"([^"]*)"`, 'i');
  const m = re.exec(attrText);
  return m ? m[1] : null;
}

function parseRigXml(svgText) {
  const vbM = /viewBox\s*=\s*"([^"]+)"/i.exec(svgText);
  let vw = 1920;
  let vh = 1080;
  if (vbM) {
    const nums = vbM[1].trim().split(/[\s,]+/).map(Number);
    if (nums.length >= 4 && nums[2] > 0 && nums[3] > 0) {
      vw = nums[2];
      vh = nums[3];
    }
  }

  const defsMatch = /<defs\b[^>]*>[\s\S]*?<\/defs>/i.exec(svgText);
  const defsXml = defsMatch ? defsMatch[0] : '';

  const bgMatch = /<rect\b[^>]*\bid="(__bg|background)"[^>]*\/?>/i.exec(svgText);
  const bgColor = bgMatch ? parseAttr(bgMatch[0], 'fill') : null;

  const motionPaths = {};
  const mpRegex = /<path\b[^>]*>/gi;
  let mp;
  while ((mp = mpRegex.exec(svgText)) !== null) {
    const tag = mp[0];
    if (tag.includes('data-role="motion-path"')) {
      const id = parseAttr(tag, 'id');
      const d = parseAttr(tag, 'd');
      if (id && d) motionPaths[id] = d;
    }
  }

  // Extract body inside <svg ...>...</svg>
  const openEnd = svgText.indexOf('>', svgText.search(/<svg\b/i));
  const closeStart = svgText.lastIndexOf('</svg>');
  let body = openEnd >= 0 && closeStart > openEnd ? svgText.slice(openEnd + 1, closeStart) : svgText;
  if (defsXml) body = body.replace(defsXml, '');
  if (bgMatch) body = body.replace(bgMatch[0], '');

  const root = { id: '__svg_root', attrs: '', ownXml: [], children: [] };
  const stack = [root];

  const tagRe = /<(\/?)(g|path|rect|circle|ellipse|polygon|polyline|line|text)\b([^>]*?)(\/?)>/gi;
  let lastIdx = 0;
  let tm;
  while ((tm = tagRe.exec(body)) !== null) {
    const isClose = tm[1] === '/';
    const tagName = tm[2].toLowerCase();
    const attrs = tm[3];
    const selfClose = tm[4] === '/';
    const curr = stack[stack.length - 1];

    if (tagName === 'g') {
      if (!isClose) {
        const gid = parseAttr(attrs, 'id') || `group_${stack.length}_${curr.children.length}`;
        const node = {
          id: gid,
          attrs,
          pivotAttr: parseAttr(attrs, 'data-pivot'),
          role: parseAttr(attrs, 'data-role') || '',
          opacity: Number(parseAttr(attrs, 'opacity') ?? 1),
          clipPath: parseAttr(attrs, 'clip-path'),
          transform: parseAttr(attrs, 'transform'),
          ownXml: [],
          children: [],
        };
        curr.children.push(node);
        if (!selfClose) stack.push(node);
      } else if (stack.length > 1) {
        stack.pop();
      }
      lastIdx = tagRe.lastIndex;
      continue;
    }

    if (tagName === 'text' && !isClose && !selfClose) {
      const endText = body.indexOf('</text>', tagRe.lastIndex);
      if (endText >= 0) {
        curr.ownXml.push(body.slice(tm.index, endText + 7));
        tagRe.lastIndex = endText + 7;
        lastIdx = tagRe.lastIndex;
        continue;
      }
    }

    if (!isClose && curr.role !== 'motion-paths' && !attrs.includes('data-role="motion-path"')) {
      curr.ownXml.push(tm[0]);
    }
    lastIdx = tagRe.lastIndex;
  }

  return { vw, vh, defsXml, bgColor, motionPaths, rootGroups: root.children.filter((g) => g.role !== 'motion-paths') };
}

function rasterizeGroupOwnShapes(node, vw, vh, defsXml, supersample = 2, transformChain = []) {
  if (!node.ownXml.length) return null;
  const openAttrs = [];
  if (node.clipPath) openAttrs.push(`clip-path="${node.clipPath}"`);
  const gOpen = openAttrs.length ? `<g ${openAttrs.join(' ')}>` : '<g>';
  const tOpens = transformChain.map((t) => `<g transform="${t}">`).join('');
  const tCloses = '</g>'.repeat(transformChain.length);
  const xml = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${vw}" height="${vh}" viewBox="0 0 ${vw} ${vh}">`,
    defsXml,
    tOpens,
    gOpen,
    ...node.ownXml,
    '</g>',
    tCloses,
    '</svg>',
  ].join('\n');

  const targetW = Math.max(64, Math.round(vw * supersample));
  const resvg = new Resvg(xml, { fitTo: { mode: 'width', value: targetW } });
  const rendered = resvg.render();
  const rw = rendered.width;
  const rh = rendered.height;
  const px = rendered.pixels; // RGBA Uint8Array

  let minX = rw;
  let minY = rh;
  let maxX = -1;
  let maxY = -1;
  for (let y = 0; y < rh; y++) {
    const rowOff = y * rw * 4;
    for (let x = 0; x < rw; x++) {
      if (px[rowOff + x * 4 + 3] > 2) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }
  if (maxX < minX || maxY < minY) return null;

  const cw = maxX - minX + 1;
  const ch = maxY - minY + 1;
  const sprite = createCanvas(cw, ch);
  const sctx = sprite.getContext('2d');
  const cropped = new Uint8ClampedArray(cw * ch * 4);
  for (let y = 0; y < ch; y++) {
    const srcStart = ((minY + y) * rw + minX) * 4;
    const dstStart = y * cw * 4;
    cropped.set(px.subarray(srcStart, srcStart + cw * 4), dstStart);
  }
  sctx.putImageData(new ImageData(cropped, cw, ch), 0, 0);

  return {
    sprite,
    sx: minX / supersample,
    sy: minY / supersample,
    sw: cw / supersample,
    sh: ch / supersample,
  };
}

// ---------- Scene Graph Nodes & AE-Style Scene ----------

export class RigPart {
  constructor(id, spriteInfo, pivotX, pivotY, opacity = 1) {
    this.id = id;
    this.spriteInfo = spriteInfo;
    this.pivotX = pivotX;
    this.pivotY = pivotY;
    this.x = 0;
    this.y = 0;
    this.rotation = 0;
    this.scaleX = 1;
    this.scaleY = 1;
    this.skewX = 0;
    this.opacity = opacity;
    this.visible = true;
    this.children = [];
    this._customDraws = [];
  }

  get scale() {
    return (this.scaleX + this.scaleY) * 0.5;
  }

  set scale(v) {
    this.scaleX = v;
    this.scaleY = v;
  }

  onDraw(fn) {
    this._customDraws.push(fn);
    return this;
  }

  draw(ctx) {
    if (!this.visible || this.opacity <= 0.001) return;
    ctx.save();
    if (this.opacity < 0.999) ctx.globalAlpha *= Math.max(0, Math.min(1, this.opacity));
    ctx.translate(this.pivotX + this.x, this.pivotY + this.y);
    if (this.rotation) ctx.rotate(this.rotation * DEG2RAD);
    if (this.skewX) ctx.transform(1, 0, Math.tan(this.skewX * DEG2RAD), 1, 0, 0);
    if (this.scaleX !== 1 || this.scaleY !== 1) ctx.scale(this.scaleX, this.scaleY);
    ctx.translate(-this.pivotX, -this.pivotY);

    if (this.spriteInfo) {
      const { sprite, sx, sy, sw, sh } = this.spriteInfo;
      ctx.drawImage(sprite, sx, sy, sw, sh);
    }
    for (const fn of this._customDraws) fn(ctx, this);
    for (const ch of this.children) ch.draw(ctx);
    ctx.restore();
  }
}

export class AnimScene {
  constructor(width = 1920, height = 1080, fps = 60, duration = 6) {
    this.width = Number(width);
    this.height = Number(height);
    this.fps = Number(fps);
    this.duration = Number(duration);
    this.bgMode = { type: 'solid', color: '#0f172a' };
    this.camera = { x: 0, y: 0, zoom: 1, rotation: 0, pivotX: this.width / 2, pivotY: this.height / 2 };
    this.partsById = new Map();
    this.rootParts = [];
    this.motionPaths = {};
    this._trimLayers = [];
    this._frameHooks = [];
    this._sourceSvgSize = { vw: this.width, vh: this.height };
  }

  bg(colorOrStops) {
    if (typeof colorOrStops === 'string') {
      this.bgMode = { type: 'solid', color: colorOrStops };
    } else if (Array.isArray(colorOrStops)) {
      this.bgMode = { type: 'linear', stops: colorOrStops };
    }
    return this;
  }

  greenscreen(color = '#00FF00') {
    this.bgMode = { type: 'solid', color };
    return this;
  }

  mountSvg(svgPath, { supersample = null, fitToScene = true } = {}) {
    const svgText = fs.readFileSync(svgPath, 'utf8');
    const parsed = parseRigXml(svgText);
    const ss = supersample ?? ((parsed.vw >= 3200 || parsed.vh >= 3200) ? 1 : 2);
    this._sourceSvgSize = { vw: parsed.vw, vh: parsed.vh };
    Object.assign(this.motionPaths, parsed.motionPaths);

    if (parsed.bgColor && this.bgMode.color === '#0f172a') {
      this.bgMode = { type: 'solid', color: parsed.bgColor };
    }

    const buildNode = (node, parentTransforms = []) => {
      const chain = node.transform ? [...parentTransforms, node.transform] : parentTransforms;
      const spriteInfo = rasterizeGroupOwnShapes(node, parsed.vw, parsed.vh, parsed.defsXml, ss, chain);
      let px = parsed.vw / 2;
      let py = parsed.vh / 2;
      if (node.pivotAttr) {
        const nums = node.pivotAttr.split(',').map((s) => Number(s.trim()));
        if (nums.length === 2 && Number.isFinite(nums[0]) && Number.isFinite(nums[1])) {
          px = nums[0];
          py = nums[1];
        }
      } else if (spriteInfo) {
        px = spriteInfo.sx + spriteInfo.sw * 0.5;
        py = spriteInfo.sy + spriteInfo.sh * 0.5;
      }
      const part = new RigPart(node.id, spriteInfo, px, py, Number.isFinite(node.opacity) ? node.opacity : 1);
      this.partsById.set(node.id, part);
      for (const ch of node.children) {
        part.children.push(buildNode(ch, chain));
      }
      return part;
    };

    const rigRoot = new RigPart('__svg_mount', null, parsed.vw / 2, parsed.vh / 2, 1);
    if (fitToScene && (parsed.vw !== this.width || parsed.vh !== this.height)) {
      const s = Math.min(this.width / parsed.vw, this.height / parsed.vh);
      rigRoot.scaleX = s;
      rigRoot.scaleY = s;
      rigRoot.x = this.width / 2 - parsed.vw / 2;
      rigRoot.y = this.height / 2 - parsed.vh / 2;
    }

    for (const top of parsed.rootGroups) {
      rigRoot.children.push(buildNode(top));
    }
    this.rootParts.push(rigRoot);
    return {
      root: rigRoot,
      part: (id) => {
        const p = this.partsById.get(id);
        if (!p) throw new Error(`RigPart '#${id}' not found in SVG (${Array.from(this.partsById.keys()).join(', ')})`);
        return p;
      },
      parts: () => Array.from(this.partsById.keys()),
      motionPath: (id) => this.getMotionPath(id),
    };
  }

  part(id) {
    const p = this.partsById.get(id);
    if (!p) throw new Error(`RigPart '#${id}' not found`);
    return p;
  }

  getMotionPath(idOrD) {
    return this.motionPaths[idOrD] || idOrD;
  }

  addTrimPath(id, pathDOrId, { stroke = '#38bdf8', strokeWidth = 8, lineCap = 'round', opacity = 1, dash = null } = {}) {
    const d = this.getMotionPath(pathDOrId);
    const sampled = sampleMotionPath(d, 28);
    const layer = {
      id,
      sampled,
      startPct: 0,
      endPct: 0,
      stroke,
      strokeWidth,
      lineCap,
      opacity,
      dash,
      visible: true,
    };
    this._trimLayers.push(layer);
    return layer;
  }

  onFrame(fn) {
    this._frameHooks.push(fn);
    return this;
  }

  stepHooks(t) {
    for (const hook of this._frameHooks) hook(t, this);
    return this;
  }

  snapshotState() {
    const parts = {};
    for (const [id, p] of this.partsById.entries()) {
      parts[id] = {
        x: p.x,
        y: p.y,
        rotation: p.rotation,
        scaleX: p.scaleX,
        scaleY: p.scaleY,
        opacity: p.opacity,
        visible: p.visible,
      };
    }
    return {
      camera: {
        x: this.camera.x,
        y: this.camera.y,
        zoom: this.camera.zoom,
        rotation: this.camera.rotation,
      },
      parts,
    };
  }

  renderFrame(ctx, t) {
    this.stepHooks(t);

    ctx.save();
    if (this.bgMode.type === 'linear') {
      const grad = ctx.createLinearGradient(0, 0, 0, this.height);
      const stops = this.bgMode.stops;
      stops.forEach((col, i) => grad.addColorStop(i / Math.max(1, stops.length - 1), col));
      ctx.fillStyle = grad;
    } else {
      ctx.fillStyle = this.bgMode.color || '#0f172a';
    }
    ctx.fillRect(0, 0, this.width, this.height);

    // Apply Camera Rig
    const cam = this.camera;
    ctx.translate(cam.pivotX - cam.x, cam.pivotY - cam.y);
    if (cam.rotation) ctx.rotate(-cam.rotation * DEG2RAD);
    if (cam.zoom !== 1) ctx.scale(cam.zoom, cam.zoom);
    ctx.translate(-cam.pivotX, -cam.pivotY);

    // Draw animated Trim Paths behind/with SVG rig (aligned in scene/SVG coords)
    for (const tlLayer of this._trimLayers) {
      if (!tlLayer.visible || tlLayer.opacity <= 0.001) continue;
      const { pts } = tlLayer.sampled;
      if (pts.length < 2) continue;
      const sPct = Math.max(0, Math.min(1, tlLayer.startPct));
      const ePct = Math.max(sPct, Math.min(1, tlLayer.endPct));
      if (ePct - sPct <= 0.0005) continue;

      const i0 = Math.floor(sPct * (pts.length - 1));
      const i1 = Math.ceil(ePct * (pts.length - 1));
      ctx.save();
      ctx.globalAlpha *= tlLayer.opacity;
      ctx.strokeStyle = tlLayer.stroke;
      ctx.lineWidth = tlLayer.strokeWidth;
      ctx.lineCap = tlLayer.lineCap;
      ctx.lineJoin = 'round';
      if (tlLayer.dash) ctx.setLineDash(tlLayer.dash);
      ctx.beginPath();
      ctx.moveTo(pts[i0].x, pts[i0].y);
      for (let k = i0 + 1; k <= i1; k++) ctx.lineTo(pts[k].x, pts[k].y);
      ctx.stroke();
      ctx.restore();
    }

    for (const rp of this.rootParts) rp.draw(ctx);
    ctx.restore();
  }
}

// ---------- Analytical Anti-Jitter Continuity Math ----------

export const TAU = Math.PI * 2;

export function clamp(v, min, max) {
  return v < min ? min : v > max ? max : v;
}

export function lerp(a, b, u) {
  return a + (b - a) * u;
}

export function normalizeDeg(deg) {
  const d = ((deg % 360) + 360) % 360;
  return d > 180 ? d - 360 : d;
}

export function lerpDeg(aDeg, bDeg, u) {
  const diff = normalizeDeg(bDeg - aDeg);
  return aDeg + diff * u;
}

/** Smooth 0 -> 1 -> 0 window with zero slope at u=0 and u=1 (safe overlays/bobbing). */
export function smoothWindow(u) {
  const x = clamp(u, 0, 1);
  return 0.5 - 0.5 * Math.cos(TAU * x);
}

/** 0 -> 1 -> 0 half-sine hump that starts and ends cleanly at 0. */
export function smoothPulse(u) {
  const x = clamp(u, 0, 1);
  return Math.sin(Math.PI * x);
}

export const ease = {
  linear: (u) => clamp(u, 0, 1),
  inQuad: (u) => { const x = clamp(u, 0, 1); return x * x; },
  outQuad: (u) => { const x = clamp(u, 0, 1); return 1 - (1 - x) * (1 - x); },
  inOutQuad: (u) => {
    const x = clamp(u, 0, 1);
    return x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2;
  },
  inCubic: (u) => { const x = clamp(u, 0, 1); return x * x * x; },
  outCubic: (u) => { const x = clamp(u, 0, 1); return 1 - Math.pow(1 - x, 3); },
  inOutCubic: (u) => {
    const x = clamp(u, 0, 1);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  },
  inOutQuart: (u) => {
    const x = clamp(u, 0, 1);
    return x < 0.5 ? 8 * Math.pow(x, 4) : 1 - Math.pow(-2 * x + 2, 4) / 2;
  },
  inOutSine: (u) => -(Math.cos(Math.PI * clamp(u, 0, 1)) - 1) / 2,
  smootherstep: (u) => {
    const x = clamp(u, 0, 1);
    return x * x * x * (x * (x * 6 - 15) + 10);
  },
  outBack: (u, s = 1.45) => {
    const x = clamp(u, 0, 1) - 1;
    return 1 + (s + 1) * x * x * x + s * x * x;
  },
  inOutBack: (u, s = 1.45) => {
    const x = clamp(u, 0, 1);
    const c2 = s * 1.525;
    return x < 0.5
      ? (Math.pow(2 * x, 2) * ((c2 + 1) * 2 * x - c2)) / 2
      : (Math.pow(2 * x - 2, 2) * ((c2 + 1) * (2 * x - 2) + c2) + 2) / 2;
  },
};

function resolveEase(easeSpec) {
  if (typeof easeSpec === 'function') return easeSpec;
  if (typeof easeSpec === 'string' && ease[easeSpec]) return ease[easeSpec];
  return ease.inOutCubic;
}

/**
 * Analytical closed-form damped spring step from `from` (with initial velocity `v0`) to `to`.
 * Exact C1 continuity at dt = 0 when chaining velocity across phases.
 */
export function stepSpring(from, to, dt, opts = {}) {
  const { freqHz = 2.2, zeta = 0.55, v0 = 0 } = opts;
  if (dt <= 0) return { value: from, velocity: v0 };
  const wn = TAU * Math.max(0.05, freqHz);
  const z = Math.max(0.05, zeta);
  const x0 = from - to;

  if (z < 0.999) {
    const wd = wn * Math.sqrt(1 - z * z);
    const A = x0;
    const B = (v0 + z * wn * x0) / wd;
    const env = Math.exp(-z * wn * dt);
    const c = Math.cos(wd * dt);
    const s = Math.sin(wd * dt);
    const disp = env * (A * c + B * s);
    const vel = env * ((B * wd - z * wn * A) * c - (A * wd + z * wn * B) * s);
    return { value: to + disp, velocity: vel };
  }
  if (z <= 1.001) {
    const env = Math.exp(-wn * dt);
    const c1 = x0;
    const c2 = v0 + wn * x0;
    const disp = env * (c1 + c2 * dt);
    const vel = env * (c2 - wn * (c1 + c2 * dt));
    return { value: to + disp, velocity: vel };
  }
  const gamma = wn * Math.sqrt(z * z - 1);
  const r1 = -z * wn + gamma;
  const r2 = -z * wn - gamma;
  const c1 = (v0 - r2 * x0) / (r1 - r2);
  const c2 = x0 - c1;
  const e1 = Math.exp(r1 * dt);
  const e2 = Math.exp(r2 * dt);
  return {
    value: to + c1 * e1 + c2 * e2,
    velocity: c1 * r1 * e1 + c2 * r2 * e2,
  };
}

/**
 * Continuous multi-waypoint Catmull-Rom steering track with arc-length
 * parameterization, analytical heading rotation, and curvature banking.
 */
export function steeringTrack(rawPoints, u, opts = {}) {
  const {
    closed = false,
    orientToTangent = true,
    headingOffsetDeg = 0,
    bankStrength = 1800,
    maxBankDeg = 18,
    arcSamplesPerSeg = 24,
  } = opts;

  const pts = rawPoints.map((p) => (Array.isArray(p) ? [p[0], p[1]] : [p.x, p.y]));
  if (pts.length === 0) return { x: 0, y: 0, rot: 0, bankDeg: 0, speed: 0, progress: 0 };
  if (pts.length === 1) return { x: pts[0][0], y: pts[0][1], rot: headingOffsetDeg, bankDeg: 0, speed: 0, progress: clamp(u, 0, 1) };

  const progress = closed ? ((u % 1) + 1) % 1 : clamp(u, 0, 1);

  function catmullPt(i) {
    if (closed) return pts[((i % pts.length) + pts.length) % pts.length];
    if (i < 0) return [2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1]];
    if (i >= pts.length) {
      const n = pts.length;
      return [2 * pts[n - 1][0] - pts[n - 2][0], 2 * pts[n - 1][1] - pts[n - 2][1]];
    }
    return pts[i];
  }

  function evalSeg(segIdx, s) {
    const p0 = catmullPt(segIdx - 1);
    const p1 = catmullPt(segIdx);
    const p2 = catmullPt(segIdx + 1);
    const p3 = catmullPt(segIdx + 2);
    const s2 = s * s;
    const s3 = s2 * s;
    const evalAxis = (a0, a1, a2, a3) =>
      0.5 * ((2 * a1) + (-a0 + a2) * s + (2 * a0 - 5 * a1 + 4 * a2 - a3) * s2 + (-a0 + 3 * a1 - 3 * a2 + a3) * s3);
    const derivAxis = (a0, a1, a2, a3) =>
      0.5 * ((-a0 + a2) + 2 * (2 * a0 - 5 * a1 + 4 * a2 - a3) * s + 3 * (-a0 + 3 * a1 - 3 * a2 + a3) * s2);
    const secondAxis = (a0, a1, a2, a3) =>
      (2 * a0 - 5 * a1 + 4 * a2 - a3) + 3 * (-a0 + 3 * a1 - 3 * a2 + a3) * s;

    return {
      x: evalAxis(p0[0], p1[0], p2[0], p3[0]),
      y: evalAxis(p0[1], p1[1], p2[1], p3[1]),
      dx: derivAxis(p0[0], p1[0], p2[0], p3[0]),
      dy: derivAxis(p0[1], p1[1], p2[1], p3[1]),
      ddx: secondAxis(p0[0], p1[0], p2[0], p3[0]),
      ddy: secondAxis(p0[1], p1[1], p2[1], p3[1]),
    };
  }

  const numSegs = closed ? pts.length : pts.length - 1;
  const table = [{ sGlobal: 0, dist: 0 }];
  let totalDist = 0;
  let prev = evalSeg(0, 0);

  for (let seg = 0; seg < numSegs; seg++) {
    for (let k = 1; k <= arcSamplesPerSeg; k++) {
      const sLocal = k / arcSamplesPerSeg;
      const cur = evalSeg(seg, sLocal);
      totalDist += Math.hypot(cur.x - prev.x, cur.y - prev.y);
      table.push({ sGlobal: seg + sLocal, dist: totalDist });
      prev = cur;
    }
  }

  let mappedGlobal = progress * numSegs;
  if (totalDist > 1e-4) {
    const targetDist = progress * totalDist;
    let lo = 0;
    let hi = table.length - 1;
    while (lo < hi - 1) {
      const mid = (lo + hi) >> 1;
      if (table[mid].dist <= targetDist) lo = mid;
      else hi = mid;
    }
    const d0 = table[lo].dist;
    const d1 = table[hi].dist;
    const frac = d1 > d0 ? (targetDist - d0) / (d1 - d0) : 0;
    mappedGlobal = lerp(table[lo].sGlobal, table[hi].sGlobal, frac);
  }

  const segIdx = Math.min(numSegs - 1, Math.floor(mappedGlobal));
  const sLocal = clamp(mappedGlobal - segIdx, 0, 1);
  const sample = evalSeg(segIdx, sLocal);
  const speed = Math.hypot(sample.dx, sample.dy);
  const headingDeg = speed > 1e-4 ? Math.atan2(sample.dy, sample.dx) * RAD2DEG + headingOffsetDeg : headingOffsetDeg;
  const denom = Math.max(1e-3, Math.pow(speed, 3));
  const curvature = (sample.dx * sample.ddy - sample.dy * sample.ddx) / denom;
  const bankDeg = clamp(-curvature * bankStrength, -maxBankDeg, maxBankDeg);

  return {
    x: sample.x,
    y: sample.y,
    rot: orientToTangent ? headingDeg : 0,
    headingDeg,
    bankDeg,
    speed,
    progress,
  };
}

/**
 * Guarantee exact C0/C1 continuity across motion phases:
 * Every segment automatically inherits the exact mathematical end state (u = 1)
 * of the previous segment — zero manual phase coordinate matching errors.
 */
export function sequence(initialState, segments, t, opts = {}) {
  const totalDur = segments.reduce((acc, s) => acc + Math.max(0.001, s.duration || 0), 0);
  const localT = opts.loop && totalDur > 0 ? ((t % totalDur) + totalDur) % totalDur : clamp(t, 0, totalDur);
  const useRotationKey = initialState && Object.prototype.hasOwnProperty.call(initialState, 'rotation') && !Object.prototype.hasOwnProperty.call(initialState, 'rot');

  const baseKeys = ['x', 'y', 'rot', 'scale', 'scaleX', 'scaleY', 'opacity'];
  let state = {
    x: 0,
    y: 0,
    rot: 0,
    scale: 1,
    scaleX: 1,
    scaleY: 1,
    opacity: 1,
    ...initialState,
  };

  function resolveTarget(seg, startState) {
    const out = { ...startState };
    if (seg.to) {
      for (const [k, v] of Object.entries(seg.to)) {
        if (typeof v === 'number') out[k] = v;
      }
    }
    if (seg.delta) {
      for (const [k, v] of Object.entries(seg.delta)) {
        if (typeof v === 'number') out[k] = (startState[k] ?? 0) + v;
      }
    }
    if (seg.spring?.to) {
      for (const [k, v] of Object.entries(seg.spring.to)) {
        if (typeof v === 'number') out[k] = v;
      }
    }
    if (seg.track?.points?.length) {
      const endSample = steeringTrack(seg.track.points, 1, seg.track);
      out.x = endSample.x;
      out.y = endSample.y;
      if (seg.track.orientToTangent !== false) {
        out.rot = endSample.rot;
        if (useRotationKey) out.rotation = endSample.rot;
      }
    }
    if (seg.customEnd) {
      Object.assign(out, seg.customEnd(startState));
    }
    return out;
  }

  let cursorTime = 0;
  for (let i = 0; i < segments.length; i++) {
    const seg = segments[i];
    const dur = Math.max(0.001, seg.duration || 0);
    const segEnd = cursorTime + dur;

    if (localT >= segEnd && i < segments.length - 1) {
      state = resolveTarget(seg, state);
      cursorTime = segEnd;
      continue;
    }

    const rawU = clamp((localT - cursorTime) / dur, 0, 1);
    const segElapsed = clamp(localT - cursorTime, 0, dur);
    const easeFn = resolveEase(seg.ease || seg.track?.ease);
    const u = easeFn(rawU);
    const endState = resolveTarget(seg, state);
    const out = { ...state, phaseIndex: i, phaseU: rawU };

    if (seg.track?.points?.length) {
      const pts = seg.track.prependStart ? [[state.x, typeof state.y === 'number' ? state.y : 0], ...seg.track.points] : seg.track.points;
      const tr = steeringTrack(pts, easeFn(rawU), seg.track);
      out.x = tr.x;
      out.y = tr.y;
      if (seg.track.orientToTangent !== false) {
        const ang = tr.rot + (seg.track.applyBank ? tr.bankDeg : 0);
        out.rot = ang;
        if (useRotationKey) out.rotation = ang;
      } else {
        if (endState.rot !== state.rot) out.rot = lerpDeg(state.rot, endState.rot, u);
        if (useRotationKey && endState.rotation !== state.rotation) out.rotation = lerpDeg(state.rotation, endState.rotation, u);
      }
      out.bankDeg = tr.bankDeg;
      for (const k of ['scale', 'scaleX', 'scaleY', 'opacity']) {
        if (endState[k] !== state[k]) out[k] = lerp(state[k], endState[k], u);
      }
    } else if (seg.spring) {
      const spOpts = seg.spring;
      for (const k of Object.keys(endState)) {
        if (typeof state[k] !== 'number' || typeof endState[k] !== 'number') continue;
        if (endState[k] === state[k]) continue;
        const res = stepSpring(state[k], endState[k], segElapsed, spOpts);
        const snapBlend = rawU > 0.88 ? ease.inOutSine((rawU - 0.88) / 0.12) : 0;
        out[k] = lerp(res.value, endState[k], snapBlend);
      }
    } else {
      const allKeys = new Set([...Object.keys(state), ...Object.keys(endState), ...baseKeys]);
      for (const k of allKeys) {
        if (typeof state[k] !== 'number' || typeof endState[k] !== 'number') continue;
        if ((k === 'rot' || k === 'rotation') && seg.shortestRot !== false) {
          out[k] = lerpDeg(state[k], endState[k], u);
        } else {
          out[k] = lerp(state[k], endState[k], u);
        }
      }
      if (seg.arcHeight) {
        out.y -= seg.arcHeight * Math.sin(Math.PI * clamp(rawU, 0, 1));
      }
    }

    if (seg.hover) {
      const env = smoothWindow(rawU);
      const cyc = seg.hover.cycles ?? 1;
      const osc = Math.sin(TAU * cyc * rawU);
      if (seg.hover.ampX) out.x += seg.hover.ampX * env * osc;
      if (seg.hover.ampY) out.y += seg.hover.ampY * env * osc;
      if (seg.hover.ampRot) {
        out.rot += seg.hover.ampRot * env * osc;
        if (useRotationKey) out.rotation += seg.hover.ampRot * env * osc;
      }
    }

    if (typeof seg.custom === 'function') {
      const merged = seg.custom(state, u, segElapsed, out, rawU);
      if (merged && typeof merged === 'object') Object.assign(out, merged);
    }

    return out;
  }

  return { ...state, phaseIndex: segments.length - 1, phaseU: 1 };
}

// ---------- Modular AE-Style Presets & Physics Helpers ----------

export const bm = {
  TAU,
  clamp,
  lerp,
  normalizeDeg,
  lerpDeg,
  smoothWindow,
  smoothPulse,
  ease,
  stepSpring,
  steeringTrack,
  sequence,
  sampleMotionPath,
  evalMotionPath,

  /** AE Motion Path + Auto-Orient + Bank */
  followPath(tl, target, pathDOrId, opts = {}) {
    const {
      start = 0,
      duration = 2,
      ease = 'power2.inOut',
      autoOrient = true,
      offsetDeg = 0,
      bankMaxDeg = 0,
      usePivotOrigin = true,
      baseX = null,
      baseY = null,
    } = opts;

    const dStr = typeof pathDOrId === 'string' ? pathDOrId : String(pathDOrId || '');
    const sampled = sampleMotionPath(dStr, 30);
    const proxy = { u: 0 };
    let prevAngle = null;

    const applyAt = (u) => {
      const pt = evalMotionPath(sampled, u);
      const bx = baseX !== null ? baseX : (usePivotOrigin ? target.pivotX : 0);
      const by = baseY !== null ? baseY : (usePivotOrigin ? target.pivotY : 0);
      target.x = pt.x - bx;
      target.y = pt.y - by;
      if (autoOrient) {
        let bank = 0;
        if (bankMaxDeg && prevAngle !== null) {
          let delta = pt.angleDeg - prevAngle;
          while (delta > 180) delta -= 360;
          while (delta < -180) delta += 360;
          bank = Math.max(-bankMaxDeg, Math.min(bankMaxDeg, delta * 3));
        }
        prevAngle = pt.angleDeg;
        target.rotation = pt.angleDeg + offsetDeg + bank;
      }
    };

    applyAt(0);
    return tl.to(proxy, {
      u: 1,
      duration,
      ease,
      onUpdate: () => applyAt(proxy.u),
    }, start);
  },

  /** Elastic pop-in from scale 0 -> 1 */
  popIn(tl, target, { start = 0, duration = 0.55, fromScale = 0.01, ease = 'back.out(1.7)' } = {}) {
    target.scaleX = fromScale;
    target.scaleY = fromScale;
    target.opacity = 0;
    return tl.to(target, { scaleX: 1, scaleY: 1, opacity: 1, duration, ease }, start);
  },

  /** Slide in with spring overshoot */
  slideIn(tl, target, { start = 0, duration = 0.65, dx = 0, dy = 80, ease = 'power3.out' } = {}) {
    const endX = target.x;
    const endY = target.y;
    target.x = endX + dx;
    target.y = endY + dy;
    target.opacity = 0;
    return tl.to(target, { x: endX, y: endY, opacity: 1, duration, ease }, start);
  },

  /** Zero-seam periodic hover/breathing loop */
  floatIdle(target, t, { ampY = 10, ampX = 0, ampRot = 0, period = 2.4, phase = 0, baseX = 0, baseY = 0, baseRot = 0 } = {}) {
    const w = (2 * Math.PI * t) / Math.max(0.1, period) + phase;
    target.x = baseX + Math.sin(w * 0.5) * ampX;
    target.y = baseY + Math.sin(w) * ampY;
    if (ampRot) target.rotation = baseRot + Math.cos(w) * ampRot;
  },

  /** Analytical pendulum/hinge swing around data-pivot */
  swing(target, t, { ampDeg = 12, period = 1.8, phase = 0, baseRot = 0 } = {}) {
    const w = (2 * Math.PI * t) / Math.max(0.1, period) + phase;
    target.rotation = baseRot + Math.sin(w) * ampDeg;
  },

  /** Continuous wheel/gear spin */
  spin(target, t, { rpm = 30, degPerSec = null, baseRot = 0 } = {}) {
    const rate = degPerSec !== null ? degPerSec : (rpm * 360) / 60;
    target.rotation = baseRot + t * rate;
  },

  /** Gravity drop + bounce offset */
  bounceDropOffset(t, { startTime = 0, height = 260, gravity = 2400, restitution = 0.52 } = {}) {
    const dt = t - startTime;
    if (dt <= 0) return { dy: -height, squashX: 1, squashY: 1 };
    let tFall = Math.sqrt((2 * height) / gravity);
    if (dt < tFall) {
      return { dy: -height + 0.5 * gravity * dt * dt, squashX: 1, squashY: 1 };
    }
    let rem = dt - tFall;
    let v = gravity * tFall * restitution;
    while (v > 20) {
      const bounceDur = (2 * v) / gravity;
      if (rem <= bounceDur) {
        const dy = -(v * rem - 0.5 * gravity * rem * rem);
        const impact = Math.max(0, 1 - Math.min(rem, bounceDur - rem) / 0.06);
        return { dy, squashX: 1 + impact * 0.14, squashY: 1 - impact * 0.14 };
      }
      rem -= bounceDur;
      v *= restitution;
    }
    return { dy: 0, squashX: 1, squashY: 1 };
  },
};
