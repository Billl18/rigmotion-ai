---
name: rigmotion-ref-tracer-qa
description: Skill opsional untuk mengubah gambar referensi (terutama flat character/prop) menjadi Rig-Ready SVG bersih minim node melalui "trace sebagai penggaris" (grid koordinat + bbox + hex + overlay IoU QA bertahap), dirancang agar mudah diikuti dengan akurat oleh model AI ringan maupun kuat.
---

# Skill Opsional: Reference Ruler & Overlay QA (Clean Flat SVG)

Gunakan skill ini ketika membuat **Rig-Ready SVG dari gambar referensi** (khususnya karakter flat design atau objek berlapis) agar proporsi, warna, dan kontur **presisi** tanpa node sampah dari auto-trace.

## ATURAN KERAS (DILARANG)
1. **DILARANG menjalankan `rm -rf`** (termasuk membersihkan cache npm) — dapat memicu peringatan keamanan dan mengganggu eksekusi.
2. **DILARANG menempel path auto-trace (VTracer/Potrace) ke SVG** — `ref_blueprint.py` hanya jadi **penggaris angka** (`bbox`, `hex`, `grid`, dan `smooth_poly_pts` 6–14 titik).
3. **DILARANG menebak warna `#HEX` atau posisi `(x, y)`** — wajib salin dari output `ref_blueprint.py` dan `scratch/ref_grid.png`.
4. **DILARANG langsung berhenti hanya karena `IoU` global tinggi!** — wajib zoom `--crop` ke minimal **2–3 area paling rumit/meliuk** (karakter/wajah/tangan, ikon kecil, garis lengkung).
5. **DILARANG menggambar elemen melengkung atau miring secara manual di ruang miring:**
   - **Objek / koin / ikon / tag / kartu yang MIRING** → WAJIB gambar **lurus simetris `0°` di `(0, 0)`** di dalam **`parent.local_frame(cx, cy, rotate=deg, scale_x=..., scale_y=...)`**! Contoh:
     ```python
     coin = scene.group("coin_gold", pivot=(684, 368))
     face = coin.local_frame(684, 368, rotate=42, scale_y=0.6)
     face.circle(0, 14, 62, fill="#d98100")  # ketebalan koin 3D
     face.circle(0, 0, 62, fill="#ffa800")   # muka koin
     face.cart_icon(0, 0, size=54, stroke="#ffffff", stroke_width=4.5)
     ```
     *(JANGAN pernah menghitung koordinat koin/troli miring manual dengan kepala — dan JANGAN campur PNG ke dalam SVG!)*
   - Gunakan helper simetris bawaan `g.star(...)`, `g.heart(...)`, dan `g.cart_icon(...)` bila cocok.
   - Lengan, kaki, dan jari/tangan → wajib pakai `g.limb(x1, y1, x2, y2, r1, r2, fill=...)` atau `smooth_poly` membulat (JANGAN `L` segitiga lancip!).
   - Kacamata, cincin, lengkungan kerah/lipatan, atau tali melengkung → wajib `ellipse`/`circle`/`C`/`smooth_poly` (JANGAN `<rect rx="5">` kotak atau `L ... L ... L` patah!).

---

## Prosedur Wajib 6 Langkah (Kerjakan Berurutan, 1 Langkah = 1 Aksi)

### Langkah 1 — Ukur Gambar Referensi (Penggaris)
Jalankan **1 perintah tunggal**:
```bash
python3 scripts/ref_blueprint.py --analyze <path_gambar_ref> --width 1920 --height 1080 --grid scratch/ref_grid.png --json scratch/ref_blueprint.json --ref-canvas scratch/ref_canvas.png
```
Catat 3 hal dari output terminal:
- `BG_HEX`
- `FG_BBOX: [x, y, w, h]`
- Daftar `PALETTE` (`#HEX`, `bbox`, `center`)

### Langkah 2 — Baca `scratch/ref_grid.png` & Tulis Peta Bagian
Buka `scratch/ref_grid.png` lewat `read_file`. Tulis daftar singkat (6–12 bagian saja):
```text
- head        | parent=torso     | pivot=(cx, cy leher)     | fill=#... | bbox=(...)
- torso       | parent=root      | pivot=(cx, cy pinggul)   | fill=#... | bbox=(...)
- arm_l_upper | parent=torso     | pivot=(x, y bahu kiri)   | fill=#... | (x1,y1)->(x2,y2), r1,r2
- arm_l_fore  | parent=arm_l_up  | pivot=(x, y siku kiri)   | fill=#... | (x1,y1)->(x2,y2), r1,r2
- leg_l_upper | parent=root      | pivot=(x, y pinggul L)   | fill=#... | (x1,y1)->(x2,y2), r1,r2
- leg_l_lower | parent=leg_l_up  | pivot=(x, y lutut L)     | fill=#... | (x1,y1)->(x2,y2), r1,r2
```
*(Susun urutan gambar dari BELAKANG ke DEPAN: `arm_back` -> `leg_back` -> `torso` -> `leg_front` -> `head` -> `arm_front`.)*

### Langkah 3 — Render `v1` (SILUET KASAR SAJA — Tanpa Detail!)
Tulis `scratch/rig_job.py` memakai bentuk besar saja (`ellipse`, `rect`, `limb`, `PathBuilder.smooth_poly` maksimal `8–10` titik per kurva). Contoh kerangka siap pakai:
```python
from rig_svg_kit import RigScene, PathBuilder

def build_rig():
    scene = RigScene(1920, 1080, background="#FFFFFF")
    hero = scene.group("hero", pivot=(960, 900))
    torso = hero.group("torso", pivot=(960, 720))
    torso.rect(870, 440, 180, 290, rx=48, fill="#2563eb")
    arm_l = torso.group("arm_left", pivot=(890, 480))
    arm_l.limb(890, 480, 790, 620, 28, 22, fill="#f5c6a5")
    head = torso.group("head", pivot=(960, 430))
    head.ellipse(960, 340, 78, 88, fill="#f5c6a5")
    return scene
```
Jalankan:
```bash
python3 scripts/run_rig_svg.py scratch/rig_job.py --out output/work_v1.svg --preview scratch/v1_preview.png --qa scratch/v1_qa.png --width 1280
```

### Langkah 4 — Cek Overlay & Baca Perintah Koreksi Python
Jalankan:
```bash
python3 scripts/ref_blueprint.py --overlay --ref scratch/ref_canvas.png --svg-png scratch/v1_preview.png --out scratch/qa_v1.png --step v1 --min-iou 75
```
1. Baca **3 baris stdout**: `GATE:`, `FIX_BBOX:`, `FIX_QUADRANT:`.
2. Buka **`scratch/qa_v1.png`** lewat `read_file`:
   - Panel 2 menunjukkan **garis magenta (tepi SVG)** di atas gambar asli.
   - Kalau ada bagian asli yang tidak tertutup magenta → perbesar/geser bagian itu sesuai angka `dx/dy`!
   - Kalau magenta keluar ke area kosong → kecilkan/tarik masuk!

### Langkah 5 — Revisi `v2` (dan `v3` bila masih `GATE: FIX`)
- Terapkan koreksi angka dari `FIX_BBOX` + `FIX_QUADRANT` langsung ke `scratch/rig_job.py`.
- Render ulang sebagai `scratch/v2_preview.png` lalu jalankan `--overlay` menjadi `scratch/qa_v2.png` (`--step v2`).
- Ulangi maksimal 3 putaran sampai **`GATE: PASS`** (atau deviasi sangat kecil dan siluet terlihat rapi).

### Langkah 5.5 — Zoom Crop QA (Wajib untuk Kurva Meliuk, Ikon Kecil & Karakter!)
Global IoU sering tertipu oleh kotak/bidang besar. Pilih **2–3 kotak area tersulit** `(x, y, w, h)` **sesuai koordinat ukuran preview `1280×720`** (gunakan `--width 1280 --height 720` saat zoom agar koordinat 1:1!):
1. Tampilkan zoom grid + hint kurva minimalis:
   ```bash
   python3 scripts/ref_blueprint.py --analyze <path_gambar_ref> --width 1280 --height 720 --crop x,y,w,h --grid scratch/zoom_grid_1.png --hint-curves
   ```
   Buka `scratch/zoom_grid_1.png` lewat `read_file` dan baca baris `CURVE_HINTS` (gunakan `smooth_poly_pts` hanya sebagai patokan anchor `PathBuilder.smooth_poly(...)`!).
2. Jalankan perbandingan zoom + skor lokal `IoU` & `RGB_RMSE`:
   ```bash
   python3 scripts/ref_blueprint.py --overlay --ref scratch/ref_canvas.png --svg-png scratch/v2_preview.png --crop x,y,w,h --out scratch/zoom_qa_1.png --step area1 --min-iou 78 --max-rmse 28
   ```
3. Buka `scratch/zoom_qa_1.png` lewat `read_file`. Jika tertulis **`ZOOM_GATE: FIX`** (baik karena `IoU`/`MATCH` rendah **atau** `RGB_RMSE > 28`), ikuti baris **`SHIFT_HINT`** (jika muncul) untuk menggeser tepat ke posisi asli, perbaiki detail/kurva area itu, dan ulangi hingga **`ZOOM_GATE: PASS`** atau sudah jelas rapi!
*(Catatan: jika crop memuat karakter, aktifkan juga **`Skill/flat_character/SKILL.md`** untuk cek wajah `local_frame`, tangan anti-cakar, dan rambut/hijab 2 lapis.)*

### Langkah 6 — Detail, Cel-Shading, Final & Progression Strip
**Baru lakukan ini SETELAH siluet global & zoom crop lulus:**
1. Tambahkan detail bersih (rambut `smooth_poly` 6–10 titik, mata/alis/mulut dalam `<g id="face">` atau `<g id="eyes">`, kacamata/ikon lengkung halus, jari/tangan membulat, kerah `smooth_poly`, sepatu, serta **1 lapis cel-shading** memakai `scene.clip_path(...)`).
2. Pastikan pangkal setiap lengan/kaki/kepala menumpuk halus (*joint tucking*) di dalam badan induknya.
3. Render final:
   ```bash
   python3 scripts/run_rig_svg.py scratch/rig_job.py --out output/<Slug>.svg --preview scratch/<Slug>_preview.png --qa scratch/<Slug>_rig_qa.png --width 1280
   ```
4. Buat strip bukti progres:
   ```bash
   python3 scripts/ref_blueprint.py --progression --ref scratch/ref_canvas.png --steps scratch/v1_preview.png scratch/v2_preview.png --final scratch/<Slug>_preview.png --out scratch/<Slug>_qa_progression.png
   ```
5. Buka **`scratch/<Slug>_rig_qa.png`** lewat `read_file` — pastikan setiap **crosshair merah `data-pivot`** duduk tepat di tengah sendinya (bahu/siku/pinggul/lutut/leher/poros roda).
