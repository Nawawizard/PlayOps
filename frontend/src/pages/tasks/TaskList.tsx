import { Plus } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { DataTable, FilterBar, Pager } from "@/components/DataTable";
import { Badge, Button, Card, Input, PageHeader, Select } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { fmtDateTime } from "@/lib/format";
import { useMaster, usePaged, usePriorities, useStatuses } from "@/lib/hooks";
import type { Task } from "@/lib/types";
import { TaskForm } from "./TaskForm";

export default function TaskList() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const [f, setF] = useState({ q: "", status_id: "", priority_id: "", zone_id: "", mine: sp.get("mine") === "1", overdue: sp.get("overdue") === "1", open_only: true });
  const [creating, setCreating] = useState(false);
  const statuses = useStatuses("task");
  const prios = usePriorities();
  const zones = useMaster("zones");
  const q = usePaged<Task>(["tasks"], "/tasks", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  return (
    <div>
      <PageHeader title="Tugas" subtitle="Penugasan, deadline dan progres pekerjaan"
        actions={can("task.create") && <Button icon={<Plus className="size-4" />} onClick={() => setCreating(true)}>Tugas baru</Button>} />
      <Card>
        <FilterBar>
          <Input placeholder="Cari judul / kode" value={f.q} onChange={(e) => set("q", e.target.value)} />
          <Select value={f.status_id} onChange={(e) => set("status_id", e.target.value)}><option value="">Semua status</option>{statuses.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>
          <Select value={f.priority_id} onChange={(e) => set("priority_id", e.target.value)}><option value="">Semua prioritas</option>{prios.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>
          <Select value={f.zone_id} onChange={(e) => set("zone_id", e.target.value)}><option value="">Semua zona</option>{zones.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>
          <div className="flex flex-wrap gap-3 text-sm sm:w-auto!">
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.mine} onChange={(e) => set("mine", e.target.checked)} />Tugas saya</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.overdue} onChange={(e) => set("overdue", e.target.checked)} />Terlambat</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.open_only} onChange={(e) => set("open_only", e.target.checked)} />Belum selesai</label>
          </div>
        </FilterBar>
        <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={(t) => nav(`/tasks/${t.id}`)} columns={[
          { key: "title", header: "Tugas", primary: true, render: (t) => <div><div className="font-semibold">{t.title}</div><div className="text-xs text-slate-500">{t.code}</div></div> },
          { key: "status", header: "Status", render: (t) => <Badge color={t.status.color}>{t.status.name}</Badge> },
          { key: "priority", header: "Prioritas", render: (t) => t.priority ? <Badge color={t.priority.color}>{t.priority.name}</Badge> : "—" },
          { key: "assignees", header: "Penerima", render: (t) => t.assignees.map((a) => a.full_name).join(", ") || "—" },
          { key: "due", header: "Deadline", render: (t) => <span className={t.is_overdue ? "font-semibold text-red-600" : ""}>{fmtDateTime(t.due_at)}</span> },
          { key: "progress", header: "Progres", hideOnMobile: true, render: (t) => (
            <div className="flex items-center gap-2"><div className="h-1.5 w-16 rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-brand-500" style={{ width: `${t.progress}%` }} /></div><span className="text-xs">{t.progress}%</span></div>) },
        ]} />
        {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      </Card>
      <TaskForm open={creating} onClose={() => setCreating(false)} onSaved={(t) => nav(`/tasks/${t.id}`)} />
    </div>
  );
}
