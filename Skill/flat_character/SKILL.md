---
name: rigmotion-flat-character
description: Skill opsional universal untuk membangun karakter flat-vector Rig-Ready SVG (adaptif terhadap segala proporsi, pose, pakaian, maupun spesies karakter dari gambar referensi).
---

# Skill Opsional: Flat Character Construction (Universal & Adaptif)

Gunakan skill ini **setiap kali gambar referensi memuat karakter** (manusia, anak, berhijab, setengah badan, penuh badan, tampak samping, chibi, editorial ramping, atau maskot) agar hasilnya luwes, konsisten, dan siap di-rig **100% pure SVG** tanpa mematok 1 gaya atau 1 rasio baku.

## 5 Prinsip Konstruksi Universal

### 1. Proporsi Selalu Diukur dari Referensi (Bukan Angka Tetap!)
- Jalankan `ref_blueprint.py --analyze <REF> --width 1280 --height 720 --crop x,y,w,h --grid scratch/zoom_char.png` tepat membungkus karakter.
- Ukur rasio aktual **`tinggi_kepala : tinggi_badan : lebar_bahu`** dari garis grid — chibi tetap chibi, editorial tetap editorial, maskot tetap mengikuti siluet aslinya.

### 2. Wajah Selalu Dirakit di `local_frame` Mengikuti Kemiringan Kepala
- Buat grup `head` (pivot di pangkal leher), lalu taruh seluruh fitur wajah (`eyes`, `brows`, `glasses`, `nose`, `mouth`, `cheeks`) di dalam **`head.local_frame(face_cx, face_cy, rotate=head_tilt)`**.
- Gambar semua fitur **sejajar horizontal di `(0, 0)`** (`ellipse`, `circle`, kurva `C`/`smooth_poly`) supaya jarak kiri–kanan simetris meski kepala miring.
- **DILARANG** menggambar bingkai kacamata atau mata dengan `<rect>` kaku bila bentuk referensi membulat/bersudut halus.

### 3. Tangan Anti-Cakar (Bangun Massa Telapak Dulu!)
- **DILARANG** menggambar jari sebagai segitiga/batang lurus `L` terpisah yang mencuat kaku.
- Urutan benar:
  1. Gambar **telapak membulat** (`ellipse` atau `smooth_poly` 4–6 titik).
  2. Tambah **jempol** terpisah memakai `g.limb(x1, y1, x2, y2, r1, r2, ...)` pendek berujung bulat.
  3. Untuk jari tersisa: jika karakter kecil/jauh → satukan jadi **massa jari lembut (*mitten* melengkung)**; jika besar/dekat → pakai kapsul `g.limb(...)` pendek membulat dengan sedikit beda panjang & sudut alami.

### 4. Penutup Kepala 2 Lapis (`back` + `front`)
- Berlaku untuk rambut panjang/cepol/ikat, hijab, maupun topi/helm:
  - **Lapis `back` (`hair_back` / `headwear_back`)**: digambar **sebelum** leher & kepala agar tertutup rapi.
  - **Lapis `front` (`hair_front` / `headwear_front`)**: digambar **setelah** wajah/dahi memakai kurva `smooth_poly` halus.
- Manfaat: saat `head` miring atau mengangguk di Tahap 3, tidak pernah muncul celah kosong atau kepala terlihat terpotong.

### 5. Sendi & Pakaian Adaptif (Gunakan `create_humanoid_rig` Bila Cocok!)
- Untuk karakter humanoid (setengah badan, 3/4, maupun penuh badan), disarankan memakai helper parametrik **`create_humanoid_rig(parent, joints, prefix="char", arm_back="right", leg_back="right", skin_color=..., draw_base_limbs=True)`** dari `scripts/rig_svg_kit.py`:
  - Hanya **`hip`** dan **`neck`** yang wajib — titik lengan (`shoulder_l/r`, `elbow_l/r`, `wrist_l/r`) dan kaki (`hip_l/r`, `knee_l/r`, `ankle_l/r`) opsional sesuai yang terlihat di gambar referensi!
  - Mesin otomatis membuat seluruh `<g id data-pivot>` berurutan dari **BELAKANG → DEPAN** (`arm_back`, `leg_back`, `leg_front`, `torso`, `head` -> `headwear_back` / `head_base` / `face` / `headwear_front`, `arm_front`) plus kapsul sendi *joint-tucked* (kedua pangkal kaki tertutup rapi oleh ujung bawah baju/rok).
  - Cukup *"pakaikan"* baju, lengan baju, celana, sepatu, rambut/hijab, wajah (`local_frame`), dan properti langsung ke slot dict yang dikembalikan (`rig["torso"]`, `rig["headwear_back"]`, `rig["face"]`, `rig["arm_r_upper"]`, dst.).
- Contoh lengkap tersedia di `examples/humanoid_demo.py`.
- Kerah, lapel, lengan baju, lipatan kain, dan rok wajib memakai **`smooth_poly` / kurva `C`** (bukan `L ... L ... L` patah-patah).

## Cek Wajib 3 Poin di `zoom_qa` Karakter
Setelah menjalankan `ref_blueprint.py --overlay --crop ...`:
1. **Wajah & Kemiringan:** apakah garis mata/kacamata/mulut sejajar dengan sudut miring kepala referensi?
2. **Tangan & Lengan:** apakah telapak & jari terlihat lembut/proporsional (bukan cakar/segitiga) dan pangkal bahu rapat?
3. **Pergeseran & Rambut/Pakaian:** ikuti angka **`SHIFT_HINT`** dari stdout jika muncul (mis. geser badan/kepala beberapa piksel agar `RGB_RMSE` turun), dan pastikan tidak ada celah di sambungan rambut/hijab/kerah.
