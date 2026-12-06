import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { Controller, useFieldArray, useForm } from "react-hook-form";
import { z } from "zod";
import { UserSelect } from "@/components/shared";
import { Button, Field, Input, Modal, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { LABELS, today } from "@/lib/format";
import { useAction, useMaster } from "@/lib/hooks";

const itemSchema = z.object({
  sku: z.string().min(1, "Wajib diisi").max(40), name: z.string().min(1, "Wajib diisi"), category_id: z.string().optional(),
  unit_id: z.string().min(1, "Pilih satuan"), item_type: z.enum(["consumable", "asset"]), min_stock: z.string(),
  description: z.string().optional(), is_active: z.boolean(),
});
type ItemV = z.infer<typeof itemSchema>;

export function ItemForm({ open, onClose, item }: { open: boolean; onClose: () => void; item?: any }) {
  const cats = useMaster("item-categories");
  const units = useMaster("units");
  const { register, handleSubmit, formState } = useForm<ItemV>({
    resolver: zodResolver(itemSchema),
    values: { sku: item?.sku ?? "", name: item?.name ?? "", category_id: item?.category_id ?? "", unit_id: item?.unit_id ?? "",
      item_type: item?.item_type ?? "consumable", min_stock: String(item?.min_stock ?? 0), description: item?.description ?? "", is_active: item?.is_active ?? true },
  });
  const save = useAction((v: ItemV) => {
    const body = { ...v, category_id: v.category_id || null, min_stock: Number(v.min_stock || 0), description: v.description || null };
    return item ? api.put(`/inventory/items/${item.id}`, body) : api.post("/inventory/items", body);
  }, { success: "Barang disimpan", invalidate: [["inventory"]], onSuccess: onClose });
  return (
    <Modal open={open} onClose={onClose} title={item ? "Ubah Barang" : "Barang Baru"}
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>Simpan</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="SKU / kode" error={formState.errors.sku?.message}><Input {...register("sku")} /></Field>
        <Field label="Nama barang" error={formState.errors.name?.message}><Input {...register("name")} /></Field>
        <Field label="Kategori"><Select {...register("category_id")}><option value="">—</option>{cats.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
        <Field label="Satuan" error={formState.errors.unit_id?.message}><Select {...register("unit_id")}><option value="">—</option>{units.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
        <Field label="Tipe"><Select {...register("item_type")}><option value="consumable">Consumable (habis pakai)</option><option value="asset">Asset</option></Select></Field>
        <Field label="Stok minimum"><Input type="number" min={0} step="any" {...register("min_stock")} /></Field>
        <Field label="Deskripsi" className="sm:col-span-2"><Textarea {...register("description")} /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" {...register("is_active")} />Aktif</label>
      </div>
    </Modal>
  );
}

const lineSchema = z.object({ item_id: z.string().min(1, "Pilih barang"), quantity: z.string().refine((v) => Number(v) !== 0, "Jumlah tidak boleh 0"), from_location_id: z.string().optional(), to_location_id: z.string().optional(), notes: z.string().optional() });
const txnSchema = z.object({
  txn_type: z.enum(["in", "out", "transfer", "adjustment"]), txn_date: z.string(), reference: z.string().optional(), notes: z.string().optional(),
  reason: z.string().optional(), event_id: z.string().optional(), lines: z.array(lineSchema).min(1),
}).refine((v) => v.txn_type !== "adjustment" || !!v.reason?.trim(), { message: "Alasan wajib untuk penyesuaian", path: ["reason"] });
type TxnV = z.infer<typeof txnSchema>;

export function TxnForm({ open, onClose, defaultType = "in" }: { open: boolean; onClose: () => void; defaultType?: TxnV["txn_type"] }) {
  const locs = useMaster("storage-locations");
  const items = useQuery({ queryKey: ["inventory", "items", "all"], queryFn: () => api.get<any>("/inventory/items", { size: 200 }), enabled: open });
  const events = useQuery({ queryKey: ["events", "open-list"], queryFn: () => api.get<any>("/events", { status: "planned,preparation,ready,ongoing", size: 100 }), enabled: open });
  const { register, handleSubmit, control, watch, formState, reset } = useForm<TxnV>({
    resolver: zodResolver(txnSchema),
    defaultValues: { txn_type: defaultType, txn_date: today(), lines: [{ item_id: "", quantity: "", from_location_id: "", to_location_id: "" }] },
  });
  const { fields, append, remove } = useFieldArray({ control, name: "lines" });
  const type = watch("txn_type");
  const save = useAction((v: TxnV) => api.post("/inventory/transactions", {
    ...v, reference: v.reference || null, notes: v.notes || null, reason: v.reason || null, event_id: v.event_id || null, post: true,
    lines: v.lines.map((l) => ({ item_id: l.item_id, quantity: Number(l.quantity), from_location_id: l.from_location_id || null, to_location_id: l.to_location_id || null, notes: l.notes || null })),
  }), { success: type === "adjustment" ? "Penyesuaian diajukan untuk approval" : "Transaksi diposting", invalidate: [["inventory"], ["dashboard"], ["approvals"]], onSuccess: () => { reset(); onClose(); } });
  const needFrom = type === "out" || type === "transfer";
  const needTo = type === "in" || type === "transfer" || type === "adjustment";
  return (
    <Modal open={open} onClose={onClose} title="Transaksi Barang" wide
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>{type === "adjustment" ? "Ajukan" : "Posting"}</Button></>}>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Jenis transaksi"><Select {...register("txn_type")}>{["in", "out", "transfer", "adjustment"].map((t) => <option key={t} value={t}>{LABELS.txn[t]}</option>)}</Select></Field>
        <Field label="Tanggal"><Input type="date" {...register("txn_date")} /></Field>
        <Field label="Referensi (No. PO / surat jalan)"><Input {...register("reference")} /></Field>
        {type === "out" && <Field label="Untuk event (opsional)" className="sm:col-span-3" hint="Mengambil dari reservasi event bila ada"><Select {...register("event_id")}><option value="">—</option>{events.data?.items.map((e: any) => <option key={e.id} value={e.id}>{e.code} {e.name}</option>)}</Select></Field>}
        {type === "adjustment" && <Field label="Alasan penyesuaian (wajib)" error={formState.errors.reason?.message} className="sm:col-span-3" hint="Jumlah positif menambah, negatif mengurangi stok. Perlu approval."><Textarea {...register("reason")} /></Field>}
      </div>
      <h4 className="mt-5 mb-2 text-sm font-bold">Barang</h4>
      <div className="space-y-3">
        {fields.map((f, i) => (
          <div key={f.id} className="grid gap-2 rounded-lg border border-slate-200 p-3 sm:grid-cols-[2fr_1fr_1.4fr_1.4fr_auto] sm:border-0 sm:p-0">
            <Select {...register(`lines.${i}.item_id`)} aria-label="Barang"><option value="">— Barang —</option>{items.data?.items.map((it: any) => <option key={it.id} value={it.id}>{it.name} ({it.sku}) · stok {Number(it.available)}</option>)}</Select>
            <Input type="number" step="any" inputMode="decimal" placeholder="Jumlah" {...register(`lines.${i}.quantity`)} aria-label="Jumlah" />
            {needFrom ? <Select {...register(`lines.${i}.from_location_id`)} aria-label="Dari lokasi"><option value="">Dari lokasi…</option>{locs.data?.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</Select> : <span className="hidden sm:block" />}
            {needTo ? <Select {...register(`lines.${i}.to_location_id`)} aria-label="Ke lokasi"><option value="">{type === "adjustment" ? "Lokasi…" : "Ke lokasi…"}</option>{locs.data?.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</Select> : <span className="hidden sm:block" />}
            <Button variant="ghost" type="button" onClick={() => fields.length > 1 && remove(i)} aria-label="Hapus baris" icon={<Trash2 className="size-4" />} />
            {formState.errors.lines?.[i] && <p className="text-xs text-red-600 sm:col-span-5">{Object.values(formState.errors.lines[i] ?? {}).map((e: any) => e?.message).filter(Boolean).join(", ")}</p>}
          </div>
        ))}
      </div>
      <Button className="mt-3" size="sm" variant="secondary" type="button" icon={<Plus className="size-4" />} onClick={() => append({ item_id: "", quantity: "", from_location_id: "", to_location_id: "" })}>Tambah baris</Button>
      <Field label="Catatan" className="mt-4"><Textarea {...register("notes")} /></Field>
    </Modal>
  );
}

const assetSchema = z.object({
  asset_tag: z.string().min(1, "Wajib diisi"), name: z.string().min(1, "Wajib diisi"), item_id: z.string().optional(), zone_id: z.string().optional(),
  location_id: z.string().optional(), serial_number: z.string().optional(), brand: z.string().optional(), model: z.string().optional(),
  purchase_date: z.string().optional(), purchase_value: z.string().optional(), status: z.enum(["operational", "maintenance", "broken", "retired"]), notes: z.string().optional(),
  condition: z.enum(["good", "fair", "poor", "damaged"]), custodian_user_id: z.string().nullable(),
});
type AssetV = z.infer<typeof assetSchema>;

export function AssetForm({ open, onClose, asset }: { open: boolean; onClose: () => void; asset?: any }) {
  const zones = useMaster("zones");
  const locs = useMaster("storage-locations");
  const { register, handleSubmit, formState, control } = useForm<AssetV>({
    resolver: zodResolver(assetSchema),
    values: { asset_tag: asset?.asset_tag ?? "", name: asset?.name ?? "", item_id: asset?.item_id ?? "", zone_id: asset?.zone_id ?? "", location_id: asset?.location_id ?? "",
      serial_number: asset?.serial_number ?? "", brand: asset?.brand ?? "", model: asset?.model ?? "", purchase_date: asset?.purchase_date ?? "",
      purchase_value: asset?.purchase_value?.toString() ?? "", status: asset?.status ?? "operational", notes: asset?.notes ?? "",
      condition: asset?.condition ?? "good", custodian_user_id: asset?.custodian_user_id ?? null },
  });
  const save = useAction((v: AssetV) => {
    const n = (x?: string) => x || null;
    const body = { ...v, item_id: n(v.item_id), zone_id: n(v.zone_id), location_id: n(v.location_id), serial_number: n(v.serial_number), brand: n(v.brand),
      model: n(v.model), purchase_date: n(v.purchase_date), purchase_value: v.purchase_value ? Number(v.purchase_value) : null, notes: n(v.notes) };
    return asset ? api.put(`/inventory/assets/${asset.id}`, body) : api.post("/inventory/assets", body);
  }, { success: "Aset disimpan", invalidate: [["inventory"]], onSuccess: onClose });
  return (
    <Modal open={open} onClose={onClose} title={asset ? "Ubah Aset" : "Aset Baru"} wide
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>Simpan</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Tag aset" error={formState.errors.asset_tag?.message}><Input {...register("asset_tag")} /></Field>
        <Field label="Nama aset / wahana" error={formState.errors.name?.message}><Input {...register("name")} /></Field>
        <Field label="Zona"><Select {...register("zone_id")}><option value="">—</option>{zones.data?.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}</Select></Field>
        <Field label="Lokasi penyimpanan"><Select {...register("location_id")}><option value="">—</option>{locs.data?.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}</Select></Field>
        <Field label="Merek"><Input {...register("brand")} /></Field>
        <Field label="Model"><Input {...register("model")} /></Field>
        <Field label="Nomor seri"><Input {...register("serial_number")} /></Field>
        <Field label="Status"><Select {...register("status")}>{Object.entries(LABELS.asset).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Kondisi fisik"><Select {...register("condition")}>{Object.entries(LABELS.assetCondition).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Penanggung jawab"><Controller control={control} name="custodian_user_id" render={({ field }) => <UserSelect value={field.value} onChange={field.onChange} />} /></Field>
        <Field label="Tanggal pembelian"><Input type="date" {...register("purchase_date")} /></Field>
        <Field label="Nilai pembelian (Rp)"><Input type="number" min={0} {...register("purchase_value")} /></Field>
        <Field label="Catatan" className="sm:col-span-2"><Textarea {...register("notes")} /></Field>
      </div>
    </Modal>
  );
}
