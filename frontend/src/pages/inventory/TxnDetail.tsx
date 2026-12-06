import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { DataTable } from "@/components/DataTable";
import { Attachments } from "@/components/shared";
import { Button, Card, KV, PageHeader, Spinner, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtDateTime, fmtNum, label } from "@/lib/format";
import { nameOf, useAction, useMaster } from "@/lib/hooks";

export default function TxnDetail() {
  const { id = "" } = useParams();
  const { can } = useAuth();
  const locs = useMaster("storage-locations", true);
  const key = ["inventory", "txn", id];
  const { data: t, isLoading } = useQuery({ queryKey: key, queryFn: () => api.get<any>(`/inventory/transactions/${id}`) });
  const post = useAction(() => api.post(`/inventory/transactions/${id}/post`), { success: "Transaksi diposting", invalidate: [["inventory"]] });
  const cancel = useAction(() => api.post(`/inventory/transactions/${id}/cancel`), { success: "Transaksi dibatalkan", invalidate: [["inventory"]] });
  if (isLoading || !t) return <Spinner />;
  return (
    <div>
      <PageHeader title={`${label("txn", t.txn_type)} ${t.code}`} subtitle={<StatusBadge value={t.status} text={label("txnStatus", t.status)} />}
        actions={can("inventory.transact") && t.status === "draft" && <><Button onClick={() => post.mutate()} loading={post.isPending}>Posting</Button><Button variant="secondary" onClick={() => cancel.mutate()}>Batalkan</Button></>} />
      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Informasi">
          <KV items={[["Tanggal", fmtDate(t.txn_date)], ["Referensi", t.reference], ["Dibuat oleh", `${t.created_by_name ?? "—"} · ${fmtDateTime(t.created_at)}`],
            ["Diposting", fmtDateTime(t.posted_at)], ["Alasan", t.reason], ["Catatan", t.notes],
            ["Event", t.event_id ? <Link className="text-brand-700 hover:underline" to={`/events/${t.event_id}`}>Lihat event</Link> : "—"],
            ["Work order", t.work_order_id ? <Link className="text-brand-700 hover:underline" to={`/maintenance/work-orders/${t.work_order_id}`}>Lihat WO</Link> : "—"]]} />
        </Card>
        <Card title="Baris barang" className="lg:col-span-2">
          <DataTable rows={t.lines} columns={[
            { key: "i", header: "Barang", primary: true, render: (l: any) => <Link className="font-semibold text-brand-700 hover:underline" to={`/inventory/items/${l.item_id}`}>{l.item.name}</Link> },
            { key: "q", header: "Jumlah", render: (l: any) => fmtNum(l.quantity) },
            { key: "f", header: "Dari", render: (l: any) => nameOf(locs.data, l.from_location_id) },
            { key: "t", header: "Ke", render: (l: any) => nameOf(locs.data, l.to_location_id) },
            { key: "n", header: "Catatan", hideOnMobile: true, render: (l: any) => l.notes ?? "—" },
          ]} />
        </Card>
        <Card title="Dokumen pendukung" className="lg:col-span-3"><Attachments entityType="stock_transaction" entityId={t.id} /></Card>
      </div>
    </div>
  );
}
