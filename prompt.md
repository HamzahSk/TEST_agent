Audit, rombak, dan tingkatkan modul **`yt-clipper`** (khususnya algoritma pemilihan *highlight/scene*, pemotongan berbasis batas kalimat/topik, rendering `editor.py`, serta desain & tata letak *subtitle*) agar hasil klip terasa seperti diedit oleh **editor video profesional** dan stabil dijalankan di GitHub Actions.

Tetap patuhi seluruh aturan di `AGENTS.md` (termasuk format commit `[skip ci]`, larangan commit video/audio/cache model besar, dan larangan menyimpan secret/API key secara langsung di file).

### 1. Perbaikan Bug Kritis FFmpeg & Stabilitas Rendering (`editor.py`)
- **Atasi Error FFmpeg Exit Code 234 (Deeply Nested `if()` Expression)**:
  - Saat ini `crop` menghasilkan ekspresi `if(lt(t, ...))` bersarang terlalu dalam (~138 level untuk klip 70 detik), yang melampaui batas kedalaman evaluator ekspresi internal FFmpeg.
  - Rombak generasi ekspresi *smart crop* di `editor.py`: batasi jumlah segmen/keyframe (misalnya maksimal 35–45 titik kontrol dengan *downsampling* cerdas atau gunakan `sendcmd` / filter script file `-filter_complex_script`) sehingga ekspresi FFmpeg selalu ringkas, aman dari *nesting limit*, dan cepat dievaluasi.
  - Tangkap dan log `stderr` FFmpeg secara lengkap jika `subprocess.run` gagal agar setiap error filter langsung terlihat jelas di log.

### 2. Rombak Algoritma Pemilihan Scene & Pemotongan Berbasis Topik (`analyzer.py`)
Saat ini pemotongan scene masih terasa acak/tidak pas konteks. Ubah pendekatannya agar bekerja layaknya editor konten profesional:
- **Sentence & Clause Boundary Snapping (Jangan Pernah Potong di Tengah Kalimat)**:
  - Setiap kandidat klip wajib dimulai tepat pada awal ucapan/kalimat (*start timestamp* segmen transkrip dengan *pre-roll* natural ~`0.15s–0.25s`) dan diakhiri tepat setelah kalimat selesai (*end timestamp* dengan *post-roll* ~`0.25s–0.4s`). Dilarang keras memotong video secara mentah berdasarkan angka detik tetap yang memutus kata/kalimat pembicara.
- **Topic-Aware & Hook-Driven Scoring**:
  - Tambahkan parameter opsional `--topic` (dan input `topic` di `.github/workflows/yt-clipper.yml`) agar pengguna bisa mengarahkan topik spesifik yang dicari, sekaligus tetap mendukung mode otomatis penuh jika `--topic` dikosongkan.
  - Skor setiap kandidat segmen (durasi target fleksibel dalam rentang `--min-duration` hingga `--max-duration`, misalnya 30–60 detik) berdasarkan gabungan sinyal:
    1. **Relevansi Topik**: Kecocokan kata kunci/frasa dengan `--topic` (atau tema dominan dari keseluruhan transkrip jika `--topic` kosong).
    2. **Hook Awal (3–5 Detik Pertama)**: Prioritaskan segmen yang dibuka dengan pertanyaan, pernyataan kontras/mengejutkan, angka/fakta kuat, atau intonasi tinggi sebagai *hook* penahan retensi penonton.
    3. **Kepadatan Informasi & Kelengkapan Alur**: Pastikan segmen memiliki struktur *Hook → Isi/Penjelasan → Kesimpulan/Punchline* yang utuh, minim jeda hening panjang (*dead air*), dan tidak tumpang tindih dengan klip lain yang sudah terpilih.
  - Jika tersedia `SCRIPT_API_ENDPOINT` + `SCRIPT_API_KEY`, gunakan LLM untuk memilih dan merangkum alasan pemilihan klip terbaik dalam format JSON terstruktur, dengan *fallback* deterministik lokal yang tetap akurat tanpa API key.

### 3. Peningkatan Kualitas Editing ala Editor Profesional (`editor.py` & `smart_crop.py`)
- **Jump-Cut Jeda Hening Otomatis (Silence Trimming / Pacing)**:
  - Deteksi jeda hening panjang (> `0.8s–1.0s`) di dalam satu klip terpilih dan pangkas secara halus (dengan *audio crossfade* singkat ~`30ms` agar tidak ada suara *click/pop*) sehingga ritme bicara terasa padat dan dinamis seperti video Shorts/Reels profesional.
- **Smart Framing & Transisi Kamera Lebih Halus**:
  - Pastikan subjek/pembicara selalu berada di *rule-of-thirds* atas (*eye-level* di sekitar 35%–42% dari tinggi frame vertikal `1080x1920`) dengan *headroom* proporsional, bukan terpotong di dagu atau dahi.
  - Terapkan *dead-zone* yang cukup lebar agar kamera virtual tidak bergoyang-goyang oleh gerakan mikro kepala, dan hanya melakukan *panning* halus saat subjek benar-benar berpindah posisi signifikan.
  - Tambahkan micro-zoom halus (*subtle punch-in* `1.0x → 1.06x`) pada momen penekanan/kalimat penting untuk menjaga dinamika visual.
- **Audio Mastering**:
  - Gunakan rantai filter audio profesional: *high-pass filter* (`highpass=f=80` untuk membuang dengung rendah), kompresi ringan (`acompressor`) agar volume vokal konsisten, dan `loudnorm=I=-16:TP=-1.5:LRA=11`.

### 4. Desain Subtitle Besar, Jelas, dan Profesional (`transcriber.py` / `subtitles.py`)
Perbaiki tampilan subtitle yang sebelumnya terlalu kecil dan kurang terbaca:
- **Ukuran & Tipografi Proporsional terhadap Resolusi**:
  - Skala ukuran font secara dinamis terhadap tinggi video (untuk `1080x1920`, gunakan ukuran font besar setara **68–82 px** / `PlayResX=1080, PlayResY=1920` di header `.ass`, huruf tebal *Bold*, font bersih seperti `Montserrat`, `Inter`, `Poppins`, atau `DejaVu Sans` yang tersedia di Linux runner).
- **Keterbacaan Maksimal & Safe Zone**:
  - Posisikan subtitle di area aman bawah-tengah (`MarginV` sekitar `360–420` px pada kanvas `1920px` agar tidak tertutup tombol UI TikTok/Reels/Shorts di bagian bawah maupun deskripsi).
  - Gunakan *outline* hitam tebal (`Outline=4`–`5`), *drop shadow* halus (`Shadow=2`), dan opsi latar kotak semi-transparan (*rounded box / opaque box* dengan *padding*) agar teks tetap kontras meskipun latar belakang video berwarna terang/putih.
- **Chunking & Active-Word Highlighting (Gaya Hormozi / Editor Modern)**:
  - Pecah subtitle menjadi frasa pendek maksimal **2–4 kata per layar** (maksimal 1–2 baris, tidak pernah memenuhi layar).
  - Manfaatkan *word-level timestamps* dari `faster-whisper` untuk memberi sorotan warna kontras (misalnya kuning cerah `#FFD400` atau cyan pada kata yang sedang diucapkan, sementara kata lain berwarna putih bersih `#FFFFFF`), lengkap dengan animasi *pop/scale* ringan (`\t` di tag ASS).

### 5. Pembaruan CLI, Workflow GitHub Actions & Pengujian
- Perbarui `yt-clipper/src/yt_clipper/cli.py` dan `.github/workflows/yt-clipper.yml` untuk mendukung input opsional `topic` dan `subtitle_size` (`medium`, `large`, `xlarge` dengan default `large`).
- Tambahkan *unit test* dan *integration test* di `yt-clipper/tests/` yang memverifikasi:
  1. Ekspresi *smart crop* FFmpeg untuk klip panjang (misal 70–90 detik) tidak melebihi batas kedalaman *nesting* dan valid dieksekusi FFmpeg tanpa exit code 234.
  2. Pemotongan klip selalu menempel pada batas kalimat (*sentence boundaries*) dan memprioritaskan segmen yang sesuai dengan `--topic`.
  3. File `.ass` memiliki `PlayResX=1080`, `PlayResY=1920`, ukuran font besar (>= 68), pemecahan 2–4 kata per baris, dan tag *highlight* per kata.
- Jalankan seluruh *test suite* dan simulasi *end-to-end* lokal menggunakan FFmpeg, verifikasi hasil MP4 dengan `ffprobe`, lalu commit & push perubahan rapi dengan tag `[skip ci]` sesuai aturan di `AGENTS.md`.
