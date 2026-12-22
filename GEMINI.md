# RigMotion AI — Three-Stage SVG Design, Motion Concept & Dynamic Animator

Repository ini adalah **Mesin Modular untuk Desain & Animasi Vektor SVG**:
- **Tahap 1 — Rig-Ready SVG Builder:** `Python Rig-SVG DSL + @resvg/resvg-js`
- **Tahap 2 — Motion Concept (Opsional):** perencanaan kontrak fase `motion_concept.txt` lewat skill opsional
- **Tahap 3 — Dynamic Animator & Continuity Auditor:** `GSAP + @napi-rs/canvas + FFmpeg` beserta helper matematika kontinuitas `C0/C1` anti-jitter dan auditor gerak `scripts/audit_rig_anim.mjs`

> **Prinsip Fleksibilitas (`User Prompt Always Wins`)**:
> Repo ini bersifat **universal dan murni mesin** (tanpa aturan folder Google Drive, jadwal, atau format bisnis pribadi). Semua panduan di folder **`Skill/`** bersifat **opsional** dan hanya diaktifkan ketika diminta oleh prompt.

---

## 1. Setup Sekali Pakai
Jalankan perintah tunggal (tanpa `&&`, `;`, `if`, atau `bash -c`):
```bash
bash scripts/setup.sh
```
*(Memverifikasi `node`, `python3`, `ffmpeg`, lalu memasang `@napi-rs/canvas`, `@resvg/resvg-js`, dan `gsap` tanpa dependency browser/Chrome sama sekali.)*

---

## 2. Tahap 1 — Desain `Rig-Ready SVG` (`scripts/run_rig_svg.py` & `scripts/ref_blueprint.py`)
Menghasilkan 1 file `.svg` bersih dengan hirarki `<g id="..." data-pivot="cx,cy">` dan opsional jalur gerak tersembunyi (`motion_path`):
- Opsional penggaris gambar referensi & QA siluet (**tanpa** menempel node auto-trace sampah):
  ```bash
  python3 scripts/ref_blueprint.py --analyze <ref_img> --width 1920 --height 1080 --grid scratch/ref_grid.png --json scratch/ref_blueprint.json --ref-canvas scratch/ref_canvas.png
  python3 scripts/ref_blueprint.py --analyze <ref_img> --width 1280 --height 720 --crop x,y,w,h --grid scratch/zoom_grid.png --hint-curves
  python3 scripts/ref_blueprint.py --overlay --ref scratch/ref_canvas.png --svg-png scratch/v1_preview.png --out scratch/qa_v1.png --step v1 --min-iou 75
  python3 scripts/ref_blueprint.py --overlay --ref scratch/ref_canvas.png --svg-png scratch/v2_preview.png --crop x,y,w,h --out scratch/zoom_qa_1.png --step area1 --min-iou 78 --max-rmse 28
  python3 scripts/ref_blueprint.py --progression --ref scratch/ref_canvas.png --steps scratch/v1_preview.png scratch/v2_preview.png --final scratch/<slug>_preview.png --out scratch/<slug>_qa_progression.png
  ```
- Tulis skrip Python memakai `scripts/rig_svg_kit.py` (`RigScene`, `RigGroup`, `PathBuilder`, `limb`, `local_frame`, `star`, `heart`, `cart_icon`, dan opsional `create_humanoid_rig(parent, joints, ...)` untuk armature karakter parametrik siap dipakaikan baju/rambut/wajah — contoh di `examples/humanoid_demo.py`), lalu jalankan:
  ```bash
  python3 scripts/run_rig_svg.py scratch/rig_job.py --out output/<slug>.svg --preview scratch/<slug>_preview.png --qa scratch/<slug>_rig_qa.png
  ```
- Preview `.png` dirender akurat oleh `@resvg/resvg-js`, sedangkan `*_rig_qa.png` menampilkan titik crosshair `data-pivot` dan nama tiap `<g id>` untuk pemeriksaan visual.

---

## 3. Penggerakan Dinamis Ala AE & Anti-Jitter (`scripts/render_anim.mjs`)
Memuat `.svg` hasil Tahap 1 lewat `scene.mountSvg(svgPath)` sehingga tiap `<g id>` mempertahankan 100% gradien, *clipPath*, *opacity*, serta hirarki *Parent–Child* tepat pada poros `data-pivot`-nya:
- Tulis skrip JS (`function animate(scene, gsap, bm, tl) { ... }`), lalu jalankan:
  - Audit kontinuitas gerak anti-jitter (opsional, direkomendasikan sebelum render final):
    ```bash
    node scripts/audit_rig_anim.mjs scratch/anim_job.js --samples 120
    ```
    *(Tambahkan `--loop` untuk mengecek sambungan loop `< 2 px` / `< 2°`, atau `--report scratch/audit_report.json` untuk menyimpan hasil.)*
  - Contact sheet QA multi-frame:
    ```bash
    node scripts/render_anim.mjs scratch/anim_job.js --preview scratch/sheet.png
    ```
  - Render video MP4 final (mis. 1080p atau 4K 60fps; tambahkan `--target-mb 75` untuk True-CBR bitrate stabil):
    ```bash
    node scripts/render_anim.mjs scratch/anim_job.js --out output/<slug>.mp4 --fps 60 --width 3840 --height 2160 --target-mb 75
    ```
    *(Flag `--width`/`--height`/`--fps` CLI otomatis menskala koordinat logis `[SIZE]` ke resolusi output final tanpa merusak posisi `TrimPaths`, `followPath`, atau kamera.)*
- Fitur dinamis tersedia di `engine/rigAnimator.mjs` (`bm`):
  - **AE & Motion Path:** `bm.followPath` (+ *autoOrient* & *bank*), `bm.steeringTrack`, `scene.addTrimPath` (*Trim Paths*), `scene.camera` (*Null Camera* pan/zoom/rot), `bm.popIn`, `bm.slideIn`, `bm.floatIdle`, `bm.swing`, `bm.spin`, `bm.bounceDropOffset`.
  - **Kontinuitas C0/C1 Anti-Jitter:** `bm.sequence` (chaining fase otomatis `endState -> next.startState`), `bm.stepSpring` (damped spring analitik), `bm.smoothWindow`, `bm.smoothPulse`, `bm.lerpDeg`, `bm.normalizeDeg`, `bm.ease`, `bm.clamp`, `bm.lerp`.

---

## 4. Skill Teknis Opsional (`Skill/`)
- **`Skill/ref_tracer_qa/SKILL.md`** — Panduan *reference ruler* & overlay IoU/`MATCH`/`SHIFT_HINT` QA (`scripts/ref_blueprint.py`) untuk membuat SVG bersih minim node lewat blok-out bertahap (`v1` -> `v2` -> detail).
- **`Skill/flat_character/SKILL.md`** — Prinsip konstruksi universal & adaptif karakter flat-vector (rasio diukur dari referensi, wajah di `local_frame`, tangan anti-cakar, penutup kepala 2 lapis, sendi adaptif).
- **`Skill/svg_designer/SKILL.md`** — Panduan desain `Rig-Ready SVG` dari gambar referensi (dekomposisi bagian bergerak, `g.limb`, `local_frame`, penempatan `data-pivot`, teknik *tucking* sambungan sendi, dan QA pivot).
- **`Skill/motion_conceptor/SKILL.md`** — Panduan Motion Director untuk menyusun kontrak `motion_concept.txt` (`[SPEC]`, `[RIG MAP]`, `[BEAT SHEET]`, `[SECONDARY & SAFETY]`) sebelum membuat kode animasi.
- **`Skill/svg_animator/SKILL.md`** — Panduan koreografi animasi (Parent–Child, `sequence`, `followPath`, `trimPath`, kamera, secondary motion, loop mulus, audit kontinuitas, dan QA contact sheet).
