Lakukan penyesuaian dan optimasi lanjutan pada modul **`yt-clipper`** agar tidak hanya akurat untuk video podcast/talking-head, tetapi juga stabil dan estetis saat memproses **video edukasi, penjelasan materi, B-roll dinamis, slide presentasi, maupun animasi gerak cepat**. Selain itu, terapkan kompresi video efisien tanpa mengurangi kejernihan visual serta hapus fitur `combined.mp4`.

Tetap patuhi seluruh aturan di `AGENTS.md` (termasuk format commit `[skip ci]`, larangan commit hasil video/audio/cache besar, dan larangan menaruh secret langsung di file).

### 1. Hapus Fitur & Output `combined.mp4`
- Hapus logika penggabungan semua klip menjadi `combined.mp4` di `yt-clipper` (`editor.py`, `cli.py`, maupun modul terkait lainnya).
- Pastikan pipeline hanya menghasilkan dan menyimpan klip-klip individual (`clip-01.mp4`, `clip-02.mp4`, dst. beserta metadata/subtitle-nya) sehingga waktu render FFmpeg dan ukuran *artifact* GitHub Actions jauh lebih hemat.
- Perbarui `.github/workflows/yt-clipper.yml`, `yt-clipper/README.md`, serta *test suite* yang masih mereferensikan `combined.mp4`.

### 2. Smart Framing Adaptif: Talking-Head vs. Video Edukasi / B-Roll / Slide (`smart_crop.py` & `editor.py`)
Saat video edukasi dengan banyak footage/elemen visual diproses, kamera tracking sering ikut melompat-lompat liar mengikuti objek bergerak atau teks di layar. Rombak `smart_crop.py` menjadi **Scene-Aware Hybrid Framing Engine**:
- **Deteksi Perpindahan Adegan (*Scene Cut Detection*)**:
  - Deteksi perubahan scene/cut mendadak antar frame (misalnya menggunakan perbedaan histogram warna / *frame difference* via OpenCV).
  - Saat terjadi *hard cut* (perpindahan dari pembicara ke footage ilustrasi/slide), **reset buffer smoothing EMA** secara instan agar kamera tidak melakukan *panning* lambat melintasi dua adegan berbeda.
- **Klasifikasi Tipe Adegan per Segmen (*Talking-Head* vs. *Visual/B-Roll/Presentation*)**:
  - **Mode 1 — Talking-Head / Pembicara Terdeteksi Stabil**:
    - Aktif hanya jika wajah/orang terdeteksi secara konsisten dengan ukuran dan kepercayaan (*confidence*) memadai di dalam segmen tersebut.
    - Terapkan *dead-zone* lebar + *heavy damping* agar kamera tetap tenang (tidak goyang oleh gerakan tangan atau ikon animasi di samping pembicara) dan jaga posisi *eye-level* di *rule-of-thirds* atas.
  - **Mode 2 — B-Roll, Slide Edukasi, Diagram, atau Banyak Elemen Bergerak (Tanpa Pembicara Dominan)**:
    - Ketika tidak ada pembicara utama atau layar berisi grafik/teks/footage edukasi yang berubah-ubah, **kunci kamera (0 panning jitter)** dan gunakan komposisi aman:
      - Tampilkan footage lanskap `16:9` secara utuh di bagian tengah kanvas `9:16` agar teks, diagram, dan animasi edukasi tidak terpotong sampingnya, dengan latar belakang *Gaussian blur* gelap yang estetis dari video itu sendiri (*smart-pad*), atau *center-crop* statis jika konten berupa aksi tanpa teks tepi.
    - Tambahkan mode baru `--crop-mode auto` (jadikan ini default baru menggantikan tracking paksa di semua frame) yang otomatis memilih *face-lock crop* saat ada pembicara dan *full-frame blur-pad* saat muncul slide/grafik/B-roll edukasi.

### 3. Kompresi Cerdas & Optimasi Kualitas-ke-Ukuran Video (`editor.py` & `downloader.py`)
Atasi ukuran file `clip-01.mp4` yang membengkak (~40 MB) padahal sumber tidak terlalu HD:
- **Anti-Upscale Berlebihan & Resolusi Proporsional**:
  - Cek resolusi sumber hasil *crop* sebelum melakukan `scale`. Jika sumber <= 720p, gunakan maksimal `720x1280` (bukan dipaksa *upscale* ke `1080x1920`), dan hanya gunakan `1080x1920` jika sumber aslinya memang >= 1080p (pastikan dimensi selalu genap).
  - Sesuaikan `PlayResX` dan `PlayResY` pada file `.ass` secara otomatis mengikuti resolusi output akhir sehingga ukuran font subtitle tetap proporsional dan tajam.
- **Encoding H.264 Efisien (Target 5–12 MB per Klip 45–60 Detik)**:
  - Gunakan `-c:v libx264 -preset medium -crf 24 -maxrate 2500k -bufsize 5000k -profile:v high -level 4.1 -pix_fmt yuv420p` (nilai CRF dapat dikonfigurasi via `--crf`, default `24`).
  - Pertahankan FPS sumber jika sumber <= 30 FPS (hindari duplikasi frame yang memboroskan bitrate).
  - Gunakan audio `-c:a aac -b:a 128k -ar 44100`.

### 4. Pengujian & Verifikasi Wajib
1. Perbarui dan tambahkan *unit test* di `yt-clipper/tests/` yang memverifikasi:
   - Tidak ada lagi pembuatan `combined.mp4` di CLI maupun `editor.py`.
   - Deteksi *scene cut* mereset smoothing tracking, serta mode `auto` beralih mulus ke *blur-pad* (tanpa *panning* liar) pada segmen tanpa wajah/slide edukasi dan kembali ke *face-lock* pada segmen pembicara.
   - Pemilihan resolusi adaptif (tidak memaksa *upscale* dari 720p ke 1080p) dan parameter kompresi FFmpeg (`-crf`, `-maxrate`, `-bufsize`, `-b:a 128k`) aktif.
2. Jalankan *integration test* lokal menggunakan video sintetis campuran (segmen wajah/objek + segmen slide/grafik bergerak cepat berdurasi ~45 detik), lalu verifikasi metadata (`ffprobe`) dan ukuran file (`ls -lh`).
3. Commit dan push seluruh perubahan secara rapi dengan tag `[skip ci]` sesuai aturan di `AGENTS.md`, lalu laporkan ringkasan perubahan, hasil uji, dan commit SHA-nya.
