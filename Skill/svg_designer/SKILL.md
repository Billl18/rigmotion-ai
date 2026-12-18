---
name: rigmotion-svg-designer
description: Skill opsional Tahap 1 untuk menggambar ilustrasi Rig-Ready SVG berkualitas tinggi dari gambar referensi menggunakan scripts/rig_svg_kit.py.
---

# Skill Tahap 1: Desainer `Rig-Ready SVG`

Fokus **100% pada kualitas visual objek, ketepatan proporsi referensi, dan kelayakan struktur engsel (`<g id data-pivot>`)** — belum membuat kode animasi video.

## 1. Pecah Objek Menjadi Bagian yang Siap Digerakkan
Sebelum menulis koordinat, petakan bagian mana yang statis dan bagian mana yang mungkin digerakkan di Tahap 2:
- Gunakan hirarki **Parent–Child** (`scene.group('car', pivot=...)` -> `car.group('wheel_front', pivot=...)`).
- Beri nama `id` Bahasa Inggris yang singkat, konsisten, dan deskriptif (`head`, `arm_left`, `wheel_front`, `lid`, `coin_1`, `screen_card`).
- **Tentukan `pivot=(cx, cy)` secara tepat pada poros fisik sendi:**
  - Roda / baling-baling / jam -> pusat lingkaran `(cx, cy)`.
  - Lengan / kaki / sayap / pintu / tuas -> pusat engsel sambungan (bahu/pinggul/engsel), bukan tengah-tengah kotak!
  - Benda melompat / berdiri -> titik tumpu alas bawah atau pusat massa.

## 2. Teknik Sambungan Anti-Putus (*Joint Tucking*)
Saat bagian berputar di Tahap 2 (`rotation`), ujung sambungan tidak boleh terlihat putus atau bolong:
- Gambar pangkal bagian yang bergerak (lengan, kepala, roda, tangkai) **masuk sedikit ke belakang layer badan induknya** dengan ujung membulat tepat di sekitar titik `pivot`.
- Susun urutan `<g>` dari belakang ke depan (mis. `arm_back` -> `body` -> `head` -> `arm_front`) agar tumpang-tindih natural.

## 3. Kualitas Visual Vektor (`scripts/rig_svg_kit.py`)
- Gunakan `PathBuilder.smooth_poly(pts, closed=True)` untuk siluet organik agar kurva halus bebas sudut patah.
- Manfaatkan `scene.linear_grad(...)`, `scene.radial_grad(...)`, `clip_rect`/`clip_path`, dan `opacity` untuk *shading*, *highlight*, dan kedalaman modern.
- Jika gambar referensi mengandung lintasan gerak yang jelas (rute panah, orbit, lintasan mobil), tambahkan jalur panduan lewat `scene.motion_path('route_main', d)` agar bisa langsung diikuti oleh Tahap 2.

## 4. QA Visual & Pivot Wajib (`run_rig_svg.py`)
1. Jalankan:
   ```bash
   python3 scripts/run_rig_svg.py scratch/rig_job.py --out output/<slug>.svg --preview scratch/<slug>_preview.png --qa scratch/<slug>_rig_qa.png
   ```
2. Periksa **`scratch/<slug>_preview.png`** DAN **`scratch/<slug>_rig_qa.png`** lewat `read_file`:
   - Bandingkan preview dengan gambar referensi: apakah proporsi, warna, detail, dan siluetnya sudah kuat & bersih?
   - Cek titik crosshair merah di `*_rig_qa.png`: pastikan setiap `data-pivot` duduk tepat di poros sendinya (bukan melayang di luar benda!).
