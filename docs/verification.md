# Verifikasi lokal

Perubahan diuji pada runner Linux dengan FFmpeg 6.1.1 dan espeak-ng.

- `pytest -q`: 17 passed (unit, mock provider, integrasi espeak/FFmpeg,
  footage 1 detik di-loop menjadi 48 frame/2 detik, narasi MP3 dinormalisasi).
- `python -m compileall -q src`: lulus.
- `git diff --check`: lulus.
- Render: `python -m ai_shorts_studio.cli --topic 'Kebiasaan kecil' --duration 30 --script-file templates/sample_script.json --output-dir media`.
- Metadata/decode: QC pipeline memakai FFprobe dan FFmpeg `-xerror` decode penuh.
  Output 1080×1920, SAR 1:1, 24 FPS, 30 detik, H.264 yuv420p + AAC.
- Frame detik 10 diperiksa visual; perbaikan menghilangkan kotak subtitle kosong
  saat ucapan selesai. Pemeriksaan ini bukan evaluasi perseptual seluruh video.

Batas verifikasi:

- Pemeriksaan `shutil.which('piper')`: None; `models/*.onnx`: kosong.
  Piper nyata tidak dijalankan; validasi pasangan/config, success dan failure
  executable diuji dengan mock.
- Pemeriksaan environment remote: endpoint/key/model lengkap = False.
  Tidak ada request berbayar; success, malformed, dan timeout diuji dengan mock.
- `import whisper`: `ModuleNotFoundError: No module named 'whisper'`.
  Refinement opsional belum diuji dengan model nyata.
- Workflow layanan GitHub (cache/artifact) belum dieksekusi dari sesi lokal ini.
- Collector jaringan tidak diuji langsung. Jalur offline dan metadata/deduplikasi
  lokal diuji; kebenaran lisensi tetap mengikuti metadata penyedia.
- Transisi memakai frame terakhir sebelumnya yang dibaurkan ke scene baru;
  bukan overlap dua footage bergerak. Subtitle fallback merupakan estimasi frasa.
- Video/audio/model/intermediate tidak dimasukkan commit; hasil MP4 ada di media.
