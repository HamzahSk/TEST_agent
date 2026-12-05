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

Piper (opsional) dapat dipasang terpisah dan diarahkan ke model suara Indonesia dengan `--piper-model` atau `PIPER_MODEL_PATH`. Tanpa model Piper eksplisit, pipeline mencoba `espeak-ng` dengan voice `id`. Jika keduanya tidak tersedia, pipeline berhenti dengan pesan yang menjelaskan dependency yang kurang; audio narasi milik pengguna dapat diberikan lewat `--narration`. Di GitHub Actions, buat repository variable `PIPER_MODEL_PATH` untuk mengaktifkan pemasangan Piper; arahkan ke model yang sudah tersedia di runner/cache.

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

Workflow `.github/workflows/generate-short.yml` memakai `workflow_dispatch` dengan input `topic`, `duration`, `visual_theme`, `voice`, dan `script`. Workflow memasang FFmpeg, memulihkan cache pip/Piper/aset, menjalankan semua stage, lalu mengunggah `media/*.mp4` sebagai artifact. Tidak ada hasil video yang ditulis ke repository.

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
- **Runner lambat:** default 24 FPS dan preset `veryfast` menjaga penggunaan CPU/RAM. Naikkan FPS hanya jika diperlukan.

## Pengujian

Unit tests yang tidak membutuhkan jaringan/FFmpeg dapat dijalankan dengan `pytest`. End-to-end membutuhkan `ffmpeg` dan `ffprobe` yang tersedia di PATH:

```bash
pytest
python -m ai_shorts_studio.cli --topic "Demo lokal" --duration 30
```

## Timeline JSON dan batas implementasi

Setelah render, edit `work/scenes.json` dan jalankan kembali dengan
`--scenes-file work/scenes.json --duration 30`. Setiap scene memiliki `id`,
`kind`, `text`, `subtitle`, `duration`, `layout`, `animation`, `accent`,
`asset_path`, `transition`, dan `data`. Total durasi harus sama dengan input.
Layout: `hero`, `split`, `chart`, `quote`, `cta`. Animasi: `zoom`, `slide-left`,
`bars`, `parallax`, `scale`. Transisi `fade`/`crossfade` membaurkan frame terakhir
scene sebelumnya selama 0,35 detik pertama scene berikutnya; `wipe` menyapu dari
kiri, `cut` langsung berganti. Timeline tidak dipendekkan. Ini blend visual,
bukan overlapping dua klip bergerak. Render memakai 24 FPS default (`--fps 8–30`)
dan dua thread encoder; 30 FPS tersedia bila anggaran runner mencukupi.

Grafik memakai `data.items`: array maksimal empat objek `{"label":"...", "value":10}`,
`data.unit` dan `data.source` wajib untuk sumber data. Nilai harus nonnegatif dan
label maksimal 30 karakter. Tanpa data, renderer memakai garis penekanan tanpa
angka statistik buatan. Verifikasi fakta/sumber tetap tanggung jawab penulis.

`asset_path` dapat menunjuk gambar PNG/JPEG atau footage lokal. Footage di-loop
bila pendek, di-trim bila panjang, di-crop vertikal dan diekstrak pada FPS render
sesuai durasi scene. JPEG intermediate dapat memakan disk besar; hapus
`work/video_frames` setelah render. Daftarkan sumber/lisensi aset pihak ketiga
melalui `AssetManager.register()`.

TTS dibangkitkan per scene, dipercepat bila perlu, lalu dipad. Subtitle dibagi
menjadi frasa maksimal tujuh kata dengan bobot panjang kata sepanjang durasi
ucapan terukur, tanpa mengisi silence. Ini estimasi, bukan forced alignment.
`--whisper-model tiny` mengaktifkan refinement opsional setelah
`pip install openai-whisper`; model harus tersedia atau dapat diunduh. Hasil
Whisper tetap harus diperiksa, terutama segmen yang melintasi batas scene.

`--narration file.mp3` didecode ke PCM, diukur durasinya, dan melaporkan selisih
dengan target di log. Audio panjang dipercepat agar tidak memotong kata, audio
pendek dipad. Tanpa Whisper, timing per scene untuk narasi eksternal adalah
perkiraan mengikuti timeline; siapkan scene yang sesuai rekaman.

Musik dan efek transisi dibuat secara
sintetis oleh modul audio sehingga tidak memerlukan unduhan musik berlisensi.

Piper memerlukan executable `piper`, file `.onnx`, dan konfigurasi `.onnx.json`
di sampingnya. Model harus dipilih pengguna sesuai bahasa dan lisensi; sistem
tidak menganggap semua model Piper mendukung Indonesia. Simpan model di `models/`
untuk cache workflow dan atur variable `PIPER_MODEL_PATH` ke path relatif tersebut.
Jika model dipilih tetapi pasangan file/executable tidak tersedia, pipeline gagal dengan pesan eksplisit. Tanpa model, workflow menggunakan espeak-ng Indonesia. Suara fallback
ini robotik. Piper dan provider remote belum termasuk verifikasi end-to-end lokal.

Secret opsional: `SCRIPT_API_KEY`, `PEXELS_API_KEY`. Endpoint/model menggunakan
`SCRIPT_API_ENDPOINT` dan `SCRIPT_API_MODEL`. CLI membaca environment tersebut;
workflow bawaan berjalan manual/offline tanpa secret. Jika mengaktifkan provider
remote di workflow, teruskan secret melalui `env` dan tambahkan argumen provider;
jangan menulis key langsung ke YAML.

## Video contoh yang diuji

```bash
python -m ai_shorts_studio.cli --topic 'Kebiasaan kecil' --duration 30 \
  --script-file templates/sample_script.json --output-dir media
```

Hasil lokal: `media/short_kebiasaan_kecil.mp4`. Folder `media` di-ignore untuk
binary, tetapi video tetap tersedia di filesystem. Workflow mengunggah `media/*.mp4`
sebagai artifact dan diagnostics meskipun render gagal. Unduh artifact untuk
memutar video; video tidak masuk commit Git.

Validasi mencakup FFprobe, decode penuh FFmpeg, codec, dimensi, durasi, subtitle,
dan asset yang hilang. Log ada di `work/logs`; manifest dan laporan ada di `work`.
Jalankan `pytest -q` untuk pengujian unit dan integrasi TTS nyata (integrasi dilewati
jika dependency sistem tidak tersedia). Workflow GitHub sendiri perlu dijalankan
melalui tab Actions untuk memverifikasi cache dan artifact di layanan GitHub.


Setup Piper: `pip install piper-tts`, lalu letakkan model suara Indonesia yang
lisensinya telah diperiksa sebagai `models/id.onnx` dan `models/id.onnx.json`.
Jalankan `python -m ai_shorts_studio.cli --topic "Demo" --piper-model models/id.onnx`.
JSON rusak, pasangan hilang, timeout, dan kegagalan executable dilaporkan tanpa
fallback diam-diam. Jangan commit model. Workflow tidak mengunduh model otomatis.

Untuk remote, atur environment `SCRIPT_API_ENDPOINT` (URL lengkap chat completions),
`SCRIPT_API_MODEL`, dan `SCRIPT_API_KEY`, lalu gunakan `--provider remote`.
Timeout 60 detik; HTTP error atau respons malformed gagal dengan pesan tersanitasi.
Tidak ada retry otomatis. Workflow menyediakan pilihan provider dan remote-assets;
isi repository secrets `SCRIPT_API_KEY`, `PEXELS_API_KEY` dan variables
`SCRIPT_API_ENDPOINT`, `SCRIPT_API_MODEL` bila diperlukan.

Pengujian: `pip install -e '.[dev]' && pytest -q`. Test provider remote dan Piper
memakai mock; integrasi offline memakai FFmpeg/espeak nyata. Untuk audit hasil:
`ffprobe -v error -show_streams -show_format -of json media/short_kebiasaan_kecil.mp4`
dan `ffmpeg -v error -xerror -i media/short_kebiasaan_kecil.mp4 -f null -`.
