# Decision Log

Format: konteks → keputusan → konsekuensi. Keputusan baru ditambahkan di bawah; keputusan
lama tidak dihapus, hanya ditandai *digantikan oleh D-xxx*.

## D-001 — Blueprint docx tidak dapat diunduh
**Konteks:** master prompt merujuk dokumen blueprint (.docx). Unduhan dari lingkungan
pengembangan ditolak (HTTP 403 / diblokir).
**Keputusan:** implementasi mengikuti master prompt v1.1 secara langsung, tanpa menebak isi blueprint.
**Konsekuensi:** mungkin ada detail blueprint yang belum tercakup. Tindakan lanjut: commit
blueprint ke `docs/` agar dapat dicocokkan, lalu catat selisihnya sebagai keputusan baru.

## D-002 — Modular monolith, endpoint sinkron
**Keputusan:** satu aplikasi FastAPI dengan modul per domain dan satu database.
Endpoint memakai SQLAlchemy sinkron (threadpool).
**Alasan:** skala 30–50 pengguna; transaksi lintas modul (event ↔ stok ↔ approval) jauh
lebih sederhana dan aman dalam satu transaksi DB.

## D-003 — Audit trail lewat event ORM + trigger append-only
**Keputusan:** audit ditulis otomatis pada `after_flush` (dalam transaksi yang sama dengan
perubahan data), sedangkan trigger PostgreSQL menolak UPDATE, DELETE dan TRUNCATE pada
`audit_logs` dan `stock_movements`.
**Konsekuensi:** tidak ada perubahan data tanpa jejak, termasuk dari kode baru, selama
model ditandai `__audited__`. Koreksi audit tidak mungkin dilakukan; ini disengaja.

## D-004 — Saldo stok hanya lewat posting
**Keputusan:** `stock_balances` dijaga trigger yang mensyaratkan flag sesi
`playops.stock_posting`, yang hanya dinyalakan oleh `post_transaction`.
**Konsekuensi:** tidak ada endpoint atau query yang dapat "mengoreksi" saldo; koreksi
harus lewat transaksi adjustment yang disetujui.

## D-005 — Token: access JWT di memori, refresh token di localStorage
**Keputusan:** access token berumur 15 menit disimpan di memori. Refresh token dirotasi
setiap pemakaian, disimpan hash-nya di DB dan dapat dicabut.
**Trade-off:** localStorage rentan jika terjadi XSS. Mitigasinya: React melakukan escaping,
tidak ada `dangerouslySetInnerHTML`, ada header keamanan di nginx, refresh token berumur
pendek dan rotasi mendeteksi penggunaan ulang. Alternatif cookie httpOnly dapat dipilih
jika frontend dan API berada di domain yang sama.

## D-006 — Permission sebagai kode, pemetaan role sebagai data
**Keputusan:** katalog permission didefinisikan di kode (karena backend memeriksanya),
sedangkan role, cakupan data dan pemetaan permission dikelola dari UI.
**Konsekuensi:** permission baru memerlukan rilis; role baru tidak. Role Manager selalu
penuh agar tidak terjadi lock-out.

## D-007 — Hub WebSocket in-process
**Keputusan:** notifikasi real-time memakai hub di memori proses API.
**Konsekuensi:** cukup untuk satu instance API (skala saat ini). Jika API diskalakan
horizontal, hub harus diganti pub/sub (misalnya PostgreSQL LISTEN/NOTIFY atau Redis).
Notifikasi tetap tersimpan di DB sehingga tidak ada yang hilang.

## D-008 — Event terlihat oleh semua pemegang `event.read`
**Konteks:** event adalah kegiatan perusahaan yang melibatkan lintas departemen dan zona.
**Keputusan:** daftar event tidak difilter per cakupan data. Mengubah event tetap
memerlukan `event.manage` dan cakupan atau keanggotaan yang sesuai.

## D-009 — Selisih stock opname dihitung saat approval
**Keputusan:** jumlah sistem dan selisih dihitung ulang pada saat approval, bukan saat
penghitungan.
**Alasan:** transaksi yang terjadi di antara penghitungan dan approval tidak boleh
menimbulkan koreksi ganda.

## D-010 — Status kustom hanya untuk tugas
**Keputusan:** Pengaturan dapat menambah status untuk modul tugas. Event, tiket
maintenance, work order dan laporan operasional memakai workflow tetap; nama dan warna
statusnya tetap dapat diubah.
**Alasan:** status modul lain menggerakkan aturan bisnis (readiness, posting stok, status
aset), sehingga status bebas akan mematahkan aturan tersebut.

## D-011 — mypy dengan `strict_optional = false`
**Keputusan:** mypy dijalankan di CI dengan baseline pragmatis. Narrowing Optional dijaga
oleh pemeriksaan runtime dan test integrasi.
**Tindak lanjut:** aktifkan `strict_optional` bertahap per modul.

## D-012 — Migrasi tidak dijalankan saat container start
**Keputusan:** migrasi dijalankan oleh `deploy.sh` setelah backup terverifikasi, bukan di
entrypoint container.
**Alasan:** mencegah migrasi berjalan paralel atau tanpa backup, terutama saat restart
otomatis atau saat beberapa replika berjalan.

## D-013 — Password sementara ditegakkan di backend
**Konteks:** awalnya kewajiban ganti password hanya dicek di UI, sehingga API tetap dapat
dipakai dengan password sementara.
**Keputusan:** `get_current_user` menolak (403 `password_change_required`) semua endpoint
selain `auth/me`, `auth/change-password` dan `auth/logout` sampai password diganti.

## D-014 — Penolakan approval wajib bercatatan
**Keputusan:** backend menolak keputusan "tolak" tanpa catatan (400 `note_required`), agar
alasan penolakan selalu tercatat di audit trail.

## D-015 — Deployment berbasis image + SSH, database terkelola
**Keputusan:** image dibangun di GitHub Actions dan disimpan di GHCR, lalu di-deploy ke
server via SSH dengan Docker Compose. PostgreSQL memakai layanan terkelola dan lampiran
disimpan di storage S3-compatible. Production hanya dipromosikan dari tag yang sudah
lolos di staging, melalui environment yang dilindungi reviewer.
**Catatan:** penyedia cloud belum dipilih. Pipeline sengaja generik (cukup host Docker
dengan akses SSH) agar dapat dipindah ke penyedia mana pun.

## D-016 — Branch kerja
**Konteks:** strategi yang diminta adalah `main`, `develop` dan `feature/*`. Sesi
pengembangan ini hanya diizinkan mendorong ke `claude/keen-hypatia-rolpij`.
**Keputusan:** seluruh pekerjaan ada di branch tersebut. Pembuatan `develop` dan
perlindungan branch (`main`/`develop`) diserahkan ke pemilik repository. Workflow CI
sudah dikonfigurasi untuk branch-branch tersebut.

## D-017 — Penyelarasan status dengan Blueprint v1.0
**Konteks:** Blueprint §4.4 dan §4.6 menetapkan status default tugas dan tiket maintenance
yang berbeda dari rilis awal.
**Keputusan:** migrasi `0002` mengganti kode status sistem di tempat (`todo→open`,
`on_hold→blocked`, `done→completed`; tiket `on_hold→waiting_parts`) sehingga tugas dan tiket
yang sudah ada tetap menunjuk ke baris yang sama. Status baru (Draft, Menunggu Review,
Terverifikasi) ditambahkan oleh `app.cli bootstrap`, yang sudah dijalankan oleh `deploy.sh`.
Nama atau warna yang diubah admin pada status lain tidak disentuh. Migrasi dapat di-downgrade;
tugas di Draft/Menunggu Review dilebur ke Terbuka/Sedang Dikerjakan.
Status *Selesai Diperbaiki* berpindah ke kategori `in_progress` karena belum final.

## D-018 — Verifikasi perbaikan dan review tugas oleh pihak lain
**Keputusan:** pemisahan tugas (Blueprint §5.3/§5.4): yang mengerjakan tidak dapat memverifikasi
pekerjaannya sendiri. Tiket diverifikasi oleh pemegang `maintenance.manage` selain teknisinya;
tugas bertanda perlu review diselesaikan oleh pembuat atau atasan yang bukan penerimanya. Review
bersifat opsional per tugas agar tugas rutin tidak terbebani.

## D-019 — Correlation ID
**Keputusan:** setiap request mendapat `X-Request-ID`. Nilai dari proxy diterima bila formatnya
aman (8–64 karakter `[A-Za-z0-9._-]`), selain itu dibuat baru. ID dikembalikan di header respons,
disimpan di setiap baris audit, dan dapat dipakai sebagai filter di Audit Trail.
