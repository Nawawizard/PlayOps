import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { DataTable, FilterBar, Pager } from "@/components/DataTable";
import { Button, Card, Input, PageHeader, Select, StatusBadge, Tabs } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtDateTime, label, LABELS } from "@/lib/format";
import { useAction, usePaged } from "@/lib/hooks";
import { ScheduleForm, TicketForm, WorkOrderForm } from "./forms";

function Tickets() {
  const nav = useNavigate();
  const [f, setF] = useState({ q: "", status: "", severity: "", mine: false, open_only: true });
  const q = usePaged<any>(["maintenance", "tickets"], "/maintenance/tickets", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  return (
    <>
      <FilterBar>
        <Input placeholder="Cari kode / judul" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <Select value={f.status} onChange={(e) => set("status", e.target.value)}><option value="">Semua status</option>{Object.entries(LABELS.ticket).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Select value={f.severity} onChange={(e) => set("severity", e.target.value)}><option value="">Semua tingkat</option>{Object.entries(LABELS.severity).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.open_only} onChange={(e) => set("open_only", e.target.checked)} /> Hanya yang aktif</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.mine} onChange={(e) => set("mine", e.target.checked)} /> Milik saya</label>
      </FilterBar>
      <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={(r) => nav(`/maintenance/tickets/${r.id}`)} columns={[
        { key: "t", header: "Tiket", primary: true, render: (r) => <div><div className="font-semibold">{r.title}</div><div className="text-xs text-slate-500">{r.code}{r.asset ? ` · ${r.asset.asset_tag} ${r.asset.name}` : ""}</div></div> },
        { key: "sv", header: "Tingkat", render: (r) => <StatusBadge value={r.severity} text={label("severity", r.severity)} /> },
        { key: "s", header: "Status", render: (r) => <StatusBadge value={r.status} text={label("ticket", r.status)} /> },
        { key: "tech", header: "Teknisi", render: (r) => r.technician_name ?? "—" },
        { key: "rep", header: "Dilaporkan", hideOnMobile: true, render: (r) => `${fmtDateTime(r.reported_at)} · ${r.reporter_name ?? ""}` },
      ]} />
      {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
    </>
  );
}

function WorkOrders() {
  const nav = useNavigate();
  const [f, setF] = useState({ status: "", mine: false });
  const q = usePaged<any>(["maintenance", "wo"], "/maintenance/work-orders", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  return (
    <>
      <FilterBar>
        <Select value={f.status} onChange={(e) => set("status", e.target.value)}><option value="">Semua status</option>{Object.entries(LABELS.wo).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.mine} onChange={(e) => set("mine", e.target.checked)} /> Ditugaskan ke saya</label>
      </FilterBar>
      <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={(r) => nav(`/maintenance/work-orders/${r.id}`)} columns={[
        { key: "t", header: "Work order", primary: true, render: (r) => <div><div className="font-semibold">{r.title}</div><div className="text-xs text-slate-500">{r.code} · {r.wo_type === "preventive" ? "Preventif" : "Korektif"}</div></div> },
        { key: "a", header: "Aset", render: (r) => r.asset ? `${r.asset.asset_tag} ${r.asset.name}` : "—" },
        { key: "s", header: "Status", render: (r) => <StatusBadge value={r.status} text={label("wo", r.status)} /> },
        { key: "tech", header: "Teknisi", render: (r) => r.technician_name ?? "—" },
        { key: "d", header: "Jadwal", render: (r) => fmtDate(r.scheduled_date) },
      ]} />
      {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
    </>
  );
}

function Schedules() {
  const { can } = useAuth();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["maintenance", "schedules"], queryFn: () => api.get<any[]>("/maintenance/schedules") });
  const [edit, setEdit] = useState<any>(null);
  const gen = useAction((id: string) => api.post(`/maintenance/schedules/${id}/generate`), { success: "Work order dibuat", invalidate: [["maintenance"]], onSuccess: (r: any) => nav(`/maintenance/work-orders/${r.id}`) });
  return (
    <>
      <DataTable rows={q.data} loading={q.isLoading} onRowClick={can("maintenance.manage") ? (r) => setEdit(r) : undefined} columns={[
        { key: "t", header: "Jadwal", primary: true, render: (r) => <div><div className="font-semibold">{r.title}</div><div className="text-xs text-slate-500">{r.asset.asset_tag} · {r.asset.name}</div></div> },
        { key: "f", header: "Interval", render: (r) => `${r.frequency_days} hari` },
        { key: "n", header: "Jatuh tempo", render: (r) => fmtDate(r.next_due_date) },
        { key: "l", header: "Terakhir", render: (r) => fmtDate(r.last_done_date) },
        { key: "a", header: "Status", render: (r) => <StatusBadge value={r.is_active ? "active" : "inactive"} text={r.is_active ? "Aktif" : "Nonaktif"} /> },
        { key: "x", header: "", render: (r) => can("maintenance.manage") && r.is_active ? <Button size="sm" variant="secondary" onClick={(e) => { e.stopPropagation(); gen.mutate(r.id); }}>Buat WO</Button> : null },
      ]} />
      {edit && <ScheduleForm open onClose={() => setEdit(null)} schedule={edit === "new" ? undefined : edit} />}
      {can("maintenance.manage") && <Button className="mt-3" size="sm" variant="secondary" icon={<Plus className="size-4" />} onClick={() => setEdit("new")}>Jadwal baru</Button>}
    </>
  );
}

export default function Maintenance() {
  const { can } = useAuth();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "tickets";
  const [form, setForm] = useState<"ticket" | "wo" | null>(null);
  return (
    <div>
      <PageHeader title="Maintenance" subtitle="Laporan kerusakan, work order teknisi dan jadwal perawatan preventif"
        actions={<>
          {can("maintenance.manage") && <Button variant="secondary" onClick={() => setForm("wo")}>Work order</Button>}
          {can("maintenance.report") && <Button icon={<Plus className="size-4" />} onClick={() => setForm("ticket")}>Lapor kerusakan</Button>}
        </>} />
      <Card>
        <Tabs value={tab} onChange={(k) => setSp({ tab: k })} tabs={[{ key: "tickets", label: "Tiket kerusakan" }, { key: "wo", label: "Work order" }, { key: "schedules", label: "Jadwal preventif" }]} />
        {tab === "tickets" && <Tickets />}
        {tab === "wo" && <WorkOrders />}
        {tab === "schedules" && <Schedules />}
      </Card>
      {form === "ticket" && <TicketForm open onClose={() => setForm(null)} />}
      {form === "wo" && <WorkOrderForm open onClose={() => setForm(null)} />}
    </div>
  );
}
