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
`CODEX_ATTEMPT_TIMEOUT_MINUTES`) → simpan perubahan sebagai artifact →
simpan session id ke `prompt.md`.

## Artifact & output

| Artifact | Isi |
|----------|-----|
| `codex-output-*` | File yang diubah + `codex-changes.patch` (siap `git apply`) |
| `codex-recovery-*` | Log percobaan, checkpoint, salinan `sessions/` untuk diagnosa |

Perubahan file **tidak** di-commit otomatis; ambil dari artifact
`codex-changes.patch`. Hanya `prompt.md` (session id) yang di-commit.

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
