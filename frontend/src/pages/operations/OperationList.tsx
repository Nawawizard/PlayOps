import { zodResolver } from "@hookform/resolvers/zod";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { DataTable, FilterBar, Pager } from "@/components/DataTable";
import { Badge, Button, Card, Field, Input, Modal, PageHeader, Select, StatusBadge, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtNum, label, LABELS, today } from "@/lib/format";
import { useAction, useMaster, usePaged } from "@/lib/hooks";

const schema = z.object({
  report_date: z.string().min(1), zone_id: z.string().min(1, "Pilih zona"), shift: z.string(), condition: z.string(),
  visitor_count: z.string().optional(), staff_on_duty: z.string().optional(), summary: z.string().min(1, "Ringkasan wajib diisi"), notes: z.string().optional(),
  department_id: z.string().optional(), follow_up_required: z.boolean(),
  issues: z.array(z.object({ description: z.string().min(1, "Isi kendala"), severity: z.string(), follow_up_action: z.string().optional() })),
});
type V = z.infer<typeof schema>;

function ReportForm({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { user } = useAuth();
  const nav = useNavigate();
  const zones = useMaster("zones");
  const depts = useMaster("departments");
  const myZones = user?.role.data_scope === "all" || user?.role.data_scope === "department" ? zones.data : zones.data?.filter((z) => user?.zones.some((u) => u.id === z.id));
  const { register, handleSubmit, control, formState } = useForm<V>({
    resolver: zodResolver(schema),
    defaultValues: { report_date: today(), zone_id: user?.zones[0]?.id ?? "", shift: "full_day", condition: "normal", summary: "", issues: [],
      department_id: user?.department?.id ?? "", follow_up_required: false },
  });
  const { fields, append, remove } = useFieldArray({ control, name: "issues" });
  const save = useAction((v: V) => api.post("/operations/reports", {
    ...v, visitor_count: v.visitor_count ? Number(v.visitor_count) : null, staff_on_duty: v.staff_on_duty ? Number(v.staff_on_duty) : null, notes: v.notes || null, department_id: v.department_id || null,
    issues: v.issues.map((i) => ({ ...i, follow_up_action: i.follow_up_action || null })),
  }), { success: "Laporan disimpan sebagai draft", invalidate: [["operations"]], onSuccess: (r: any) => { onClose(); nav(`/operations/${r.id}`); } });
  return (
    <Modal open={open} onClose={onClose} title="Laporan Operasional Harian" wide
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>Simpan</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Tanggal"><Input type="date" max={today()} {...register("report_date")} /></Field>
        <Field label="Zona" error={formState.errors.zone_id?.message}><Select {...register("zone_id")}><option value="">—</option>{myZones?.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}</Select></Field>
        <Field label="Departemen"><Select {...register("department_id")}><option value="">—</option>{depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        <Field label="Shift"><Select {...register("shift")}>{Object.entries(LABELS.shift).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Kondisi operasional"><Select {...register("condition")}>{Object.entries(LABELS.condition).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Jumlah pengunjung"><Input type="number" min={0} inputMode="numeric" {...register("visitor_count")} /></Field>
        <Field label="Petugas bertugas"><Input type="number" min={0} inputMode="numeric" {...register("staff_on_duty")} /></Field>
        <Field label="Ringkasan operasional" error={formState.errors.summary?.message} className="sm:col-span-2"><Textarea {...register("summary")} /></Field>
        <Field label="Catatan" className="sm:col-span-2"><Textarea {...register("notes")} /></Field>
        <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" className="size-4 accent-brand-600" {...register("follow_up_required")} />Perlu tindak lanjut atasan</label>
      </div>
      <h4 className="mt-5 mb-2 text-sm font-bold">Kendala & tindak lanjut</h4>
      <div className="space-y-3">
        {fields.map((f, i) => (
          <div key={f.id} className="grid gap-2 rounded-lg border border-slate-200 p-3 sm:grid-cols-[2fr_1fr_2fr_auto]">
            <Input placeholder="Kendala" {...register(`issues.${i}.description`)} />
            <Select {...register(`issues.${i}.severity`)}>{Object.entries(LABELS.severity).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
            <Input placeholder="Tindak lanjut" {...register(`issues.${i}.follow_up_action`)} />
            <Button variant="ghost" type="button" onClick={() => remove(i)} icon={<Trash2 className="size-4" />} aria-label="Hapus" />
          </div>
        ))}
      </div>
      <Button className="mt-2" size="sm" variant="secondary" type="button" icon={<Plus className="size-4" />} onClick={() => append({ description: "", severity: "low", follow_up_action: "" })}>Tambah kendala</Button>
    </Modal>
  );
}

export default function OperationList() {
  const { can } = useAuth();
  const nav = useNavigate();
  const zones = useMaster("zones");
  const [f, setF] = useState({ date_from: "", date_to: "", zone_id: "", status: "", condition: "" });
  const [open, setOpen] = useState(false);
  const q = usePaged<any>(["operations"], "/operations/reports", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  return (
    <div>
      <PageHeader title="Operasional" subtitle="Laporan harian per zona, kondisi, kendala dan tindak lanjut"
        actions={can("operations.create") && <Button icon={<Plus className="size-4" />} onClick={() => setOpen(true)}>Laporan harian</Button>} />
      <Card>
        <FilterBar>
          <Input type="date" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} aria-label="Dari" />
          <Input type="date" value={f.date_to} onChange={(e) => set("date_to", e.target.value)} aria-label="Sampai" />
          <Select value={f.zone_id} onChange={(e) => set("zone_id", e.target.value)}><option value="">Semua zona</option>{zones.data?.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}</Select>
          <Select value={f.condition} onChange={(e) => set("condition", e.target.value)}><option value="">Semua kondisi</option>{Object.entries(LABELS.condition).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
          <Select value={f.status} onChange={(e) => set("status", e.target.value)}><option value="">Semua status</option>{Object.entries(LABELS.report).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        </FilterBar>
        <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={(r) => nav(`/operations/${r.id}`)} columns={[
          { key: "d", header: "Tanggal", primary: true, render: (r) => <span className="font-semibold">{fmtDate(r.report_date)} · {r.zone_name}</span> },
          { key: "s", header: "Shift", render: (r) => label("shift", r.shift) },
          { key: "c", header: "Kondisi", render: (r) => <StatusBadge value={r.condition} text={label("condition", r.condition)} /> },
          { key: "v", header: "Pengunjung", render: (r) => fmtNum(r.visitor_count) },
          { key: "i", header: "Kendala", render: (r) => <span>{r.issues.length}{r.follow_up_required && <Badge tone="amber" className="ml-2">Tindak lanjut</Badge>}</span> },
          { key: "st", header: "Status", render: (r) => <StatusBadge value={r.status} text={label("report", r.status)} /> },
          { key: "by", header: "Pelapor", hideOnMobile: true, render: (r) => r.created_by_name ?? "—" },
        ]} />
        {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      </Card>
      {open && <ReportForm open={open} onClose={() => setOpen(false)} />}
    </div>
  );
}
