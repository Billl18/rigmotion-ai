---
name: rigmotion-svg-animator
description: Skill opsional Tahap 3 untuk menggerakkan Rig-Ready SVG (+ opsional motion_concept.txt) menjadi video MP4 memakai GSAP, anti-jitter C0/C1 continuity math (`bm.sequence`, `bm.stepSpring`, `bm.smoothWindow`), After Effects-style helpers, auditor gerak, dan @napi-rs/canvas.
---

# Skill Tahap 3: Animator `Rig-Ready SVG` (Ala After Effects)

Fokus **100% pada koreografi gerak, kontinuitas antar fase (*C0/C1 anti-jitter*), ritme (*timing & spacing*), fisika dinamis, dan kualitas sinematik**. Tidak perlu menggambar ulang path objek dari nol — langsung mount `.svg` hasil Tahap 1 (dan ikuti `motion_concept.txt` dari Tahap 2 bila tersedia).

## 1. Struktur Skrip (`scratch/anim_job.js`)
```javascript
// [DURATION: 6.0]
// [FPS: 60]
// [SIZE: 1920x1080]

function animate(scene, gsap, bm, tl) {
  scene.bg(['#0f172a', '#1e293b']); // atau scene.greenscreen('#00FF00')
  const rig = scene.mountSvg('path/to/artwork.svg');
  // susun tween GSAP (tl) &/atau scene.onFrame(t => ...)
}
```
*(Periksa daftar ID tersedia via `rig.parts()` atau lihat `*_rig_qa.png` dari Tahap 1.)*

## 2. Prinsip Gerak Dinamis & Anti-Jitter (Bukan Kaku `linear`)
1. **Chaining Fase Anti-Jitter (`bm.sequence`):**
   - Jika `motion_concept.txt` memiliki beberapa fase gerak berurutan, gunakan `bm.sequence(initialState, segments, t, { loop })` di dalam `scene.onFrame(t)` sehingga tiap fase otomatis mewarisi `endState` eksak fase sebelumnya (tanpa lompat koordinat atau sudut!).
   - Gunakan `bm.stepSpring(from, to, dt, { freqHz, zeta, v0 })` untuk *overshoot* analitik yang mulus, dan `bm.lerpDeg` untuk rotasi sudut terpendek.
   - Untuk *hover/breathing/shake* di dalam satu segmen, gunakan `hover: { ampY, ampRot, cycles }` atau `bm.smoothWindow(u)` / `bm.smoothPulse(u)` agar nilainya tepat `0` di awal dan akhir fase.
2. **Layering & Secondary Motion (*Overlap*):**
   - Jangan cuma menggerakkan 1 objek secara bersamaan kaku. Beri jeda masuk bertahap (*stagger* `0.06–0.15s`), gerakkan induk (`#car` / `#body`) di `tl` atau `bm.sequence`, sambil memberi gerak sekunder pada anak (`#wheel_front`, `#head`, `#leaf`) menggunakan `bm.swing` / `bm.spin` / `bm.floatIdle`.
3. **Follow Path + Auto-Orient (`bm.followPath`):**
   - Gunakan `bm.followPath(tl, rig.part('plane'), rig.motionPath('route_main'), { start: 0.5, duration: 3.0, autoOrient: true, bankMaxDeg: 14 })` agar objek meluncur berkecepatan konstan mengikuti kurva sekaligus miring alami di tikungan.
4. **Trim Paths (`scene.addTrimPath`):**
   - Untuk garis rute, panah, atau aksen grafis yang menggambar sendiri, buat `const tr = scene.addTrimPath('route', d, { stroke: '#38bdf8', strokeWidth: 8 })` lalu tween `tl.to(tr, { endPct: 1, duration: 2.0 })`.
5. **Camera Rig (`scene.camera`):**
   - Tween `scene.camera` (`x`, `y`, `zoom`, `rotation`) secara halus pada `tl` untuk memberi efek *push-in*, *pan* mengikuti aksi, atau aksen dinamis.
6. **Loop Mulus (jika diminta loop):**
   - Pastikan fungsi `onFrame` memakai periode tepat membagi `duration` (`period = duration / k`), dan posisi akhir tween `tl` / `bm.sequence` kembali tepat ke posisi awal di `t = duration`.

## 3. Audit Kontinuitas & QA Visual Sebelum Render Final
1. Jalankan auditor kontinuitas terlebih dahulu (tambahkan `--loop` jika video loop):
   ```bash
   node scripts/audit_rig_anim.mjs scratch/anim_job.js --samples 120 --report scratch/audit_report.json
   ```
   Pastikan `STATUS: PASS` (bebas `NaN`/Inf, bebas lonjakan posisi `Δpos` atau rotasi `Δrot`, serta seam loop `< 2 px` / `< 2°` bila `--loop`).
2. Jalankan contact sheet QA visual:
   ```bash
   node scripts/render_anim.mjs scratch/anim_job.js --preview scratch/sheet.png
   ```
3. Periksa `scratch/sheet.png` lewat `read_file`: pastikan di semua 8 sampel waktu tidak ada objek terpotong pinggir frame, sendi tidak lepas dari badan, dan alur geraknya terbaca jelas.
4. Setelah lolos audit & QA, render MP4 final (`--fps 60`) lalu cek visual hasilnya sebelum dikirim.
