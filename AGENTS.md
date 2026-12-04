# AGENTS.md — instruksi untuk agent Codex

Dokumen ini dibaca otomatis oleh Codex CLI di setiap sesi. Ikuti aturan di sini.

## Git: Codex boleh commit dan push sendiri

Kamu berjalan di GitHub Actions dengan izin tulis penuh (lihat
`.github/codex/config.toml`). Kamu **diperbolehkan dan diharapkan** menutup
pekerjaan dengan git, tanpa meminta approval:

1. Verifikasi dulu: jalankan test/lint/script yang relevan sampai lulus.
2. `git add -A`
3. `git commit -m "<tipe>(<scope>): <ringkasan> [skip ci]"`
4. `git push origin HEAD:${GITHUB_REF_NAME:-main}`

Aturan push:

- **Selalu** tambahkan `[skip ci]` di subject commit yang kamu push. Ini mencegah
  loop workflow (push → run → push lagi).
- Push ke branch yang sedang dicekout. **Jangan** `git push --force`,
  `git push -f`, `git reset --hard`, atau menulis ulang history.
- Kalau push ditolak karena branch dilindungi, jangan akali; laporkan di ringkasan
  akhir dan biarkan perubahan ada di worktree (workflow akan mengunggahnya sebagai artifact).
- Boleh membuat beberapa commit kecil yang logis, bukan satu commit raksasa.
- Setelah push berhasil, sebutkan SHA/commit di ringkasan akhir.

## File `.github/workflows`

- Kamu **boleh** menambah atau mengubah file di `.github/workflows/`.
- Jangan pernah menaruh secret/token/API key di workflow atau di file mana pun.
  Gunakan `${{ secrets.NAMA_SECRET }}` dan dokumentasikan di README.

## Yang tidak boleh di-commit

- Hasil render video, audio, cache model TTS, dan aset biner besar → unggah
  lewat artifact, bukan commit.
- `prompt.md` (workflow mengelola penanda session id di file ini).
- File sementara di `$RUNNER_TEMP`, `output_artifact/`, `codex_diagnostics/`.

## Gaya kerja

- Jangan meninggalkan placeholder, `TODO: implement`, fungsi kosong, atau data palsu.
- Jangan mengklaim sesuatu berhasil sebelum benar-benar dijalankan dan dicek.
- Kalau ada langkah yang gagal, tulis penyebab konkretnya (perintah + error) di ringkasan akhir.
