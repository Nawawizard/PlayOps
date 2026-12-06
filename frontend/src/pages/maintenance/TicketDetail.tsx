import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AuditHistory, Attachments, Comments, UserSelect } from "@/components/shared";
import { Button, Card, Field, KV, Modal, PageHeader, Spinner, StatusBadge, Tabs, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtDateTime, label } from "@/lib/format";
import { useAction } from "@/lib/hooks";
import { WorkOrderForm } from "./forms";

const NEXT: Record<string, string[]> = {
  open: ["assigned", "cancelled"], assigned: ["in_progress", "open", "cancelled"], in_progress: ["waiting_parts", "resolved"],
  waiting_parts: ["in_progress", "cancelled"], resolved: ["verified", "in_progress"], verified: ["closed"], closed: [], cancelled: [],
};
const FINISHED = ["verified", "closed", "cancelled"];
// Button text where the target status alone would read oddly.
const ACTION: Record<string, Record<string, string>> = {
  resolved: { verified: "Verifikasi perbaikan", in_progress: "Kembalikan untuk perbaikan" },
  verified: { closed: "Tutup tiket" },
};

export default function TicketDetail() {
  const { id = "" } = useParams();
  const { user, can } = useAuth();
  const { data: t, isLoading } = useQuery({ queryKey: ["maintenance", "ticket", id], queryFn: () => api.get<any>(`/maintenance/tickets/${id}`) });
  const wos = useQuery({ queryKey: ["maintenance", "wo", "ticket", id], queryFn: () => api.get<any>("/maintenance/work-orders", { ticket_id: id, size: 50 }) });
  const [tab, setTab] = useState("wo");
  const [assignOpen, setAssignOpen] = useState(false);
  const [tech, setTech] = useState<string | null>(null);
  const [move, setMove] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [resolution, setResolution] = useState("");
  const [woOpen, setWoOpen] = useState(false);
  const inv = [["maintenance"]];
  const assign = useAction(() => api.post(`/maintenance/tickets/${id}/assign`, { technician_id: tech, note: note || null }), { success: "Teknisi ditugaskan", invalidate: inv, onSuccess: () => { setAssignOpen(false); setNote(""); } });
  const transition = useAction(() => api.post(`/maintenance/tickets/${id}/transition`, { to_status: move, note: note || null, resolution: resolution || null }),
    { success: "Status diperbarui", invalidate: inv, onSuccess: () => { setMove(null); setNote(""); setResolution(""); } });
  if (isLoading || !t) return <Spinner />;
  const manager = can("maintenance.manage");
  const isTech = t.technician_id === user?.id;
  const sendBack = (s: string | null) => t.status === "resolved" && s === "in_progress";
  const allowed = (NEXT[t.status] ?? []).filter((s) => {
    if (s === "assigned") return false;
    if (s === "verified") return manager && !isTech; // the technician cannot verify their own repair
    if (["closed", "cancelled", "open"].includes(s) || sendBack(s)) return manager;
    return manager || (isTech && ["in_progress", "waiting_parts", "resolved"].includes(s));
  });
  const noteRequired = move === "cancelled" || sendBack(move);
  return (
    <div>
      <PageHeader title={t.title} subtitle={<span className="flex flex-wrap items-center gap-2">{t.code}<StatusBadge value={t.status} text={label("ticket", t.status)} /><StatusBadge value={t.severity} text={label("severity", t.severity)} /></span>}
        actions={<>
          {manager && !FINISHED.includes(t.status) && <Button variant="secondary" onClick={() => { setTech(t.technician_id); setAssignOpen(true); }}>{t.technician_id ? "Ganti teknisi" : "Tugaskan teknisi"}</Button>}
          {allowed.map((s) => <Button key={s} variant={s === "cancelled" ? "danger" : "primary"} onClick={() => setMove(s)}>{ACTION[t.status]?.[s] ?? label("ticket", s)}</Button>)}
        </>} />
      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Detail">
          <KV items={[["Aset", t.asset ? <Link className="text-brand-700 hover:underline" to={`/inventory?tab=assets&asset=${t.asset.id}`}>{t.asset.asset_tag} · {t.asset.name}</Link> : "—"],
            ["Status aset", t.asset ? label("asset", t.asset.status) : "—"], ["Teknisi", t.technician_name ?? "—"], ["Pelapor", t.reporter_name],
            ["Dilaporkan", fmtDateTime(t.reported_at)], ["Diselesaikan", fmtDateTime(t.resolved_at)],
            ["Diverifikasi", t.verified_at ? `${fmtDateTime(t.verified_at)} · ${t.verifier_name ?? ""}` : "—"], ["Tidak beroperasi", t.asset_out_of_service ? "Ya" : "Tidak"]]} />
          <p className="mt-4 text-sm whitespace-pre-wrap">{t.description}</p>
          {t.resolution && <div className="mt-3 rounded-lg bg-emerald-50 p-3 text-sm"><b>Penyelesaian:</b> {t.resolution}</div>}
        </Card>
        <Card className="lg:col-span-2">
          <Tabs value={tab} onChange={setTab} tabs={[{ key: "wo", label: "Work order", count: wos.data?.total }, { key: "docs", label: "Foto & dokumen" }, { key: "discussion", label: "Diskusi" }, { key: "audit", label: "Riwayat" }]} />
          {tab === "wo" && (<>
            <ul className="divide-y divide-slate-100">
              {wos.data?.items.map((w: any) => (
                <li key={w.id}><Link to={`/maintenance/work-orders/${w.id}`} className="flex items-center justify-between py-3 hover:bg-slate-50">
                  <div><div className="text-sm font-semibold">{w.title}</div><div className="text-xs text-slate-500">{w.code} · {w.technician_name ?? "—"} · {fmtDate(w.scheduled_date)}</div></div>
                  <StatusBadge value={w.status} text={label("wo", w.status)} />
                </Link></li>
              ))}
            </ul>
            {manager && !FINISHED.includes(t.status) && <Button className="mt-3" size="sm" variant="secondary" onClick={() => setWoOpen(true)}>Buat work order</Button>}
          </>)}
          {tab === "docs" && <Attachments entityType="maintenance_ticket" entityId={t.id} />}
          {tab === "discussion" && <Comments entityType="maintenance_ticket" entityId={t.id} />}
          {tab === "audit" && <AuditHistory entityType="maintenance_tickets" entityId={t.id} />}
        </Card>
      </div>
      <Modal open={assignOpen} onClose={() => setAssignOpen(false)} title="Tugaskan teknisi"
        footer={<><Button variant="secondary" onClick={() => setAssignOpen(false)}>Batal</Button><Button disabled={!tech} loading={assign.isPending} onClick={() => assign.mutate()}>Tugaskan</Button></>}>
        <div className="space-y-3">
          <Field label="Teknisi"><UserSelect value={tech} onChange={setTech} /></Field>
          <Field label="Catatan"><Textarea value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        </div>
      </Modal>
      <Modal open={!!move} onClose={() => setMove(null)} title={move ? (ACTION[t.status]?.[move] ?? `Ubah status: ${label("ticket", move)}`) : ""}
        footer={<><Button variant="secondary" onClick={() => setMove(null)}>Batal</Button>
          <Button loading={transition.isPending} disabled={(move === "resolved" && !resolution.trim()) || (noteRequired && !note.trim())} onClick={() => transition.mutate()}>Simpan</Button></>}>
        <div className="space-y-3">
          {move === "resolved" && <Field label="Penyelesaian (wajib)"><Textarea value={resolution} onChange={(e) => setResolution(e.target.value)} /></Field>}
          {move === "verified" && <p className="text-sm text-slate-600">Pastikan aset sudah dicek dan aman digunakan. Setelah diverifikasi, aset kembali berstatus beroperasi.</p>}
          <Field label={move === "cancelled" ? "Alasan (wajib)" : sendBack(move) ? "Yang perlu diperbaiki (wajib)" : "Catatan"}><Textarea value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        </div>
      </Modal>
      {woOpen && <WorkOrderForm open onClose={() => setWoOpen(false)} ticket={t} />}
    </div>
  );
}
