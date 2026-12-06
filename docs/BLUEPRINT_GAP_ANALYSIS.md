# Pencocokan Blueprint v1.0 ↔ Implementasi

Sumber: `docs/PlayOps_Master_System_Blueprint_v1.0.docx` (6 Desember 2026).
Status: ✅ sesuai · 🟡 sebagian · ❌ belum · 🔷 berbeda dengan sengaja (lihat DECISION_LOG) · ❓ butuh keputusan pemilik (Blueprint §19)

## Sudah sesuai (ringkas)

Modul 4.1–4.11 tersedia end-to-end; permission diperiksa di backend; created_by dari akun login;
audit append-only dengan before/after; saldo stok hanya dari posting + ledger, transaksi terkunci
(row lock) sehingga stok tidak negatif; transaksi posted tidak dapat diedit; reservasi terpisah dari
pengeluaran fisik; master data dinonaktifkan bila sudah dipakai; UUID PK, FK/unique/check constraint;
timestamp `timestamptz` (UTC) dengan tampilan Asia/Jakarta; lampiran di object storage dengan
validasi tipe/ukuran dan kontrol akses unduhan; pagination & filter server-side; workflow event
Draft→…→Completed/Cancelled; Docker Compose di VPS; backup + uji restore; load test 50 user.

## Selisih

Batch 1 (migrasi `0002`, D-017–D-019) menutup G1, G2, G3, G4, G6, G10 dan G13.

| # | Blueprint | Kondisi saat ini | Status | Rencana |
|---|---|---|---|---|
| G1 | §4.4 Status tugas default: Draft, Open, In Progress, Blocked, In Review, Completed, Cancelled; §5.3 verifikasi In Review oleh supervisor/manager | Status default: Belum Dikerjakan, Sedang Dikerjakan, Ditunda, Selesai, Dibatalkan | ✅ | Ganti status default sesuai blueprint; tugas yang memerlukan review hanya dapat diselesaikan oleh pemegang `task.manage` |
| G2 | §4.6 Status maintenance: Reported, Assigned, In Progress, Waiting for Parts, Resolved, Verified, Closed; §5.4 verifikasi sebelum ditutup | Tanpa *Waiting for Parts* dan *Verified* (ada *on_hold*) | ✅ | Tambah status Menunggu Suku Cadang & Terverifikasi; penutupan harus melalui verifikasi oleh pihak berwenang (bukan teknisi yang mengerjakan) |
| G3 | §4.3/§11 Asset: kondisi dan penanggung jawab (custodian) | Asset punya status operasional, belum kondisi & penanggung jawab | ✅ | Tambah `condition` dan `custodian_user_id` + UI |
| G4 | §4.10/§7.3 Audit menyimpan `request_id` (correlation ID) | Belum ada | ✅ | Middleware membuat/menerima `X-Request-ID`, disimpan di audit log & dikembalikan di header |
| G5 | §7.1 Notifikasi stok mencapai batas minimum | Hanya filter "stok kritis" | ❌ | Notifikasi ke pemegang `inventory.transact`/`inventory.approve` saat posting membuat stok ≤ minimum |
| G6 | §4.5/§15.7 Laporan operasional per zona **atau departemen**, penanda perlu tindak lanjut, konversi ke **task** atau ticket | Per zona; konversi hanya ke ticket maintenance | ✅ | Tambah departemen & `follow_up_required`; tombol konversi kendala → tugas |
| G7 | §4.9/§15.11 Filter laporan: zona, departemen, PIC, kategori, status; ekspor mencantumkan filter | Sebagian besar laporan hanya filter periode | 🟡 | Tambah filter per laporan + cetak filter di Excel/PDF |
| G8 | §4.1/§15.2 Dashboard manager: filter periode/departemen/zona/status/PIC, kalender event & deadline, feed aktivitas terbaru | Kartu KPI, ringkasan zona, aktivitas per karyawan | 🟡 | Tambah filter, kalender, feed aktivitas |
| G9 | §15.6 Board tugas per status (kanban), kalender deadline, aksi cepat (mulai/blokir/ajukan review/selesai) | Daftar tugas | ❌ | Tambah tampilan board + aksi cepat |
| G10 | §3 Staff melihat tugas yang **dibagikan** kepadanya | Hanya dibuat/ditugaskan | ✅ | Tambah "pengikut/dibagikan ke" pada tugas |
| G11 | §4.8/§15.10 Diskusi event hanya untuk anggota tim & pihak berwenang | Komentar event terlihat semua pemegang `event.read` | 🟡 | Batasi diskusi event ke tim, PIC, pembuat, dan cakupan manajer/supervisor |
| G12 | §15.1 Login: tampil/sembunyikan password; pesan gagal tidak membocorkan keberadaan akun; §6 rate limiting login | Pesan "akun dikunci" muncul sebelum password diverifikasi; tanpa batas per-IP | 🟡 | Pesan seragam, tombol tampilkan password, rate limit per IP |
| G13 | §4.2 Mengarsipkan event; §5.1 manager meninjau & menutup event setelah evaluasi | Belum ada arsip/penutupan | ✅ | Tambah arsip (event selesai/batal) dan penanda "ditinjau" oleh manager |
| G14 | Lampiran A / §19: seed contoh master data yang dapat diganti | Tidak ada seed contoh | ❌ | Perintah `python -m app.cli seed-sample` (opsional, hanya untuk dev/staging) |
| G15 | §18.1 Concurrency test dua pengguna transaksi stok bersamaan | Dikunci di kode, belum ada test konkuren | 🟡 | Tambah test konkuren |
| G16 | §7.2 Laporan terjadwal harian/mingguan/bulanan di dashboard | Belum | ❌ | Ringkasan periodik di dashboard (pengiriman eksternal menunggu keputusan) |
| G17 | §16 Filter dalam panel di smartphone; Date picker, Drawer | Filter ditumpuk di atas daftar | 🟡 | Panel filter yang bisa dilipat di mobile |
| G18 | §17.2 Struktur repo (`infra/`, `docs/system-specification.md`, dst.) | `deploy/`, `docs/ARCHITECTURE.md`, dst. | 🔷 | Tidak diubah; fungsi sama. Pemetaan nama dicatat di sini |
| G19 | §17 Autentikasi disarankan session cookie HttpOnly + CSRF | JWT access token di memori + refresh token di localStorage (D-005) | 🔷❓ | Disarankan beralih ke refresh token di cookie HttpOnly+Secure+SameSite (frontend & API satu domain). Menunggu persetujuan |
| G20 | §3/§10 Satu pengguna dapat memiliki lebih dari satu role dan cakupan departemen | Satu role, satu departemen, banyak zona | 🟡❓ | Perlu keputusan: apakah benar dibutuhkan pada operasional nyata |
| G21 | §4.10 Approval flow dapat dikonfigurasi per jenis transaksi & ambang nominal; approval bertahap (`approval_steps`) | 4 jenis approval tetap, satu tahap | 🟡❓ | Menunggu approval matrix dari pemilik (Blueprint §19) |
| G22 | §4.3 Peminjaman & pengembalian barang; §19 aturan stok negatif, valuasi, barang rusak/hilang | Tidak ada peminjaman; stok negatif selalu ditolak | ❓ | Menunggu keputusan aturan inventory |
| G23 | §4.5 Format laporan operasional dapat disesuaikan (field sederhana) | Field tetap | ❓ | Perlu daftar field tambahan yang diinginkan |
| G24 | §4.8 Email/push; §19 retensi data | In-app + real-time saja; retensi belum ditetapkan | ❓ | Menunggu keputusan |

## Keputusan yang dibutuhkan dari pemilik (Blueprint §19)

1. **Approval matrix** — transaksi apa saja yang wajib approval, batas nominal, siapa approver, perlu bertahap atau tidak (G21).
2. **Aturan inventory** — stok negatif, metode valuasi, barang rusak/hilang, perlu peminjaman/pengembalian (G22).
3. **Multi-role / multi-departemen** per karyawan (G20).
4. **Autentikasi** — setuju beralih ke cookie HttpOnly (G19).
5. **Notifikasi eksternal** (email/push) dan **retensi data** (G24).
6. **Field tambahan** laporan operasional (G23).
7. Data nyata: departemen, zona, jabatan, supervisor, kategori biaya anggaran, mata uang.
