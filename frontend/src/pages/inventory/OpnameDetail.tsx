import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Badge, Button, Card, Input, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtNum } from "@/lib/format";
import { useAction } from "@/lib/hooks";

export default function OpnameDetail() {
  const { id = "" } = useParams();
  const { can } = useAuth();
  const key = ["inventory", "opname", id];
  const { data: o, isLoading } = useQuery({ queryKey: key, queryFn: () => api.get<any>(`/inventory/opnames/${id}`) });
  const [counts, setCounts] = useState<Record<string, string>>({});
  useEffect(() => { if (o) setCounts(Object.fromEntries(o.lines.map((l: any) => [l.id, String(Number(l.counted_qty))]))); }, [o]);
  const save = useAction(() => api.put(`/inventory/opnames/${id}/counts`, Object.entries(counts).map(([line_id, v]) => ({ line_id, counted_qty: Number(v || 0) }))), { success: "Hasil hitung disimpan", invalidate: [["inventory"]] });
  const submit = useAction(async () => { await api.put(`/inventory/opnames/${id}/counts`, Object.entries(counts).map(([line_id, v]) => ({ line_id, counted_qty: Number(v || 0) }))); return api.post(`/inventory/opnames/${id}/submit`); },
    { success: "Stock opname diajukan untuk approval", invalidate: [["inventory"], ["approvals"]] });
  if (isLoading || !o) return <Spinner />;
  const editable = o.status === "draft" && can("inventory.transact");
  return (
    <div>
      <PageHeader title={`Stock opname ${o.code}`} subtitle={`${o.location.name} · ${fmtDate(o.opname_date)}`}
        actions={editable && <><Button variant="secondary" loading={save.isPending} onClick={() => save.mutate()}>Simpan</Button><Button loading={submit.isPending} onClick={() => confirm("Kirim hasil opname untuk approval?") && submit.mutate()}>Kirim untuk approval</Button></>} />
      <Card bodyClass="p-0">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100">
            <thead className="bg-slate-50/70"><tr>{["Barang", "Sistem", "Fisik", "Selisih"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100">
              {o.lines.map((l: any) => {
                const diff = Number(counts[l.id] ?? l.counted_qty) - Number(l.system_qty);
                return (
                  <tr key={l.id}>
                    <td className="td font-semibold">{l.item.name}</td>
                    <td className="td">{fmtNum(l.system_qty)}</td>
                    <td className="td w-36">{editable ? <Input type="number" min={0} step="any" inputMode="decimal" value={counts[l.id] ?? ""} onChange={(e) => setCounts({ ...counts, [l.id]: e.target.value })} /> : fmtNum(l.counted_qty)}</td>
                    <td className="td">{diff === 0 ? <Badge tone="green">Sesuai</Badge> : <span className={diff < 0 ? "font-semibold text-red-600" : "font-semibold text-emerald-700"}>{diff > 0 ? "+" : ""}{fmtNum(diff)}</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
      <p className="mt-3 text-xs text-slate-500">Setelah disetujui, sistem membuat transaksi “Hasil Opname” untuk menyesuaikan saldo sesuai jumlah fisik.</p>
    </div>
  );
}
