Audit, perbaiki, dan tingkatkan proyek **AI Shorts Studio** agar menghasilkan video Shorts vertikal (1080x1920, H.264 + AAC, durasi 30–60 detik, bahasa Indonesia) yang benar-benar mulus, rapi secara visual, dan terverifikasi end-to-end. Tetap patuhi seluruh aturan di `AGENTS.md` (termasuk format commit `[skip ci]`, larangan commit binary/video/cache besar, dan larangan menaruh secret langsung di file).

### 1. Audit & Perbaikan Bug / Keterbatasan Saat Ini
Periksa implementasi yang sudah ada lalu perbaiki masalah-masalah berikut:
- **FPS & Gerakan Terasa Kaku**: Naikkan FPS default rendering (misalnya ke 24 atau 30 FPS dengan opsi konfigurasi yang jelas dan tetap aman untuk runner GitHub Actions) agar animasi, transisi, dan gerakan kamera terasa lebih halus.
- **Footage Video Terpotong / Ekstrak Terlalu Sedikit**: Perbaiki cara pemrosesan footage video lokal/aset agar durasi, *trimming/looping*, resolusi (`1080x1920`), dan frame rate sesuai kebutuhan *scene* secara wajar (tidak sekadar memotong paksa 32 frame @ 2 FPS tanpa konteks durasi scene).
- **Transisi & Komposisi Visual**: Tingkatkan variasi visual antar-*scene* agar tidak monoton. Dukung transisi yang lebih halus (seperti *crossfade* / *xfade* atau *slide/wipe* yang sinkron dengan durasi *scene* tanpa merusak total durasi akhir) serta tata letak *kinetic typography*, *infographic* (dengan data nyata/terstruktur, bukan sekadar placeholder 01–04), *shape*, *parallax*, dan *zoom/pan/scale*.
- **Sinkronisasi Audio & Subtitle**: Perbaiki *timing* subtitle agar selaras dengan durasi narasi/ucapan per kalimat atau segmen (dukung integrasi Whisper bila tersedia sebagai *refinement* opsional, dengan *fallback* kalkulasi durasi teks/audio yang akurat jika Whisper tidak dipasang). Pastikan *narration* eksternal (`--narration`) ditangani dengan jelas (misalnya menyesuaikan/melaporkan selisih durasi terhadap target durasi video).
- **Verifikasi Piper TTS & Provider Remote**: Uji dan rapikan alur Piper TTS (`.onnx` + `.onnx.json`) serta provider naskah *remote* (OpenAI-compatible) dengan *error handling* yang jelas, *mock/unit test* yang solid, dan uji coba nyata bila *environment*/model tersedia.

### 2. Arsitektur, Asset & Quality Control
- Pertahankan struktur modular (`core`, `content`, `assets`, `audio`, `graphics`, `rendering`, `quality`, `templates`, `config`) tanpa menumpuk logika di satu file raksasa.
- Pastikan **Asset Collection** tetap ketat soal sumber dan lisensi (Wikimedia Commons / Pexels opsional, *caching*, deteksi duplikat SHA-256, dan metadata lengkap), serta **Quality Control** memvalidasi resolusi `1080x1920`, *aspect ratio* `9:16`, durasi, *stream* video & audio, tidak ada *subtitle overflow* keluar batas layar, tidak ada *missing asset*, dan hasil MP4 dapat di-*decode* penuh tanpa korup oleh FFmpeg/FFprobe.
- Pastikan mode **manual / offline tanpa API key** tetap berjalan 100% tanpa error.

### 3. GitHub Actions & Dokumentasi
- Periksa `.github/workflows/generate-short.yml` agar *cache* (`pip`, model TTS, aset aman), *environment/secrets* opsional, langkah *build/render/validate*, dan *upload artifact* berjalan bersih.
- Perbarui `README.md` agar akurat sesuai implementasi terbaru, termasuk cara menjalankan *test*, *setup* Piper TTS, penggunaan *remote provider*, dan *troubleshooting*.

### 4. Pengujian & Output Wajib
1. Jalankan *unit test* dan *integration test* yang relevan dan pastikan semuanya lulus.
2. Lakukan *rendering* end-to-end satu video contoh berbahasa Indonesia (durasi 30–60 detik, `1080x1920`), simpan hasilnya ke folder `media/`, dan verifikasi metadata + *decode* videonya menggunakan `ffprobe` dan `ffmpeg`.
3. Jika ada bagian yang tidak bisa diuji penuh di *environment* saat ini (misalnya karena keterbatasan jaringan, model TTS tertentu, atau *runner* CI), laporkan secara jujur lengkap dengan perintah dan pesan error-nya.
4. Commit dan push perubahan kode secara bertahap/rapi dengan menyertakan `[skip ci]` sesuai aturan di `AGENTS.md`.
