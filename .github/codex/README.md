# Codex config (dipakai `.github/workflows/codex.yml`)

| File | Fungsi |
|------|--------|
| `config.toml` | Isi `$CODEX_HOME/config.toml`: model, provider, `base_url`, retry, timeout, **dan izin edit file**. Disalin apa adanya oleh workflow (`install -m 600`). |

`config.toml` **tidak** berisi API key — hanya `env_key = "XINGCHIAPI_API_KEY"`,
yaitu nama environment variable yang diisi dari repository secret.

## Izin: Codex bebas mengedit file project

Hak akses Codex diatur dari `config.toml`, bukan dari flag CLI:

```toml
approval_policy = "never"            # tidak pernah minta approval
sandbox_mode = "danger-full-access"  # boleh baca/tulis seluruh workspace + di luar workspace
```

Kombinasi ini adalah preset *Full Access* Codex CLI, jadi
`.github/scripts/run-codex-with-recovery.sh` **tidak** lagi memakai
`--dangerously-bypass-approvals-and-sandbox`. Efeknya:

- Codex boleh membuat, mengubah, dan menghapus file di repo project ini,
  termasuk file baru dan file di luar folder workspace runner.
- Jaringan aktif, jadi `pip`/`npm`/`curl` dan unduhan aset tetap jalan.

Workflow memverifikasi kedua baris di atas ada di `$CODEX_HOME/config.toml`
(step *Configure Codex*) dan gagal cepat dengan pesan jelas kalau tidak ada.
Kalau ingin lebih ketat, ganti `sandbox_mode` menjadi `workspace-write`;
tabel `[sandbox_workspace_write]` di file ini sudah menyiapkan
`network_access = true` dan `writable_roots` untuk path tambahan.

## Commit & push: Codex yang melakukan

Codex **boleh commit dan push sendiri** ke branch yang sedang dicekout. Aturan
lengkapnya ada di `AGENTS.md` (dibaca otomatis oleh Codex). Ringkasnya:

- Codex verifikasi dulu (test/lint), lalu `git add -A`, `git commit -m "... [skip ci]"`,
  `git push origin HEAD:$GITHUB_REF_NAME`.
- `[skip ci]` **wajib** supaya push tidak memicu loop workflow.
- Tidak boleh `--force` / `reset --hard`.
- Workflow tetap punya jaring pengaman: step *Commit and push leftover changes*
  meng-commit sisa perubahan yang belum di-commit Codex, lalu push.

### Secret yang dibutuhkan untuk push

| Secret | Status | Isi |
|--------|--------|-----|
| `XINGCHIAPI_API_KEY` | wajib | API key provider model |
| `CODEX_PUSH_TOKEN` | sangat disarankan | Classic PAT dengan scope **`repo` + `workflow`** (atau fine-grained PAT: *Contents: read/write* + *Workflows: read/write*) |

**Kenapa file workflow "biasanya ditolak" — ini jawabannya:** GitHub melindungi
file di `.github/workflows` secara terpisah. Token bawaan `GITHUB_TOKEN` di dalam
Actions **tidak pernah** punya izin `workflows`, dan tidak ada blok
`permissions:` yang bisa memberikannya. Push yang menyentuh
`.github/workflows/*` ditolak dengan:

```
! [remote rejected] ... (refusing to allow a GitHub App to create or update
  workflow `.github/workflows/x.yml` without `workflows` permission)
```

Repo ini **tidak punya `.gitignore`** dan `.github/` tidak di-ignore sama sekali
(cek: `git check-ignore -v .github/workflows/codex.yml` → kosong). Jadi kalau
`CODEX_PUSH_TOKEN` kosong, workflow tetap jalan dan tetap push file biasa (pakai
`GITHUB_TOKEN` + `permissions: contents: write`), tapi penambahan/perubahan file
workflow akan gagal.

Catatan: push memakai `GITHUB_TOKEN` tidak memicu workflow lain; push memakai PAT
memicu, tapi sudah dicegah oleh `[skip ci]`. Kalau branch dilindungi, beri izin
bypass ke token itu atau jalankan dari branch kerja.

## Sesi: baru atau lanjut?

Tidak ada lagi mode issue/komentar. Semua kendali lewat `prompt.md`.

| Isi `prompt.md` | Yang terjadi |
|-----------------|--------------|
| Tanpa baris session id | Codex membuat **sesi baru** |
| Ada `<!-- codex-session: <id> -->` | Codex **melanjutkan** sesi itu (`codex exec resume <id>`) |

Contoh isi `prompt.md` untuk melanjutkan sesi:

```markdown
lanjutkan dari patch yang tadi, tambahkan dukungan versi 10.2

<!-- codex-session: 019ad9c5-1e2b-7c3f-8a4b-6d5e2f1a0b9c -->
<freepi: 019ad9c5-1e2b-7c3f-8a4b-6d5e2f1a0b9c>
<freepi>
```

Bentuk penanda lain yang juga dikenali:

```markdown
session_id: 019ad9c5-1e2b-7c3f-8a4b-6d5e2f1a0b9c
codex resume 019ad9c5-1e2b-7c3f-8a4b-6d5e2f1a0b9c
```

Setelah run selesai, workflow **menulis sendiri** session id ke `prompt.md` dan
push sebagai `chore(codex): simpan session id [skip ci]`, jadi push berikutnya
otomatis melanjutkan sesi. Commit itu memakai `[skip ci]` supaya tidak memicu
loop workflow. Untuk memaksa sesi baru: hapus baris penanda itu.

Kalau sesi di `prompt.md` sudah kedaluwarsa (cache GitHub Actions hilang),
resume gagal lalu workflow otomatis beralih ke sesi baru — dengan peringatan di
log, bukan error.

## Cara menjalankan

1. **Push `prompt.md`** ke `main` → workflow jalan otomatis (aktifkan blok `push:`
   di `codex.yml` kalau belum).
2. **Manual** → Actions → *Codex Bot Developer* → *Run workflow*.

Alur per run: baca `prompt.md` → buang baris penanda session id → restore cache
sesi + checkpoint → jalankan Codex (maks `CODEX_MAX_ATTEMPTS`, tiap percobaan
`CODEX_ATTEMPT_TIMEOUT_MINUTES`) → kumpulkan perubahan + `codex-changes.patch` →
commit/push sisa perubahan → simpan session id ke `prompt.md`.

## Artifact & output

| Artifact | Isi |
|----------|-----|
| `codex-output-*` | File yang diubah + `codex-changes.patch` (siap `git apply`) |
| `codex-recovery-*` | Log percobaan, checkpoint, salinan `sessions/` untuk diagnosa |

Perubahan file **di-commit dan di-push** ke branch oleh Codex sendiri (atau oleh
step *Commit and push leftover changes* sebagai cadangan). Artifact tetap diunggah
sebagai backup + `codex-changes.patch` siap `git apply`. Hanya `prompt.md`
(session id) yang di-commit oleh workflow.

## Ganti model / endpoint

Edit `config.toml`:

```toml
model = "gpt-6.1-sol"
model_reasoning_effort = "medium"   # minimal | low | medium | high
approval_policy = "never"
sandbox_mode = "danger-full-access"

[model_providers.OpenAI]
base_url = "https://api.xingchiapi.com/v1"
wire_api = "responses"
env_key = "XINGCHIAPI_API_KEY"
```

Kalau nama secret-nya beda, ubah juga `env_key` dan blok `env:` di workflow.

## Script pendukung

| Script | Fungsi |
|--------|--------|
| `.github/scripts/codex-session.sh` | `get` / `strip` / `set` penanda session id di `prompt.md` |
| `.github/scripts/run-codex-with-recovery.sh` | Jalankan Codex, resume sesi, retry + checkpoint worktree |
