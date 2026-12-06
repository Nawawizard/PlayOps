"""Permission catalogue (code-defined) and the default role matrix.

Permission *codes* live in code because the backend checks them; which role
holds which permission is data, editable from Settings > Roles.
"""

PERMISSIONS: dict[str, tuple[str, str]] = {
    # code: (module, description)
    "dashboard.manager": ("dashboard", "Melihat dashboard manajer (ringkasan seluruh operasional)"),
    "users.read": ("employees", "Melihat data karyawan"),
    "users.manage": ("employees", "Menambah/mengubah karyawan, role dan status akun"),
    "roles.manage": ("employees", "Mengelola role dan permission"),
    "master.manage": ("settings", "Mengelola master data"),
    "task.read": ("tasks", "Melihat tugas (sesuai cakupan data)"),
    "task.create": ("tasks", "Membuat tugas dan menugaskan karyawan"),
    "task.manage": ("tasks", "Mengubah/menghapus tugas dalam cakupan data"),
    "event.read": ("events", "Melihat event"),
    "event.create": ("events", "Membuat event"),
    "event.manage": ("events", "Mengubah event, tim, anggaran, kebutuhan, checklist"),
    "event.approve": ("events", "Menyetujui rencana & anggaran event"),
    "inventory.read": ("inventory", "Melihat barang, stok dan transaksi"),
    "inventory.transact": ("inventory", "Membuat transaksi barang masuk/keluar/pindah/opname"),
    "inventory.manage": ("inventory", "Mengelola master barang dan aset"),
    "inventory.approve": ("inventory", "Menyetujui penyesuaian stok dan stock opname"),
    "operations.read": ("operations", "Melihat laporan operasional"),
    "operations.create": ("operations", "Membuat laporan operasional harian"),
    "operations.review": ("operations", "Meninjau laporan operasional"),
    "maintenance.read": ("maintenance", "Melihat tiket & work order maintenance"),
    "maintenance.report": ("maintenance", "Melaporkan kerusakan"),
    "maintenance.manage": ("maintenance", "Menugaskan teknisi, mengelola work order & jadwal"),
    "maintenance.work": ("maintenance", "Mengerjakan work order (teknisi)"),
    "announcement.manage": ("communication", "Membuat pengumuman"),
    "reports.view": ("reports", "Melihat laporan & analitik"),
    "reports.export": ("reports", "Ekspor laporan Excel/PDF"),
    "audit.read": ("audit", "Melihat audit trail & histori aktivitas karyawan"),
    "approval.decide": ("audit", "Memutuskan permintaan approval"),
}

ALL = list(PERMISSIONS)

BASE_STAFF = ["task.read", "event.read", "operations.read", "operations.create", "maintenance.report", "maintenance.read"]

DEFAULT_ROLES: dict[str, dict] = {
    "manager": {"name": "Manager", "data_scope": "all", "permissions": ALL,
                "description": "Akses penuh ke seluruh modul"},
    "supervisor": {
        "name": "Supervisor", "data_scope": "department",
        "description": "Akses sesuai departemen yang menjadi tanggung jawabnya",
        "permissions": [p for p in ALL if p not in ("roles.manage", "users.manage", "master.manage")],
    },
    "team_leader": {
        "name": "Team Leader", "data_scope": "zone",
        "description": "Memimpin tim di zona yang ditugaskan",
        "permissions": BASE_STAFF + ["task.create", "task.manage", "operations.review", "inventory.read",
                                     "users.read", "reports.view"],
    },
    "staff": {"name": "Staff", "data_scope": "own", "permissions": BASE_STAFF,
              "description": "Hanya pekerjaan yang ditugaskan atau relevan"},
    "inventory_staff": {
        "name": "Inventory Staff", "data_scope": "own",
        "description": "Pengelolaan gudang dan transaksi stok",
        "permissions": BASE_STAFF + ["inventory.read", "inventory.transact", "inventory.manage"],
    },
    "event_staff": {
        "name": "Event Staff", "data_scope": "own",
        "description": "Perencanaan dan pelaksanaan event",
        "permissions": BASE_STAFF + ["event.create", "event.manage", "inventory.read", "task.create"],
    },
    "maintenance_staff": {
        "name": "Maintenance Staff", "data_scope": "own",
        "description": "Teknisi perawatan dan perbaikan",
        "permissions": BASE_STAFF + ["maintenance.work", "inventory.read"],
    },
}
