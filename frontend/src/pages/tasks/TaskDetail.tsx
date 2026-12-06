import { useQuery } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AuditHistory, Attachments, Comments, UserMultiSelect } from "@/components/shared";
import { Badge, Button, Card, Field, Input, KV, Modal, PageHeader, Select, Spinner, Tabs, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime } from "@/lib/format";
import { nameOf, useAction, useMaster, useStatuses } from "@/lib/hooks";
import type { Task } from "@/lib/types";
import { TaskForm } from "./TaskForm";

export default function TaskDetail() {
  const { id = "" } = useParams();
  const { user, can } = useAuth();
  const nav = useNavigate();
  const key = ["tasks", id];
  const { data: t, isLoading, error } = useQuery({ queryKey: key, queryFn: () => api.get<Task>(`/tasks/${id}`) });
  const history = useQuery({ queryKey: [...key, "history"], queryFn: () => api.get<any[]>(`/tasks/${id}/history`) });
  const statuses = useStatuses("task");
  const zones = useMaster("zones");
  const depts = useMaster("departments");
  const [tab, setTab] = useState("checklist");
  const [editing, setEditing] = useState(false);
  const [statusOpen, setStatusOpen] = useState(false);
  const [assignOpen, setAssignOpen] = useState(false);
  const [newStatus, setNewStatus] = useState("");
  const [note, setNote] = useState("");
  const [assignees, setAssignees] = useState<string[]>([]);
  const [watchOpen, setWatchOpen] = useState(false);
  const [watchers, setWatchers] = useState<string[]>([]);
  const [newItem, setNewItem] = useState("");
  const inv = [["tasks"], ["dashboard"]];
  const changeStatus = useAction((v?: { status_id: string; note?: string }) => api.post(`/tasks/${id}/status`, v ?? { status_id: newStatus, note: note || null }), { success: "Status diperbarui", invalidate: inv, onSuccess: () => { setStatusOpen(false); setNote(""); } });
  const toggle = useAction((v: { id: string; done: boolean }) => api.patch(`/tasks/${id}/checklist/${v.id}`, { is_done: v.done }), { invalidate: inv });
  const addItem = useAction(() => api.post(`/tasks/${id}/checklist`, { title: newItem }), { invalidate: inv, onSuccess: () => setNewItem("") });
  const delItem = useAction((itemId: string) => api.del(`/tasks/${id}/checklist/${itemId}`), { invalidate: inv });
  const saveAssignees = useAction(() => api.put(`/tasks/${id}/assignees`, { assignee_ids: assignees }), { success: "Penerima tugas diperbarui", invalidate: inv, onSuccess: () => setAssignOpen(false) });
  const saveWatchers = useAction(() => api.put(`/tasks/${id}/watchers`, { watcher_ids: watchers }), { success: "Daftar berbagi diperbarui", invalidate: inv, onSuccess: () => setWatchOpen(false) });
  const del = useAction(() => api.del(`/tasks/${id}`), { success: "Tugas dihapus", invalidate: [["tasks"]], onSuccess: () => nav("/tasks") });
  if (isLoading) return <Spinner />;
  if (error || !t) return <p className="text-sm text-red-600">{(error as Error)?.message ?? "Tidak ditemukan"}</p>;
  const isAssignee = t.assignees.some((a) => a.id === user?.id);
  const canManage = t.created_by === user?.id || can("task.manage");
  const canWork = isAssignee || canManage;
  // Review flow (blueprint §5.3): mirrors the rules enforced in services/tasks.change_status.
  const canReview = canManage && !isAssignee;
  const inReview = t.status.code === "in_review";
  const reviewStatus = statuses.data?.find((s) => s.code === "in_review");
  const doneStatus = statuses.data?.find((s) => s.category === "done" && s.is_active);
  const choices = (statuses.data ?? []).filter((s) => s.is_active && (s.id === t.status.id || !t.requires_review || (
    s.category === "done" ? inReview && canReview : !inReview || canReview || s.category === "cancelled")));
  const sendingBack = t.requires_review && inReview && newStatus !== t.status.id && choices.find((s) => s.id === newStatus)?.category !== "done";
  return (
    <div>
      <PageHeader title={t.title} subtitle={<span className="flex flex-wrap items-center gap-2">{t.code}<Badge color={t.status.color}>{t.status.name}</Badge>{t.is_overdue && <Badge tone="red">Terlambat</Badge>}{t.requires_review && <Badge tone="indigo">Perlu review</Badge>}{t.priority && <Badge color={t.priority.color}>{t.priority.name}</Badge>}</span>}
        actions={<>
          {t.requires_review && isAssignee && !inReview && t.status.category !== "done" && t.status.category !== "cancelled" && reviewStatus &&
            <Button loading={changeStatus.isPending} onClick={() => changeStatus.mutate({ status_id: reviewStatus.id })}>Kirim untuk review</Button>}
          {inReview && canReview && doneStatus && <Button loading={changeStatus.isPending} onClick={() => changeStatus.mutate({ status_id: doneStatus.id, note: "Disetujui" })}>Setujui</Button>}
          {canWork && <Button variant={t.requires_review ? "secondary" : "primary"} onClick={() => { setNewStatus(t.status.id); setStatusOpen(true); }}>Ubah status</Button>}
          {canManage && <Button variant="secondary" icon={<Pencil className="size-4" />} onClick={() => setEditing(true)}>Ubah</Button>}
          {canManage && t.status.category === "open" && <Button variant="ghost" icon={<Trash2 className="size-4" />} onClick={() => confirm("Hapus tugas ini?") && del.mutate()} />}
        </>} />
      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <Card title="Detail">
            {t.description && <p className="mb-4 text-sm whitespace-pre-wrap">{t.description}</p>}
            <KV items={[
              ["Jenis", t.task_type?.name], ["Deadline", fmtDateTime(t.due_at)], ["Mulai", fmtDateTime(t.start_at)], ["Selesai", fmtDateTime(t.completed_at)],
              ["Departemen", nameOf(depts.data, t.department_id)], ["Zona", nameOf(zones.data, t.zone_id)],
              ["Event", t.event_id ? <Link className="text-brand-700 hover:underline" to={`/events/${t.event_id}`}>Lihat event</Link> : "—"],
              ["Tiket maintenance", t.maintenance_ticket_id ? <Link className="text-brand-700 hover:underline" to={`/maintenance/tickets/${t.maintenance_ticket_id}`}>Lihat tiket</Link> : "—"],
              ["Dibuat oleh", `${t.created_by_name ?? "—"} · ${fmtDateTime(t.created_at)}`], ["Progres", `${t.progress}%`],
            ]} />
          </Card>
          <Card>
            <Tabs value={tab} onChange={setTab} tabs={[{ key: "checklist", label: "Checklist", count: t.checklist.length }, { key: "discussion", label: "Komentar" }, { key: "files", label: "Lampiran" }, { key: "audit", label: "Riwayat perubahan" }]} />
            {tab === "checklist" && (
              <div>
                <ul className="space-y-1">
                  {t.checklist.map((c) => (
                    <li key={c.id} className="flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-slate-50">
                      <input type="checkbox" className="size-5 accent-brand-600" checked={c.is_done} disabled={!canWork} onChange={(e) => toggle.mutate({ id: c.id, done: e.target.checked })} />
                      <span className={`flex-1 text-sm ${c.is_done ? "text-slate-400 line-through" : ""}`}>{c.title}</span>
                      {c.done_at && <span className="text-xs text-slate-400">{fmtDateTime(c.done_at)}</span>}
                      {canManage && <button onClick={() => delItem.mutate(c.id)} aria-label="Hapus"><Trash2 className="size-4 text-slate-400" /></button>}
                    </li>
                  ))}
                </ul>
                {canWork && (
                  <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (newItem.trim()) addItem.mutate(); }}>
                    <Input value={newItem} onChange={(e) => setNewItem(e.target.value)} placeholder="Tambah item checklist" />
                    <Button type="submit" variant="secondary" icon={<Plus className="size-4" />} loading={addItem.isPending}>Tambah</Button>
                  </form>
                )}
              </div>
            )}
            {tab === "discussion" && <Comments entityType="task" entityId={t.id} />}
            {tab === "files" && <Attachments entityType="task" entityId={t.id} />}
            {tab === "audit" && <AuditHistory entityType="tasks" entityId={t.id} />}
          </Card>
        </div>
        <div className="space-y-5">
          <Card title="Penerima tugas" actions={canManage && <Button size="sm" variant="secondary" onClick={() => { setAssignees(t.assignees.map((a) => a.id)); setAssignOpen(true); }}>Atur</Button>}>
            {t.assignees.length ? <ul className="space-y-1.5 text-sm">{t.assignees.map((a) => <li key={a.id}>{a.full_name} <span className="text-xs text-slate-400">{a.employee_code}</span></li>)}</ul> : <p className="text-sm text-slate-500">Belum ditugaskan</p>}
          </Card>
          <Card title="Dibagikan kepada" actions={canManage && <Button size="sm" variant="secondary" onClick={() => { setWatchers(t.watchers.map((w) => w.id)); setWatchOpen(true); }}>Atur</Button>}>
            {t.watchers.length ? <ul className="space-y-1.5 text-sm">{t.watchers.map((w) => <li key={w.id}>{w.full_name} <span className="text-xs text-slate-400">{w.employee_code}</span></li>)}</ul> : <p className="text-sm text-slate-500">Tidak dibagikan</p>}
          </Card>
          <Card title="Riwayat status">
            <ol className="space-y-3 border-l-2 border-slate-100 pl-4">
              {history.data?.map((h) => (
                <li key={h.id} className="text-sm">
                  <div className="font-semibold">{nameOf(statuses.data, h.to_status_id)}</div>
                  <div className="text-xs text-slate-500">{h.changed_by_name ?? "—"} · {fmtDateTime(h.changed_at)}</div>
                  {h.note && <div className="text-xs text-slate-600">{h.note}</div>}
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
      <TaskForm open={editing} onClose={() => setEditing(false)} task={t} />
      <Modal open={statusOpen} onClose={() => setStatusOpen(false)} title="Ubah status tugas"
        footer={<><Button variant="secondary" onClick={() => setStatusOpen(false)}>Batal</Button><Button loading={changeStatus.isPending} disabled={sendingBack && !note.trim()} onClick={() => changeStatus.mutate(undefined)}>Simpan</Button></>}>
        <div className="space-y-3">
          <Field label="Status"><Select value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>{choices.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
          {t.requires_review && !inReview && <p className="text-xs text-slate-500">Tugas ini perlu review: kirim ke "Menunggu Review" saat pekerjaan selesai.</p>}
          {inReview && !canReview && <p className="text-xs text-slate-500">Tugas sedang direview oleh pembuat tugas atau atasan.</p>}
          <Field label={sendingBack ? "Yang perlu diperbaiki (wajib)" : "Catatan"}><Textarea value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        </div>
      </Modal>
      <Modal open={assignOpen} onClose={() => setAssignOpen(false)} title="Penerima tugas"
        footer={<><Button variant="secondary" onClick={() => setAssignOpen(false)}>Batal</Button><Button loading={saveAssignees.isPending} onClick={() => saveAssignees.mutate()}>Simpan</Button></>}>
        <UserMultiSelect value={assignees} onChange={setAssignees} />
      </Modal>
      <Modal open={watchOpen} onClose={() => setWatchOpen(false)} title="Bagikan tugas"
        footer={<><Button variant="secondary" onClick={() => setWatchOpen(false)}>Batal</Button><Button loading={saveWatchers.isPending} onClick={() => saveWatchers.mutate(undefined)}>Simpan</Button></>}>
        <p className="mb-3 text-sm text-slate-500">Karyawan yang dibagikan dapat melihat dan mengomentari tugas, tetapi tidak mengubah statusnya.</p>
        <UserMultiSelect value={watchers} onChange={setWatchers} />
      </Modal>
    </div>
  );
}
