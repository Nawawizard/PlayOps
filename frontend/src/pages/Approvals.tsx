import { useState } from "react";
import { Link } from "react-router-dom";
import { DataTable, FilterBar, Pager } from "@/components/DataTable";
import { Button, Card, Field, Modal, PageHeader, Select, StatusBadge, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, fmtMoney, fmtNum, label, LABELS } from "@/lib/format";
import { useAction, usePaged } from "@/lib/hooks";

const LINK: Record<string, string> = { events: "/events", stock_transactions: "/inventory/transactions", stock_opnames: "/inventory/opnames" };

function Payload({ p }: { p: any }) {
  if (!p) return null;
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
      {Object.entries(p).map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-slate-500">{k}</dt>
          <dd className="break-words">{Array.isArray(v) ? `${v.length} baris` : typeof v === "number" ? (k.includes("amount") || k.includes("total") ? fmtMoney(v) : fmtNum(v)) : String(v ?? "—")}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function Approvals() {
  const { user } = useAuth();
  const [f, setF] = useState({ status: "pending", request_type: "", mine: false });
  const q = usePaged<any>(["approvals"], "/approvals", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  const [sel, setSel] = useState<any>(null);
  const [note, setNote] = useState("");
  const decide = useAction((approve: boolean) => api.post(`/approvals/${sel.id}/decide`, { approve, note: note || null }),
    { success: "Keputusan disimpan", invalidate: [["approvals"], ["events"], ["inventory"], ["dashboard"]], onSuccess: () => { setSel(null); setNote(""); } });
  return (
    <div>
      <PageHeader title="Persetujuan" subtitle="Rencana event, anggaran, penyesuaian stok dan stock opname yang menunggu keputusan" />
      <Card>
        <FilterBar>
          <Select value={f.status} onChange={(e) => set("status", e.target.value)}><option value="">Semua status</option>{Object.entries(LABELS.approval).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
          <Select value={f.request_type} onChange={(e) => set("request_type", e.target.value)}><option value="">Semua jenis</option>{Object.entries(LABELS.request).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.mine} onChange={(e) => set("mine", e.target.checked)} /> Pengajuan saya</label>
        </FilterBar>
        <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={setSel} columns={[
          { key: "t", header: "Pengajuan", primary: true, render: (r) => <div><div className="font-semibold">{r.title}</div><div className="text-xs text-slate-500">{label("request", r.request_type)}</div></div> },
          { key: "by", header: "Diajukan oleh", render: (r) => `${r.requested_by_name ?? "—"} · ${fmtDateTime(r.created_at)}` },
          { key: "s", header: "Status", render: (r) => <StatusBadge value={r.status} text={label("approval", r.status)} /> },
          { key: "d", header: "Diputuskan", hideOnMobile: true, render: (r) => r.decided_at ? `${r.decided_by_name} · ${fmtDateTime(r.decided_at)}` : "—" },
        ]} />
        {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      </Card>
      <Modal open={!!sel} onClose={() => setSel(null)} title={sel?.title ?? ""}
        footer={sel?.status === "pending" && sel.requested_by !== user?.id ? <>
          <Button variant="danger" disabled={!note.trim()} loading={decide.isPending} onClick={() => decide.mutate(false)}>Tolak</Button>
          <Button loading={decide.isPending} onClick={() => decide.mutate(true)}>Setujui</Button>
        </> : <Button variant="secondary" onClick={() => setSel(null)}>Tutup</Button>}>
        {sel && <div className="space-y-4">
          <div className="text-sm text-slate-600">{label("request", sel.request_type)} · diajukan {sel.requested_by_name} pada {fmtDateTime(sel.created_at)}</div>
          {LINK[sel.entity_type] && <Link className="text-sm text-brand-700 hover:underline" to={`${LINK[sel.entity_type]}/${sel.entity_id}`}>Buka dokumen terkait →</Link>}
          <Payload p={sel.payload} />
          {sel.decision_note && <div className="rounded-lg bg-slate-50 p-3 text-sm"><b>Catatan keputusan:</b> {sel.decision_note}</div>}
          {sel.status === "pending" && sel.requested_by === user?.id && <p className="text-xs text-amber-700">Anda tidak dapat memutuskan pengajuan Anda sendiri.</p>}
          {sel.status === "pending" && sel.requested_by !== user?.id && <Field label="Catatan (wajib bila menolak)"><Textarea value={note} onChange={(e) => setNote(e.target.value)} /></Field>}
        </div>}
      </Modal>
    </div>
  );
}
