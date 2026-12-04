# AI Shorts Studio

AI Shorts Studio adalah pipeline Python yang menghasilkan video Shorts vertikal berbahasa Indonesia secara offline-first. Setiap tahap menyimpan artefak yang dapat diperiksa:

`Topic Input → Script Generation → Scene Planning → Asset Collection → Voice Generation → Graphics Composition → FFmpeg Rendering → Quality Validation → MP4 Artifact`

Output adalah MP4 H.264, 1080×1920, AAC, dengan durasi 30–60 detik. Tidak ada API AI berbayar yang wajib. Mode manual menggunakan template naskah atau teks yang diberikan pengguna.

## Instalasi lokal

Install Python 3.10+, FFmpeg/FFprobe, lalu jalankan:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Pillow dan Requests adalah dependency wajib. CairoSVG bersifat opsional untuk aset SVG:

```bash
python -m pip install -e '.[svg]'
```

Piper (opsional) dapat dipasang terpisah dan diarahkan ke model suara Indonesia dengan `--piper-model` atau `PIPER_MODEL_PATH`. Jika Piper tidak tersedia, pipeline mencoba `espeak-ng` dengan voice `id`. Jika keduanya tidak tersedia, pipeline berhenti dengan pesan yang menjelaskan dependency yang kurang; audio narasi milik pengguna dapat diberikan lewat `--narration`. Di GitHub Actions, buat repository variable `PIPER_MODEL_PATH` untuk mengaktifkan pemasangan Piper; arahkan ke model yang sudah tersedia di runner/cache.

## Penggunaan

Render 45 detik dengan naskah bawaan:

```bash
python -m ai_shorts_studio.cli --topic "Mengapa tidur cukup penting"
```

Naskah teks atau JSON dapat diberikan secara manual:

```bash
python -m ai_shorts_studio.cli \
  --topic "Kebiasaan membaca" \
  --duration 30 \
  --script-file templates/sample_script.json \
  --visual-theme cinematic-neon \
  --verbose
```

Artefak disimpan di `output/` dan intermediate files di `work/`: `script.json`, `scenes.json`, `audio_plan.json`, `subtitles.srt`, `graphics_manifest.json`, `quality_report.json`, serta log FFmpeg. Video dan audio lokal di-ignore Git sehingga tidak perlu di-commit.

### Provider naskah

`manual` adalah default dan tidak membutuhkan jaringan. `--provider remote` memakai endpoint OpenAI-compatible dari `SCRIPT_API_ENDPOINT`, `SCRIPT_API_KEY`, dan `SCRIPT_API_MODEL`; provider tersebut opsional dan sengaja tidak dipanggil pada mode manual.

### Asset

Pipeline default tidak mengunduh apa pun dan menggunakan abstract backgrounds. `--remote-assets` mengaktifkan pencarian Wikimedia Commons; hanya item yang memiliki URL sumber dan metadata lisensi eksplisit yang disimpan. `PEXELS_API_KEY` mengaktifkan pencarian gambar Pexels secara opsional. `work/assets/manifest.json` menyimpan URL, lisensi, author, dan SHA-256 untuk duplicate detection dan audit.

## GitHub Actions

Workflow `.github/workflows/generate-short.yml` memakai `workflow_dispatch` dengan input `topic`, `duration`, `visual_theme`, `voice`, dan `script`. Workflow memasang FFmpeg, memulihkan cache pip/Piper/aset, menjalankan semua stage, lalu mengunggah `output/*.mp4` sebagai artifact. Tidak ada hasil video yang ditulis ke repository.

## Arsitektur kode

- `core`: model, konfigurasi tervalidasi, logging, pipeline stage wrapper.
- `content`: provider naskah dan scene planner JSON.
- `assets`: collector Wikimedia/Pexels opsional, metadata lisensi, cache, hash duplikat.
- `audio`: Piper/espeak/fallback, musik, efek, mixing, subtitle SRT.
- `graphics`: renderer Pillow dengan layout dan animasi bervariasi, adapter CairoSVG.
- `rendering`: FFmpeg image-pipe, concat timeline, H.264/AAC encoding.
- `quality`: FFprobe validation untuk resolusi, rasio, durasi, codec, audio, subtitle, asset.

## Troubleshooting

- **FFmpeg/FFprobe tidak ditemukan:** pasang paket `ffmpeg` dan cek `ffmpeg -version`.
- **TTS tidak ditemukan:** pasang `espeak-ng` atau siapkan model Piper Indonesia, atau berikan audio dengan `--narration`.
- **Pillow gagal dipasang:** gunakan Python 3.10+ dan upgrade `pip`.
- **Output terlalu singkat:** gunakan `--duration` 30–60; pipeline memotong/mengisi timeline ke durasi target.
- **Asset tidak muncul:** jalankan tanpa remote asset untuk mode offline, atau pastikan API Wikimedia dapat diakses. Asset tanpa lisensi tidak pernah dipakai.
- **Validasi gagal:** buka `work/quality_report.json` dan `work/logs/*.stderr.log`; pesan stage juga ditampilkan di terminal.
- **Runner lambat:** default 12 FPS dan preset `veryfast` menjaga penggunaan CPU/RAM. Naikkan FPS hanya jika diperlukan.

## Pengujian

Unit tests yang tidak membutuhkan jaringan/FFmpeg dapat dijalankan dengan `pytest`. End-to-end membutuhkan `ffmpeg` dan `ffprobe` yang tersedia di PATH:

```bash
pytest
python -m ai_shorts_studio.cli --topic "Demo lokal" --duration 30
```
