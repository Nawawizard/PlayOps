# Business Rules — PlayOps

Dokumen ini adalah acuan aturan bisnis yang **ditegakkan di backend** (UI hanya
mencerminkannya). Setiap perubahan aturan wajib memperbarui dokumen ini dan dicatat di
[DECISION_LOG.md](DECISION_LOG.md).

## Umum

- Semua perubahan data dicatat di audit trail: siapa, kapan, aksi, data sebelum dan
  sesudah, serta alasan (header `X-Change-Reason`, wajib di aksi sensitif).
- `created_by` dan `updated_by` diisi server. Klien (termasuk Staff) tidak dapat
  mengatur atau mengubah siapa yang memasukkan data.
- Audit log dan ledger stok tidak dapat diubah atau dihapus, bahkan oleh administrator
  aplikasi (dijaga trigger database).
- Master data yang sudah dipakai tidak dihapus, melainkan dinonaktifkan.
- Cakupan data per role: `all` (semua), `department` (departemen sendiri), `zone` (zona
  yang ditugaskan), `own` (data yang dibuat sendiri atau ditugaskan kepadanya).

## Akun dan akses

- Password minimal 10 karakter, di-hash Argon2. Setelah 5 kali gagal login, akun
  dikunci 15 menit. Setiap percobaan gagal diaudit.
- Akun baru dan akun yang password-nya di-reset memakai password sementara. Sebelum
  password diganti, API hanya mengizinkan `auth/me`, `auth/change-password` dan `auth/logout`.
- Reset password, perubahan status akun (aktif, nonaktif, ditangguhkan) dan logout
  mencabut sesi. Perubahan status akun wajib disertai alasan.
- Pengguna tidak dapat mengubah role atau status akunnya sendiri, dan tidak dapat
  mencabut `roles.manage` dari role-nya sendiri.
- Role Manager selalu memiliki seluruh permission. Role bawaan sistem tidak dapat dihapus.

## Tugas

- Tugas dapat memiliki banyak penerima, deadline, prioritas, checklist, komentar dan lampiran.
- Status default (Blueprint §4.4): **Draft, Terbuka, Sedang Dikerjakan, Terhambat, Menunggu
  Review, Selesai, Dibatalkan**. Tugas baru berstatus Terbuka.
- Staff (cakupan `own`) hanya melihat tugas yang ia buat, yang ditugaskan kepadanya, atau yang
  **dibagikan** kepadanya. Penerima bagian (watcher) dapat membaca dan berkomentar, tetapi tidak
  mengubah status, dan ikut menerima notifikasi tugas.
- Tugas bertanda **perlu review** (Blueprint §5.3) hanya dapat diselesaikan dari status Menunggu
  Review, dan hanya oleh pembuat tugas atau atasan yang bukan penerima tugas. Mengembalikan tugas
  dari Menunggu Review wajib disertai catatan perbaikan.
- Setiap perubahan status tercatat di `task_status_history`. Status kustom dapat
  ditambahkan dari Pengaturan, tetapi hanya untuk modul tugas.
- Progres dihitung dari checklist. Status kategori `done` mengisi `completed_at`.
- Tugas yang sudah berjalan tidak dapat dihapus; statusnya diubah menjadi Dibatalkan.
- Penerima tugas yang tidak aktif ditolak.

## Event

Alur: **Draft → Planned → Preparation → Ready → Ongoing → Completed**. Pembatalan
(Cancelled) dapat dilakukan dari status mana pun sebelum Completed. Mundur satu tahap
juga diizinkan sebelum Ongoing.

- **Draft → Planned** memerlukan approval rencana (`event_plan`), kecuali pengubahnya
  memiliki `event.approve`.
- **Preparation → Ready** ditolak jika masih ada checklist fase persiapan yang belum
  selesai, atau kebutuhan barang belum seluruhnya direservasi atau dikeluarkan.
- **Cancelled** wajib disertai alasan. Semua reservasi stok aktif event dilepas.
- Anggaran: item rencana diajukan untuk approval (`event_budget`). Mengubah nilai rencana
  setelah disetujui membatalkan status "disetujui", sehingga anggaran perlu diajukan ulang.
  Rencana anggaran tidak dapat diubah setelah event selesai.
- Event yang sudah selesai atau dibatalkan tidak dapat diubah. Evaluasi hanya dapat diisi
  setelah event selesai.
- PIC tidak dapat dikeluarkan dari tim; PIC harus diganti terlebih dahulu.
- Event dapat dilihat semua pemegang `event.read` (lihat D-008).
- Event yang selesai **direview** oleh pemegang `event.approve` yang bukan PIC-nya, dengan
  catatan evaluasi wajib (Blueprint §5.1). Event selesai hanya dapat diarsipkan setelah direview;
  event batal dapat langsung diarsipkan. Event arsip disembunyikan dari daftar default, hanya
  dapat dibaca, dan dapat dibuka kembali oleh pengelolanya.

## Inventory

- **Saldo tidak pernah diubah langsung.** Saldo hanya berubah lewat posting transaksi:
  barang masuk, keluar, pemindahan, penyesuaian dan hasil opname. Setiap posting menulis
  ledger `stock_movements` beserta saldo setelahnya.
- Barang keluar dan pemindahan tidak boleh melebihi **stok tersedia** (saldo dikurangi
  reservasi aktif milik event lain). Pengeluaran untuk suatu event memakai reservasinya sendiri.
- Penyesuaian (adjustment) wajib disertai alasan dan approval (`stock_adjustment`) sebelum diposting.
- Stock opname: jumlah sistem diambil saat disetujui, lalu selisih hitung fisik diposting
  sebagai transaksi `opname` setelah approval (`stock_opname`) (lihat D-009).
- Transaksi yang sudah diposting tidak dapat dibatalkan atau diubah. Koreksi dilakukan
  dengan transaksi baru.
- Reservasi event tidak boleh melebihi kebutuhan event.
- Material work order dikeluarkan dari stok otomatis saat work order diselesaikan.
- Aset mencatat **kondisi fisik** (Baik, Cukup, Kurang, Rusak) terpisah dari status operasional,
  serta **penanggung jawab** yang harus karyawan aktif.

## Operasional

- Satu laporan per zona, per tanggal, per shift. Tanggal tidak boleh di masa depan.
- Laporan dapat mencantumkan departemen dan penanda **perlu tindak lanjut**.
- Staff hanya dapat melapor untuk zona yang ditugaskan kepadanya.
- Laporan yang sudah dikirim tidak dapat diubah. Hanya laporan terkirim yang dapat
  ditinjau, dan peninjau bukan pembuat laporan.
- Kendala dapat diteruskan menjadi tiket maintenance (sekali saja per kendala).
- Kendala dapat dijadikan **tugas** (sekali saja per kendala) oleh pemegang `task.create` yang
  berhak atas laporan tersebut. Tugas mewarisi zona dan departemen laporan, penerimanya adalah
  penanggung jawab tindak lanjut, dan kendala berubah menjadi Dalam Proses.

## Maintenance

- Alur tiket (Blueprint §4.6): **Dilaporkan → Ditugaskan → Dikerjakan ⇄ Menunggu Suku Cadang →
  Selesai Diperbaiki → Terverifikasi → Ditutup**, atau Dibatalkan. Status Ditugaskan memerlukan teknisi.
- **Verifikasi** (Blueprint §5.4) hanya oleh pemegang `maintenance.manage` yang bukan teknisi
  tiket tersebut. Tiket tidak dapat ditutup sebelum diverifikasi. Pengelola dapat mengembalikan
  tiket Selesai Diperbaiki ke Dikerjakan dengan catatan wajib.
- Status Selesai Diperbaiki wajib disertai uraian perbaikan.
- Status aset mengikuti tiket yang ditandai "tidak dapat beroperasi": aset menjadi *Rusak*
  saat dilaporkan, *Perbaikan* saat tiket dikerjakan, dan kembali *Beroperasi* saat tiket
  diverifikasi, ditutup atau dibatalkan, selama tidak ada tiket "tidak dapat beroperasi" lain yang
  masih terbuka untuk aset tersebut.
- Work order: Direncanakan → Dikerjakan → Selesai (wajib uraian tindakan), atau
  Dibatalkan (wajib alasan). Hanya teknisi yang ditugaskan atau pengelola maintenance
  yang dapat mengerjakannya.
- Jadwal preventif: job terjadwal membuat work order untuk jadwal yang jatuh tempo dalam
  3 hari, tanpa duplikasi selama work order sebelumnya masih terbuka. Saat work order
  preventif selesai, `last_done_date` diperbarui dan `next_due_date` dimajukan sesuai interval.

## Approval

- Jenis: rencana event, anggaran event, penyesuaian stok dan stock opname. Pemutus
  memerlukan `approval.decide` dan permission modul (`event.approve` atau
  `inventory.approve`). Pemutus dengan cakupan departemen hanya dapat memutus pengajuan
  dari departemennya.
- Pengaju tidak dapat memutus pengajuannya sendiri, kecuali pemegang cakupan `all`.
- Penolakan wajib disertai catatan. Keputusan bersifat final dan diaudit.

## Komunikasi

- Notifikasi dikirim untuk penugasan, komentar, perubahan jadwal atau status, approval
  dan pengingat deadline. Notifikasi real-time dikirim lewat WebSocket.
- Pengumuman dapat ditujukan ke semua karyawan, satu departemen atau satu zona, dapat
  dijadwalkan dan diberi tanggal berakhir.
- Lampiran dibatasi pada gambar, PDF, dokumen Office dan teks/CSV, dengan ukuran
  maksimum yang dapat dikonfigurasi.

## Laporan

- Melihat laporan memerlukan `reports.view`. Ekspor Excel atau PDF memerlukan
  `reports.export`, dan setiap ekspor dicatat di audit trail.
