# Arsitektur PlayOps

## Gambaran umum

PlayOps adalah **modular monolith**: satu aplikasi FastAPI dan satu database PostgreSQL,
dibagi per modul bisnis dengan batas yang jelas. Frontend adalah SPA React yang di-build
menjadi PWA statis dan disajikan nginx. nginx juga mem-proxy `/api` (REST + WebSocket) ke API.

```
Browser / PWA ──HTTPS──> reverse proxy (TLS) ──> nginx (web) ──/api──> FastAPI (api) ──> PostgreSQL
                                                     │                      ├──> S3-compatible storage (lampiran)
                                                     └─ file statis PWA     └──> WebSocket /api/v1/ws (notifikasi real-time)
```

GitHub hanya menyimpan kode dan menjalankan CI/CD. Backend dan database di-host di
server/cloud terpisah (lihat [DEPLOYMENT.md](DEPLOYMENT.md)).

## Backend (`backend/app`)

| Folder | Isi |
|---|---|
| `core/` | konfigurasi (`config.py`), DB session, konteks request, error, keamanan (Argon2, JWT), **audit trail** (`audit.py`), katalog permission dan role default, dependency auth/RBAC, storage, hub WebSocket |
| `models/` | model SQLAlchemy per modul: `org`, `master`, `audit`, `common`, `task`, `event`, `inventory`, `operations`, `maintenance` |
| `schemas/` | skema Pydantic untuk request/response |
| `services/` | logika bisnis: posting stok, approval, transisi status event/tiket, notifikasi, penomoran dokumen, scheduler, ekspor, filter akses data |
| `api/` | router per modul di bawah `/api/v1` |
| `bootstrap.py`, `cli.py` | sinkronisasi permission, role, status sistem dan prioritas default; pembuatan admin; job terjadwal |

Endpoint bersifat sinkron (threadpool FastAPI) dengan satu session SQLAlchemy per request.
Endpoint yang mengubah data melakukan `commit` secara eksplisit.

### Alur request

1. `RequestContextMiddleware` (ASGI murni) membuat `RequestContext` (IP, user agent,
   alasan perubahan dari header `X-Change-Reason`) dan menyimpannya di `ContextVar`.
2. Dependency `get_current_user` memvalidasi JWT dan sesi di `user_sessions`, mengisi
   `ctx.user_id`, lalu menolak akun dengan password sementara (kecuali endpoint
   ganti password / me / logout).
3. Dependency `require("perm.code")` memeriksa permission. Filter baris per cakupan data
   (`all` / `department` / `zone` / `own`) ada di `services/access.py`.
4. Saat `flush`, event ORM mengisi `created_by/updated_by` dan menulis `audit_logs`.

### Autentikasi

- Password di-hash dengan Argon2id. Akun terkunci 15 menit setelah 5 kali gagal login.
- Access token JWT HS256 berlaku 15 menit dan membawa id sesi. Refresh token acak
  (disimpan sebagai SHA-256 di `user_sessions`) dirotasi setiap kali dipakai; token lama
  langsung tidak berlaku. Logout, reset password dan penonaktifan akun mencabut sesi.
- Akun baru dan akun yang di-reset wajib mengganti password. Ini ditegakkan di backend.

### RBAC

- Permission didefinisikan sebagai kode di `core/permissions.py` (katalog). Pemetaan
  role→permission adalah **data**: disinkronkan saat bootstrap dan dapat diubah dari UI
  (Karyawan → Role & permission). Perubahan tersebut diaudit dan wajib diberi alasan.
- Role default: Manager (all), Supervisor (department), Team Leader (zone), Staff,
  Inventory Staff, Event Staff dan Maintenance Staff (own).
- Role Manager selalu memiliki semua permission dan tidak dapat dikurangi, sehingga
  sistem tidak bisa terkunci tanpa admin.

### Audit trail (prioritas utama)

- Setiap tabel entitas memiliki `created_by`, `created_at`, `updated_by` dan `updated_at`.
  Nilainya diisi server dari user yang login, bukan dari input klien.
- Model dengan `__audited__ = True` otomatis menulis `audit_logs` pada create (snapshot),
  update (hanya kolom yang berubah, termasuk relasi many-to-many) dan delete. Kolom
  sensitif (`password_hash`, hash token) tidak pernah dicatat.
- Aksi eksplisit (login, login gagal, logout, approve/reject, posting stok, ekspor,
  ganti/reset password) dicatat melalui `audit.record()`.
- **Tamper protection** dijaga di level database: trigger `playops_append_only` menolak
  `UPDATE`, `DELETE` dan `TRUNCATE` pada `audit_logs` dan `stock_movements`, bahkan dari
  aplikasi sendiri.

### Inventory: saldo tidak pernah diubah langsung

- Saldo (`stock_balances`) hanya berubah lewat `services/inventory.post_transaction`, yang
  mengunci baris saldo, memvalidasi stok tersedia (dikurangi reservasi aktif), menulis
  ledger `stock_movements` dan memperbarui saldo.
- Trigger `playops_stock_balance_guard` menolak perubahan `stock_balances` kecuali dalam
  transaksi yang menyalakan flag sesi `playops.stock_posting`. Flag ini hanya dinyalakan
  oleh fungsi posting dan dimatikan kembali sesudahnya.
- Penyesuaian (adjustment) dan hasil stock opname baru diposting setelah disetujui.

### Approval

`ApprovalRequest` generik dengan registry handler (`services/approvals.register`). Jenis yang
tersedia: `event_plan`, `event_budget`, `stock_adjustment` dan `stock_opname`. Pengaju tidak
dapat menyetujui pengajuannya sendiri, kecuali pemegang cakupan `all`. Keputusan diaudit.

### Notifikasi dan real-time

Notifikasi disimpan di tabel `notifications`, lalu setelah commit dikirim ke klien yang
terhubung lewat WebSocket `/api/v1/ws?token=…`. Hub WebSocket berjalan in-process
(lihat D-007). Klien yang offline melihat notifikasi saat membuka aplikasi.

### Job terjadwal

Loop asyncio di proses API (setiap 15 menit, dengan advisory lock Postgres agar tidak
berjalan ganda) atau `python -m app.cli run-jobs` (untuk cron eksternal). Job ini:

- mengirim pengingat deadline tugas (<24 jam), tugas terlambat dan event besok;
- membuat work order preventif untuk jadwal yang jatuh tempo dalam 3 hari.

Setiap pengingat dideduplikasi.

### File

`core/storage.py` menyediakan backend `local` (development) atau `s3` (S3-compatible,
untuk staging/production). Upload divalidasi berdasarkan tipe MIME (gambar, PDF, dokumen
Office, CSV/teks) dan ukuran maksimum (`PLAYOPS_MAX_UPLOAD_MB`).

### Laporan

Setiap laporan memiliki satu definisi data yang dirender ke JSON (layar), XLSX (openpyxl)
atau PDF (reportlab). Ekspor memerlukan `reports.export` dan dicatat di audit trail.

## Frontend (`frontend/src`)

| Path | Isi |
|---|---|
| `lib/api.ts` | klien fetch: access token di memori, refresh token di localStorage, refresh otomatis saat 401, header alasan perubahan, unduh file |
| `lib/auth.tsx` | konteks user dan `can(permission)` |
| `lib/hooks.ts` | hook master data, paging dan mutasi (toast + invalidasi cache) |
| `components/` | UI kit (`ui.tsx`), `DataTable` (tabel di desktop, kartu di mobile), layout sidebar + bottom nav, komentar, lampiran, riwayat audit dan dialog alasan |
| `pages/` | satu folder per modul |

- Semua data diambil dari API; tidak ada mock data.
- Navigasi dan tombol disembunyikan sesuai permission. Penegakan akses yang
  sesungguhnya tetap di backend.
- PWA (vite-plugin-pwa) menyediakan app shell offline dan dapat di-install. Data selalu dari server.
- Desain: light mode, font Manrope, aksen electric blue (`brand-*` di `index.css`),
  abu-abu netral, form satu kolom di mobile.

## Lingkungan

| Env | Konfigurasi | Database |
|---|---|---|
| development | `backend/.env` (lokal, tidak di-commit) atau default compose | Postgres lokal / container |
| test | variabel CI, `PLAYOPS_ENV=test` (scheduler mati) | `playops_test` yang di-reset setiap sesi |
| staging | file env di server + GitHub Environment `staging` | database staging terkelola |
| production | file env di server + GitHub Environment `production` (dilindungi reviewer) | database production terkelola |

Di staging dan production, aplikasi menolak start jika `PLAYOPS_SECRET_KEY` masih default
atau terlalu pendek. Dokumentasi OpenAPI (`/docs`) dimatikan di production.
