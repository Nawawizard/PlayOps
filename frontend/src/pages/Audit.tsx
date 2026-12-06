import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { DataTable, FilterBar, Pager } from "@/components/DataTable";
import { DiffView } from "@/components/shared";
import { Badge, Card, Input, KV, Modal, PageHeader, Select, Tabs } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtDateTime, label, LABELS } from "@/lib/format";
import { usePaged, useUsers } from "@/lib/hooks";

const ENTITIES = ["users", "roles", "tasks", "events", "event_budget_items", "event_requirements", "items", "stock_transactions", "stock_opnames", "assets",
  "operational_reports", "maintenance_tickets", "work_orders", "maintenance_schedules", "approval_requests", "announcements", "departments", "zones", "report"];

function Logs() {
  const [sp] = useSearchParams();
  const users = useUsers();
  const [f, setF] = useState({ actor_user_id: sp.get("actor") ?? "", entity_type: "", action: "", request_id: "", date_from: "", date_to: "" });
  const q = usePaged<any>(["audit"], "/audit-logs", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  const [sel, setSel] = useState<any>(null);
  return (
    <>
      <FilterBar>
        <Select value={f.actor_user_id} onChange={(e) => set("actor_user_id", e.target.value)}><option value="">Semua pengguna</option>{users.data?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>
        <Select value={f.entity_type} onChange={(e) => set("entity_type", e.target.value)}><option value="">Semua entitas</option>{ENTITIES.map((x) => <option key={x} value={x}>{x}</option>)}</Select>
        <Select value={f.action} onChange={(e) => set("action", e.target.value)}><option value="">Semua aksi</option>{Object.entries(LABELS.action).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Input placeholder="Request ID" value={f.request_id} onChange={(e) => set("request_id", e.target.value.trim())} />
        <Input type="date" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} aria-label="Dari" />
        <Input type="date" value={f.date_to} onChange={(e) => set("date_to", e.target.value)} aria-label="Sampai" />
      </FilterBar>
      <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={setSel} columns={[
        { key: "w", header: "Waktu", primary: true, render: (r) => <span className="font-semibold">{fmtDateTime(r.occurred_at)}</span> },
        { key: "u", header: "Pengguna", render: (r) => r.actor_name ?? "Sistem" },
        { key: "a", header: "Aksi", render: (r) => <Badge tone={r.action === "delete" || r.action === "reject" || r.action === "login_failed" ? "red" : r.action === "create" ? "green" : "blue"}>{label("action", r.action)}</Badge> },
        { key: "e", header: "Entitas", render: (r) => <span className="font-mono text-xs">{r.entity_type}</span> },
        { key: "r", header: "Alasan", hideOnMobile: true, render: (r) => r.reason ?? "—" },
      ]} />
      {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      <Modal open={!!sel} onClose={() => setSel(null)} title="Detail audit" wide>
        {sel && <>
          <KV items={[["Waktu", fmtDateTime(sel.occurred_at)], ["Pengguna", sel.actor_name ?? "Sistem"], ["Aksi", label("action", sel.action)], ["Entitas", `${sel.entity_type} · ${sel.entity_id ?? "—"}`],
            ["Alasan", sel.reason ?? "—"], ["Status persetujuan", sel.approval_status ? label("approval", sel.approval_status) : "—"], ["IP", sel.ip_address ?? "—"],
            ["Request ID", sel.request_id ? <button className="font-mono text-xs text-brand-700 hover:underline" onClick={() => { set("request_id", sel.request_id); setSel(null); }}>{sel.request_id}</button> : "—"]]} />
          <div className="mt-4"><DiffView before={sel.before_json} after={sel.after_json} /></div>
          <p className="mt-4 text-xs text-slate-500">Catatan audit bersifat append-only: basis data menolak perubahan dan penghapusan.</p>
        </>}
      </Modal>
    </>
  );
}

function Activity() {
  const [days, setDays] = useState(7);
  const [, setSp] = useSearchParams();
  const q = useQuery({ queryKey: ["audit", "activity", days], queryFn: () => api.get<any[]>("/audit-logs/activity-summary", { days }) });
  return (
    <>
      <FilterBar><Select value={days} onChange={(e) => setDays(Number(e.target.value))}><option value={1}>24 jam</option><option value={7}>7 hari</option><option value={30}>30 hari</option></Select></FilterBar>
      <DataTable rows={q.data?.map((r) => ({ ...r, id: r.user_id }))} loading={q.isLoading} onRowClick={(r) => setSp({ tab: "logs", actor: r.user_id })} columns={[
        { key: "n", header: "Karyawan", primary: true, render: (r) => <span className="font-semibold">{r.full_name}</span> },
        { key: "a", header: "Jumlah aktivitas", render: (r) => r.actions },
        { key: "l", header: "Terakhir aktif", render: (r) => fmtDateTime(r.last_activity) },
      ]} />
    </>
  );
}

export default function Audit() {
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "logs";
  return (
    <div>
      <PageHeader title="Audit Trail" subtitle="Siapa melakukan apa, kapan, data sebelum dan sesudah, serta alasannya" />
      <Card>
        <Tabs value={tab} onChange={(k) => setSp({ tab: k })} tabs={[{ key: "logs", label: "Log aktivitas" }, { key: "activity", label: "Ringkasan per karyawan" }]} />
        {tab === "logs" ? <Logs key={sp.get("actor") ?? ""} /> : <Activity />}
      </Card>
    </div>
  );
}
