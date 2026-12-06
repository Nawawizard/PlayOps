import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { DataTable, FilterBar, Pager } from "@/components/DataTable";
import { Badge, Button, Card, Field, Input, Modal, PageHeader, Select, Stat, StatusBadge, Tabs } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtNum, label, LABELS } from "@/lib/format";
import { nameOf, useAction, useMaster, usePaged } from "@/lib/hooks";
import { AssetForm, ItemForm, TxnForm } from "./forms";

function Items() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [sp] = useSearchParams();
  const cats = useMaster("item-categories");
  const [f, setF] = useState({ q: "", category_id: "", item_type: "", low_stock: sp.get("low") === "1" });
  const [open, setOpen] = useState(false);
  const q = usePaged<any>(["inventory", "items"], "/inventory/items", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  return (
    <>
      <FilterBar>
        <Input placeholder="Cari nama / SKU" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <Select value={f.category_id} onChange={(e) => set("category_id", e.target.value)}><option value="">Semua kategori</option>{cats.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
        <Select value={f.item_type} onChange={(e) => set("item_type", e.target.value)}><option value="">Semua tipe</option><option value="consumable">Consumable</option><option value="asset">Asset</option></Select>
        <label className="flex items-center gap-1.5 text-sm sm:w-auto!"><input type="checkbox" checked={f.low_stock} onChange={(e) => set("low_stock", e.target.checked)} />Stok kritis</label>
        {can("inventory.manage") && <Button className="sm:ml-auto sm:w-auto!" icon={<Plus className="size-4" />} onClick={() => setOpen(true)}>Barang</Button>}
      </FilterBar>
      <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={(i) => nav(`/inventory/items/${i.id}`)} columns={[
        { key: "name", header: "Barang", primary: true, render: (i) => <div><div className="font-semibold">{i.name}</div><div className="text-xs text-slate-500">{i.sku}</div></div> },
        { key: "cat", header: "Kategori", render: (i) => i.category?.name ?? "—" },
        { key: "type", header: "Tipe", hideOnMobile: true, render: (i) => (i.item_type === "asset" ? "Asset" : "Consumable") },
        { key: "on", header: "Saldo", render: (i) => `${fmtNum(i.on_hand)} ${i.unit.name}` },
        { key: "res", header: "Reservasi", render: (i) => fmtNum(i.reserved) },
        { key: "av", header: "Tersedia", render: (i) => <span className={i.is_low ? "font-bold text-amber-700" : ""}>{fmtNum(i.available)}</span> },
        { key: "min", header: "Min", hideOnMobile: true, render: (i) => fmtNum(i.min_stock) },
        { key: "low", header: "", render: (i) => i.is_low && <Badge tone="amber">Kritis</Badge> },
      ]} />
      {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      <ItemForm open={open} onClose={() => setOpen(false)} />
    </>
  );
}

function Transactions() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [f, setF] = useState({ q: "", txn_type: "", status: "", date_from: "", date_to: "" });
  const [open, setOpen] = useState(false);
  const q = usePaged<any>(["inventory", "txns"], "/inventory/transactions", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  return (
    <>
      <FilterBar>
        <Input placeholder="Kode / referensi" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <Select value={f.txn_type} onChange={(e) => set("txn_type", e.target.value)}><option value="">Semua jenis</option>{Object.entries(LABELS.txn).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Select value={f.status} onChange={(e) => set("status", e.target.value)}><option value="">Semua status</option>{Object.entries(LABELS.txnStatus).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Input type="date" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} aria-label="Dari tanggal" />
        <Input type="date" value={f.date_to} onChange={(e) => set("date_to", e.target.value)} aria-label="Sampai tanggal" />
        {can("inventory.transact") && <Button className="sm:ml-auto sm:w-auto!" icon={<Plus className="size-4" />} onClick={() => setOpen(true)}>Transaksi</Button>}
      </FilterBar>
      <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={(t) => nav(`/inventory/transactions/${t.id}`)} columns={[
        { key: "code", header: "Kode", primary: true, render: (t) => <span className="font-semibold">{t.code}</span> },
        { key: "type", header: "Jenis", render: (t) => label("txn", t.txn_type) },
        { key: "date", header: "Tanggal", render: (t) => fmtDate(t.txn_date) },
        { key: "lines", header: "Barang", render: (t) => t.lines.map((l: any) => `${l.item.name} (${fmtNum(l.quantity)})`).join(", ") },
        { key: "status", header: "Status", render: (t) => <StatusBadge value={t.status} text={label("txnStatus", t.status)} /> },
        { key: "by", header: "Oleh", hideOnMobile: true, render: (t) => t.created_by_name ?? "—" },
      ]} />
      {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      <TxnForm open={open} onClose={() => setOpen(false)} />
    </>
  );
}

function Balances() {
  const locs = useMaster("storage-locations");
  const [loc, setLoc] = useState("");
  const { data, isLoading } = useQuery({ queryKey: ["inventory", "balances", loc], queryFn: () => api.get<any[]>("/inventory/balances", { location_id: loc }) });
  return (
    <>
      <FilterBar><Select value={loc} onChange={(e) => setLoc(e.target.value)}><option value="">Semua lokasi</option>{locs.data?.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</Select></FilterBar>
      <DataTable rows={data?.map((b) => ({ ...b, id: b.item_id + b.location_id }))} loading={isLoading} columns={[
        { key: "item", header: "Barang", primary: true, render: (b) => <span className="font-semibold">{b.item_name} <span className="text-xs font-normal text-slate-400">{b.sku}</span></span> },
        { key: "loc", header: "Lokasi", render: (b) => b.location_name },
        { key: "q", header: "Saldo", render: (b) => `${fmtNum(b.quantity)} ${b.unit}` },
        { key: "r", header: "Reservasi", render: (b) => fmtNum(b.reserved) },
        { key: "a", header: "Tersedia", render: (b) => fmtNum(b.available) },
      ]} />
    </>
  );
}

function Opnames() {
  const nav = useNavigate();
  const { can } = useAuth();
  const locs = useMaster("storage-locations");
  const q = usePaged<any>(["inventory", "opnames"], "/inventory/opnames", {});
  const [open, setOpen] = useState(false);
  const [loc, setLoc] = useState("");
  const create = useAction(() => api.post("/inventory/opnames", { location_id: loc }), { invalidate: [["inventory"]], onSuccess: (o: any) => nav(`/inventory/opnames/${o.id}`) });
  return (
    <>
      {can("inventory.transact") && <div className="mb-3"><Button icon={<Plus className="size-4" />} onClick={() => setOpen(true)}>Mulai stock opname</Button></div>}
      <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={(o) => nav(`/inventory/opnames/${o.id}`)} columns={[
        { key: "code", header: "Kode", primary: true, render: (o) => <span className="font-semibold">{o.code}</span> },
        { key: "loc", header: "Lokasi", render: (o) => o.location.name },
        { key: "date", header: "Tanggal", render: (o) => fmtDate(o.opname_date) },
        { key: "n", header: "Barang", render: (o) => o.lines.length },
        { key: "s", header: "Status", render: (o) => <StatusBadge value={o.status === "submitted" ? "pending" : o.status} text={{ draft: "Draft", submitted: "Menunggu approval", approved: "Disetujui", rejected: "Ditolak" }[o.status as string] ?? o.status} /> },
      ]} />
      {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      <Modal open={open} onClose={() => setOpen(false)} title="Stock opname baru" footer={<Button disabled={!loc} loading={create.isPending} onClick={() => create.mutate()}>Buat</Button>}>
        <Field label="Lokasi yang dihitung" hint="Semua barang yang tercatat di lokasi ini akan dimasukkan ke lembar hitung."><Select value={loc} onChange={(e) => setLoc(e.target.value)}><option value="">—</option>{locs.data?.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</Select></Field>
      </Modal>
    </>
  );
}

function Assets() {
  const { can } = useAuth();
  const zones = useMaster("zones");
  const [f, setF] = useState({ q: "", status: "", zone_id: "", condition: "" });
  const [edit, setEdit] = useState<any | null | undefined>(undefined);
  const q = usePaged<any>(["inventory", "assets"], "/inventory/assets", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  return (
    <>
      <FilterBar>
        <Input placeholder="Cari tag / nama / seri" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <Select value={f.status} onChange={(e) => set("status", e.target.value)}><option value="">Semua status</option>{Object.entries(LABELS.asset).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Select value={f.zone_id} onChange={(e) => set("zone_id", e.target.value)}><option value="">Semua zona</option>{zones.data?.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}</Select>
        <Select value={f.condition} onChange={(e) => set("condition", e.target.value)}><option value="">Semua kondisi</option>{Object.entries(LABELS.assetCondition).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        {can("inventory.manage") && <Button className="sm:ml-auto sm:w-auto!" icon={<Plus className="size-4" />} onClick={() => setEdit(null)}>Aset</Button>}
      </FilterBar>
      <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={can("inventory.manage") ? (a) => setEdit(a) : undefined} columns={[
        { key: "tag", header: "Aset", primary: true, render: (a) => <div><div className="font-semibold">{a.name}</div><div className="text-xs text-slate-500">{a.asset_tag}</div></div> },
        { key: "zone", header: "Zona", render: (a) => nameOf(zones.data, a.zone_id) },
        { key: "brand", header: "Merek/Model", hideOnMobile: true, render: (a) => [a.brand, a.model].filter(Boolean).join(" ") || "—" },
        { key: "sn", header: "No. Seri", hideOnMobile: true, render: (a) => a.serial_number ?? "—" },
        { key: "cond", header: "Kondisi", hideOnMobile: true, render: (a) => label("assetCondition", a.condition) },
        { key: "cust", header: "Penanggung jawab", hideOnMobile: true, render: (a) => a.custodian_name ?? "—" },
        { key: "st", header: "Status", render: (a) => <StatusBadge value={a.status} text={label("asset", a.status)} /> },
      ]} />
      {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      <AssetForm open={edit !== undefined} asset={edit ?? undefined} onClose={() => setEdit(undefined)} />
    </>
  );
}

function Reservations() {
  const nav = useNavigate();
  const { data, isLoading } = useQuery({ queryKey: ["inventory", "reservations"], queryFn: () => api.get<any[]>("/inventory/reservations") });
  return (
    <DataTable rows={data} loading={isLoading} empty="Tidak ada reservasi aktif" onRowClick={(r) => r.event_id && nav(`/events/${r.event_id}`)} columns={[
      { key: "item", header: "Barang", primary: true, render: (r) => <span className="font-semibold">{r.item_name}</span> },
      { key: "loc", header: "Lokasi", render: (r) => r.location_name },
      { key: "q", header: "Jumlah", render: (r) => fmtNum(r.quantity) },
      { key: "ev", header: "Event", render: (r) => r.event_name ?? "—" },
      { key: "d", header: "Tanggal", render: (r) => fmtDate(r.created_at) },
    ]} />
  );
}

export default function Inventory() {
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "items";
  const { data: s } = useQuery({ queryKey: ["inventory", "summary"], queryFn: () => api.get<any>("/inventory/summary") });
  return (
    <div>
      <PageHeader title="Inventory" subtitle="Barang, stok, transaksi dan aset — saldo hanya berubah melalui transaksi" />
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Barang aktif" value={s?.items ?? "—"} />
        <Stat label="Stok kritis" value={s?.low_stock ?? "—"} tone={s?.low_stock ? "amber" : "slate"} onClick={() => setSp({ tab: "items", low: "1" })} />
        <Stat label="Penyesuaian menunggu" value={s?.pending_adjustments ?? "—"} tone={s?.pending_adjustments ? "blue" : "slate"} />
        <Stat label="Reservasi aktif" value={s?.active_reservations ?? "—"} onClick={() => setSp({ tab: "reservations" })} />
        <Stat label="Aset rusak/perbaikan" value={s?.assets_broken ?? "—"} tone={s?.assets_broken ? "red" : "slate"} onClick={() => setSp({ tab: "assets" })} />
      </div>
      <Card>
        <Tabs value={tab} onChange={(t) => setSp({ tab: t })} tabs={[
          { key: "items", label: "Barang" }, { key: "transactions", label: "Transaksi" }, { key: "balances", label: "Saldo per lokasi" },
          { key: "opname", label: "Stock opname" }, { key: "assets", label: "Aset" }, { key: "reservations", label: "Reservasi" }]} />
        {tab === "items" && <Items />}
        {tab === "transactions" && <Transactions />}
        {tab === "balances" && <Balances />}
        {tab === "opname" && <Opnames />}
        {tab === "assets" && <Assets />}
        {tab === "reservations" && <Reservations />}
      </Card>
    </div>
  );
}
