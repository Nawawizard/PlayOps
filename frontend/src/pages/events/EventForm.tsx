import { zodResolver } from "@hookform/resolvers/zod";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";
import { UserSelect } from "@/components/shared";
import { Button, Field, Input, Modal, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { fromLocalInput, toLocalInput } from "@/lib/format";
import { useAction, useMaster } from "@/lib/hooks";
import type { EventT } from "@/lib/types";

const schema = z.object({
  name: z.string().min(1, "Nama event wajib diisi").max(200),
  event_type_id: z.string().optional(),
  description: z.string().optional(),
  zone_id: z.string().optional(),
  department_id: z.string().optional(),
  venue: z.string().optional(),
  start_at: z.string().min(1, "Wajib diisi"),
  end_at: z.string().min(1, "Wajib diisi"),
  pic_user_id: z.string().nullable().optional(),
  expected_visitors: z.string().optional(),
}).refine((v) => !v.start_at || !v.end_at || v.end_at >= v.start_at, { message: "Selesai harus setelah mulai", path: ["end_at"] });
type V = z.infer<typeof schema>;

export function EventForm({ open, onClose, ev, onSaved }: { open: boolean; onClose: () => void; ev?: EventT; onSaved?: (e: EventT) => void }) {
  const types = useMaster("event-types");
  const zones = useMaster("zones");
  const depts = useMaster("departments");
  const { register, handleSubmit, control, formState } = useForm<V>({
    resolver: zodResolver(schema),
    values: {
      name: ev?.name ?? "", event_type_id: ev?.event_type_id ?? "", description: ev?.description ?? "", zone_id: ev?.zone_id ?? "",
      department_id: ev?.department_id ?? "", venue: ev?.venue ?? "", start_at: toLocalInput(ev?.start_at), end_at: toLocalInput(ev?.end_at),
      pic_user_id: ev?.pic_user_id ?? null, expected_visitors: ev?.expected_visitors?.toString() ?? "",
    },
  });
  const save = useAction((v: V) => {
    const body = {
      ...v, event_type_id: v.event_type_id || null, zone_id: v.zone_id || null, department_id: v.department_id || null,
      description: v.description || null, venue: v.venue || null, start_at: fromLocalInput(v.start_at), end_at: fromLocalInput(v.end_at),
      pic_user_id: v.pic_user_id || null, expected_visitors: v.expected_visitors ? Number(v.expected_visitors) : null,
    };
    return ev ? api.patch<EventT>(`/events/${ev.id}`, body) : api.post<EventT>("/events", body);
  }, { success: ev ? "Event diperbarui" : "Event dibuat", invalidate: [["events"], ["dashboard"]], onSuccess: (e) => { onSaved?.(e); onClose(); } });
  return (
    <Modal open={open} onClose={onClose} title={ev ? "Ubah Event" : "Event Baru"} wide
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>Simpan</Button></>}>
      <form className="grid grid-cols-1 gap-3 sm:grid-cols-2" onSubmit={(e) => e.preventDefault()}>
        <Field label="Nama event" error={formState.errors.name?.message} className="sm:col-span-2"><Input {...register("name")} /></Field>
        <Field label="Jenis event"><Select {...register("event_type_id")}><option value="">—</option>{types.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></Field>
        <Field label="PIC"><Controller control={control} name="pic_user_id" render={({ field }) => <UserSelect value={field.value} onChange={field.onChange} />} /></Field>
        <Field label="Mulai" error={formState.errors.start_at?.message}><Input type="datetime-local" {...register("start_at")} /></Field>
        <Field label="Selesai" error={formState.errors.end_at?.message}><Input type="datetime-local" {...register("end_at")} /></Field>
        <Field label="Zona"><Select {...register("zone_id")}><option value="">—</option>{zones.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></Field>
        <Field label="Departemen penanggung jawab"><Select {...register("department_id")}><option value="">—</option>{depts.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></Field>
        <Field label="Lokasi / venue"><Input {...register("venue")} /></Field>
        <Field label="Target pengunjung"><Input type="number" min={0} inputMode="numeric" {...register("expected_visitors")} /></Field>
        <Field label="Deskripsi" className="sm:col-span-2"><Textarea {...register("description")} /></Field>
      </form>
    </Modal>
  );
}
