// [DURATION: 3.0]
// [FPS: 30]
// [SIZE: 1920x1080]

function animate(scene, gsap, bm, tl) {
  scene.bg(['#0f172a', '#1e293b']);

  const rig = scene.mountSvg('output/smoke.svg');
  const rocket = rig.part('rocket');
  const flame = rig.part('flame');
  const routeD = rig.motionPath('route_main');

  // AE-style Trim Path dashed trail
  const trail = scene.addTrimPath('trail', routeD, {
    stroke: '#38bdf8',
    strokeWidth: 7,
    dash: [18, 14],
    opacity: 0.75,
  });

  // Pop-in at start, follow curved path with auto-orient + subtle bank, and trail draws along
  bm.popIn(tl, rocket, { start: 0, duration: 0.35 });
  bm.followPath(tl, rocket, routeD, {
    start: 0.25,
    duration: 2.35,
    ease: 'power2.inOut',
    autoOrient: true,
    bankMaxDeg: 10,
  });
  tl.to(trail, { endPct: 1, duration: 2.35, ease: 'power2.inOut' }, 0.25);

  // Camera subtle push-in
  tl.to(scene.camera, { zoom: 1.08, x: 60, y: -40, duration: 2.6, ease: 'power1.inOut' }, 0.2);

  // Continuous secondary flicker on child flame
  scene.onFrame((t) => {
    flame.scaleX = 0.9 + Math.sin(t * 28) * 0.16;
    flame.scaleY = 0.95 + Math.cos(t * 24) * 0.08;
  });
}
