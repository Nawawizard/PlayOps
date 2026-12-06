import { useQuery } from "@tanstack/react-query";
import { Pencil } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { DataTable, Pager } from "@/components/DataTable";
import { AuditHistory } from "@/components/shared";
import { Badge, Button, Card, KV, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, fmtNum, label } from "@/lib/format";
import { usePaged } from "@/lib/hooks";
import { ItemForm } from "./forms";

export default function ItemDetail() {
  const { id = "" } = useParams();
  const { can } = useAuth();
  const [edit, setEdit] = useState(false);
  const { data: it, isLoading } = useQuery({ queryKey: ["inventory", "item", id], queryFn: () => api.get<any>(`/inventory/items/${id}`) });
  const bal = useQuery({ queryKey: ["inventory", "balances", id], queryFn: () => api.get<any[]>("/inventory/balances", { item_id: id }) });
  const mv = usePaged<any>(["inventory", "movements", id], "/inventory/movements", { item_id: id });
  if (isLoading || !it) return <Spinner />;
  return (
    <div>
      <PageHeader title={it.name} subtitle={<span className="flex items-center gap-2">{it.sku}{it.is_low && <Badge tone="amber">Stok kritis</Badge>}{!it.is_active && <Badge>Nonaktif</Badge>}</span>}
        actions={can("inventory.manage") && <Button variant="secondary" icon={<Pencil className="size-4" />} onClick={() => setEdit(true)}>Ubah</Button>} />
      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Informasi">
          <KV items={[["Kategori", it.category?.name], ["Satuan", it.unit.name], ["Tipe", it.item_type === "asset" ? "Asset" : "Consumable"],
            ["Stok minimum", fmtNum(it.min_stock)], ["Saldo", fmtNum(it.on_hand)], ["Reservasi", fmtNum(it.reserved)], ["Tersedia", fmtNum(it.available)]]} />
          {it.description && <p className="mt-3 text-sm text-slate-600">{it.description}</p>}
        </Card>
        <Card title="Saldo per lokasi" className="lg:col-span-2">
          <DataTable rows={bal.data?.map((b) => ({ ...b, id: b.location_id }))} loading={bal.isLoading} empty="Belum ada stok" columns={[
            { key: "l", header: "Lokasi", primary: true, render: (b) => b.location_name },
            { key: "q", header: "Saldo", render: (b) => fmtNum(b.quantity) },
            { key: "r", header: "Reservasi", render: (b) => fmtNum(b.reserved) },
            { key: "a", header: "Tersedia", render: (b) => fmtNum(b.available) },
          ]} />
        </Card>
        <Card title="Riwayat transaksi (kartu stok)" className="lg:col-span-3">
          <DataTable rows={mv.data?.items} loading={mv.isLoading} columns={[
            { key: "t", header: "Waktu", primary: true, render: (m) => fmtDateTime(m.occurred_at) },
            { key: "c", header: "Transaksi", render: (m) => <Link className="text-brand-700 hover:underline" to={`/inventory/transactions/${m.transaction_id}`}>{m.transaction_code}</Link> },
            { key: "ty", header: "Jenis", render: (m) => label("txn", m.txn_type) },
            { key: "l", header: "Lokasi", render: (m) => m.location_name },
            { key: "q", header: "Perubahan", render: (m) => <span className={Number(m.quantity_change) < 0 ? "text-red-600" : "text-emerald-700"}>{Number(m.quantity_change) > 0 ? "+" : ""}{fmtNum(m.quantity_change)}</span> },
            { key: "b", header: "Saldo", render: (m) => fmtNum(m.balance_after) },
            { key: "u", header: "Oleh", render: (m) => m.actor_name ?? "—" },
          ]} />
          {mv.data && <Pager page={mv.page} size={mv.data.size} total={mv.data.total} onChange={mv.setPage} />}
        </Card>
        <Card title="Riwayat perubahan data barang" className="lg:col-span-3"><AuditHistory entityType="items" entityId={it.id} /></Card>
      </div>
      <ItemForm open={edit} onClose={() => setEdit(false)} item={it} />
    </div>
  );
}
