# Deployment, Backup & Restore — Runbook

> Status: pipeline dan skrip sudah dibuat dan diuji secara lokal (rehearsal end-to-end:
> deploy pertama ke DB kosong, re-deploy dengan backup terverifikasi, rollback otomatis
> saat release gagal, serta backup dan restore). **Belum ada deployment ke staging atau
> production**: server, database terkelola, domain dan secret belum disediakan.

## Topologi target

```
GitHub (kode + Actions) ──build──> GHCR (image playops-api / playops-web, tag = 12 karakter SHA)
                                      │ pull
Server staging / production: reverse proxy TLS (Caddy/nginx/LB) → 127.0.0.1:8080 web (nginx) → api (FastAPI)
                                                                                    ├→ PostgreSQL terkelola
                                                                                    └→ S3-compatible bucket (lampiran)
```

GitHub **bukan** hosting backend atau database. Setiap lingkungan memerlukan:

1. Server Linux dengan Docker + Compose plugin, dan user deploy yang dapat menjalankan `docker`.
2. Database PostgreSQL 16 terkelola, **terpisah** untuk staging dan production.
3. Bucket S3-compatible untuk lampiran (production), dengan backup/versioning aktif.
4. Domain + TLS di reverse proxy yang meneruskan ke `127.0.0.1:8080`, termasuk upgrade
   WebSocket untuk `/api/v1/ws`.

## Persiapan server (sekali per lingkungan)

```bash
sudo mkdir -p /opt/playops/scripts /opt/playops/backups && sudo chown -R deploy: /opt/playops
```

Buat `/opt/playops/.env` **di server** (`chmod 600`, jangan pernah di-commit):

```dotenv
PLAYOPS_ENV=production                 # atau staging
PLAYOPS_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require
PLAYOPS_SECRET_KEY=<hasil: python -c "import secrets; print(secrets.token_urlsafe(48))">
PLAYOPS_CORS_ORIGINS=https://playops.example.com
PLAYOPS_STORAGE_BACKEND=s3
PLAYOPS_S3_BUCKET=...
PLAYOPS_S3_REGION=...
PLAYOPS_S3_ENDPOINT_URL=...            # kosongkan untuk AWS
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
PLAYOPS_RUN_SCHEDULER=true             # hanya SATU instance API yang menjalankan scheduler
```

Aplikasi menolak start di staging atau production jika secret key masih default atau
kurang dari 32 karakter.

## Konfigurasi GitHub

Settings → Environments:

| Environment | Proteksi | Secrets | Variables |
|---|---|---|---|
| `staging` | branch `develop` | `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, opsional `SMOKE_EMAIL`, `SMOKE_PASSWORD` (akun khusus smoke test di staging) | `PUBLIC_URL` |
| `production` | **required reviewers**, hanya branch `main` | `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS` | `PUBLIC_URL` |

`DEPLOY_KNOWN_HOSTS` berisi output `ssh-keyscan <host>` yang sudah diverifikasi; host key
checking tidak pernah dimatikan. Secret tidak pernah dicetak oleh workflow.

## Alur rilis

Strategi branch: `feature/*` → PR ke `develop` → staging otomatis → PR `develop` → `main`
→ promosi manual ke production.

1. **CI** (`backend-ci`, `frontend-ci`) berjalan di setiap push atau PR: lint, type check,
   round-trip migrasi, `alembic check`, test backend dengan PostgreSQL, test dan build frontend.
2. **integration-test** (push/PR ke `main` atau `develop`): build image Docker, menjalankan
   seluruh stack, lalu `scripts/smoke_test.py --full`.
3. **deploy-staging** (push ke `develop`): build dan push image ke GHCR, lalu menjalankan
   `deploy.sh` di server dan smoke test ke `PUBLIC_URL` (full jika akun smoke tersedia).
   Workflow gagal jika URL publik tidak dapat diakses.
4. **deploy-production** (manual, `workflow_dispatch` dari `main`): input tag image yang
   sudah lolos di staging dan teks konfirmasi `deploy production`, lalu persetujuan
   reviewer. Workflow memverifikasi image ada, menjalankan `deploy.sh`, kemudian smoke
   test **read-only** ke URL publik. Data uji tidak pernah ditulis ke production.

### Yang dilakukan `deploy.sh <tag>` di server

1. `docker compose pull` image tag tersebut.
2. **Backup terverifikasi** via `backup.sh`: `pg_dump` format custom, diverifikasi dengan
   `pg_restore --list` (tabel inti harus ada) dan disertai checksum. Jika DB belum punya
   skema (deploy pertama), langkah ini dilewati. Jika backup gagal, deploy berhenti.
3. `alembic upgrade head` dan `app.cli bootstrap` di container sekali-jalan.
4. `docker compose up -d`, lalu health check lokal hingga 2 menit.
5. Jika gagal: image dikembalikan ke tag sebelumnya (`CURRENT_TAG`) dan skrip keluar
   dengan error. **Skema DB tidak di-downgrade otomatis.**

## Aturan migrasi

- Migrasi dijalankan oleh pipeline, bukan saat container start.
- Migrasi **harus kompatibel mundur** dengan versi aplikasi sebelumnya (expand → migrate →
  contract) agar rollback image tetap aman.
- Migrasi destruktif (drop kolom/tabel, perubahan tipe yang lossy) dipecah menjadi rilis
  terpisah, ditinjau di PR, dan diuji di staging menggunakan salinan data yang dianonimkan.
  Tidak dijalankan otomatis ke production tanpa backup terverifikasi.
- Jangan pernah mengubah database production secara manual. Perubahan data massal dibuat
  sebagai migrasi atau perintah CLI yang ditinjau dan diaudit.

## Backup

- Otomatis sebelum setiap deploy (`pre-<tag>`).
- Terjadwal: tambahkan cron di server, misalnya backup harian pukul 02.00 WIB dengan retensi 30 hari:
  ```cron
  0 19 * * * /opt/playops/scripts/backup.sh daily >> /opt/playops/backups/backup.log 2>&1
  ```
- Salin folder backup ke penyimpanan lain (bucket terpisah atau region lain). Aktifkan
  juga PITR (point-in-time recovery) di layanan database terkelola.
- **Uji restore minimal sebulan sekali** ke database sementara (lihat bawah).

## Restore

Restore bersifat destruktif dan dilakukan manual, tidak pernah dari CI.

```bash
docker compose -p playops -f /opt/playops/docker-compose.prod.yml stop api
/opt/playops/scripts/restore.sh /opt/playops/backups/playops-YYYYMMDDTHHMMSSZ-label.dump
# skrip memverifikasi checksum, meminta konfirmasi nama database,
# membuat backup "pre-restore" dari data saat ini, lalu pg_restore --single-transaction
docker compose -p playops -f /opt/playops/docker-compose.prod.yml start api
python3 scripts/smoke_test.py --base https://playops.example.com
```

**Uji restore tanpa menyentuh production:** buat database sementara, arahkan file env
salinan ke database itu (`PLAYOPS_ENV_FILE=/tmp/restore-test.env`), jalankan
`restore.sh`, lalu bandingkan jumlah baris `audit_logs`, `users`, `stock_movements` dan
`alembic_version`. Hapus database sementara setelah selesai.

## Rollback

- **Aplikasi:** jalankan `deploy.sh <tag-sebelumnya>` (atau workflow production dengan tag
  lama). Ini aman selama migrasi mengikuti aturan kompatibel-mundur di atas.
- **Skema/data:** jika migrasi merusak data, restore dari backup `pre-<tag>`. Lakukan
  setelah keputusan tertulis dan dicatat di DECISION_LOG.

## Pengecekan pasca-deploy

- `GET /api/health` → `{"status":"ok","env":"production"}`.
- `scripts/smoke_test.py --base <url>` (read-only) lulus.
- Login dari perangkat mobile, cek notifikasi real-time (WebSocket melalui reverse proxy).
- Deployment hanya dinyatakan berhasil jika URL publik benar-benar dapat diakses dan lolos smoke test.
