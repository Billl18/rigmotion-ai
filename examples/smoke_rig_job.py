"""Minimal Rig-Ready SVG example: rocket with nested fins, flame, and curved motion path."""

from rig_svg_kit import PathBuilder, RigScene


def build_rig() -> RigScene:
    scene = RigScene(1920, 1080)

    body_grad = scene.linear_grad("rocket_grad", 260, 775, 260, 865, [(0.0, "#f8fafc"), (1.0, "#94a3b8")])
    flame_grad = scene.radial_grad("flame_grad", 180, 820, 65, [(0.0, "#fef08a"), (0.55, "#f97316"), (1.0, "#ef4444")])

    # Motion route for AE-style followPath + trimPath
    route = PathBuilder().M(260, 820).C(620, 780, 960, 260, 1620, 280).build()
    scene.motion_path("route_main", route)

    # Rocket centered around local origin (260, 820) so pivot sits cleanly at center
    rocket = scene.group("rocket", pivot=(260, 820))

    flame = rocket.group("flame", pivot=(185, 820))
    flame.path(
        PathBuilder().M(195, 795).Q(115, 820, 195, 845).Z(),
        fill=flame_grad,
    )

    fins = rocket.group("fins", pivot=(210, 820))
    fins.polygon([(195, 792), (165, 755), (235, 792)], fill="#ef4444")
    fins.polygon([(195, 848), (165, 885), (235, 848)], fill="#ef4444")

    hull = rocket.group("hull", pivot=(260, 820))
    hull.path(
        PathBuilder().M(190, 790).Q(275, 775, 340, 820).Q(275, 865, 190, 850).Z(),
        fill=body_grad,
        stroke="#1e293b",
        stroke_width=4,
    )
    hull.circle(272, 820, 16, fill="#38bdf8", stroke="#0f172a", stroke_width=4)

    return scene
