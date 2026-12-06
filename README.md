# PlayOps

Aplikasi web cloud + PWA untuk manajemen operasional perusahaan wahana permainan
(30–50 karyawan, satu lokasi, banyak zona dan departemen).

Modul: Dashboard · Event · Inventory · Tugas · Operasional · Maintenance · Karyawan ·
Komunikasi (notifikasi, komentar, pengumuman) · Laporan & Analitik (Excel/PDF) ·
Audit & Approval · Pengaturan & Master Data.

| Lapisan | Teknologi |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, React Router, TanStack Query, React Hook Form + Zod, PWA |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 |
| Database | PostgreSQL 16 |
| Lainnya | WebSocket, S3-compatible file storage, Docker, GitHub Actions |

Dokumentasi: [Arsitektur](docs/ARCHITECTURE.md) · [ERD](docs/ERD.md) ·
[Business rules](docs/BUSINESS_RULES.md) · [Deployment, backup & restore](docs/DEPLOYMENT.md) ·
[Decision log](docs/DECISION_LOG.md) · [Changelog](docs/CHANGELOG.md) ·
[Status pengembangan](docs/DEVELOPMENT_STATUS.md)

## Menjalankan secara lokal

### Opsi A — Docker Compose (paling cepat)

```bash
docker compose up -d --build
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m app.cli bootstrap
docker compose run --rm -e PLAYOPS_ADMIN_PASSWORD='password-awal-minimal-10' api \
  python -m app.cli create-admin --email anda@perusahaan.id --name "Nama Anda"
```

Buka http://localhost:8080 dan login. Password awal wajib diganti saat login pertama.

### Opsi B — Tanpa Docker

Prasyarat: Python 3.12, Node 22, PostgreSQL 16 dengan database `playops` dan `playops_test`.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # sesuaikan; jangan di-commit
alembic upgrade head
python -m app.cli bootstrap
PLAYOPS_ADMIN_PASSWORD='password-awal-minimal-10' python -m app.cli create-admin --email anda@perusahaan.id --name "Nama Anda"
uvicorn app.main:app --reload
```

```bash
cd frontend
npm ci
npm run dev                    # http://localhost:5173, /api diproksi ke :8000
```

## Pengujian

```bash
cd backend && ruff check . && mypy app && pytest -q        # memakai database playops_test (di-reset)
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
python3 scripts/smoke_test.py --base http://localhost:8080  # read-only; --full menulis data uji
python3 scripts/load_test.py --base http://localhost:8080 --email … --password …   # staging/lokal saja
```

Tes backend berjalan terhadap PostgreSQL sungguhan (bukan mock) dan
menjalankan migrasi Alembic dari nol di setiap sesi tes.

## Struktur

```
backend/   FastAPI app (app/api, app/services, app/models, app/schemas, app/core), Alembic, tests
frontend/  React PWA (src/pages per modul, src/components, src/lib)
deploy/    docker-compose.prod.yml dan skrip server: deploy.sh, backup.sh, restore.sh
scripts/   smoke_test.py
docs/      dokumentasi
.github/   workflow CI/CD
```

## Keamanan

Tidak ada credential di repository. Konfigurasi lokal memakai `backend/.env` (diabaikan git).
Secret staging dan production disimpan di file env pada server dan di GitHub Environments.
Lihat [DEPLOYMENT.md](docs/DEPLOYMENT.md).
