const dtf = new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const df = new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short", year: "numeric" });
const nf = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 3 });
const cf = new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 });

export const fmtDateTime = (v?: string | null) => (v ? dtf.format(new Date(v)) : "—");
export const fmtDate = (v?: string | null) => (v ? df.format(new Date(v.length === 10 ? v + "T00:00:00" : v)) : "—");
export const fmtNum = (v?: string | number | null) => (v === null || v === undefined || v === "" ? "—" : nf.format(Number(v)));
export const fmtMoney = (v?: string | number | null) => (v === null || v === undefined ? "—" : cf.format(Number(v)));

export function relTime(v: string): string {
  const diff = (Date.now() - new Date(v).getTime()) / 1000;
  if (diff < 60) return "baru saja";
  if (diff < 3600) return `${Math.floor(diff / 60)} mnt lalu`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} jam lalu`;
  if (diff < 604800) return `${Math.floor(diff / 86400)} hari lalu`;
  return fmtDate(v);
}

/** Convert ISO string to value for <input type="datetime-local"> in local time. */
export function toLocalInput(v?: string | null): string {
  if (!v) return "";
  const d = new Date(v);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
export const fromLocalInput = (v?: string | null) => (v ? new Date(v).toISOString() : null);
export const today = () => toLocalInput(new Date().toISOString()).slice(0, 10);

export const LABELS: Record<string, Record<string, string>> = {
  event: { draft: "Draft", planned: "Direncanakan", preparation: "Persiapan", ready: "Siap", ongoing: "Berlangsung", completed: "Selesai", cancelled: "Dibatalkan" },
  ticket: { open: "Dilaporkan", assigned: "Ditugaskan", in_progress: "Dikerjakan", waiting_parts: "Menunggu Suku Cadang", resolved: "Selesai Diperbaiki", verified: "Terverifikasi", closed: "Ditutup", cancelled: "Dibatalkan" },
  wo: { planned: "Direncanakan", in_progress: "Dikerjakan", completed: "Selesai", cancelled: "Dibatalkan" },
  report: { draft: "Draft", submitted: "Dikirim", reviewed: "Ditinjau" },
  assetCondition: { good: "Baik", fair: "Cukup", poor: "Kurang", damaged: "Rusak" },
  condition: { normal: "Normal", minor_issue: "Kendala Ringan", major_issue: "Kendala Berat", closed: "Tutup" },
  shift: { morning: "Pagi", afternoon: "Siang", evening: "Malam", full_day: "Seharian" },
  severity: { low: "Rendah", medium: "Sedang", high: "Tinggi", critical: "Kritis" },
  txn: { in: "Barang Masuk", out: "Barang Keluar", transfer: "Pemindahan", adjustment: "Penyesuaian", opname: "Hasil Opname" },
  txnStatus: { draft: "Draft", pending_approval: "Menunggu Approval", posted: "Diposting", rejected: "Ditolak", cancelled: "Dibatalkan" },
  asset: { operational: "Beroperasi", maintenance: "Perbaikan", broken: "Rusak", retired: "Nonaktif" },
  approval: { pending: "Menunggu", approved: "Disetujui", rejected: "Ditolak", cancelled: "Dibatalkan" },
  issue: { open: "Terbuka", in_progress: "Ditindaklanjuti", resolved: "Selesai" },
  user: { active: "Aktif", inactive: "Nonaktif", suspended: "Ditangguhkan" },
  scope: { all: "Seluruh data", department: "Departemen", zone: "Zona", own: "Milik sendiri / ditugaskan" },
  action: { create: "Membuat", update: "Mengubah", delete: "Menghapus", login: "Login", logout: "Logout", login_failed: "Login gagal",
    approve: "Menyetujui", reject: "Menolak", post: "Memposting", export: "Ekspor", change_password: "Ganti password",
    reset_password: "Reset password", budget_approved: "Anggaran disetujui" },
  request: { event_plan: "Rencana Event", event_budget: "Anggaran Event", stock_adjustment: "Penyesuaian Stok", stock_opname: "Stock Opname" },
};
export const label = (group: string, v?: string | null) => (v ? LABELS[group]?.[v] ?? v : "—");

export const TONE: Record<string, string> = {
  draft: "slate", planned: "sky", preparation: "indigo", ready: "blue", ongoing: "amber", completed: "green", cancelled: "slate",
  open: "red", assigned: "sky", in_progress: "blue", on_hold: "amber", waiting_parts: "amber", resolved: "teal", verified: "green", closed: "green",
  submitted: "blue", reviewed: "green", pending_approval: "amber", posted: "green", rejected: "red",
  pending: "amber", approved: "green", low: "slate", medium: "sky", high: "amber", critical: "red",
  normal: "green", minor_issue: "amber", major_issue: "red", operational: "green", maintenance: "amber", broken: "red", retired: "slate",
  active: "green", inactive: "slate", suspended: "red",
};
