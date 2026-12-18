---
name: rigmotion-svg-animator
description: Skill opsional Tahap 2 untuk menggerakkan Rig-Ready SVG menjadi video MP4 memakai GSAP, After Effects-style helpers (followPath, trimPath, camera, parenting), dan @napi-rs/canvas.
---

# Skill Tahap 2: Animator `Rig-Ready SVG` (Ala After Effects)

Fokus **100% pada koreografi gerak, ritme (*timing & spacing*), fisika dinamis, dan kualitas sinematik**. Tidak perlu menggambar ulang path objek dari nol — langsung mount `.svg` hasil Tahap 1.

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

## 2. Prinsip Gerak Dinamis (Bukan Kaku `linear`)
1. **Layering & Secondary Motion (*Overlap*):**
   - Jangan cuma menggerakkan 1 objek secara bersamaan kaku. Beri jeda masuk bertahap (*stagger* `0.06–0.15s`), gerakkan induk (`#car` / `#body`) di `tl`, sambil memberi gerak sekunder pada anak (`#wheel_front`, `#head`, `#leaf`) menggunakan `bm.swing` / `bm.spin` / `bm.floatIdle`.
2. **Follow Path + Auto-Orient (`bm.followPath`):**
   - Gunakan `bm.followPath(tl, rig.part('plane'), rig.motionPath('route_main'), { start: 0.5, duration: 3.0, autoOrient: true, bankMaxDeg: 14 })` agar objek meluncur berkecepatan konstan mengikuti kurva sekaligus miring alami di tikungan.
3. **Trim Paths (`scene.addTrimPath`):**
   - Untuk garis rute, panah, atau aksen grafis yang menggambar sendiri, buat `const tr = scene.addTrimPath('route', d, { stroke: '#38bdf8', strokeWidth: 8 })` lalu tween `tl.to(tr, { endPct: 1, duration: 2.0 })`.
4. **Camera Rig (`scene.camera`):**
   - Tween `scene.camera` (`x`, `y`, `zoom`, `rotation`) secara halus pada `tl` untuk memberi efek *push-in*, *pan* mengikuti aksi, atau aksen dinamis.
5. **Loop Mulus (jika diminta loop):**
   - Pastikan fungsi `onFrame` memakai periode tepat membagi `duration` (`period = duration / k`), dan posisi akhir tween `tl` kembali tepat ke posisi awal di `t = duration`.

## 3. QA Visual Sebelum Render Final
1. Jalankan contact sheet terlebih dahulu:
   ```bash
   node scripts/render_anim.mjs scratch/anim_job.js --preview scratch/sheet.png
   ```
2. Periksa `scratch/sheet.png` lewat `read_file`: pastikan di semua 8 sampel waktu tidak ada objek terpotong pinggir frame, sendi tidak lepas dari badan, dan alur geraknya terbaca jelas.
3. Setelah lolos QA, render MP4 final (`--fps 60`) lalu cek visual hasilnya sebelum dikirim.
