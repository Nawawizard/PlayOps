import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Controller, useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { UserSelect } from "@/components/shared";
import { Button, Field, Input, Modal, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { LABELS } from "@/lib/format";
import { useAction, useMaster, usePriorities } from "@/lib/hooks";

export function useAssets(enabled = true) {
  return useQuery({ queryKey: ["inventory", "assets", "all"], queryFn: () => api.get<any>("/inventory/assets", { size: 200 }), enabled });
}

const ticketSchema = z.object({
  title: z.string().min(1, "Judul wajib diisi").max(200), description: z.string().min(1, "Jelaskan kerusakan"),
  asset_id: z.string(), zone_id: z.string(), severity: z.string(), priority_id: z.string(), asset_out_of_service: z.boolean(),
});
type TV = z.infer<typeof ticketSchema>;

export function TicketForm({ open, onClose, assetId }: { open: boolean; onClose: () => void; assetId?: string }) {
  const nav = useNavigate();
  const assets = useAssets(open);
  const zones = useMaster("zones");
  const prios = usePriorities();
  const { register, handleSubmit, formState } = useForm<TV>({
    resolver: zodResolver(ticketSchema),
    defaultValues: { title: "", description: "", asset_id: assetId ?? "", zone_id: "", severity: "medium", priority_id: "", asset_out_of_service: false },
  });
  const save = useAction((v: TV) => api.post("/maintenance/tickets", { ...v, asset_id: v.asset_id || null, zone_id: v.zone_id || null, priority_id: v.priority_id || null }),
    { success: "Laporan kerusakan dikirim", invalidate: [["maintenance"]], onSuccess: (r: any) => { onClose(); nav(`/maintenance/tickets/${r.id}`); } });
  return (
    <Modal open={open} onClose={onClose} title="Laporkan kerusakan"
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>Kirim</Button></>}>
      <div className="space-y-3">
        <Field label="Judul" error={formState.errors.title?.message}><Input {...register("title")} /></Field>
        <Field label="Deskripsi kerusakan" error={formState.errors.description?.message}><Textarea {...register("description")} /></Field>
        <Field label="Aset / wahana"><Select {...register("asset_id")}><option value="">— (tidak terkait aset)</option>{assets.data?.items.map((a: any) => <option key={a.id} value={a.id}>{a.asset_tag} · {a.name}</option>)}</Select></Field>
        <Field label="Zona"><Select {...register("zone_id")}><option value="">—</option>{zones.data?.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}</Select></Field>
        <Field label="Tingkat kerusakan"><Select {...register("severity")}>{Object.entries(LABELS.severity).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Prioritas"><Select {...register("priority_id")}><option value="">—</option>{prios.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" {...register("asset_out_of_service")} /> Aset tidak dapat beroperasi</label>
      </div>
    </Modal>
  );
}

const woSchema = z.object({
  title: z.string().min(1, "Judul wajib diisi").max(200), wo_type: z.string(), asset_id: z.string(), instructions: z.string().optional(),
  technician_id: z.string().nullable(), scheduled_date: z.string().optional(),
});
type WV = z.infer<typeof woSchema>;

export function WorkOrderForm({ open, onClose, ticket }: { open: boolean; onClose: () => void; ticket?: any }) {
  const nav = useNavigate();
  const assets = useAssets(open);
  const { register, handleSubmit, control, formState } = useForm<WV>({
    resolver: zodResolver(woSchema),
    defaultValues: { title: ticket ? `Perbaikan: ${ticket.title}` : "", wo_type: "corrective", asset_id: ticket?.asset_id ?? "", technician_id: ticket?.technician_id ?? null, instructions: "", scheduled_date: "" },
  });
  const save = useAction((v: WV) => api.post("/maintenance/work-orders", {
    ...v, ticket_id: ticket?.id ?? null, asset_id: v.asset_id || null, instructions: v.instructions || null, scheduled_date: v.scheduled_date || null,
  }), { success: "Work order dibuat", invalidate: [["maintenance"]], onSuccess: (r: any) => { onClose(); nav(`/maintenance/work-orders/${r.id}`); } });
  return (
    <Modal open={open} onClose={onClose} title="Work order baru"
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>Simpan</Button></>}>
      <div className="space-y-3">
        <Field label="Judul" error={formState.errors.title?.message}><Input {...register("title")} /></Field>
        <Field label="Jenis"><Select {...register("wo_type")}><option value="corrective">Korektif</option><option value="preventive">Preventif</option></Select></Field>
        <Field label="Aset"><Select {...register("asset_id")}><option value="">—</option>{assets.data?.items.map((a: any) => <option key={a.id} value={a.id}>{a.asset_tag} · {a.name}</option>)}</Select></Field>
        <Field label="Teknisi"><Controller control={control} name="technician_id" render={({ field }) => <UserSelect value={field.value} onChange={field.onChange} />} /></Field>
        <Field label="Jadwal"><Input type="date" {...register("scheduled_date")} /></Field>
        <Field label="Instruksi kerja"><Textarea {...register("instructions")} /></Field>
      </div>
    </Modal>
  );
}

const schSchema = z.object({
  title: z.string().min(1, "Judul wajib diisi"), asset_id: z.string().min(1, "Pilih aset"), description: z.string().optional(),
  frequency_days: z.string().regex(/^\d+$/, "Angka hari"), next_due_date: z.string().min(1, "Wajib"), technician_id: z.string().nullable(), is_active: z.boolean(),
});
type SV = z.infer<typeof schSchema>;

export function ScheduleForm({ open, onClose, schedule }: { open: boolean; onClose: () => void; schedule?: any }) {
  const assets = useAssets(open);
  const { register, handleSubmit, control, formState } = useForm<SV>({
    resolver: zodResolver(schSchema),
    defaultValues: schedule ? { ...schedule, description: schedule.description ?? "", frequency_days: String(schedule.frequency_days) }
      : { title: "", asset_id: "", description: "", frequency_days: "30", next_due_date: "", technician_id: null, is_active: true },
  });
  const save = useAction((v: SV) => {
    const body = { ...v, frequency_days: Number(v.frequency_days), description: v.description || null };
    return schedule ? api.put(`/maintenance/schedules/${schedule.id}`, body) : api.post("/maintenance/schedules", body);
  }, { success: "Jadwal disimpan", invalidate: [["maintenance"]], onSuccess: onClose });
  return (
    <Modal open={open} onClose={onClose} title={schedule ? "Ubah jadwal preventif" : "Jadwal preventif baru"}
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>Simpan</Button></>}>
      <div className="space-y-3">
        <Field label="Judul" error={formState.errors.title?.message}><Input {...register("title")} /></Field>
        <Field label="Aset" error={formState.errors.asset_id?.message}><Select {...register("asset_id")}><option value="">—</option>{assets.data?.items.map((a: any) => <option key={a.id} value={a.id}>{a.asset_tag} · {a.name}</option>)}</Select></Field>
        <Field label="Interval (hari)" error={formState.errors.frequency_days?.message}><Input type="number" min={1} {...register("frequency_days")} /></Field>
        <Field label="Jatuh tempo berikutnya" error={formState.errors.next_due_date?.message}><Input type="date" {...register("next_due_date")} /></Field>
        <Field label="Teknisi default"><Controller control={control} name="technician_id" render={({ field }) => <UserSelect value={field.value} onChange={field.onChange} />} /></Field>
        <Field label="Deskripsi pekerjaan"><Textarea {...register("description")} /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" {...register("is_active")} /> Aktif</label>
      </div>
    </Modal>
  );
}
