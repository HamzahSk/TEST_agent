Build AI Shorts Studio

Buat sebuah proyek bernama AI Shorts Studio, yaitu automated short-video production system berbasis Python, FFmpeg, dan GitHub Actions.

Target

- Video vertikal 1080x1920.
- Durasi default 30–60 detik.
- Bahasa Indonesia.
- Gaya motion graphics cinematic.
- Visual gabungan footage, gambar, typography, infographic, dan abstract animation.
- Output MP4 H.264 dengan audio AAC.

1. Arsitektur

Bangun sistem modular dengan pipeline:

Topic Input → Script Generation → Scene Planning → Asset Collection → Voice Generation → Graphics Composition → FFmpeg Rendering → Quality Validation → MP4 Artifact.

Setiap tahap harus independen dan memiliki error handling.

2. Teknologi

Prioritaskan tools gratis dan open-source:

- Python 3
- FFmpeg dan FFprobe
- Pillow
- CairoSVG
- Piper TTS
- Whisper (opsional)
- Wikimedia Commons API
- Pexels API (opsional, hanya jika API key tersedia)
- GitHub Actions

Jangan mewajibkan layanan AI API berbayar. AI script generation harus memiliki provider abstraction. Sediakan mode manual script agar sistem tetap berfungsi tanpa API AI.

3. Motion Graphics Engine

Buat reusable scene renderer yang mendukung:

- Kinetic typography
- Animated subtitles
- Infographics
- Animated shapes
- Image and video backgrounds
- Zoom, pan, fade, slide, scale
- Transitions
- Parallax sederhana
- Sound effects

Gunakan konfigurasi JSON untuk setiap scene.

Jangan membuat semua scene terlihat sama. Sediakan variasi komposisi, animasi, dan durasi.

4. Asset Management

Buat sistem pencarian dan pengelolaan aset:

- Image collector
- Video collector
- Asset downloader
- Metadata dan sumber aset
- License tracking
- Duplicate detection
- Asset caching

Jangan mengunduh aset yang tidak memiliki informasi lisensi atau sumber yang jelas.

5. Audio

Buat modul audio terpisah:

- Indonesian TTS
- Background music
- Sound effects
- Audio mixing
- Subtitle timing

Utamakan Piper TTS jika tersedia model bahasa Indonesia yang sesuai. Sediakan fallback dan opsi menggunakan audio narasi yang diberikan pengguna.

6. Rendering

FFmpeg menjadi rendering engine utama.

Implementasikan:

- Scene composition
- Timeline management
- Subtitle rendering
- Audio synchronization
- Transitions
- Hardware-independent encoding
- Configurable bitrate dan quality
- Final video validation menggunakan FFprobe

7. GitHub Actions

Buat workflow_dispatch dengan input:

- topic
- duration
- visual_theme
- voice
- script (opsional)

Workflow harus:

1. Install dependencies.
2. Restore cache.
3. Generate konten.
4. Collect assets.
5. Generate audio.
6. Render video.
7. Validate hasil.
8. Upload MP4 sebagai GitHub Actions Artifact.

Tambahkan caching untuk dependencies, model TTS, dan aset yang aman untuk digunakan kembali.

Jangan commit hasil video ke repository.

8. Struktur kode

Pisahkan:

- core
- content
- assets
- audio
- graphics
- rendering
- quality
- templates
- config

Jangan membuat satu file Python raksasa.

9. Quality Control

Periksa:

- Resolusi video
- Aspect ratio
- Durasi
- Audio stream
- Subtitle overflow
- Missing assets
- Rendering errors
- Video corruption

Jika gagal, tampilkan pesan error yang jelas dan simpan log untuk debugging.

10. Cara pengerjaan

Kerjakan secara bertahap:

Phase 1: Analisis dan setup project.
Phase 2: Implementasi pipeline dan scene planner.
Phase 3: Implementasi graphics engine.
Phase 4: Implementasi audio dan TTS.
Phase 5: Integrasi FFmpeg.
Phase 6: GitHub Actions.
Phase 7: Testing end-to-end menggunakan satu video contoh.

Jangan meninggalkan placeholder, fungsi kosong, atau implementasi palsu.

Jangan mengklaim fitur berhasil sebelum benar-benar diuji.

Pastikan proyek dapat berjalan dengan mode manual tanpa API key berbayar. Jika suatu layanan membutuhkan API key, jadikan opsional.

Prioritaskan efisiensi CPU dan RAM karena rendering akan berjalan di GitHub-hosted runners.

Buat dokumentasi instalasi, konfigurasi, penggunaan lokal, GitHub Actions, serta troubleshooting.

Mulai dengan memeriksa repository yang tersedia, lalu implementasikan sistem sampai menghasilkan satu video Shorts yang benar-benar bisa diputar.


simpan video hasil testing nya ke folder media