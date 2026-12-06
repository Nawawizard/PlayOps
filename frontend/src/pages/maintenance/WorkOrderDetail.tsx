import { useQuery } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AuditHistory, Attachments, Comments, ReasonDialog } from "@/components/shared";
import { Button, Card, Empty, Field, Input, KV, Modal, PageHeader, Select, Spinner, StatusBadge, Tabs, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtDateTime, fmtNum, label } from "@/lib/format";
import { useAction, useMaster } from "@/lib/hooks";

export default function WorkOrderDetail() {
  const { id = "" } = useParams();
  const { user, can } = useAuth();
  const { data: w, isLoading } = useQuery({ queryKey: ["maintenance", "wo", id], queryFn: () => api.get<any>(`/maintenance/work-orders/${id}`) });
  const items = useQuery({ queryKey: ["inventory", "items", "all"], queryFn: () => api.get<any>("/inventory/items", { size: 200 }) });
  const locs = useMaster("storage-locations");
  const [tab, setTab] = useState("materials");
  const [mat, setMat] = useState({ item_id: "", location_id: "", quantity: "" });
  const [done, setDone] = useState<null | { findings: string; actions_taken: string; labor_hours: string }>(null);
  const [cancelling, setCancelling] = useState(false);
  const inv = [["maintenance"], ["inventory"]];
  const start = useAction(() => api.post(`/maintenance/work-orders/${id}/start`), { success: "Pekerjaan dimulai", invalidate: inv });
  const addMat = useAction(() => api.post(`/maintenance/work-orders/${id}/materials`, { ...mat, quantity: mat.quantity }), { success: "Material ditambahkan", invalidate: inv, onSuccess: () => setMat({ item_id: "", location_id: "", quantity: "" }) });
  const delMat = useAction((mid: string) => api.del(`/maintenance/work-orders/${id}/materials/${mid}`), { invalidate: inv });
  const complete = useAction(() => api.post(`/maintenance/work-orders/${id}/complete`, { findings: done?.findings || null, actions_taken: done?.actions_taken, labor_hours: done?.labor_hours || null }),
    { success: "Work order selesai; material dikeluarkan dari stok", invalidate: inv, onSuccess: () => setDone(null) });
  const cancel = useAction((r: string) => api.post(`/maintenance/work-orders/${id}/cancel`, {}, r), { success: "Work order dibatalkan", invalidate: inv, onSuccess: () => setCancelling(false) });
  if (isLoading || !w) return <Spinner />;
  const worker = can("maintenance.manage") || w.technician_id === user?.id;
  const open = ["planned", "in_progress"].includes(w.status);
  return (
    <div>
      <PageHeader title={w.title} subtitle={<span className="flex flex-wrap items-center gap-2">{w.code} · {w.wo_type === "preventive" ? "Preventif" : "Korektif"}<StatusBadge value={w.status} text={label("wo", w.status)} /></span>}
        actions={<>
          {worker && w.status === "planned" && <Button loading={start.isPending} onClick={() => start.mutate()}>Mulai kerjakan</Button>}
          {worker && w.status === "in_progress" && <Button onClick={() => setDone({ findings: "", actions_taken: "", labor_hours: "" })}>Selesaikan</Button>}
          {can("maintenance.manage") && open && <Button variant="danger" onClick={() => setCancelling(true)}>Batalkan</Button>}
        </>} />
      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Detail">
          <KV items={[["Aset", w.asset ? `${w.asset.asset_tag} · ${w.asset.name}` : "—"], ["Tiket", w.ticket_id ? <Link className="text-brand-700 hover:underline" to={`/maintenance/tickets/${w.ticket_id}`}>Lihat tiket</Link> : "—"],
            ["Teknisi", w.technician_name ?? "—"], ["Jadwal", fmtDate(w.scheduled_date)], ["Mulai", fmtDateTime(w.started_at)], ["Selesai", fmtDateTime(w.completed_at)],
            ["Jam kerja", w.labor_hours != null ? fmtNum(w.labor_hours) : "—"]]} />
          {w.instructions && <><h4 className="mt-4 text-xs font-bold text-slate-500 uppercase">Instruksi</h4><p className="text-sm whitespace-pre-wrap">{w.instructions}</p></>}
          {w.findings && <><h4 className="mt-3 text-xs font-bold text-slate-500 uppercase">Temuan</h4><p className="text-sm whitespace-pre-wrap">{w.findings}</p></>}
          {w.actions_taken && <><h4 className="mt-3 text-xs font-bold text-slate-500 uppercase">Tindakan</h4><p className="text-sm whitespace-pre-wrap">{w.actions_taken}</p></>}
        </Card>
        <Card className="lg:col-span-2">
          <Tabs value={tab} onChange={setTab} tabs={[{ key: "materials", label: "Material", count: w.materials.length }, { key: "docs", label: "Dokumentasi" }, { key: "discussion", label: "Diskusi" }, { key: "audit", label: "Riwayat" }]} />
          {tab === "materials" && (<>
            {!w.materials.length ? <Empty text="Belum ada material" /> : (
              <ul className="divide-y divide-slate-100">
                {w.materials.map((m: any) => (
                  <li key={m.id} className="flex items-center justify-between py-2 text-sm">
                    <span>{m.item.name} — {fmtNum(m.quantity)} <span className="text-slate-500">@ {locs.data?.find((l) => l.id === m.location_id)?.name ?? "—"}</span></span>
                    {m.stock_transaction_id ? <Link className="text-xs text-brand-700 hover:underline" to={`/inventory/transactions/${m.stock_transaction_id}`}>Sudah dikeluarkan</Link>
                      : worker && open && <Button size="sm" variant="ghost" icon={<Trash2 className="size-4" />} onClick={() => delMat.mutate(m.id)} aria-label="Hapus" />}
                  </li>
                ))}
              </ul>
            )}
            {worker && open && (
              <div className="mt-3 grid gap-2 sm:grid-cols-[2fr_1.5fr_1fr_auto]">
                <Select value={mat.item_id} onChange={(e) => setMat({ ...mat, item_id: e.target.value })}><option value="">Barang…</option>{items.data?.items.map((i: any) => <option key={i.id} value={i.id}>{i.code} · {i.name}</option>)}</Select>
                <Select value={mat.location_id} onChange={(e) => setMat({ ...mat, location_id: e.target.value })}><option value="">Lokasi…</option>{locs.data?.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</Select>
                <Input type="number" min={0} step="any" placeholder="Qty" value={mat.quantity} onChange={(e) => setMat({ ...mat, quantity: e.target.value })} />
                <Button disabled={!mat.item_id || !mat.location_id || !(Number(mat.quantity) > 0)} loading={addMat.isPending} onClick={() => addMat.mutate()}>Tambah</Button>
              </div>
            )}
            <p className="mt-2 text-xs text-slate-500">Material dikeluarkan dari stok secara otomatis saat work order diselesaikan.</p>
          </>)}
          {tab === "docs" && <Attachments entityType="work_order" entityId={w.id} />}
          {tab === "discussion" && <Comments entityType="work_order" entityId={w.id} />}
          {tab === "audit" && <AuditHistory entityType="work_orders" entityId={w.id} />}
        </Card>
      </div>
      <Modal open={!!done} onClose={() => setDone(null)} title="Selesaikan work order"
        footer={<><Button variant="secondary" onClick={() => setDone(null)}>Batal</Button><Button disabled={!done?.actions_taken.trim()} loading={complete.isPending} onClick={() => complete.mutate()}>Selesai</Button></>}>
        {done && <div className="space-y-3">
          <Field label="Temuan"><Textarea value={done.findings} onChange={(e) => setDone({ ...done, findings: e.target.value })} /></Field>
          <Field label="Tindakan yang dilakukan (wajib)"><Textarea value={done.actions_taken} onChange={(e) => setDone({ ...done, actions_taken: e.target.value })} /></Field>
          <Field label="Jam kerja"><Input type="number" min={0} step="0.25" value={done.labor_hours} onChange={(e) => setDone({ ...done, labor_hours: e.target.value })} /></Field>
        </div>}
      </Modal>
      <ReasonDialog open={cancelling} onClose={() => setCancelling(false)} title="Batalkan work order" requireReason danger confirmLabel="Batalkan" loading={cancel.isPending} onConfirm={(r) => cancel.mutate(r)} />
    </div>
  );
}
