---
name: rigmotion-motion-conceptor
description: Skill opsional Tahap 2 (Motion Director) untuk menyusun kontrak konsep animasi anti-jitter (`motion_concept.txt`) dari file Rig-Ready SVG + rig QA preview sebelum masuk ke Tahap 3 (kode animasi & render MP4).
---

# Skill Tahap 2: Motion Conceptor (`motion_concept.txt`)

Fokus **100% pada perencanaan gerak, kontrak sambungan fase (*C0/C1 continuity*), hirarki gerak sekunder, dan batas aman sendi** — belum menulis kode JavaScript animasi atau merender MP4.

## 1. Input yang Harus Dibaca
1. File `.svg` hasil Tahap 1 — baca seluruh `<g id="..." data-pivot="x,y">`, struktur *parent–child*, dan `<path data-role="motion-path" id="...">`.
2. Preview `*_rig_qa.png` (dan/atau `*_preview.png`) lewat `read_file` — verifikasi visual titik poros *pivot*, overlap *joint tucking*, dan ruang kosong kanvas.
3. Brief tambahan dari prompt user (durasi, loop, gaya, greenscreen, dsb.) — selalu menjadi prioritas tertinggi.

## 2. Output Wajib: 1 File `motion_concept.txt`
Gunakan 4 blok terstruktur berikut agar Tahap 3 dapat langsung menerjemahkannya ke `bm.sequence(...)`, `tl`, dan `scene.onFrame(...)` tanpa menebak koordinat:

```text
[SPEC]
TITLE: <nama singkat>
SVG_SOURCE: <nama_file.svg>
SIZE: <1920x1080 atau sesuai brief>
FPS: <60 atau sesuai brief>
DURATION: <detik, mis. 6.0>
LOOP: <YES | NO>
BACKGROUND: <solid hex / linear gradient / greenscreen #00FF00>
MOOD: <energetic | smooth corporate | playful bouncy | cinematic>

[RIG MAP]
- <part_id> | parent=<root/parent_id> | pivot=(x,y) | role=<HERO | SECONDARY | STATIC | FX> | safe_rot=<min..max deg>
- motion_path: <path_id> | usage=<followPath | addTrimPath | unused>

[BEAT SHEET]
(Aturan wajib: endState Fase N WAJIB identik dengan startState Fase N+1!)
- Phase 1 [0.00s -> 1.20s] <nama aksi>
  target: <part_id>
  startState: { x: 0, y: 0, rotation: 0, scale: 1, opacity: 1 }
  endState:   { x: ..., y: ..., rotation: ..., scale: ..., opacity: 1 }
  method: <bm.sequence | bm.followPath | bm.popIn | bm.slideIn | tl.to | spring>
  ease/params: <ease='inOutCubic' / freqHz=2.2, zeta=0.55 / bankMaxDeg=10>
  camera: <zoom/x/y start -> end>
- Phase 2 [1.20s -> 3.00s] ...

[SECONDARY & SAFETY]
- <child_part_id>: <bm.swing / bm.spin / bm.floatIdle / bm.smoothWindow> | amp=<...> | period=<duration/k jika LOOP=YES>
- trim_path: <id> | stroke=<hex> | window=<t0 -> t1>
- loop_seam: <jika LOOP=YES: pastikan endState akhir == startState t=0, dan semua period membagi habis DURATION>
- clipping_guard: <catatan batas frame agar objek & kamera tidak terpotong pinggir>
```

## 3. Aturan Kontinuitas Anti-Jitter (Wajib Diterapkan di Konsep)
1. **Jangan Lompat Koordinat Antar Fase:** setiap `Phase N+1` harus mewarisi persis `endState` dari `Phase N`. Gunakan `bm.sequence(initialState, segments, t)` sebagai referensi model Mental/Tahap 3.
2. **Transisi Rotasi Terpendek:** rotasi antar fase harus mencantumkan sudut terpendek (`lerpDeg`) agar objek tidak berputar tiba-tiba 350°.
3. **Envelope Halus untuk Gerak Tambahan:** efek *hover/bobbing/shake* yang hanya hidup di tengah fase wajib menggunakan `bm.smoothWindow(u)` atau `bm.smoothPulse(u)` sehingga amplitudonya `0` tepat di awal dan akhir fase.
4. **Hormat Batas Sendi (*Joint Tucking*):** baca `*_rig_qa.png` dan batasi `safe_rot` lengan/kaki/pintu/kepala agar pangkalnya tidak pernah keluar atau menampakkan celah kosong.
5. **Loop Matematis:** jika `LOOP: YES`, setiap siklus periodik (`floatIdle`, `swing`, `spin`) harus memiliki `period = DURATION / k` (dengan `k` bilangan bulat).
