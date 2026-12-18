# RigMotion AI — Two-Stage SVG Design & Dynamic Animator

Repository ini adalah **Mesin 2 Tahap untuk Desain & Animasi Vektor SVG** (`Python Rig-SVG DSL + @resvg/resvg-js` untuk Tahap 1, serta `GSAP + @napi-rs/canvas + FFmpeg` untuk Tahap 2) beserta kumpulan **Skill Opsional (`Skill/`)**.

> **Prinsip Fleksibilitas (`User Prompt Always Wins`)**:
> Repo ini bersifat **universal dan murni mesin** (tanpa aturan folder Google Drive, jadwal, atau format bisnis pribadi). Panduan di folder **`Skill/`** bersifat opsional dan selalu mengikuti instruksi spesifik di prompt chat.

---

## 1. Setup Sekali Pakai
Jalankan perintah tunggal (tanpa `&&`, `;`, `if`, atau `bash -c`):
```bash
bash scripts/setup.sh
```
*(Memverifikasi `node`, `python3`, `ffmpeg`, lalu memasang `@napi-rs/canvas`, `@resvg/resvg-js`, dan `gsap` tanpa dependency browser/Chrome sama sekali.)*

---

## 2. Tahap 1 — Desain `Rig-Ready SVG` (`scripts/run_rig_svg.py`)
Menghasilkan 1 file `.svg` bersih dengan hirarki `<g id="..." data-pivot="cx,cy">` dan opsional jalur gerak tersembunyi (`motion_path`):
- Tulis skrip Python memakai `scripts/rig_svg_kit.py` (`RigScene`, `RigGroup`, `PathBuilder`), lalu jalankan:
  ```bash
  python3 scripts/run_rig_svg.py scratch/rig_job.py --out output/<slug>.svg --preview scratch/<slug>_preview.png --qa scratch/<slug>_rig_qa.png
  ```
- Preview `.png` dirender akurat oleh `@resvg/resvg-js`, sedangkan `*_rig_qa.png` menampilkan titik crosshair `data-pivot` dan nama tiap `<g id>` untuk pemeriksaan visual.

---

## 3. Tahap 2 — Penggerakan Dinamis Ala AE (`scripts/render_anim.mjs`)
Memuat `.svg` hasil Tahap 1 lewat `scene.mountSvg(svgPath)` sehingga tiap `<g id>` mempertahankan 100% gradien, *clipPath*, *opacity*, serta hirarki *Parent–Child* tepat pada poros `data-pivot`-nya:
- Tulis skrip JS (`function animate(scene, gsap, bm, tl) { ... }`), lalu jalankan:
  - Contact sheet QA multi-frame:
    ```bash
    node scripts/render_anim.mjs scratch/anim_job.js --preview scratch/sheet.png
    ```
  - Render video MP4 final (mis. 1080p/4K 60fps):
    ```bash
    node scripts/render_anim.mjs scratch/anim_job.js --out output/<slug>.mp4 --fps 60 --width 1920 --height 1080
    ```
- Fitur dinamis tersedia di `engine/rigAnimator.mjs` (`bm`): `bm.followPath` (+ *autoOrient* & *bank*), `scene.addTrimPath` (*Trim Paths*), `scene.camera` (*Null Camera* pan/zoom/rot), `bm.popIn`, `bm.slideIn`, `bm.floatIdle`, `bm.swing`, `bm.spin`, dan `bm.bounceDropOffset`, ditambah kebebasan penuh menulis tween `GSAP` maupun `scene.onFrame(t)` kustom.

---

## 4. Skill Teknis Opsional (`Skill/`)
- **`Skill/svg_designer/SKILL.md`** — Panduan desain `Rig-Ready SVG` dari gambar referensi (dekomposisi bagian bergerak, penempatan `data-pivot`, teknik *tucking* sambungan sendi, dan QA pivot).
- **`Skill/svg_animator/SKILL.md`** — Panduan koreografi animasi (Parent–Child, `followPath`, `trimPath`, kamera, secondary motion, loop mulus, dan QA contact sheet).
