# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/). Versi mengikuti SemVer.

## [Unreleased]

### Changed — penyelarasan Blueprint v1.0 (migrasi `0002`)
- Status tugas mengikuti blueprint: Draft, Terbuka, Sedang Dikerjakan, Terhambat, Menunggu
  Review, Selesai, Dibatalkan. Tugas dapat ditandai **perlu review**.
- Status tiket maintenance: Menunggu Suku Cadang menggantikan Tertunda; tahap baru
  **Terverifikasi** sebelum Ditutup. Aset kembali beroperasi setelah verifikasi.

### Added
- Tugas dapat **dibagikan** ke karyawan lain (watcher).
- Aset: kondisi fisik dan penanggung jawab, beserta filter.
- Laporan operasional: departemen, penanda perlu tindak lanjut, konversi kendala → tugas.
- Event: review manajer, arsip dan buka arsip; filter "Arsip" di daftar event.
- `X-Request-ID` pada setiap request, disimpan di audit log dan dapat difilter.

## 0.1.0 — rilis awal (belum di-deploy)

### Added
- **Fondasi backend:** FastAPI modular monolith, 49 tabel PostgreSQL dengan migrasi Alembic
  awal, autentikasi Argon2 + JWT dengan rotasi refresh token, lockout login, RBAC dengan
  7 role default dan cakupan data, audit trail otomatis + trigger append-only, approval
  generik, penomoran dokumen dan storage lokal/S3.
- **Modul:** Dashboard (manajer & staf), Tugas, Event (workflow, tim, anggaran, kebutuhan
  barang + reservasi, checklist, evaluasi), Inventory (master barang, aset, transaksi
  masuk/keluar/pindah/penyesuaian, stock opname, reservasi, ledger), Operasional (laporan
  harian per zona, kendala, eskalasi), Maintenance (tiket, work order, material, jadwal
  preventif, riwayat aset), Karyawan & role, Komunikasi (notifikasi real-time, komentar,
  lampiran, pengumuman), Laporan (7 laporan dengan ekspor Excel/PDF), Audit & Approval,
  Pengaturan & master data.
- **Job terjadwal:** pengingat deadline/terlambat, pengingat event, pembuatan WO preventif.
- **Frontend:** React PWA dengan layout sidebar, tampilan kartu dan bottom navigation di
  mobile, font Manrope dengan aksen electric blue, serta semua halaman modul.
- **Infrastruktur:** Dockerfile API dan web, docker-compose untuk development, workflow
  GitHub Actions (backend-ci, frontend-ci, integration-test, deploy-staging,
  deploy-production), skrip server `deploy.sh`, `backup.sh`, `restore.sh` dan
  `scripts/smoke_test.py`.
- **Dokumentasi:** README, arsitektur, ERD, business rules, runbook deployment/backup/restore,
  decision log, status pengembangan.

### Security
- Password sementara ditegakkan di backend (D-013).
- Penolakan approval wajib bercatatan (D-014).

### Fixed
- `PLAYOPS_CORS_ORIGINS` berformat koma tidak dapat dibaca pydantic-settings.
- `today()` di frontend memakai tanggal UTC, bukan tanggal lokal (salah tanggal sebelum pukul 07.00 WIB).
- `deploy.sh`: deploy pertama ke DB kosong gagal di verifikasi backup; rollback tidak
  berjalan jika `compose up` gagal karena container tidak sehat.
