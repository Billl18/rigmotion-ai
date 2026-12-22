#!/usr/bin/env python3
"""
Rig-Ready SVG DSL for Stage 1 (Design & Joint Rigging).
Outputs clean, hierarchical SVG with <g id="..." data-pivot="cx,cy"> and optional
hidden motion paths so Stage 2 (GSAP + @napi-rs/canvas) can animate every part cleanly.
"""

from __future__ import annotations

import math
from html import escape
from pathlib import Path


def _fmt(v: float) -> str:
    s = f"{float(v):.2f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


class PathBuilder:
    """Fluent SVG path data ('d') builder with Catmull-Rom smooth spline support."""

    def __init__(self) -> None:
        self._cmds: list[str] = []

    def M(self, x: float, y: float) -> "PathBuilder":
        self._cmds.append(f"M {_fmt(x)} {_fmt(y)}")
        return self

    def L(self, x: float, y: float) -> "PathBuilder":
        self._cmds.append(f"L {_fmt(x)} {_fmt(y)}")
        return self

    def C(self, x1: float, y1: float, x2: float, y2: float, x: float, y: float) -> "PathBuilder":
        self._cmds.append(f"C {_fmt(x1)} {_fmt(y1)}, {_fmt(x2)} {_fmt(y2)}, {_fmt(x)} {_fmt(y)}")
        return self

    def Q(self, x1: float, y1: float, x: float, y: float) -> "PathBuilder":
        self._cmds.append(f"Q {_fmt(x1)} {_fmt(y1)}, {_fmt(x)} {_fmt(y)}")
        return self

    def A(self, rx: float, ry: float, rot: float, large_arc: int, sweep: int, x: float, y: float) -> "PathBuilder":
        self._cmds.append(f"A {_fmt(rx)} {_fmt(ry)} {_fmt(rot)} {int(large_arc)} {int(sweep)} {_fmt(x)} {_fmt(y)}")
        return self

    def Z(self) -> "PathBuilder":
        self._cmds.append("Z")
        return self

    @classmethod
    def smooth_poly(cls, pts: list[tuple[float, float]], closed: bool = True, tension: float = 0.35) -> str:
        """Convert polygon points into a smooth C1 cubic Bezier path."""
        n = len(pts)
        if n < 2:
            return ""
        if n == 2:
            return f"M {_fmt(pts[0][0])} {_fmt(pts[0][1])} L {_fmt(pts[1][0])} {_fmt(pts[1][1])}"
        pb = cls().M(pts[0][0], pts[0][1])
        k = float(tension) / 2.0
        seg_count = n if closed else n - 1
        for i in range(seg_count):
            p0 = pts[(i - 1) % n] if closed else pts[max(0, i - 1)]
            p1 = pts[i]
            p2 = pts[(i + 1) % n]
            p3 = pts[(i + 2) % n] if closed else pts[min(n - 1, i + 2)]
            c1x = p1[0] + (p2[0] - p0[0]) * k
            c1y = p1[1] + (p2[1] - p0[1]) * k
            c2x = p2[0] - (p3[0] - p1[0]) * k
            c2y = p2[1] - (p3[1] - p1[1]) * k
            pb.C(c1x, c1y, c2x, c2y, p2[0], p2[1])
        if closed:
            pb.Z()
        return pb.build()

    @classmethod
    def tapered_limb(
        cls,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        r1: float,
        r2: float | None = None,
    ) -> str:
        """Build a clean rounded tapered capsule centered at joints (x1,y1) and (x2,y2) for gap-free rotation."""
        ra = max(0.5, float(r1))
        rb = ra if r2 is None else max(0.5, float(r2))
        dx = float(x2) - float(x1)
        dy = float(y2) - float(y1)
        dist = math.hypot(dx, dy)
        if dist <= abs(ra - rb) + 1e-3:
            cx, cy, r = (x1, y1, ra) if ra >= rb else (x2, y2, rb)
            return (
                f"M {_fmt(cx - r)} {_fmt(cy)} "
                f"A {_fmt(r)} {_fmt(r)} 0 1 0 {_fmt(cx + r)} {_fmt(cy)} "
                f"A {_fmt(r)} {_fmt(r)} 0 1 0 {_fmt(cx - r)} {_fmt(cy)} Z"
            )
        base_ang = math.atan2(dy, dx)
        sin_a = max(-0.9999, min(0.9999, (ra - rb) / dist))
        half_span = math.acos(sin_a)
        a_top = base_ang - half_span
        a_bot = base_ang + half_span
        p1_top = (x1 + ra * math.cos(a_top), y1 + ra * math.sin(a_top))
        p2_top = (x2 + rb * math.cos(a_top), y2 + rb * math.sin(a_top))
        p2_bot = (x2 + rb * math.cos(a_bot), y2 + rb * math.sin(a_bot))
        p1_bot = (x1 + ra * math.cos(a_bot), y1 + ra * math.sin(a_bot))
        large1 = 1 if (math.pi - half_span) > (math.pi / 2) else 0
        large2 = 1 if half_span > (math.pi / 2) else 0
        return (
            f"M {_fmt(p1_top[0])} {_fmt(p1_top[1])} "
            f"L {_fmt(p2_top[0])} {_fmt(p2_top[1])} "
            f"A {_fmt(rb)} {_fmt(rb)} 0 {large2} 1 {_fmt(p2_bot[0])} {_fmt(p2_bot[1])} "
            f"L {_fmt(p1_bot[0])} {_fmt(p1_bot[1])} "
            f"A {_fmt(ra)} {_fmt(ra)} 0 {large1} 1 {_fmt(p1_top[0])} {_fmt(p1_top[1])} Z"
        )

    def build(self) -> str:
        return " ".join(self._cmds)


def _style_attrs(
    fill: str = "none",
    stroke: str = "none",
    stroke_width: float = 0.0,
    opacity: float = 1.0,
    linecap: str = "round",
    linejoin: str = "round",
    dash: str | None = None,
) -> str:
    parts = [f'fill="{escape(str(fill))}"']
    if stroke and stroke != "none":
        parts.append(f'stroke="{escape(str(stroke))}"')
        parts.append(f'stroke-width="{_fmt(stroke_width)}"')
        parts.append(f'stroke-linecap="{escape(linecap)}"')
        parts.append(f'stroke-linejoin="{escape(linejoin)}"')
        if dash:
            parts.append(f'stroke-dasharray="{escape(dash)}"')
    if opacity < 0.999:
        parts.append(f'opacity="{_fmt(opacity)}"')
    return " ".join(parts)


class RigGroup:
    """Hierarchical <g> node carrying an id, optional joint pivot, and child shapes/groups."""

    def __init__(
        self,
        group_id: str,
        pivot: tuple[float, float] | None = None,
        opacity: float = 1.0,
        clip_path: str | None = None,
        role: str = "",
        transform: str | None = None,
    ) -> None:
        self.id = str(group_id).strip()
        if not self.id:
            raise ValueError("RigGroup id must be non-empty")
        self.pivot = (float(pivot[0]), float(pivot[1])) if pivot is not None else None
        self.opacity = float(opacity)
        self.clip_path = clip_path
        self.role = role
        self.transform = transform
        self.children: list[str | "RigGroup"] = []

    def group(
        self,
        group_id: str,
        pivot: tuple[float, float] | None = None,
        opacity: float = 1.0,
        clip_path: str | None = None,
        role: str = "",
        transform: str | None = None,
    ) -> "RigGroup":
        g = RigGroup(group_id, pivot=pivot, opacity=opacity, clip_path=clip_path, role=role, transform=transform)
        self.children.append(g)
        return g

    def local_frame(
        self,
        cx: float,
        cy: float,
        rotate: float = 0.0,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
        skew_x: float = 0.0,
        frame_id: str | None = None,
    ) -> "RigGroup":
        """Create a transformed child frame so tilted objects/icons can be drawn perfectly straight at (0, 0)."""
        ops = [f"translate({_fmt(cx)},{_fmt(cy)})"]
        if rotate:
            ops.append(f"rotate({_fmt(rotate)})")
        if skew_x:
            ops.append(f"skewX({_fmt(skew_x)})")
        if scale_x != 1.0 or scale_y != 1.0:
            ops.append(f"scale({_fmt(scale_x)},{_fmt(scale_y)})")
        fid = frame_id or f"{self.id}_local_{len(self.children)}"
        return self.group(fid, transform=" ".join(ops))

    def path(
        self,
        d: str | PathBuilder,
        fill: str = "none",
        stroke: str = "none",
        stroke_width: float = 0.0,
        opacity: float = 1.0,
        linecap: str = "round",
        linejoin: str = "round",
        dash: str | None = None,
        elem_id: str | None = None,
        role: str = "",
    ) -> "RigGroup":
        d_str = d.build() if isinstance(d, PathBuilder) else str(d)
        extra = []
        if elem_id:
            extra.append(f'id="{escape(elem_id)}"')
        if role:
            extra.append(f'data-role="{escape(role)}"')
        attrs = _style_attrs(fill, stroke, stroke_width, opacity, linecap, linejoin, dash)
        extra_s = (" " + " ".join(extra)) if extra else ""
        self.children.append(f'<path{extra_s} d="{escape(d_str)}" {attrs} />')
        return self

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        rx: float = 0.0,
        ry: float = 0.0,
        fill: str = "none",
        stroke: str = "none",
        stroke_width: float = 0.0,
        opacity: float = 1.0,
    ) -> "RigGroup":
        r_attr = f' rx="{_fmt(rx)}" ry="{_fmt(ry or rx)}"' if (rx or ry) else ""
        attrs = _style_attrs(fill, stroke, stroke_width, opacity)
        self.children.append(
            f'<rect x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(w)}" height="{_fmt(h)}"{r_attr} {attrs} />'
        )
        return self

    def circle(
        self,
        cx: float,
        cy: float,
        r: float,
        fill: str = "none",
        stroke: str = "none",
        stroke_width: float = 0.0,
        opacity: float = 1.0,
    ) -> "RigGroup":
        attrs = _style_attrs(fill, stroke, stroke_width, opacity)
        self.children.append(f'<circle cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="{_fmt(r)}" {attrs} />')
        return self

    def ellipse(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        fill: str = "none",
        stroke: str = "none",
        stroke_width: float = 0.0,
        opacity: float = 1.0,
    ) -> "RigGroup":
        attrs = _style_attrs(fill, stroke, stroke_width, opacity)
        self.children.append(f'<ellipse cx="{_fmt(cx)}" cy="{_fmt(cy)}" rx="{_fmt(rx)}" ry="{_fmt(ry)}" {attrs} />')
        return self

    def polygon(
        self,
        pts: list[tuple[float, float]],
        fill: str = "none",
        stroke: str = "none",
        stroke_width: float = 0.0,
        opacity: float = 1.0,
    ) -> "RigGroup":
        p_str = " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in pts)
        attrs = _style_attrs(fill, stroke, stroke_width, opacity)
        self.children.append(f'<polygon points="{p_str}" {attrs} />')
        return self

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        stroke: str = "#000000",
        stroke_width: float = 2.0,
        linecap: str = "round",
        opacity: float = 1.0,
        dash: str | None = None,
    ) -> "RigGroup":
        attrs = _style_attrs("none", stroke, stroke_width, opacity, linecap=linecap, dash=dash)
        self.children.append(f'<line x1="{_fmt(x1)}" y1="{_fmt(y1)}" x2="{_fmt(x2)}" y2="{_fmt(y2)}" {attrs} />')
        return self

    def limb(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        r1: float,
        r2: float | None = None,
        fill: str = "#000000",
        stroke: str = "none",
        stroke_width: float = 0.0,
        opacity: float = 1.0,
    ) -> "RigGroup":
        """Draw a joint-tucked tapered capsule limb connecting pivot (x1,y1) to (x2,y2)."""
        d = PathBuilder.tapered_limb(x1, y1, x2, y2, r1, r2)
        return self.path(d, fill=fill, stroke=stroke, stroke_width=stroke_width, opacity=opacity)

    def star(
        self,
        cx: float,
        cy: float,
        r_outer: float,
        r_inner: float | None = None,
        points: int = 5,
        fill: str = "#facc15",
        stroke: str = "none",
        stroke_width: float = 0.0,
        opacity: float = 1.0,
    ) -> "RigGroup":
        """Draw a crisp mathematically symmetrical regular star."""
        ri = float(r_outer) * 0.44 if r_inner is None else float(r_inner)
        pts = []
        total = max(3, int(points)) * 2
        for i in range(total):
            ang = -math.pi / 2 + (math.pi * i) / (total / 2)
            r = float(r_outer) if i % 2 == 0 else ri
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        return self.polygon(pts, fill=fill, stroke=stroke, stroke_width=stroke_width, opacity=opacity)

    def heart(
        self,
        cx: float,
        cy: float,
        size: float = 40.0,
        fill: str = "#f43f5e",
        stroke: str = "none",
        stroke_width: float = 0.0,
        opacity: float = 1.0,
    ) -> "RigGroup":
        """Draw a symmetrical flat vector heart centered at (cx, cy)."""
        s = float(size) / 2.0
        d = (
            PathBuilder()
            .M(cx, cy + s * 0.92)
            .C(cx - s * 1.15, cy + s * 0.25, cx - s * 1.15, cy - s * 0.85, cx, cy - s * 0.22)
            .C(cx + s * 1.15, cy - s * 0.85, cx + s * 1.15, cy + s * 0.25, cx, cy + s * 0.92)
            .Z()
        )
        return self.path(d, fill=fill, stroke=stroke, stroke_width=stroke_width, opacity=opacity)

    def cart_icon(
        self,
        cx: float,
        cy: float,
        size: float = 48.0,
        stroke: str = "#ffffff",
        stroke_width: float = 4.0,
        opacity: float = 1.0,
    ) -> "RigGroup":
        """Draw a clean symmetrical shopping-cart icon centered at (cx, cy) — combine with local_frame() for tilted coins."""
        s = float(size) / 48.0
        p = lambda x, y: (cx + x * s, cy + y * s)
        basket = PathBuilder()
        basket.M(*p(-22, -16)).L(*p(-15, -16)).L(*p(-9, 8)).L(*p(15, 8)).L(*p(20, -10)).L(*p(-13, -10))
        self.path(basket, fill="none", stroke=stroke, stroke_width=stroke_width, opacity=opacity)
        self.line(*p(-8, 14), *p(14, 14), stroke=stroke, stroke_width=stroke_width * 0.85, opacity=opacity)
        self.circle(*p(-7, 20), 3.6 * s, fill="none", stroke=stroke, stroke_width=stroke_width * 0.8, opacity=opacity)
        self.circle(*p(12, 20), 3.6 * s, fill="none", stroke=stroke, stroke_width=stroke_width * 0.8, opacity=opacity)
        return self

    def text(
        self,
        content: str,
        x: float,
        y: float,
        font_size: float = 36.0,
        fill: str = "#0f172a",
        font_family: str = "sans-serif",
        font_weight: str = "700",
        anchor: str = "middle",
        opacity: float = 1.0,
    ) -> "RigGroup":
        op = f' opacity="{_fmt(opacity)}"' if opacity < 0.999 else ""
        self.children.append(
            f'<text x="{_fmt(x)}" y="{_fmt(y)}" font-family="{escape(font_family)}" '
            f'font-size="{_fmt(font_size)}" font-weight="{escape(str(font_weight))}" '
            f'text-anchor="{escape(anchor)}" fill="{escape(fill)}"{op}>{escape(content)}</text>'
        )
        return self

    def render(self, indent: int = 2) -> str:
        pad = " " * indent
        attrs = [f'id="{escape(self.id)}"']
        if self.pivot is not None:
            attrs.append(f'data-pivot="{_fmt(self.pivot[0])},{_fmt(self.pivot[1])}"')
        if self.role:
            attrs.append(f'data-role="{escape(self.role)}"')
        if self.opacity < 0.999:
            attrs.append(f'opacity="{_fmt(self.opacity)}"')
        if self.clip_path:
            attrs.append(f'clip-path="url(#{escape(self.clip_path)})"')
        if self.transform:
            attrs.append(f'transform="{escape(self.transform)}"')
        lines = [f"{pad}<g {' '.join(attrs)}>"]
        for ch in self.children:
            if isinstance(ch, RigGroup):
                lines.append(ch.render(indent + 2))
            else:
                lines.append(f"{pad}  {ch}")
        lines.append(f"{pad}</g>")
        return "\n".join(lines)


class RigScene:
    """Root SVG container managing <defs>, named RigGroups, and motion paths."""

    def __init__(self, width: int = 1920, height: int = 1080, background: str | None = None) -> None:
        self.width = int(width)
        self.height = int(height)
        self.background = background
        self._defs: list[str] = []
        self._motion_paths: list[tuple[str, str]] = []
        self._groups: list[RigGroup] = []

    def linear_grad(
        self,
        grad_id: str,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        stops: list[tuple[float, str, float]] | list[tuple[float, str]],
        units: str = "userSpaceOnUse",
    ) -> str:
        stop_xml = []
        for st in stops:
            off = st[0]
            col = st[1]
            op = st[2] if len(st) > 2 else 1.0
            stop_xml.append(f'      <stop offset="{_fmt(off * 100)}%" stop-color="{escape(col)}" stop-opacity="{_fmt(op)}" />')
        self._defs.append(
            f'    <linearGradient id="{escape(grad_id)}" gradientUnits="{escape(units)}" '
            f'x1="{_fmt(x1)}" y1="{_fmt(y1)}" x2="{_fmt(x2)}" y2="{_fmt(y2)}">\n'
            + "\n".join(stop_xml)
            + "\n    </linearGradient>"
        )
        return f"url(#{grad_id})"

    def radial_grad(
        self,
        grad_id: str,
        cx: float,
        cy: float,
        r: float,
        stops: list[tuple[float, str, float]] | list[tuple[float, str]],
        units: str = "userSpaceOnUse",
    ) -> str:
        stop_xml = []
        for st in stops:
            off = st[0]
            col = st[1]
            op = st[2] if len(st) > 2 else 1.0
            stop_xml.append(f'      <stop offset="{_fmt(off * 100)}%" stop-color="{escape(col)}" stop-opacity="{_fmt(op)}" />')
        self._defs.append(
            f'    <radialGradient id="{escape(grad_id)}" gradientUnits="{escape(units)}" '
            f'cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="{_fmt(r)}">\n'
            + "\n".join(stop_xml)
            + "\n    </radialGradient>"
        )
        return f"url(#{grad_id})"

    def clip_rect(self, clip_id: str, x: float, y: float, w: float, h: float, rx: float = 0.0) -> str:
        r_attr = f' rx="{_fmt(rx)}" ry="{_fmt(rx)}"' if rx else ""
        self._defs.append(
            f'    <clipPath id="{escape(clip_id)}">\n'
            f'      <rect x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(w)}" height="{_fmt(h)}"{r_attr} />\n'
            f'    </clipPath>'
        )
        return clip_id

    def clip_path(self, clip_id: str, d: str | PathBuilder) -> str:
        d_str = d.build() if isinstance(d, PathBuilder) else str(d)
        self._defs.append(
            f'    <clipPath id="{escape(clip_id)}">\n'
            f'      <path d="{escape(d_str)}" />\n'
            f'    </clipPath>'
        )
        return clip_id

    def motion_path(self, path_id: str, d: str | PathBuilder) -> str:
        """Embed an invisible guide path for Stage 2 followPath/trimPath."""
        d_str = d.build() if isinstance(d, PathBuilder) else str(d)
        self._motion_paths.append((str(path_id), d_str))
        return path_id

    def group(
        self,
        group_id: str,
        pivot: tuple[float, float] | None = None,
        opacity: float = 1.0,
        clip_path: str | None = None,
        role: str = "",
        transform: str | None = None,
    ) -> RigGroup:
        g = RigGroup(group_id, pivot=pivot, opacity=opacity, clip_path=clip_path, role=role, transform=transform)
        self._groups.append(g)
        return g

    def validate(self) -> list[str]:
        seen: set[str] = set()
        dups: list[str] = []

        def _walk(g: RigGroup) -> None:
            if g.id in seen:
                dups.append(g.id)
            seen.add(g.id)
            for ch in g.children:
                if isinstance(ch, RigGroup):
                    _walk(ch)

        for root_g in self._groups:
            _walk(root_g)
        if dups:
            raise ValueError(f"Duplicate RigGroup id(s): {', '.join(dups)}")
        if not self._groups:
            raise ValueError("RigScene has no RigGroups to export.")
        return sorted(seen)

    def to_svg(self) -> str:
        self.validate()
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" viewBox="0 0 {self.width} {self.height}">'
        ]
        if self._defs:
            parts.append("  <defs>")
            parts.extend(self._defs)
            parts.append("  </defs>")
        if self.background:
            parts.append(f'  <rect id="__bg" x="0" y="0" width="{self.width}" height="{self.height}" fill="{escape(self.background)}" />')
        for g in self._groups:
            parts.append(g.render(2))
        if self._motion_paths:
            parts.append('  <g id="__motion_paths" data-role="motion-paths" opacity="0">')
            for pid, d_str in self._motion_paths:
                parts.append(f'    <path id="{escape(pid)}" data-role="motion-path" d="{escape(d_str)}" fill="none" stroke="none" />')
            parts.append("  </g>")
        parts.append("</svg>")
        return "\n".join(parts) + "\n"

    def save(self, out_path: str | Path) -> Path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.to_svg(), encoding="utf-8")
        return p


def create_humanoid_rig(
    parent: RigScene | RigGroup,
    joints: dict[str, tuple[float, float]],
    *,
    prefix: str = "char",
    arm_back: str = "right",
    leg_back: str = "right",
    radii: dict[str, float] | None = None,
    skin_color: str = "#f1c29b",
    draw_base_limbs: bool = False,
) -> dict[str, RigGroup]:
    """
    Build a parametric, joint-tucked character armature (<g id data-pivot>) from reference joint coordinates.
    Only 'hip' and 'neck' are required; arms and legs are optional (works for busts, 3/4, or full-body rigs).
    Returns a dict of named slot RigGroups ready to be clothed/styled by the caller.
    """
    if "hip" not in joints or "neck" not in joints:
        raise ValueError("joints must include at least 'hip' and 'neck' (x, y) tuples.")

    hip = joints["hip"]
    neck = joints["neck"]
    torso_len = max(40.0, math.hypot(neck[0] - hip[0], neck[1] - hip[1]))
    rad = {
        "neck": torso_len * 0.085,
        "arm_upper": torso_len * 0.105,
        "arm_fore": torso_len * 0.09,
        "arm_wrist": torso_len * 0.068,
        "leg_upper": torso_len * 0.145,
        "leg_knee": torso_len * 0.115,
        "leg_ankle": torso_len * 0.08,
    }
    if radii:
        for k, v in radii.items():
            rad[k] = float(v)

    root = parent.group(prefix, pivot=hip)
    slots: dict[str, RigGroup] = {"root": root}

    def _build_arm(side: str) -> None:
        s_code = "l" if side == "left" else "r"
        sh = joints.get(f"shoulder_{s_code}")
        el = joints.get(f"elbow_{s_code}")
        wr = joints.get(f"wrist_{s_code}")
        if sh is None:
            return
        upper = root.group(f"{prefix}_arm_{s_code}_upper", pivot=sh)
        slots[f"arm_{s_code}_upper"] = upper
        if draw_base_limbs and el is not None:
            upper.limb(sh[0], sh[1], el[0], el[1], rad["arm_upper"], rad["arm_fore"], fill=skin_color)
        if el is not None:
            fore = upper.group(f"{prefix}_arm_{s_code}_fore", pivot=el)
            slots[f"arm_{s_code}_fore"] = fore
            if draw_base_limbs and wr is not None:
                fore.limb(el[0], el[1], wr[0], wr[1], rad["arm_fore"], rad["arm_wrist"], fill=skin_color)
            if wr is not None:
                hand = fore.group(f"{prefix}_hand_{s_code}", pivot=wr)
                slots[f"hand_{s_code}"] = hand
                if draw_base_limbs:
                    hand.circle(wr[0], wr[1], rad["arm_wrist"] * 1.15, fill=skin_color)

    def _build_leg(side: str) -> None:
        s_code = "l" if side == "left" else "r"
        hp = joints.get(f"hip_{s_code}")
        kn = joints.get(f"knee_{s_code}")
        ak = joints.get(f"ankle_{s_code}")
        if hp is None:
            return
        upper = root.group(f"{prefix}_leg_{s_code}_upper", pivot=hp)
        slots[f"leg_{s_code}_upper"] = upper
        if draw_base_limbs and kn is not None:
            upper.limb(hp[0], hp[1], kn[0], kn[1], rad["leg_upper"], rad["leg_knee"], fill=skin_color)
        if kn is not None:
            lower = upper.group(f"{prefix}_leg_{s_code}_lower", pivot=kn)
            slots[f"leg_{s_code}_lower"] = lower
            if draw_base_limbs and ak is not None:
                lower.limb(kn[0], kn[1], ak[0], ak[1], rad["leg_knee"], rad["leg_ankle"], fill=skin_color)
            if ak is not None:
                foot = lower.group(f"{prefix}_foot_{s_code}", pivot=ak)
                slots[f"foot_{s_code}"] = foot

    ab = "right" if arm_back == "right" else "left"
    af = "left" if ab == "right" else "right"
    lb = "right" if leg_back == "right" else "left"
    lf = "left" if lb == "right" else "right"

    # Strict back-to-front Z-order: both legs tuck cleanly behind torso hem; only front arm overlaps torso
    _build_arm(ab)
    _build_leg(lb)
    _build_leg(lf)

    torso = root.group(f"{prefix}_torso", pivot=hip)
    slots["torso"] = torso

    head = root.group(f"{prefix}_head", pivot=neck)
    slots["head"] = head
    hw_back = head.group(f"{prefix}_headwear_back", pivot=neck)
    head_base = head.group(f"{prefix}_head_base", pivot=neck)
    face = head.group(f"{prefix}_face", pivot=neck)
    hw_front = head.group(f"{prefix}_headwear_front", pivot=neck)
    slots["headwear_back"] = hw_back
    slots["head_base"] = head_base
    slots["face"] = face
    slots["headwear_front"] = hw_front

    if draw_base_limbs:
        hd = joints.get("head")
        if hd is None:
            ux = (neck[0] - hip[0]) / torso_len
            uy = (neck[1] - hip[1]) / torso_len
            hd = (neck[0] + ux * torso_len * 0.28, neck[1] + uy * torso_len * 0.28)
        head_base.limb(neck[0], neck[1] + rad["neck"] * 0.6, hd[0], hd[1] + rad["neck"], rad["neck"], rad["neck"], fill=skin_color)

    _build_arm(af)
    return slots
