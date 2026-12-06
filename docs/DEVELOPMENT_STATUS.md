# Development Status

_Terakhir diperbarui: 6 Desember 2026 · branch `claude/keen-hypatia-rolpij`_

## Ringkasan

Seluruh 11 modul sudah diimplementasikan end-to-end (database → API → UI) dan teruji.
Aplikasi **belum di-deploy** ke staging maupun production karena server, database
terkelola, domain dan secret belum disediakan (lihat "Butuh tindakan pemilik").

Blueprint v1.0 sudah dicocokkan ([BLUEPRINT_GAP_ANALYSIS.md](BLUEPRINT_GAP_ANALYSIS.md)).
Batch pertama penyelarasan (G1, G2, G3, G4, G6, G10, G13; migrasi `0002`) selesai. Selisih
lain yang tidak butuh keputusan dikerjakan bertahap; G19–G24 menunggu keputusan pemilik.

## Status per fase

| Fase | Cakupan | Status | Bukti verifikasi |
|---|---|---|---|
| 1. Fondasi | struktur repo, konfigurasi env, model, migrasi awal, bootstrap | ✅ selesai | `alembic upgrade/downgrade/upgrade` + `alembic check` bersih (lokal & CI) |
| 2. Auth & RBAC | login, refresh, lockout, sesi, 7 role, cakupan data, password sementara | ✅ selesai | test `test_auth_rbac.py` (15) |
| 3. Audit & master data | audit otomatis + append-only, approval, pengaturan master | ✅ selesai | test trigger DB; verifikasi manual UPDATE/DELETE ditolak di container |
| 4. Tugas & komunikasi | tugas, checklist, komentar, lampiran, notifikasi WS, pengumuman | ✅ selesai | `test_tasks_comms.py`; tugas dibuat via UI pada smoke test browser |
| 5. Event & inventory | workflow event, anggaran, reservasi, transaksi, opname, aset | ✅ selesai | `test_inventory_events.py` (7) + smoke test stok end-to-end |
| 6. Operasional & maintenance | laporan zona, kendala, tiket, WO, material, jadwal preventif | ✅ selesai | `test_ops_maintenance.py` |
| 7. Dashboard, laporan, job | dashboard manajer/staf, 7 laporan + XLSX/PDF, scheduler | ✅ selesai | `test_reports_dashboard.py` |
| 8. Frontend PWA | semua halaman, responsif, PWA | ✅ selesai | lint, typecheck, vitest (8), build; Playwright: 18 halaman desktop + mobile tanpa error konsol/HTTP |
| 9. Hardening & rilis | Docker, CI/CD, backup/restore, load test, deploy | 🟡 sebagian | lihat di bawah |

### Fase 9 — rincian

| Item | Status |
|---|---|
| Dockerfile API + web, compose dev | ✅ image dibangun dan stack berjalan; health, login via nginx, SPA routing OK |
| GitHub Actions (5 workflow) | ✅ `backend-ci` & `frontend-ci` **lulus di GitHub**; `integration-test` diuji langkah-per-langkah secara lokal (20/20 smoke check); deploy workflow lolos `actionlint` |
| Deploy script | ✅ rehearsal lokal dengan registry & Postgres sementara: deploy pertama, re-deploy dengan backup terverifikasi, **rollback otomatis** saat release gagal |
| Backup & restore | ✅ diuji: backup → restore ke DB baru → jumlah baris dan revisi migrasi identik, trigger append-only ikut ter-restore |
| Load test | ✅ lokal: 50 user konkuren, 0,2 dtk jeda, 30 dtk → 115 req/dtk, 0 error, p50 210 ms, p95 446 ms (2 worker, data kecil). Ulangi di staging dengan data realistis. |
| Deploy staging | ⛔ belum — butuh server, DB, domain dan secret |
| Deploy production | ⛔ belum — menunggu staging + persetujuan |

## Jumlah test

- Backend: 39 test pytest terhadap PostgreSQL sungguhan (migrasi dijalankan dari nol setiap sesi).
- Frontend: 8 test vitest + lint + typecheck + build.
- End-to-end: `scripts/smoke_test.py` (read-only 5 check, `--full` 20 check), smoke test
  browser Playwright (lokal), `scripts/load_test.py`.

## Butuh tindakan pemilik repository

1. **Keputusan blueprint §19:** jawab pertanyaan G19–G24 di
   [BLUEPRINT_GAP_ANALYSIS.md](BLUEPRINT_GAP_ANALYSIS.md).
2. **Branch:** buat `develop` dari `main` dan aktifkan proteksi branch `main`/`develop`.
   Review lalu merge branch kerja ini (D-016).
3. **Infrastruktur:** sediakan server staging dan production (Docker), PostgreSQL 16
   terkelola (terpisah per lingkungan), bucket S3-compatible, domain dan TLS.
4. **GitHub Environments:** buat `staging` dan `production` (dengan required reviewers),
   lalu isi secret dan variable sesuai [DEPLOYMENT.md](DEPLOYMENT.md).
5. **Akun awal:** jalankan `create-admin` di server setelah deploy pertama.

## Keterbatasan & backlog

- Hub WebSocket in-process: cukup untuk satu instance API (D-007).
- Laporan PDF memakai font standar reportlab; aksara non-Latin belum diuji.
- PWA: app shell tersedia offline; input data saat offline (antrean sinkronisasi) belum ada.
- Push notification (Web Push) ke perangkat yang aplikasinya tertutup belum ada; notifikasi
  in-app dan real-time sudah ada.
- mypy `strict_optional` belum aktif (D-011).
- Belum ada test E2E browser di CI; skrip Playwright saat ini hanya dijalankan lokal.

## Cara melanjutkan (untuk sesi berikutnya)

1. Baca dokumen ini, [ARCHITECTURE.md](ARCHITECTURE.md) dan [BUSINESS_RULES.md](BUSINESS_RULES.md).
2. Siapkan lingkungan sesuai README (opsi A atau B), lalu jalankan seluruh test.
3. Ambil item dari "Butuh tindakan pemilik" atau "Keterbatasan & backlog".
4. Setiap perubahan aturan bisnis: perbarui BUSINESS_RULES, tambahkan entri di
   DECISION_LOG dan CHANGELOG, dan sertakan test.
