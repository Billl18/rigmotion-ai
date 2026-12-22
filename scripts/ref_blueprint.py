#!/usr/bin/env python3
"""
Pure-Python reference ruler & silhouette QA helper for RigMotion Stage 1.
Uses ONLY Pillow + numpy (zero heavy/browser dependencies, zero traced SVG junk!).

Modes:
  1) --analyze <ref_img> --width 1920 --height 1080 --grid scratch/ref_grid.png --json scratch/ref_blueprint.json [--ref-canvas scratch/ref_canvas.png] [--crop x,y,w,h] [--hint-curves]
     -> Samples border BG, foreground bbox, dominant palette hex + region bboxes, and renders numbered coordinate grid.
     -> With --crop x,y,w,h: magnifies a small detail region with TRUE CANVAS coordinates (fine 20-50px grid) + optional --hint-curves (6-12 anchor points).

  2) --overlay --ref <ref_img_or_canvas> --svg-png <preview.png> --out scratch/qa_v1.png [--step v1] [--min-iou 75] [--tol 26] [--crop x,y,w,h] [--max-rmse 28]
     -> Renders 3-panel diagnostic (ORIGINAL | 50% SVG + MAGENTA EDGE OVERLAY | SVG PREVIEW)
        and prints objective IoU%, local RGB RMSE (when --crop is used), bbox delta, worst quadrant, and exact FIX directives.

  3) --progression --ref <ref_img> --steps v1.png v2.png ... --final <final.png> --out scratch/qa_progression.png
     -> Builds horizontal visual history strip (ORIGINAL -> v1 -> v2 -> ... -> FINAL).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _hex(rgb: tuple[int, int, int] | np.ndarray) -> str:
    return f"#{int(rgb[0]):02x}{int(rgb[1]):02x}{int(rgb[2]):02x}"


def _sample_border_bg(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    strip = max(2, min(8, min(h, w) // 40))
    samples = np.concatenate(
        [
            rgb[:strip, :, :].reshape(-1, 3),
            rgb[-strip:, :, :].reshape(-1, 3),
            rgb[:, :strip, :].reshape(-1, 3),
            rgb[:, -strip:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    return np.median(samples, axis=0).astype(np.float32)


def _load_rgba_on_bg(path: Path, target_w: int, target_h: int, fit_bg: tuple[int, int, int] | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (rgb_uint8[H,W,3], fg_mask_bool[H,W], bg_rgb_float32[3]) letterboxed inside target_w x target_h."""
    src = Image.open(path).convert("RGBA")
    sw, sh = src.size
    arr = np.asarray(src)
    has_alpha_bg = bool((arr[:, :, 3] < 245).mean() > 0.04)

    if fit_bg is not None:
        bg_rgb = np.array(fit_bg, dtype=np.float32)
    elif has_alpha_bg:
        bg_rgb = np.array([255.0, 255.0, 255.0], dtype=np.float32)
    else:
        bg_rgb = _sample_border_bg(arr[:, :, :3])

    scale = min(target_w / max(1, sw), target_h / max(1, sh))
    nw = max(1, int(round(sw * scale)))
    nh = max(1, int(round(sh * scale)))
    ox = (target_w - nw) // 2
    oy = (target_h - nh) // 2

    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas_rgba = Image.new("RGBA", (target_w, target_h), (int(bg_rgb[0]), int(bg_rgb[1]), int(bg_rgb[2]), 0 if has_alpha_bg else 255))
    canvas_rgba.paste(resized, (ox, oy), resized)

    bg_solid = Image.new("RGBA", (target_w, target_h), (int(bg_rgb[0]), int(bg_rgb[1]), int(bg_rgb[2]), 255))
    composited = Image.alpha_composite(bg_solid, canvas_rgba).convert("RGB")
    rgb = np.asarray(composited, dtype=np.uint8)
    alpha = np.asarray(canvas_rgba, dtype=np.uint8)[:, :, 3]
    return rgb, alpha, bg_rgb


def _foreground_mask(rgb: np.ndarray, alpha: np.ndarray, bg_rgb: np.ndarray, tol: float = 26.0) -> np.ndarray:
    if (alpha < 245).mean() > 0.04:
        return alpha > 40
    diff = np.linalg.norm(rgb.astype(np.float32) - bg_rgb.reshape(1, 1, 3), axis=2)
    mask = diff > tol
    # Remove isolated 1px speckles with cheap 3x3 neighbor vote
    if mask.any() and mask.shape[0] >= 3 and mask.shape[1] >= 3:
        m = mask.astype(np.uint8)
        nb = (
            m[:-2, :-2] + m[:-2, 1:-1] + m[:-2, 2:]
            + m[1:-1, :-2] + m[1:-1, 1:-1] + m[1:-1, 2:]
            + m[2:, :-2] + m[2:, 1:-1] + m[2:, 2:]
        )
        cleaned = np.zeros_like(mask)
        cleaned[1:-1, 1:-1] = nb >= 4
        return cleaned
    return mask


def _bbox_from_mask(mask: np.ndarray) -> tuple[int, int, int, int] | None:
    ys, xs = np.nonzero(mask)
    if xs.size == 0:
        return None
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    return (x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def _edge_mask(mask: np.ndarray, thickness: int = 2) -> np.ndarray:
    if not mask.any():
        return mask
    eroded = mask.copy()
    for _ in range(max(1, thickness)):
        p = np.pad(eroded, 1, mode="constant", constant_values=False)
        eroded = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return mask & (~eroded)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for cand in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/DejaVuSans-Bold.ttf",
    ):
        if Path(cand).is_file():
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _draw_grid(rgb: np.ndarray, out_path: Path, step_minor: int = 100, step_major: int = 200) -> None:
    im = Image.fromarray(rgb).convert("RGBA")
    h, w, _ = rgb.shape
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = _load_font(max(14, min(22, w // 85)))

    for x in range(0, w, step_minor):
        is_maj = (x % step_major == 0)
        draw.line([(x, 0), (x, h)], fill=(0, 180, 255, 130 if is_maj else 65), width=2 if is_maj else 1)
        if is_maj:
            draw.rectangle([x + 2, 2, x + 56, 26], fill=(15, 23, 42, 200))
            draw.text((x + 6, 4), str(x), fill=(248, 250, 252, 255), font=font)
    for y in range(0, h, step_minor):
        is_maj = (y % step_major == 0)
        draw.line([(0, y), (w, y)], fill=(0, 180, 255, 130 if is_maj else 65), width=2 if is_maj else 1)
        if is_maj and y > 0:
            draw.rectangle([2, y + 2, 56, y + 26], fill=(15, 23, 42, 200))
            draw.text((6, y + 4), str(y), fill=(248, 250, 252, 255), font=font)

    # Subtle center crosshair
    cx, cy = w // 2, h // 2
    draw.line([(cx - 24, cy), (cx + 24, cy)], fill=(255, 64, 64, 210), width=3)
    draw.line([(cx, cy - 24), (cx, cy + 24)], fill=(255, 64, 64, 210), width=3)

    merged = Image.alpha_composite(im, overlay).convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    merged.save(out_path)


def _parse_crop(crop_str: str, w: int, h: int) -> tuple[int, int, int, int] | None:
    if not crop_str:
        return None
    parts = [int(round(float(t.strip()))) for t in crop_str.split(",") if t.strip()]
    if len(parts) != 4:
        raise ValueError("--crop must be 'x,y,w,h'")
    x, y, cw, ch = parts
    x0 = max(0, min(w - 2, x))
    y0 = max(0, min(h - 2, y))
    x1 = max(x0 + 2, min(w, x + cw))
    y1 = max(y0 + 2, min(h, y + ch))
    return (x0, y0, x1 - x0, y1 - y0)


def _draw_zoom_grid(crop_rgb: np.ndarray, crop_box: tuple[int, int, int, int], out_path: Path) -> None:
    x0, y0, cw, ch = crop_box
    scale = max(2, min(5, int(round(900 / max(cw, ch)))))
    zw, zh = cw * scale, ch * scale
    im = Image.fromarray(crop_rgb).resize((zw, zh), Image.Resampling.NEAREST).convert("RGBA")
    overlay = Image.new("RGBA", (zw, zh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    step = 10 if max(cw, ch) <= 140 else (20 if max(cw, ch) <= 320 else 40)
    maj = step * 2
    font = _load_font(15)

    first_x = ((x0 + step - 1) // step) * step
    for gx in range(first_x, x0 + cw, step):
        lx = (gx - x0) * scale
        is_maj = (gx % maj == 0)
        draw.line([(lx, 0), (lx, zh)], fill=(0, 190, 255, 165 if is_maj else 80), width=2 if is_maj else 1)
        if is_maj:
            draw.rectangle([lx + 2, 2, lx + 48, 22], fill=(15, 23, 42, 215))
            draw.text((lx + 5, 3), str(gx), fill=(255, 255, 255, 255), font=font)

    first_y = ((y0 + step - 1) // step) * step
    for gy in range(first_y, y0 + ch, step):
        ly = (gy - y0) * scale
        is_maj = (gy % maj == 0)
        draw.line([(0, ly), (zw, ly)], fill=(0, 190, 255, 165 if is_maj else 80), width=2 if is_maj else 1)
        if is_maj and ly > 20:
            draw.rectangle([2, ly + 2, 48, ly + 22], fill=(15, 23, 42, 215))
            draw.text((5, ly + 3), str(gy), fill=(255, 255, 255, 255), font=font)

    merged = Image.alpha_composite(im, overlay).convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    merged.save(out_path)


def _extract_curve_hints(crop_rgb: np.ndarray, crop_mask: np.ndarray, crop_box: tuple[int, int, int, int], max_contours: int = 4) -> list[dict]:
    """Return minimal simplified anchor-point hints (6-12 pts in TRUE CANVAS coords) if OpenCV is installed."""
    try:
        import cv2  # type: ignore
    except Exception:
        return []
    x0, y0, _, _ = crop_box
    m8 = (crop_mask.astype(np.uint8)) * 255
    contours, _ = cv2.findContours(m8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)
    hints: list[dict] = []
    for cnt in contours:
        area = float(cv2.contourArea(cnt))
        if area < 45.0:
            continue
        peri = float(cv2.arcLength(cnt, True))
        eps = max(1.8, peri * 0.022)
        approx = cv2.approxPolyDP(cnt, eps, True)
        # Re-adjust epsilon slightly so point count stays clean (<= 14 anchors)
        while len(approx) > 14 and eps < peri * 0.15:
            eps *= 1.35
            approx = cv2.approxPolyDP(cnt, eps, True)
        pts = [[int(pt[0][0] + x0), int(pt[0][1] + y0)] for pt in approx]
        if len(pts) < 3:
            continue
        mask_c = np.zeros(crop_mask.shape, dtype=np.uint8)
        cv2.drawContours(mask_c, [cnt], -1, 255, -1)
        med = np.median(crop_rgb[mask_c > 0], axis=0)
        hints.append({"area": int(round(area)), "hex": _hex(med), "smooth_poly_pts": pts})
        if len(hints) >= max_contours:
            break
    return hints


def cmd_analyze(args: argparse.Namespace) -> int:
    ref_p = Path(args.analyze).resolve()
    if not ref_p.is_file():
        print(f"[error] Reference image not found: {ref_p}", file=sys.stderr)
        return 1

    w, h = int(args.width), int(args.height)
    rgb, alpha, bg_rgb = _load_rgba_on_bg(ref_p, w, h)
    crop_box = _parse_crop(args.crop, w, h)

    if crop_box is not None:
        x0, y0, cw, ch = crop_box
        c_rgb = rgb[y0 : y0 + ch, x0 : x0 + cw]
        c_alpha = alpha[y0 : y0 + ch, x0 : x0 + cw]
        c_bg = _sample_border_bg(c_rgb)
        c_fg = _foreground_mask(c_rgb, c_alpha, c_bg, tol=max(16.0, args.tol * 0.85))
        grid_out = Path(args.grid or "scratch/zoom_grid.png").resolve()
        _draw_zoom_grid(c_rgb, crop_box, grid_out)
        hints = _extract_curve_hints(c_rgb, c_fg, crop_box) if args.hint_curves else []
        # Local dominant palette
        q_quant = Image.fromarray(c_rgb).quantize(colors=8, method=Image.Quantize.MEDIANCUT)
        q_idx = np.asarray(q_quant)
        pal_raw = q_quant.getpalette() or []
        fg_total = max(1, int(c_fg.sum()))
        local_pal = []
        if c_fg.any():
            for idx in np.unique(q_idx[c_fg]):
                sub = (q_idx == idx) & c_fg
                pct = int(sub.sum()) / fg_total * 100.0
                if pct < 2.0:
                    continue
                r, g, b = pal_raw[idx * 3 : idx * 3 + 3]
                local_pal.append({"hex": _hex((r, g, b)), "pct": round(pct, 1)})
            local_pal.sort(key=lambda d: d["pct"], reverse=True)
        print(f"[ok] Zoom Grid (true canvas coords): {grid_out}")
        print(f"CROP_BOX: [{x0}, {y0}, {cw}, {ch}] | LOCAL_BG: {_hex(np.round(c_bg))}")
        print("LOCAL_PALETTE:", ", ".join(f"{p['hex']}({p['pct']:.0f}%)" for p in local_pal[:6]))
        if hints:
            print("CURVE_HINTS (ruler anchors ONLY — wrap with smooth_poly, NOT raw trace):")
            for i, hn in enumerate(hints, start=1):
                print(f"  Contour {i} ({hn['hex']}, area={hn['area']}px, {len(hn['smooth_poly_pts'])} pts): {hn['smooth_poly_pts']}")
        elif args.hint_curves:
            print("CURVE_HINTS: (no OpenCV contours found or cv2 unavailable; read fine zoom grid manually)")
        return 0
    fg = _foreground_mask(rgb, alpha, bg_rgb, tol=args.tol)
    bbox = _bbox_from_mask(fg)

    palette_info = []
    if fg.any():
        # Quantize downsampled image for speed & clean flat regions
        q_scale = min(1.0, 480.0 / max(w, h))
        qw, qh = max(32, int(round(w * q_scale))), max(32, int(round(h * q_scale)))
        q_im = Image.fromarray(rgb).resize((qw, qh), Image.Resampling.BILINEAR)
        q_fg = np.asarray(Image.fromarray((fg * 255).astype(np.uint8)).resize((qw, qh), Image.Resampling.NEAREST)) > 127
        q_quant = q_im.quantize(colors=max(4, min(16, args.colors + 2)), method=Image.Quantize.MEDIANCUT)
        q_idx = np.asarray(q_quant)
        pal_raw = q_quant.getpalette() or []
        fg_total = int(q_fg.sum())
        entries = []
        for idx in np.unique(q_idx[q_fg]):
            sub = (q_idx == idx) & q_fg
            cnt = int(sub.sum())
            pct = cnt / max(1, fg_total) * 100.0
            if pct < 1.2:
                continue
            r, g, b = pal_raw[idx * 3 : idx * 3 + 3]
            sub_bb = _bbox_from_mask(sub)
            if not sub_bb:
                continue
            bx = int(round(sub_bb[0] / q_scale))
            by = int(round(sub_bb[1] / q_scale))
            bw = int(round(sub_bb[2] / q_scale))
            bh = int(round(sub_bb[3] / q_scale))
            entries.append({
                "hex": _hex((r, g, b)),
                "pct": round(pct, 1),
                "bbox": [bx, by, bw, bh],
                "center": [bx + bw // 2, by + bh // 2],
            })
        entries.sort(key=lambda d: d["pct"], reverse=True)
        palette_info = entries[: args.colors]

    # Quadrant occupancy inside foreground bbox (for rough balance cue)
    quads = {}
    if bbox:
        bx, by, bw, bh = bbox
        mx, my = bx + bw // 2, by + bh // 2
        for name, sl in (
            ("TL", fg[by:my, bx:mx]),
            ("TR", fg[by:my, mx : bx + bw]),
            ("BL", fg[my : by + bh, bx:mx]),
            ("BR", fg[my : by + bh, mx : bx + bw]),
        ):
            quads[name] = round(float(sl.mean() * 100.0) if sl.size else 0.0, 1)

    grid_out = Path(args.grid or "scratch/ref_grid.png").resolve()
    json_out = Path(args.json or "scratch/ref_blueprint.json").resolve()
    canvas_out = Path(args.ref_canvas or "scratch/ref_canvas.png").resolve()

    _draw_grid(rgb, grid_out)
    canvas_out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb).save(canvas_out)

    data = {
        "canvas": [w, h],
        "bg_hex": _hex(np.round(bg_rgb)),
        "foreground_bbox": list(bbox) if bbox else [0, 0, w, h],
        "foreground_center": [bbox[0] + bbox[2] // 2, bbox[1] + bbox[3] // 2] if bbox else [w // 2, h // 2],
        "foreground_aspect": round(bbox[2] / max(1, bbox[3]), 3) if bbox else round(w / h, 3),
        "quadrant_fill_pct": quads,
        "palette": palette_info,
        "note": "Use hex, bbox, and grid coordinates as a RULER only. Draw clean SVG primitives/smooth_poly (minimal nodes), NEVER paste raw trace paths.",
    }
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(data, indent=2), encoding="utf-8")

    print(f"[ok] Grid: {grid_out}")
    print(f"[ok] Ref Canvas: {canvas_out}")
    print(f"[ok] Blueprint JSON: {json_out}")
    print(f"CANVAS: {w}x{h} | BG_HEX: {data['bg_hex']}")
    print(f"FG_BBOX: {data['foreground_bbox']} (x, y, w, h) | CENTER: {data['foreground_center']} | ASPECT: {data['foreground_aspect']}")
    print("PALETTE (top foreground colors + bbox):")
    for p in palette_info:
        print(f"  {p['hex']} | {p['pct']:4.1f}% | bbox={p['bbox']} | center={p['center']}")
    return 0


def _estimate_shift_hint(ref_rgb: np.ndarray, svg_rgb: np.ndarray, max_shift: int = 28) -> tuple[int, int, float, float]:
    """Find small (dx, dy) shift of SVG patch that best lowers RGB RMSE against REF patch."""
    h, w, _ = ref_rgb.shape
    scale = min(1.0, 96.0 / max(1, max(w, h)))
    sw, sh = max(24, int(round(w * scale))), max(24, int(round(h * scale)))
    ra = np.asarray(Image.fromarray(ref_rgb).resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)
    sa = np.asarray(Image.fromarray(svg_rgb).resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)
    base_rmse = float(np.sqrt(np.mean((ra - sa) ** 2)))
    lim = max(2, int(round(max_shift * scale)))
    best = (0, 0, base_rmse)
    for dy in range(-lim, lim + 1, 2):
        for dx in range(-lim, lim + 1, 2):
            if dx == 0 and dy == 0:
                continue
            rx0, rx1 = max(0, dx), min(sw, sw + dx)
            ry0, ry1 = max(0, dy), min(sh, sh + dy)
            sx0, sx1 = max(0, -dx), min(sw, sw - dx)
            sy0, sy1 = max(0, -dy), min(sh, sh - dy)
            if rx1 - rx0 < sw // 2 or ry1 - ry0 < sh // 2:
                continue
            err = float(np.sqrt(np.mean((ra[ry0:ry1, rx0:rx1] - sa[sy0:sy1, sx0:sx1]) ** 2)))
            if err < best[2]:
                best = (dx, dy, err)
    return (int(round(best[0] / scale)), int(round(best[1] / scale)), base_rmse, best[2])


def cmd_overlay(args: argparse.Namespace) -> int:
    ref_p = Path(args.ref).resolve()
    svg_p = Path(args.svg_png).resolve()
    out_p = Path(args.out).resolve()
    if not ref_p.is_file() or not svg_p.is_file():
        print("[error] --ref or --svg-png not found", file=sys.stderr)
        return 1

    svg_probe = Image.open(svg_p)
    tw, th = svg_probe.size
    ref_rgb, ref_a, ref_bg = _load_rgba_on_bg(ref_p, tw, th)
    svg_rgb, svg_a, svg_bg = _load_rgba_on_bg(svg_p, tw, th)

    ref_fg = _foreground_mask(ref_rgb, ref_a, ref_bg, tol=args.tol)
    svg_fg = _foreground_mask(svg_rgb, svg_a, svg_bg, tol=args.tol)
    crop_box = _parse_crop(args.crop, tw, th)

    iou_reliable = True
    color_match_pct = 100.0
    shift_info = None
    if crop_box is not None:
        x0, y0, cw, ch = crop_box
        ref_view = ref_rgb[y0 : y0 + ch, x0 : x0 + cw]
        svg_view = svg_rgb[y0 : y0 + ch, x0 : x0 + cw]
        c_bg = _sample_border_bg(ref_view)
        ref_mask_v = _foreground_mask(ref_view, ref_a[y0 : y0 + ch, x0 : x0 + cw], c_bg, tol=max(16.0, args.tol * 0.85))
        svg_mask_v = _foreground_mask(svg_view, svg_a[y0 : y0 + ch, x0 : x0 + cw], _sample_border_bg(svg_view), tol=max(16.0, args.tol * 0.85))
        diff_px = np.max(np.abs(ref_view.astype(np.int16) - svg_view.astype(np.int16)), axis=2)
        color_match_pct = float((diff_px <= 26).mean() * 100.0)
        rmse = float(np.sqrt(np.mean((ref_view.astype(np.float32) - svg_view.astype(np.float32)) ** 2)))
        if ref_mask_v.mean() > 0.88 or svg_mask_v.mean() > 0.88:
            iou_reliable = False
        shift_info = _estimate_shift_hint(ref_view, svg_view)
    else:
        ref_view, svg_view = ref_rgb, svg_rgb
        ref_mask_v, svg_mask_v = ref_fg, svg_fg
        diff_px = np.max(np.abs(ref_rgb.astype(np.int16) - svg_rgb.astype(np.int16)), axis=2)
        color_match_pct = float((diff_px <= 26).mean() * 100.0)
        rmse = float(np.sqrt(np.mean((ref_rgb.astype(np.float32) - svg_rgb.astype(np.float32)) ** 2)))

    vw, vh = ref_view.shape[1], ref_view.shape[0]
    inter = int((ref_mask_v & svg_mask_v).sum())
    union = int((ref_mask_v | svg_mask_v).sum())
    iou = (inter / max(1, union)) * 100.0

    r_bb = _bbox_from_mask(ref_mask_v) or (0, 0, vw, vh)
    s_bb = _bbox_from_mask(svg_mask_v) or (0, 0, vw, vh)
    r_cx, r_cy = r_bb[0] + r_bb[2] / 2.0, r_bb[1] + r_bb[3] / 2.0
    s_cx, s_cy = s_bb[0] + s_bb[2] / 2.0, s_bb[1] + s_bb[3] / 2.0
    dx = int(round(r_cx - s_cx))
    dy = int(round(r_cy - s_cy))
    dw = int(round(r_bb[2] - s_bb[2]))
    dh = int(round(r_bb[3] - s_bb[3]))

    # Quadrant error analysis (gives smaller AI models exact literal directives!)
    mx, my = int(r_cx), int(r_cy)
    quad_defs = (
        ("KIRI ATAS (TL)", (slice(r_bb[1], max(r_bb[1] + 1, my)), slice(r_bb[0], max(r_bb[0] + 1, mx)))),
        ("KANAN ATAS (TR)", (slice(r_bb[1], max(r_bb[1] + 1, my)), slice(mx, max(mx + 1, r_bb[0] + r_bb[2])))),
        ("KIRI BAWAH (BL)", (slice(my, max(my + 1, r_bb[1] + r_bb[3])), slice(r_bb[0], max(r_bb[0] + 1, mx)))),
        ("KANAN BAWAH (BR)", (slice(my, max(my + 1, r_bb[1] + r_bb[3])), slice(mx, max(mx + 1, r_bb[0] + r_bb[2])))),
    )
    worst_q = ("-", 0.0, "")
    for qname, sl in quad_defs:
        rq = ref_mask_v[sl]
        sq = svg_mask_v[sl]
        if rq.size == 0:
            continue
        if not iou_reliable:
            err_ratio = float((diff_px[sl] > 26).mean() * 100.0)
            action = "DETAIL/WARNA BELUM SAMA (rapikan bentuk & posisi di area ini)"
        else:
            miss = int((rq & ~sq).sum())
            extra = int((sq & ~rq).sum())
            err_ratio = (miss + extra) / float(max(1, rq.size)) * 100.0
            action = "KURANG LUAS (tambah/perbesar bentuk ke area ini)" if miss >= extra else "KELEBIHAN (kecilkan/rapikan bentuk dari area ini)"
        if err_ratio > worst_q[1]:
            worst_q = (qname, err_ratio, action)

    # Build 3-panel visual image
    pw = 520 if crop_box is not None else min(640, vw)
    ph = max(160, min(560, int(round(pw * vh / max(1, vw)))))
    pad = 14
    hdr_h = 44
    label_h = 26
    sheet_w = pad * 4 + pw * 3
    sheet_h = hdr_h + label_h + ph + pad * 2

    # Overlay image: 50% SVG blend + bright magenta edge (or mismatch highlight on multi-bg crops)
    ov_arr = (ref_view.astype(np.float32) * 0.55 + svg_view.astype(np.float32) * 0.45).clip(0, 255).astype(np.uint8)
    if iou_reliable:
        edge = _edge_mask(svg_mask_v, thickness=max(1, vw // 260))
        ov_arr[edge] = np.array([255, 0, 220], dtype=np.uint8)
    else:
        edge = _edge_mask(diff_px > 28, thickness=1)
        ov_arr[edge] = np.array([255, 0, 220], dtype=np.uint8)
    ov_im = Image.fromarray(ov_arr)
    ov_d = ImageDraw.Draw(ov_im)
    if iou_reliable:
        box_w = max(1, vw // 280)
        ov_d.rectangle([r_bb[0], r_bb[1], r_bb[0] + r_bb[2], r_bb[1] + r_bb[3]], outline=(255, 64, 64), width=box_w)
        ov_d.rectangle([s_bb[0], s_bb[1], s_bb[0] + s_bb[2], s_bb[1] + s_bb[3]], outline=(0, 230, 255), width=box_w)

    sheet = Image.new("RGB", (sheet_w, sheet_h), (15, 23, 42))
    sd = ImageDraw.Draw(sheet)
    if crop_box is not None:
        if iou_reliable:
            passed = (iou >= args.min_iou) and (rmse <= args.max_rmse)
            metric_s = f"IoU={iou:.1f}% (min {args.min_iou:.0f}%) | MATCH={color_match_pct:.1f}%"
        else:
            passed = (color_match_pct >= args.min_iou) and (rmse <= args.max_rmse)
            metric_s = f"IoU=N/A (multi-bg) | MATCH={color_match_pct:.1f}% (min {args.min_iou:.0f}%)"
        tag = f"ZOOM {args.step.upper()} [{crop_box[0]},{crop_box[1]},{crop_box[2]}x{crop_box[3]}]"
        hdr_text = f"{tag} | {metric_s} | RMSE={rmse:.1f} (max {args.max_rmse:.0f}) | GATE: {'PASS' if passed else 'FIX'}"
    else:
        passed = iou >= args.min_iou
        hdr_text = f"{args.step.upper()} | IoU={iou:.1f}% (min {args.min_iou:.0f}%) | dx={dx:+d}px dy={dy:+d}px dw={dw:+d}px dh={dh:+d}px | GATE: {'PASS' if passed else 'FIX'}"
    status = "PASS" if passed else "FIX"
    hdr_col = (22, 101, 52) if passed else (153, 27, 27)
    sd.rectangle([0, 0, sheet_w, hdr_h], fill=hdr_col)
    sd.text((pad, 12), hdr_text, fill=(255, 255, 255), font=_load_font(16))

    f_lbl = _load_font(15)
    res_mode = Image.Resampling.NEAREST if (crop_box is not None and max(vw, vh) < pw) else Image.Resampling.LANCZOS
    mid_lbl = "2. OVERLAY (magenta=SVG edge, cyan=SVG bbox)" if iou_reliable else "2. OVERLAY (magenta=pixel mismatch)"
    panels = (
        ("1. ORIGINAL REF (red=ref bbox)" if iou_reliable else "1. ORIGINAL REF", Image.fromarray(ref_view)),
        (mid_lbl, ov_im),
        ("3. SVG PREVIEW", Image.fromarray(svg_view)),
    )
    for i, (lbl, pim) in enumerate(panels):
        px = pad + i * (pw + pad)
        py = hdr_h + pad
        sd.text((px, py), lbl, fill=(226, 232, 240), font=f_lbl)
        sheet.paste(pim.resize((pw, ph), res_mode), (px, py + label_h))

    out_p.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_p)

    print(f"[ok] Overlay QA: {out_p}")
    if crop_box is not None:
        if iou_reliable:
            print(f"ZOOM_GATE: {status} (IoU={iou:.1f}% min={args.min_iou:.0f}%, MATCH={color_match_pct:.1f}%, RGB_RMSE={rmse:.1f} max={args.max_rmse:.0f})")
        else:
            print(f"ZOOM_GATE: {status} (IoU=N/A multi-bg, MATCH={color_match_pct:.1f}% min={args.min_iou:.0f}%, RGB_RMSE={rmse:.1f} max={args.max_rmse:.0f})")
        if rmse > args.max_rmse:
            print(f"FIX_DETAIL: detail internal/warna/kurva dalam crop masih jauh dari asli (RMSE={rmse:.1f} > {args.max_rmse:.0f}) -> perhalus bentuk kurva & warna sesuai zoom grid!")
        if shift_info is not None:
            sdx, sdy, base_e, best_e = shift_info
            if (abs(sdx) >= 3 or abs(sdy) >= 3) and (base_e - best_e) >= 4.0:
                print(f"SHIFT_HINT: geser isi crop X={sdx:+d}px, Y={sdy:+d}px (estimasi RMSE {base_e:.1f} -> {best_e:.1f})")
    else:
        print(f"GATE: {status} (IoU={iou:.1f}%, min={args.min_iou:.0f}%)")
    if iou_reliable:
        print(f"REF_BBOX: {list(r_bb)} | SVG_BBOX: {list(s_bb)}")
        if abs(dx) > 12 or abs(dy) > 12 or abs(dw) > 20 or abs(dh) > 20:
            print(f"FIX_BBOX: geser X={dx:+d}px, Y={dy:+d}px | ubah lebar={dw:+d}px, tinggi={dh:+d}px")
        else:
            print("FIX_BBOX: posisi dan ukuran bbox sudah rapat.")
    if worst_q[1] > 4.0:
        print(f"FIX_QUADRANT: area terburuk = {worst_q[0]} (err={worst_q[1]:.1f}%) -> {worst_q[2]}")
    return (1 if (args.strict and not passed) else 0)


def cmd_progression(args: argparse.Namespace) -> int:
    ref_p = Path(args.ref).resolve()
    out_p = Path(args.out).resolve()
    items: list[tuple[str, Path]] = [("ORIGINAL", ref_p)]
    for i, sp in enumerate(args.steps or [], start=1):
        items.append((f"v{i}", Path(sp).resolve()))
    if args.final:
        items.append(("FINAL", Path(args.final).resolve()))

    valid = [(lbl, p) for lbl, p in items if p.is_file()]
    if not valid:
        print("[error] No valid images for --progression", file=sys.stderr)
        return 1

    th = 360
    pad = 14
    lbl_h = 26
    resized = []
    for lbl, p in valid:
        im = Image.open(p).convert("RGB")
        tw = max(120, int(round(th * im.width / max(1, im.height))))
        resized.append((lbl, im.resize((tw, th), Image.Resampling.LANCZOS)))

    total_w = pad + sum(im.width + pad for _, im in resized)
    sheet = Image.new("RGB", (total_w, th + lbl_h + pad * 2), (15, 23, 42))
    sd = ImageDraw.Draw(sheet)
    f_lbl = _load_font(16)
    cx = pad
    for lbl, im in resized:
        sd.text((cx, pad), lbl, fill=(248, 250, 252), font=f_lbl)
        sheet.paste(im, (cx, pad + lbl_h))
        cx += im.width + pad

    out_p.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_p)
    print(f"[ok] Progression strip ({len(resized)} panels): {out_p}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Reference ruler, overlay IoU QA, and progression builder for RigMotion.")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--analyze", help="Reference image path to measure & draw coordinate grid.")
    mode.add_argument("--overlay", action="store_true", help="Compare SVG preview against reference with magenta outline & IoU.")
    mode.add_argument("--progression", action="store_true", help="Build horizontal ORIGINAL -> v1 -> ... -> FINAL strip.")

    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--colors", type=int, default=8)
    p.add_argument("--tol", type=float, default=26.0)
    p.add_argument("--grid", default="scratch/ref_grid.png")
    p.add_argument("--json", default="scratch/ref_blueprint.json")
    p.add_argument("--ref-canvas", default="scratch/ref_canvas.png")

    p.add_argument("--ref", default="")
    p.add_argument("--svg-png", default="")
    p.add_argument("--out", default="scratch/qa_v1.png")
    p.add_argument("--step", default="v1")
    p.add_argument("--min-iou", type=float, default=75.0)
    p.add_argument("--max-rmse", type=float, default=28.0)
    p.add_argument("--crop", default="", help="Optional 'x,y,w,h' zoom crop in canvas/preview coordinates.")
    p.add_argument("--hint-curves", action="store_true", help="Print minimal Douglas-Peucker anchor hints for --crop.")
    p.add_argument("--strict", action="store_true")

    p.add_argument("--steps", nargs="*", default=[])
    p.add_argument("--final", default="")
    args = p.parse_args()

    if args.analyze:
        return cmd_analyze(args)
    if args.overlay:
        return cmd_overlay(args)
    return cmd_progression(args)


if __name__ == "__main__":
    raise SystemExit(main())
