import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { DataTable } from "@/components/DataTable";
import { AuditHistory, Attachments, Comments, ReasonDialog, UserSelect } from "@/components/shared";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, KV, Modal, PageHeader, Select, Spinner, StatusBadge, Tabs, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, fmtMoney, fmtNum, fromLocalInput, label } from "@/lib/format";
import { nameOf, useAction, useMaster, useUsers } from "@/lib/hooks";
import type { EventT, Task } from "@/lib/types";
import { TaskForm } from "../tasks/TaskForm";
import { EventForm } from "./EventForm";

const FLOW = ["draft", "planned", "preparation", "ready", "ongoing", "completed"];
const NEXT: Record<string, string[]> = {
  draft: ["planned"], planned: ["preparation", "draft"], preparation: ["ready", "planned"], ready: ["ongoing", "preparation"], ongoing: ["completed"],
};

function Stepper({ status }: { status: string }) {
  const idx = FLOW.indexOf(status);
  return (
    <ol className="mb-5 flex gap-1 overflow-x-auto">
      {FLOW.map((s, i) => (
        <li key={s} className={`flex-1 rounded-md px-2 py-1.5 text-center text-xs font-semibold whitespace-nowrap ${status === "cancelled" ? "bg-slate-100 text-slate-400" : i < idx ? "bg-brand-100 text-brand-700" : i === idx ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-500"}`}>
          {label("event", s)}
        </li>
      ))}
    </ol>
  );
}

function Team({ ev }: { ev: EventT }) {
  const key = ["events", ev.id, "team"];
  const { data } = useQuery({ queryKey: key, queryFn: () => api.get<any[]>(`/events/${ev.id}/team`) });
  const [uid, setUid] = useState<string | null>(null);
  const [role, setRole] = useState("Anggota");
  const add = useAction(() => api.post(`/events/${ev.id}/team`, { user_id: uid, role_in_event: role }), { invalidate: [key], success: "Anggota ditambahkan", onSuccess: () => setUid(null) });
  const del = useAction((mid: string) => api.del(`/events/${ev.id}/team/${mid}`), { invalidate: [key] });
  return (
    <div>
      <ul className="mb-4 divide-y divide-slate-100">
        {data?.map((m) => (
          <li key={m.id} className="flex items-center justify-between py-2 text-sm">
            <span><b>{m.user.full_name}</b> <span className="text-slate-500">· {m.role_in_event}</span></span>
            {ev.can_manage && m.user.id !== ev.pic_user_id && <button onClick={() => del.mutate(m.id)} aria-label="Hapus"><Trash2 className="size-4 text-slate-400" /></button>}
          </li>
        ))}
      </ul>
      {ev.can_manage && (
        <div className="grid gap-2 sm:grid-cols-[1fr_180px_auto]">
          <UserSelect value={uid} onChange={setUid} />
          <Input value={role} onChange={(e) => setRole(e.target.value)} placeholder="Peran" />
          <Button disabled={!uid} loading={add.isPending} onClick={() => add.mutate()} icon={<Plus className="size-4" />}>Tambah</Button>
        </div>
      )}
    </div>
  );
}

function Budget({ ev }: { ev: EventT }) {
  const key = ["events", ev.id, "budget"];
  const { data } = useQuery({ queryKey: key, queryFn: () => api.get<any>(`/events/${ev.id}/budget`) });
  const [edit, setEdit] = useState<any | null>(null);
  const save = useAction((v: any) => v.id ? api.put(`/events/${ev.id}/budget/${v.id}`, v) : api.post(`/events/${ev.id}/budget`, v),
    { invalidate: [key], success: "Anggaran disimpan", onSuccess: () => setEdit(null) });
  const del = useAction((iid: string) => api.del(`/events/${ev.id}/budget/${iid}`), { invalidate: [key] });
  const submit = useAction(() => api.post(`/events/${ev.id}/budget/submit`), { invalidate: [key, ["approvals"]], success: "Anggaran diajukan untuk approval" });
  if (!data) return <Spinner />;
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {data.approved ? <Badge tone="green">Anggaran disetujui</Badge> : data.pending_approval ? <Badge tone="amber">Menunggu approval</Badge> : <Badge>Belum diajukan</Badge>}
        <span className="text-sm text-slate-600">Rencana <b>{fmtMoney(data.total_planned)}</b> · Realisasi <b>{fmtMoney(data.total_actual)}</b></span>
        <div className="ml-auto flex gap-2">
          {ev.can_manage && <Button size="sm" variant="secondary" icon={<Plus className="size-4" />} onClick={() => setEdit({ category: "", description: "", planned_amount: 0, actual_amount: 0 })}>Item</Button>}
          {ev.can_manage && !data.approved && !data.pending_approval && data.items.length > 0 && <Button size="sm" onClick={() => submit.mutate()} loading={submit.isPending}>Ajukan approval</Button>}
        </div>
      </div>
      <DataTable rows={data.items} empty="Belum ada item anggaran" onRowClick={ev.can_manage ? (r: any) => setEdit(r) : undefined} columns={[
        { key: "cat", header: "Kategori", primary: true, render: (r: any) => r.category },
        { key: "desc", header: "Uraian", render: (r: any) => r.description },
        { key: "p", header: "Rencana", render: (r: any) => fmtMoney(r.planned_amount) },
        { key: "a", header: "Realisasi", render: (r: any) => fmtMoney(r.actual_amount) },
        { key: "x", header: "", hideOnMobile: true, render: (r: any) => ev.can_manage && <button onClick={(e) => { e.stopPropagation(); del.mutate(r.id); }} aria-label="Hapus"><Trash2 className="size-4 text-slate-400" /></button> },
      ]} />
      <Modal open={!!edit} onClose={() => setEdit(null)} title="Item anggaran" footer={<><Button variant="secondary" onClick={() => setEdit(null)}>Batal</Button><Button loading={save.isPending} onClick={() => save.mutate({ ...edit, planned_amount: Number(edit.planned_amount), actual_amount: Number(edit.actual_amount) })}>Simpan</Button></>}>
        {edit && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Kategori"><Input value={edit.category} onChange={(e) => setEdit({ ...edit, category: e.target.value })} placeholder="Dekorasi, Hadiah, Konsumsi…" /></Field>
            <Field label="Uraian"><Input value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
            <Field label="Rencana (Rp)" hint={data.approved ? "Mengubah rencana membatalkan approval" : undefined}><Input type="number" min={0} inputMode="numeric" value={edit.planned_amount} onChange={(e) => setEdit({ ...edit, planned_amount: e.target.value })} /></Field>
            <Field label="Realisasi (Rp)"><Input type="number" min={0} inputMode="numeric" value={edit.actual_amount} onChange={(e) => setEdit({ ...edit, actual_amount: e.target.value })} /></Field>
            <Field label="Catatan" className="sm:col-span-2"><Textarea value={edit.notes ?? ""} onChange={(e) => setEdit({ ...edit, notes: e.target.value })} /></Field>
          </div>
        )}
      </Modal>
    </div>
  );
}

function Requirements({ ev }: { ev: EventT }) {
  const key = ["events", ev.id, "requirements"];
  const { data } = useQuery({ queryKey: key, queryFn: () => api.get<any[]>(`/events/${ev.id}/requirements`) });
  const items = useQuery({ queryKey: ["inventory", "items", "all"], queryFn: () => api.get<any>("/inventory/items", { size: 200 }) });
  const locs = useMaster("storage-locations");
  const [add, setAdd] = useState({ item_id: "", quantity: "" });
  const [res, setRes] = useState<any | null>(null);
  const create = useAction(() => api.post(`/events/${ev.id}/requirements`, { item_id: add.item_id, quantity: Number(add.quantity) }), { invalidate: [key], onSuccess: () => setAdd({ item_id: "", quantity: "" }) });
  const reserve = useAction(() => api.post(`/events/${ev.id}/requirements/${res.id}/reserve`, { location_id: res.location_id, quantity: Number(res.quantity) }), { invalidate: [key], success: "Stok direservasi", onSuccess: () => setRes(null) });
  const release = useAction((rid: string) => api.post(`/events/${ev.id}/reservations/${rid}/release`), { invalidate: [key] });
  const del = useAction((rid: string) => api.del(`/events/${ev.id}/requirements/${rid}`), { invalidate: [key] });
  const balances = useQuery({ queryKey: ["inventory", "balances", res?.item_id], queryFn: () => api.get<any[]>("/inventory/balances", { item_id: res?.item_id }), enabled: !!res });
  return (
    <div>
      {!data?.length ? <Empty text="Belum ada kebutuhan barang" /> : (
        <ul className="mb-4 divide-y divide-slate-100">
          {data.map((r) => {
            const covered = Number(r.reserved) + Number(r.issued);
            return (
              <li key={r.id} className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold">{r.item_name} <span className="text-xs font-normal text-slate-400">{r.item_sku}</span></div>
                    <div className="text-xs text-slate-500">Butuh {fmtNum(r.quantity)} {r.unit} · Reservasi {fmtNum(r.reserved)} · Dikeluarkan {fmtNum(r.issued)} · Tersedia di gudang {fmtNum(r.available_total)}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    {covered >= Number(r.quantity) ? <Badge tone="green">Terpenuhi</Badge> : <Badge tone="amber">Kurang {fmtNum(Number(r.quantity) - covered)}</Badge>}
                    {ev.can_manage && covered < Number(r.quantity) && <Button size="sm" variant="secondary" onClick={() => setRes({ id: r.id, item_id: r.item_id, location_id: "", quantity: Number(r.quantity) - covered })}>Reservasi</Button>}
                    {ev.can_manage && <button onClick={() => del.mutate(r.id)} aria-label="Hapus"><Trash2 className="size-4 text-slate-400" /></button>}
                  </div>
                </div>
                {r.reservations.filter((x: any) => x.status === "active").map((x: any) => (
                  <div key={x.id} className="mt-1 ml-3 flex items-center gap-2 text-xs text-slate-600">
                    <ArrowRight className="size-3" /> {fmtNum(x.quantity)} di {nameOf(locs.data, x.location_id)}
                    {ev.can_manage && <button className="text-red-600 hover:underline" onClick={() => release.mutate(x.id)}>lepas</button>}
                  </div>
                ))}
              </li>
            );
          })}
        </ul>
      )}
      {ev.can_manage && (
        <div className="grid gap-2 sm:grid-cols-[1fr_140px_auto]">
          <Select value={add.item_id} onChange={(e) => setAdd({ ...add, item_id: e.target.value })}><option value="">— Pilih barang —</option>{items.data?.items.map((i: any) => <option key={i.id} value={i.id}>{i.name} ({i.sku})</option>)}</Select>
          <Input type="number" min={0} inputMode="decimal" placeholder="Jumlah" value={add.quantity} onChange={(e) => setAdd({ ...add, quantity: e.target.value })} />
          <Button disabled={!add.item_id || !Number(add.quantity)} loading={create.isPending} onClick={() => create.mutate()} icon={<Plus className="size-4" />}>Tambah</Button>
        </div>
      )}
      <Modal open={!!res} onClose={() => setRes(null)} title="Reservasi stok" footer={<><Button variant="secondary" onClick={() => setRes(null)}>Batal</Button><Button disabled={!res?.location_id} loading={reserve.isPending} onClick={() => reserve.mutate()}>Reservasi</Button></>}>
        {res && (
          <div className="space-y-3">
            <Field label="Lokasi penyimpanan"><Select value={res.location_id} onChange={(e) => setRes({ ...res, location_id: e.target.value })}>
              <option value="">— Pilih lokasi —</option>
              {balances.data?.map((b) => <option key={b.location_id} value={b.location_id}>{b.location_name} (tersedia {fmtNum(b.available)})</option>)}
            </Select></Field>
            <Field label="Jumlah"><Input type="number" min={0} value={res.quantity} onChange={(e) => setRes({ ...res, quantity: e.target.value })} /></Field>
          </div>
        )}
      </Modal>
    </div>
  );
}

function Checklist({ ev }: { ev: EventT }) {
  const key = ["events", ev.id, "checklist"];
  const users = useUsers();
  const { data } = useQuery({ queryKey: key, queryFn: () => api.get<any[]>(`/events/${ev.id}/checklist`) });
  const [n, setN] = useState({ title: "", phase: "preparation", assignee_id: null as string | null, due_at: "" });
  const add = useAction(() => api.post(`/events/${ev.id}/checklist`, { ...n, due_at: fromLocalInput(n.due_at) }), { invalidate: [key], onSuccess: () => setN({ ...n, title: "", due_at: "" }) });
  const upd = useAction((v: { id: string; is_done: boolean }) => api.patch(`/events/${ev.id}/checklist/${v.id}`, { is_done: v.is_done }), { invalidate: [key] });
  const del = useAction((cid: string) => api.del(`/events/${ev.id}/checklist/${cid}`), { invalidate: [key] });
  const phases = { preparation: "Persiapan", execution: "Pelaksanaan", closing: "Penutupan" } as Record<string, string>;
  return (
    <div>
      {Object.entries(phases).map(([p, title]) => {
        const rows = data?.filter((c) => c.phase === p) ?? [];
        if (!rows.length) return null;
        return (
          <div key={p} className="mb-4">
            <h4 className="mb-1 text-xs font-bold text-slate-500 uppercase">{title} ({rows.filter((r) => r.is_done).length}/{rows.length})</h4>
            <ul>
              {rows.map((c) => (
                <li key={c.id} className="flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-slate-50">
                  <input type="checkbox" className="size-5 accent-brand-600" checked={c.is_done} onChange={(e) => upd.mutate({ id: c.id, is_done: e.target.checked })} />
                  <span className={`flex-1 text-sm ${c.is_done ? "text-slate-400 line-through" : ""}`}>{c.title}</span>
                  <span className="hidden text-xs text-slate-500 sm:block">{nameOf(users.data, c.assignee_id)}{c.due_at ? ` · ${fmtDateTime(c.due_at)}` : ""}</span>
                  {ev.can_manage && <button onClick={() => del.mutate(c.id)} aria-label="Hapus"><Trash2 className="size-4 text-slate-400" /></button>}
                </li>
              ))}
            </ul>
          </div>
        );
      })}
      {!data?.length && <Empty text="Belum ada checklist" />}
      {ev.can_manage && (
        <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_140px_180px_180px_auto]">
          <Input placeholder="Item checklist" value={n.title} onChange={(e) => setN({ ...n, title: e.target.value })} />
          <Select value={n.phase} onChange={(e) => setN({ ...n, phase: e.target.value })}>{Object.entries(phases).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
          <UserSelect value={n.assignee_id} onChange={(v) => setN({ ...n, assignee_id: v })} />
          <Input type="datetime-local" value={n.due_at} onChange={(e) => setN({ ...n, due_at: e.target.value })} />
          <Button disabled={!n.title.trim()} loading={add.isPending} onClick={() => add.mutate()} icon={<Plus className="size-4" />}>Tambah</Button>
        </div>
      )}
    </div>
  );
}

function EventTasks({ ev }: { ev: EventT }) {
  const { data } = useQuery({ queryKey: ["tasks", "event", ev.id], queryFn: () => api.get<any>("/tasks", { event_id: ev.id, size: 100 }) });
  const [open, setOpen] = useState(false);
  return (
    <div>
      {ev.can_manage && <div className="mb-3"><Button size="sm" icon={<Plus className="size-4" />} onClick={() => setOpen(true)}>Tugas event</Button></div>}
      <DataTable rows={data?.items as Task[] | undefined} empty="Belum ada tugas untuk event ini" columns={[
        { key: "t", header: "Tugas", primary: true, render: (t) => <Link to={`/tasks/${t.id}`} className="font-semibold text-brand-700 hover:underline">{t.title}</Link> },
        { key: "s", header: "Status", render: (t) => <Badge color={t.status.color}>{t.status.name}</Badge> },
        { key: "a", header: "Penerima", render: (t) => t.assignees.map((a) => a.full_name).join(", ") || "—" },
        { key: "d", header: "Deadline", render: (t) => <span className={t.is_overdue ? "text-red-600" : ""}>{fmtDateTime(t.due_at)}</span> },
      ]} />
      <TaskForm open={open} onClose={() => setOpen(false)} defaults={{ event_id: ev.id, zone_id: ev.zone_id }} />
    </div>
  );
}

function Evaluation({ ev }: { ev: EventT }) {
  const key = ["events", ev.id, "evaluation"];
  const { data, isLoading } = useQuery({ queryKey: key, queryFn: () => api.get<any>(`/events/${ev.id}/evaluation`) });
  const [form, setForm] = useState<any | null>(null);
  const save = useAction(() => api.put(`/events/${ev.id}/evaluation`, { ...form, rating: Number(form.rating), actual_visitors: form.actual_visitors ? Number(form.actual_visitors) : null }), { invalidate: [key], success: "Evaluasi disimpan", onSuccess: () => setForm(null) });
  if (isLoading) return <Spinner />;
  if (ev.status !== "completed") return <Empty text="Evaluasi dapat diisi setelah event selesai" />;
  if (form)
    return (
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Penilaian (1–5)"><Select value={form.rating} onChange={(e) => setForm({ ...form, rating: e.target.value })}>{[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n}</option>)}</Select></Field>
        <Field label="Pengunjung aktual"><Input type="number" min={0} value={form.actual_visitors ?? ""} onChange={(e) => setForm({ ...form, actual_visitors: e.target.value })} /></Field>
        {(["summary", "went_well", "issues", "improvements"] as const).map((k) => (
          <Field key={k} className="sm:col-span-2" label={{ summary: "Ringkasan", went_well: "Yang berjalan baik", issues: "Kendala", improvements: "Perbaikan ke depan" }[k]}>
            <Textarea value={form[k] ?? ""} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
          </Field>
        ))}
        <div className="flex gap-2 sm:col-span-2"><Button loading={save.isPending} disabled={!form.summary} onClick={() => save.mutate()}>Simpan</Button><Button variant="secondary" onClick={() => setForm(null)}>Batal</Button></div>
      </div>
    );
  return data ? (
    <div>
      <KV items={[["Penilaian", "★".repeat(data.rating) + "☆".repeat(5 - data.rating)], ["Pengunjung aktual", fmtNum(data.actual_visitors)], ["Ringkasan", data.summary], ["Yang berjalan baik", data.went_well], ["Kendala", data.issues], ["Perbaikan", data.improvements]]} />
      {ev.can_manage && <Button className="mt-4" size="sm" variant="secondary" onClick={() => setForm(data)}>Ubah evaluasi</Button>}
      <div className="mt-5"><Attachments entityType="event_evaluation" entityId={data.id} /></div>
    </div>
  ) : ev.can_manage ? <Button onClick={() => setForm({ rating: 4, summary: "" })}>Isi evaluasi</Button> : <Empty text="Belum ada evaluasi" />;
}

export default function EventDetail() {
  const { id = "" } = useParams();
  const key = ["events", id];
  const { data: ev, isLoading, error } = useQuery({ queryKey: key, queryFn: () => api.get<EventT>(`/events/${id}`) });
  const history = useQuery({ queryKey: [...key, "history"], queryFn: () => api.get<any[]>(`/events/${id}/history`) });
  const zones = useMaster("zones");
  const [tab, setTab] = useState("team");
  const [editing, setEditing] = useState(false);
  const [move, setMove] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const { user, can } = useAuth();
  const evInv = [["events"], ["dashboard"]];
  const review = useAction((note: string) => api.post(`/events/${id}/review`, { note }), { success: "Event direview", invalidate: evInv, onSuccess: () => setReviewing(false) });
  const archive = useAction(() => api.post(`/events/${id}/archive`), { success: "Event diarsipkan", invalidate: evInv });
  const unarchive = useAction(() => api.post(`/events/${id}/unarchive`), { success: "Event dikembalikan dari arsip", invalidate: evInv });
  const transition = useAction((note: string) => api.post(`/events/${id}/transition`, { to_status: move, note: note || null }), {
    invalidate: [["events"], ["approvals"], ["dashboard"]], onSuccess: (r: any) => { setMove(null); if (r.result === "pending_approval") alert("Perubahan ke Direncanakan menunggu approval manajer."); },
  });
  if (isLoading) return <Spinner />;
  if (error || !ev) return <ErrorBox error={error ?? new Error("Tidak ditemukan")} />;
  return (
    <div>
      <PageHeader title={ev.name} subtitle={<span className="flex flex-wrap items-center gap-2">{ev.code}<StatusBadge value={ev.status} text={label("event", ev.status)} />{ev.pending_approval && <Badge tone="amber">Menunggu approval</Badge>}{ev.budget_approved && <Badge tone="green">Anggaran disetujui</Badge>}</span>}
        actions={ev.archived_at ? (ev.can_manage && <Button variant="secondary" loading={unarchive.isPending} onClick={() => unarchive.mutate()}>Buka arsip</Button>)
          : ["completed", "cancelled"].includes(ev.status) ? <>
            {ev.status === "completed" && !ev.reviewed_at && can("event.approve") && ev.pic_user_id !== user?.id && <Button onClick={() => setReviewing(true)}>Review event</Button>}
            {ev.can_manage && (ev.status === "cancelled" || ev.reviewed_at) && <Button variant="secondary" loading={archive.isPending} onClick={() => confirm("Arsipkan event ini? Event arsip hanya dapat dibaca.") && archive.mutate()}>Arsipkan</Button>}
          </> : ev.can_manage && <>
          {(NEXT[ev.status] ?? []).map((s) => <Button key={s} variant={FLOW.indexOf(s) > FLOW.indexOf(ev.status) ? "primary" : "secondary"} onClick={() => setMove(s)} disabled={!!ev.pending_approval}>{FLOW.indexOf(s) > FLOW.indexOf(ev.status) ? "→ " : "← "}{label("event", s)}</Button>)}
          <Button variant="secondary" icon={<Pencil className="size-4" />} onClick={() => setEditing(true)}>Ubah</Button>
          <Button variant="ghost" onClick={() => setMove("cancelled")}>Batalkan</Button>
        </>} />
      <Stepper status={ev.status} />
      {ev.archived_at && <div className="mb-4 rounded-lg bg-slate-100 px-4 py-3 text-sm">Event diarsipkan {fmtDateTime(ev.archived_at)} — hanya dapat dibaca.</div>}
      {ev.status === "completed" && !ev.reviewed_at && <div className="mb-4 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">Event selesai dan menunggu review manajer sebelum dapat diarsipkan.</div>}
      {ev.reviewed_at && <div className="mb-4 rounded-lg bg-emerald-50 px-4 py-3 text-sm"><b>Review manajer</b> ({fmtDateTime(ev.reviewed_at)}): {ev.review_note}</div>}
      {ev.status === "cancelled" && <div className="mb-4 rounded-lg bg-slate-100 px-4 py-3 text-sm">Dibatalkan: {ev.cancel_reason}</div>}
      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <Card>
            <Tabs value={tab} onChange={setTab} tabs={[
              { key: "team", label: "Tim" }, { key: "budget", label: "Anggaran" }, { key: "inventory", label: "Kebutuhan barang" },
              { key: "checklist", label: "Checklist" }, { key: "tasks", label: "Tugas" }, { key: "discussion", label: "Diskusi" },
              { key: "files", label: "Lampiran" }, { key: "evaluation", label: "Evaluasi" }, { key: "audit", label: "Riwayat" }]} />
            {tab === "team" && <Team ev={ev} />}
            {tab === "budget" && <Budget ev={ev} />}
            {tab === "inventory" && <Requirements ev={ev} />}
            {tab === "checklist" && <Checklist ev={ev} />}
            {tab === "tasks" && <EventTasks ev={ev} />}
            {tab === "discussion" && <Comments entityType="event" entityId={ev.id} />}
            {tab === "files" && <Attachments entityType="event" entityId={ev.id} />}
            {tab === "evaluation" && <Evaluation ev={ev} />}
            {tab === "audit" && <AuditHistory entityType="events" entityId={ev.id} />}
          </Card>
        </div>
        <div className="space-y-5">
          <Card title="Informasi">
            <KV items={[["Jenis", ev.event_type?.name], ["Mulai", fmtDateTime(ev.start_at)], ["Selesai", fmtDateTime(ev.end_at)],
              ["Zona", nameOf(zones.data, ev.zone_id)], ["Venue", ev.venue], ["PIC", ev.pic?.full_name], ["Target pengunjung", fmtNum(ev.expected_visitors)]]} />
            {ev.description && <p className="mt-4 text-sm whitespace-pre-wrap text-slate-700">{ev.description}</p>}
          </Card>
          <Card title="Riwayat status">
            <ol className="space-y-3 border-l-2 border-slate-100 pl-4">
              {history.data?.map((h) => (
                <li key={h.id} className="text-sm"><div className="font-semibold">{label("event", h.to_status)}</div><div className="text-xs text-slate-500">{h.changed_by_name ?? "—"} · {fmtDateTime(h.changed_at)}</div>{h.note && <div className="text-xs">{h.note}</div>}</li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
      <EventForm open={editing} onClose={() => setEditing(false)} ev={ev} />
      <ReasonDialog open={reviewing} onClose={() => setReviewing(false)} title="Review event" message="Tuliskan evaluasi singkat hasil event." requireReason
        confirmLabel="Simpan review" loading={review.isPending} onConfirm={(note) => review.mutate(note)} />
      <ReasonDialog open={!!move} onClose={() => setMove(null)} title={`Ubah status ke ${label("event", move)}`} requireReason={move === "cancelled"} danger={move === "cancelled"}
        loading={transition.isPending} onConfirm={(r) => transition.mutate(r)}
        message={move === "ready" ? "Sistem memeriksa checklist persiapan dan reservasi barang sebelum event dinyatakan siap." : undefined} />
    </div>
  );
}
