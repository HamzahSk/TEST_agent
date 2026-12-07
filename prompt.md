Buat modul dan pipeline baru bernama **`yt-clipper`** di dalam repositori ini beserta GitHub Actions workflow-nya. Fitur ini bertugas mengunduh video dari YouTube, melakukan transkripsi audio secara gratis/lokal, mendeteksi momen terbaik (*highlights*), menyesuaikan *framing* kamera berdasarkan deteksi posisi wajah/orang secara otomatis (untuk format potret maupun lanskap), memotong, menggabungkan, dan menempelkan *subtitle* ke dalam hasil akhir video MP4 siap tayang.

Tetap patuhi seluruh aturan di `AGENTS.md` (termasuk format commit `[skip ci]`, larangan commit hasil video/audio/cache model besar, dan larangan menyimpan API key/secret secara langsung di dalam kode maupun file YAML).

### 1. Struktur Folder & Arsitektur `yt-clipper`
Buat direktori khusus `yt-clipper/` dengan arsitektur modular yang bersih (jangan menumpuk semua logika dalam satu file):
- `yt-clipper/README.md`: Dokumentasi instalasi, dependensi sistem (`ffmpeg`, `yt-dlp`), cara pakai CLI, opsi *custom format*, dan penjelasan cara kerja *smart crop*.
- `yt-clipper/requirements.txt` (atau terintegrasi di `pyproject.toml`): Dependensi Python seperti `yt-dlp`, `faster-whisper` (atau `openai-whisper`), `opencv-python-headless`, `mediapipe` (atau Haar Cascade/DNN OpenCV sebagai *fallback* ringan), dan `numpy`.
- `yt-clipper/src/yt_clipper/`:
  - `downloader.py`: Modul pengunduh video & audio terbaik menggunakan `yt-dlp` (mendukung resolusi hingga 1080p dan penanganan *error* URL/region/format).
  - `transcriber.py`: Modul transkripsi gratis/lokal menggunakan `faster-whisper` (model `base` atau `small` yang di-cache) untuk menghasilkan *timestamp* per kalimat dan per kata (*word-level timestamps*) dalam format JSON dan SRT/ASS.
  - `analyzer.py`: Modul pemilihan klip/segmen menarik (*highlight extraction*). Gunakan pendekatan *offline-first* (analisis kepadatan dialog, kata kunci pemicu/hook, intonasi/energi audio) dengan dukungan opsional endpoint LLM OpenAI-compatible jika environment variable tersedia.
  - `smart_crop.py`: Konsep pelacakan posisi subjek/orang untuk konversi rasio aspek (lihat detail konsep pada Bagian 2).
  - `editor.py`: Modul pemrosesan FFmpeg untuk memotong segmen video, menerapkan *crop* dinamis atau *letterbox/blur-background*, menggabungkan (*concat*) beberapa klip dengan transisi halus (`xfade`), menormalisasi audio (`loudnorm`), dan melakukan *hardsub* (membakar subtitle bergaya modern/dinamis dengan format `.ass` ke video).
  - `cli.py`: Antarmuka CLI lengkap dengan parameter seperti `--url`, `--aspect-ratio` (`9:16`, `16:9`, `1:1`, `4:5`), `--crop-mode` (`smart-track`, `center`, `blur-pad`), `--clip-duration`, `--max-clips`, `--subtitle-style`, `--whisper-model`, dan `--output-dir`.

### 2. Konsep Deteksi Posisi Orang & Penyesuaian Format (`smart_crop.py`)
Implementasikan logika *Subject-Aware Framing* agar saat video lanskap (`16:9`) diubah ke potret (`9:16` - 1080x1920) atau persegi (`1:1`), subjek utama tidak terpotong:
1. **Deteksi Wajah & Tubuh (Face/Person Tracking)**:
   - Analisis frame video secara berkala (misalnya setiap beberapa frame untuk efisiensi CPU di GitHub Actions) menggunakan `mediapipe` (Face Detection / Pose) atau OpenCV DNN/Haar Cascade.
   - Hitung titik pusat (*bounding box center* `cx, cy`) dari pembicara atau subjek utama di setiap *scene*.
2. **Temporal Smoothing (Anti-Jitter)**:
   - Terapkan *Exponential Moving Average* (EMA) atau *dead-zone threshold* pada koordinat `cx` agar pergerakan *crop window* tidak bergetar kasar mengikuti gerakan kepala kecil, melainkan bergeser mulus seperti pergerakan kameramen (*virtual pan*).
3. **Penanganan Multi-Subjek & Fallback**:
   - Jika terdeteksi **1 orang**: Kunci bingkai pada posisi orang tersebut dengan *headroom* yang proporsional.
   - Jika terdeteksi **2 orang berjauhan** (misal podcast): Gunakan mode *split-screen* atas-bawah otomatis atau arahkan fokus ke area tengah/pembicara aktif.
   - Jika **tidak ada orang terdeteksi** (misal *B-roll*, layar presentasi, atau *gameplay*): Beralih mulus ke mode `center-crop` atau mode `blur-pad` (video asli utuh di tengah dengan latar belakang *Gaussian blur* dari video itu sendiri).
   - Jika target format adalah **lanskap (`16:9`)**: Pertahankan rasio asli, lakukan *upscale/letterbox* rapi ke `1920x1080` bila perlu tanpa memotong subjek.

### 3. GitHub Actions Workflow Baru
Buat file workflow baru di `.github/workflows/yt-clipper.yml`:
- Trigger menggunakan `workflow_dispatch` dengan input interaktif:
  - `youtube_url` (string, wajib): URL video YouTube yang akan diproses.
  - `aspect_ratio` (choice, default `9:16`): Pilihan `9:16` (Potret/Shorts/TikTok), `16:9` (Lanskap), `1:1` (Square), `4:5` (Feed).
  - `crop_mode` (choice, default `smart-track`): Pilihan `smart-track`, `center`, `blur-pad`.
  - `max_clips` (string, default `3`): Jumlah maksimal klip yang dihasilkan.
  - `clip_duration` (string, default `45`): Target durasi per klip dalam detik (misal `30-60`).
  - `language` (string, default `id`): Bahasa transkripsi (`id`, `en`, `auto`).
  - `burn_subtitles` (boolean, default `true`): Aktifkan *hardsub* otomatis.
- Konfigurasi runner:
  - Install `ffmpeg` dan `yt-dlp` versi terbaru.
  - Pasang caching untuk `pip` dan model `faster-whisper` (`~/.cache/huggingface`) agar eksekusi berikutnya jauh lebih cepat.
  - Jalankan pipeline `yt-clipper` dan unggah seluruh hasil klip `.mp4`, file transkrip `.srt`, serta log eksekusi ke **GitHub Actions Artifacts** (jangan pernah commit hasil video ke repo).

### 4. Pengujian & Verifikasi Wajib
1. Buat *unit test* di `yt-clipper/tests/` yang menguji:
   - Kalkulasi koordinat *smart crop* & *EMA smoothing* (dengan data simulasi *bounding box* wajah).
   - Pembuatan file subtitle `.ass` / `.srt` dari hasil transkrip.
   - Pembuatan perintah filter FFmpeg untuk rasio `9:16`, `16:9`, `1:1`, dan `4:5`.
2. Jalankan *integration test* lokal menggunakan sampel video sintetis (dibuat via FFmpeg `testsrc` + suara TTS/sintetis) untuk memverifikasi alur transkripsi, *tracking*, pemotongan, penggabungan, dan *hardsub* berjalan mulus dari awal hingga akhir tanpa bergantung pada jaringan luar jika akses YouTube dibatasi di lingkungan CI.
3. Verifikasi file MP4 hasil uji coba menggunakan `ffprobe` (pastikan resolusi sesuai target seperti `1080x1920` atau `1920x1080`, codec H.264 + AAC, dan tidak korup).
4. Commit seluruh kode dengan rapi menggunakan tag `[skip ci]` sesuai aturan di `AGENTS.md`, lalu push ke branch aktif dan laporkan ringkasan serta commit SHA-nya.
