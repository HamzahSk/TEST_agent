# yt-clipper

Pipeline CPU lokal: YouTube → Whisper → skor highlight → pelacakan subjek → klip MP4 dan kompilasi dengan crossfade. Tidak memerlukan layanan transkripsi berbayar.

## Instalasi

Python 3.10+; disarankan 3.11 pada Linux. Pasang FFmpeg (termasuk ffprobe, libx264, libass) dan font DejaVu Sans:

```sh
sudo apt-get update
sudo apt-get install -y ffmpeg fonts-dejavu-core
python -m pip install -e ./yt-clipper
python -m pip install --upgrade yt-dlp
```

`yt-dlp` terpasang sebagai dependensi Python; update sebelum unduhan karena perubahan YouTube dapat memerlukan versi terbaru. FFmpeg workflow menggunakan paket distro runner. Whisper pertama kali mengunduh model Hugging Face; setelah model tersimpan di `~/.cache/huggingface`, pemrosesan lokal dapat memakai `--local-model-only`. Model default `base`; `small` lebih akurat dan lebih berat, `tiny` cocok untuk smoke test. Tidak ada cache/model/media yang perlu di-commit.

## Pemakaian

```sh
yt-clipper --url 'https://www.youtube.com/watch?v=VIDEO_ID' \
  --aspect-ratio 9:16 --crop-mode smart-track --clip-duration 45 --max-clips 3 \
  --language id --whisper-model base --subtitle-style karaoke --output-dir output/yt-clipper

yt-clipper --input /path/video.mp4 --language auto --aspect-ratio 16:9 \
  --crop-mode blur-pad --no-burn-subtitles
```

Format: `9:16` = 1080×1920, `16:9` = 1920×1080, `1:1` = 1080×1080, `4:5` = 1080×1350. Pilihan format kustom tersedia melalui empat preset ini; untuk menambahkan resolusi/preset baru, ubah tabel `SIZES` di `editor.py` (dimensi harus genap). Durasi berupa angka detik positif, bukan rentang; batas maksimum klip dapat menghasilkan lebih sedikit klip jika sumber pendek. Video harus memiliki audio. `modern` menghasilkan subtitle kalimat; `karaoke` memakai timing kata dengan sorotan progresif ASS. Subtitle masing-masing klip disesuaikan ke waktu lokal klip. `combined.mp4` menggabungkan hasil yang sudah di-hardsub dengan xfade dan acrossfade; transisi mengurangi durasi kompilasi. SRT klip cocok dengan MP4 klip; SRT transkrip cocok dengan sumber, bukan kompilasi.

Hasil: `clip-*.mp4`, `combined.mp4`, transkrip JSON/SRT/ASS, subtitle per klip, koordinat tracking JSON, dan `execution.log`. Audio dinormalisasi loudnorm; keluaran H.264/AAC yuv420p. Unduhan sumber disimpan di direktori keluaran tetapi tidak diunggah oleh workflow.

## Smart crop dan pemilihan highlight

OpenCV Haar mendeteksi wajah pada frame berlebar 640 px setiap 0,5 detik. Jika tidak menemukan wajah, HOG mendeteksi tubuh. Pusat subjek memakai dead-zone dan EMA; interpolasi linear pada setiap frame FFmpeg menghasilkan virtual pan. Crop diberi headroom dan dibatasi ke dalam sumber. Dua subjek terbesar memakai titik tengah (bukan deteksi pembicara aktif); dua orang berjauhan masih dapat terpotong pada potret sempit. Pilih `blur-pad` bila keduanya harus selalu terlihat. Ketika deteksi hilang, koordinat bergerak halus menuju tengah. Ini fallback center-crop; `blur-pad` eksplisit mempertahankan seluruh frame dengan latar Gaussian blur. Haar/HOG ringan tetapi kurang andal pada wajah kecil, profil, atau cahaya buruk. Lanskap selalu mempertahankan seluruh sumber dengan letterbox, termasuk ketika mode smart-track dipilih.

Highlight offline memberi skor kepadatan dialog, kata hook Indonesia/Inggris, dan energi RMS audio. Jendela tidak saling tumpang tindih dan disusun kronologis. Ini heuristik ketertarikan, bukan pemahaman semantik atau pengenalan emosi/intonasi penuh. Whisper menyediakan timestamp segmen dan kata, lalu diekspor JSON/SRT/ASS.

Opsional: set `YT_CLIPPER_LLM_URL` ke endpoint lengkap `/v1/chat/completions`, `YT_CLIPPER_LLM_MODEL`, dan `YT_CLIPPER_LLM_KEY` lewat environment. Endpoint menerima transkrip; kegagalan layanan otomatis kembali ke skor lokal. Workflow default tidak memakai LLM. Jika mengaktifkannya, gunakan `${{ secrets.YT_CLIPPER_LLM_KEY }}` untuk key dalam environment workflow, jangan literal token. Jangan gunakan endpoint yang tidak dipercaya.

## GitHub Actions

Jalankan **yt-clipper** melalui Actions → Run workflow. Input URL diperlukan; pilih rasio, crop, jumlah/durasi, bahasa, dan hardsub. Model dan pip di-cache; hasil serta log diunggah sebagai artifact selama 7 hari bahkan saat pipeline gagal. YouTube dapat memblokir IP runner, membatasi wilayah/login, atau tidak menyediakan format; pipeline melaporkan error dan tidak mengarang hasil. Gunakan input lokal untuk pengujian yang tidak memerlukan YouTube.

## Verifikasi

```sh
python -m pip install pytest
python -m unittest discover -s yt-clipper/tests -v
sudo apt-get install -y espeak-ng
# Unduh tiny sekali; integration selanjutnya melarang download model.
python -c "from faster_whisper import WhisperModel; WhisperModel('tiny', device='cpu', compute_type='int8')"
YT_CLIPPER_INTEGRATION=1 python -m unittest discover -s yt-clipper/tests -v
```

Integration test memakai FFmpeg testsrc2 dan suara espeak-ng sungguhan, menjalankan Whisper tiny cached, smart-track tanpa deteksi (fallback), dua klip, hardsub, dan crossfade. Pengujian tambahan merender blur-pad pada seluruh rasio, memeriksa dimensi dan codec dengan ffprobe, lalu mendekode kompilasi sepenuhnya. Test sintetis tidak membuktikan akurasi deteksi wajah nyata; unit test memeriksa geometri, smoothing, dan subtitle. Media uji disimpan di `/tmp/yt-clipper-test` atau `YT_CLIPPER_TEST_OUTPUT`, bukan di repository.

Kompatibilitas yang diverifikasi: OpenCV 4.x (5.x tidak menyediakan CascadeClassifier pada build yang diuji) dan PyAV <17 (PyAV 19 menolak `metadata_errors` dari faster-whisper 1.2.1). Batas versi dependensi mempertahankan API tersebut.
