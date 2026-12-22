#!/usr/bin/env python3
"""Minimal demo showing how create_humanoid_rig() builds a flexible, joint-tucked character armature."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from rig_svg_kit import PathBuilder, RigScene, create_humanoid_rig  # noqa: E402


def build_rig() -> RigScene:
    scene = RigScene(1280, 720, background="#e2e8f0")

    joints = {
        "hip": (640, 440),
        "neck": (640, 265),
        "head": (640, 200),
        "shoulder_l": (582, 290),
        "elbow_l": (542, 365),
        "wrist_l": (510, 430),
        "shoulder_r": (698, 290),
        "elbow_r": (762, 240),
        "wrist_r": (795, 175),
        "hip_l": (608, 450),
        "knee_l": (596, 555),
        "ankle_l": (588, 650),
        "hip_r": (672, 450),
        "knee_r": (690, 555),
        "ankle_r": (700, 650),
    }

    rig = create_humanoid_rig(
        scene,
        joints,
        prefix="hero",
        arm_back="left",
        leg_back="left",
        skin_color="#d99a6c",
        draw_base_limbs=True,
    )

    # Paint clothing & accessories directly onto standard slots
    rig["torso"].path(
        PathBuilder.smooth_poly(
            [(572, 282), (708, 282), (700, 455), (580, 455)],
            closed=True,
            tension=0.25,
        ),
        fill="#2563eb",
    )
    # Sleeves wrapping joint pivots cleanly
    rig["arm_l_upper"].limb(*joints["shoulder_l"], *joints["elbow_l"], 22, 18, fill="#1d4ed8")
    rig["arm_r_upper"].limb(*joints["shoulder_r"], *joints["elbow_r"], 22, 18, fill="#3b82f6")
    # Trousers wrapping leg pivots cleanly
    rig["leg_l_upper"].limb(*joints["hip_l"], *joints["knee_l"], 28, 22, fill="#1e293b")
    rig["leg_l_lower"].limb(*joints["knee_l"], *joints["ankle_l"], 22, 16, fill="#1e293b")
    rig["leg_r_upper"].limb(*joints["hip_r"], *joints["knee_r"], 28, 22, fill="#334155")
    rig["leg_r_lower"].limb(*joints["knee_r"], *joints["ankle_r"], 22, 16, fill="#334155")
    # Shoes
    rig["foot_l"].ellipse(578, 662, 30, 14, fill="#0f172a")
    rig["foot_r"].ellipse(712, 662, 30, 14, fill="#0f172a")
    # Back + front headwear + curved face inside local_frame
    rig["headwear_back"].ellipse(640, 198, 62, 66, fill="#1e293b")
    rig["head_base"].ellipse(640, 204, 48, 56, fill="#d99a6c")
    face = rig["face"].local_frame(640, 206, rotate=0, frame_id="hero_face_local")
    face.circle(-16, -6, 5, fill="#0f172a")
    face.circle(16, -6, 5, fill="#0f172a")
    face.path(PathBuilder().M(-14, 14).Q(0, 28, 14, 14), fill="none", stroke="#0f172a", stroke_width=4)
    rig["headwear_front"].path(
        PathBuilder.smooth_poly([(592, 188), (618, 148), (668, 150), (690, 190), (656, 174), (620, 176)], closed=True),
        fill="#1e293b",
    )
    # Anti-claw rounded palm + thumb on waving hand
    rig["hand_r"].ellipse(*joints["wrist_r"], 16, 20, fill="#d99a6c")
    rig["hand_r"].limb(782, 176, 770, 160, 7, 5, fill="#d99a6c")

    return scene
