# yt-clipper — downloader YouTube dengan login cookie

Modul ini mengunduh video YouTube lewat `yt-dlp` dan mendukung **cookie login**
agar unduhan tidak diblokir bot-check (`Sign in to confirm you're not a bot`,
HTTP 403, batas usia, atau video terbatas).

Pipeline lengkap tersedia: unduhan YouTube, transkripsi Whisper, pemilihan
highlight, smart crop, subtitle, dan klip individual. Mode `download` tetap
tersedia untuk menguji unduhan saja.

## Struktur

```
yt-clipper/
├── pyproject.toml
├── requirements.txt
├── src/yt_clipper/
│   ├── cookies.py       # normalisasi cookie browser -> file Netscape
│   ├── downloader.py    # wrapper yt-dlp + diagnosa error login
│   └── cli.py           # perintah `download`
├── scripts/upload_cookies.py  # kirim cookie ke GitHub secret
└── tests/
```

## Instalasi

Butuh Python 3.10+, `ffmpeg` (untuk render audio/video), dan akses jaringan.

Sejak yt-dlp **2025.11.12**, YouTube juga butuh **JavaScript runtime**. Deno
adalah satu-satunya yang aktif secara default; tanpa itu yt-dlp melewatkan
format tertentu dan URL stream-nya kena HTTP 403 — dan ini tidak bisa
diperbaiki dengan cookie. Pasang Deno (>= 2.3.0) atau pakai Node >= 22 dengan
`--js-runtimes node`.

```bash
# Deno (disarankan)
curl -fsSL https://deno.land/install.sh | sh

python -m pip install -e ./yt-clipper
```

## Login dengan cookie (GitHub secret)

Workflow membutuhkan secret **`YTDLP_COOKIES`**. Isinya cookie YouTube dari
browser yang sudah login, dalam format apa pun yang disalin dari DevTools:

- snippet `xhr.setRequestHeader('Cookie', '...')`
- header `Cookie: ...`
- `document.cookie = '...'`
- file Netscape (`# Netscape HTTP Cookie File`)

### 1. Ambil cookie dari browser

Buka `youtube.com` dalam keadaan login, buka DevTools → Network, pilih request
ke `youtube.com`, lalu salin header `Cookie` (atau jalankan di Console:
`document.cookie`). Cookie harus diambil dari akun yang berhak atas video.

### 2. Kirim cookie ke secret

Skrip ini mengubah cookie ke format Netscape dan menyimpannya sebagai secret
melalui GitHub CLI. Nilai cookie tidak pernah dicetak, dan file sementara
dihapus setelah selesai.

Jalankan **tanpa** pipe dan tanpa `--from-file`: skrip akan meminta kamu
tempel cookie langsung di terminal, lalu tekan Enter pada baris kosong.

```bash
# pasang & login sekali saja
gh auth login

# tempel cookie saat diminta (cara paling mudah)
python yt-clipper/scripts/upload_cookies.py --repo OWNER/REPO
# cookie> ....tempel di sini....
#       > (Enter kosong untuk selesai)

# dari file
python yt-clipper/scripts/upload_cookies.py --repo OWNER/REPO --from-file cookie.txt

# paksa mode tempel walau input di-pipe
python yt-clipper/scripts/upload_cookies.py --repo OWNER/REPO --from-file -

# pipe (macOS/Linux)
pbpaste | python yt-clipper/scripts/upload_cookies.py --repo OWNER/REPO

# cek konversi tanpa mengubah secret
python yt-clipper/scripts/upload_cookies.py --dry-run --from-file cookie.txt
```

Saat menempel, teks cookie terlihat di layar dan tersimpan di scrollback
terminal. Tutup terminal (atau bersihkan scrollback) setelah secret diperbarui,
dan jangan menyimpan cookie di file yang ikut ter-commit.

Tanpa `--repo`, skrip memakai repo yang terdeteksi `gh` di direktori kerja.
Nama secret bisa diganti dengan `--name`.

Setara manual tanpa skrip:

```bash
python -c "import sys; sys.path.insert(0,'yt-clipper/src'); \
from yt_clipper.cookies import normalize_cookie_text; \
print(normalize_cookie_text(sys.stdin.read()), end='')" < cookie.txt \
  | gh secret set YTDLP_COOKIES --repo OWNER/REPO
```

### 3. Pakai di workflow

Jalankan workflow `yt-clipper` dari tab Actions, isi URL video, dan biarkan
`use_cookies = true`. Workflow menulis secret ke `$RUNNER_TEMP`, mengatur
permission `600`, lalu meneruskannya ke `yt-dlp` lewat `--cookies`.

## Pemakaian CLI

```bash
# pipeline lengkap dengan cookie dari secret/environment
YTDLP_COOKIES="$(cat cookie.txt)" python -m yt_clipper --url "https://youtu.be/VIDEO_ID" \
  --aspect-ratio 9:16 --crop-mode auto --clip-duration 45 --max-clips 3 \
  --topic "audio mastering" --subtitle-size large \
  --language id --output-dir output/yt-clipper

# unduh saja (video publik)
python -m yt_clipper download --url "https://youtu.be/VIDEO_ID" --output-dir yt-clipper/output

# dengan cookie dari file / env
python -m yt_clipper download --url "https://youtu.be/VIDEO_ID" --cookies cookie.txt
YTDLP_COOKIES="$(cat cookie.txt)" python -m yt_clipper download --url "https://youtu.be/VIDEO_ID"

# lokal: ambil cookie dari browser yang sedang login
python -m yt_clipper download --url "https://youtu.be/VIDEO_ID" \
  --cookies-from-browser chrome

# batasi resolusi
python -m yt_clipper download --url "https://youtu.be/VIDEO_ID" --max-height 720
```

`--topic` bersifat opsional; jika kosong, pipeline memilih tema dominan dari
transkrip. Gunakan `--min-duration` dan `--max-duration` untuk membatasi
rentang durasi klip. Ukuran subtitle yang tersedia adalah `medium`, `large`
(default), dan `xlarge`. Jika `SCRIPT_API_ENDPOINT` dan `SCRIPT_API_KEY`
tersedia di environment runner, endpoint tersebut digunakan untuk reranking
editorial dan pipeline kembali ke ranking lokal jika layanan tidak tersedia.

Urutan sumber cookie: `--cookies` → env `YTDLP_COOKIES` → env
`YTDLP_COOKIES_FILE` → tanpa cookie. `--cookies-from-browser` mengambil cookie
langsung dari browser lokal dan tidak digabung dengan sumber cookie lain. Hasil
unduhan bernama `source.<ext>`
(maksimal `--max-height`, container MP4, H.264 + AAC bila sumbernya tersedia).

## Cara kerja cookie

yt-dlp hanya membaca file cookie Netscape. `cookies.py` mem-parse input mentah,
memvalidasi nama cookie, lalu menulis tujuh kolom:

```
.youtube.com<TAB>TRUE<TAB>/<TAB>TRUE<TAB><expiry><TAB>NAME<TAB>value
```

Cookie `__Secure-*` tetap ditandai `TRUE` pada kolom secure karena YouTube
melayaninya lewat HTTPS. File hasil selalu `chmod 600`, dan log hanya memuat
nama cookie.

## Troubleshooting

| Gejala | Penyebab & solusi |
| --- | --- |
| `No supported JavaScript runtime could be found` + HTTP 403 | Deno tidak ada di PATH. Pasang Deno (workflow sudah melakukannya) atau jalankan dengan `--js-runtimes node` bila Node >= 22. Cookie tidak menolong untuk kasus ini. |
| `Sign in to confirm you're not a bot` / HTTP 403 | Cookie tidak ada atau sudah kedaluwarsa. Perbarui secret `YTDLP_COOKIES`, lalu ulangi. Bila cookie baru tetap gagal, coba unduh tanpa cookie: dengan cookie aktif yt-dlp melewati client `visionos` yang biasanya berhasil tanpa JS runtime. |
| 403 hanya di GitHub Actions, lancar di laptop | IP runner (Azure) dicurigai YouTube. Tidak ada flag yang mengubahnya; pakai cookie dari akun nyata, provider PO token, atau unduh di mesin sendiri. |
| `Requested format is not available` | Video tidak punya format ≤ `--max-height`. Naikkan nilainya. |
| `Private video` / `members-only` | Akun pada cookie tidak berhak. Ambil cookie dari akun yang berlangganan. |
| `yt-dlp belum terpasang` | `python -m pip install -e ./yt-clipper` |
| `--cookies-from-browser` gagal di GitHub Actions | Browser profile hanya tersedia di mesin tempat browser itu terpasang; gunakan secret `YTDLP_COOKIES` di Actions. |
| `gh secret set gagal` | Jalankan `gh auth login` dan pastikan punya akses admin ke repo. |

## Keamanan

- **Jangan** menempel cookie ke kode, YAML, issue, atau commit. Hanya secret
  `YTDLP_COOKIES`.
- Cookie login setara akses akun Google. Ambil cookie dari akun khusus/burner
  bila memungkinkan, dan revoke sesi (`myaccount.google.com` → Security →
  Devices) bila bocor. Cookie yang pernah dibagikan di chat sebaiknya dianggap
  bocor: login ulang dan buat cookie baru sebelum mengunggah secret.
- `yt-clipper/output/`, `*.cookies.txt`, dan `yt-cookies.txt` di-ignore Git.

## Pengujian

```bash
python -m pytest -q yt-clipper/tests
```

Test mencakup parsing snippet DevTools, pembentukan file Netscape, permission
file, pemilihan format, dan penerusan `cookiefile` ke yt-dlp (dengan modul
`yt_dlp` palsu, tanpa jaringan).

## Framing dan kompresi

Default `--crop-mode auto` mengunci wajah dominan setelah tiga deteksi stabil.
Hard cut mereset EMA; tanpa wajah stabil, seluruh gambar tampil di tengah
latar blur gelap tanpa panning atau zoom. Deteksi disampling tiap 0,25 detik;
wajah kecil/profil dapat beralih ke blur-pad sebagai komposisi aman.
`smart-track`, `center`, dan `blur-pad` tetap dapat dipilih manual.

Kanvas mengikuti sisi pendek sumber: maksimal 720 untuk sumber di bawah
1080p, maksimal 1080 untuk sumber >=1080p, selalu genap. Subtitle ASS mengikuti
resolusi kanvas. H.264 memakai preset medium, `--crf 24`, VBV 2500k/5000k,
AAC 128k/44,1 kHz, dan FPS sumber hingga 30. Ukuran 5–12 MB untuk 45–60 detik
adalah sasaran, bukan jaminan: kompleksitas gambar memengaruhi bitrate.
Unduhan dibatasi resolusi aslinya (maksimal 1080p), tanpa upscale/transcode tambahan.
Output hanya `clip-XX.mp4` beserta subtitle, tracking, dan metadata; tidak ada
render gabungan.
