import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";
import { UserMultiSelect } from "@/components/shared";
import { Button, Field, Input, Modal, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { fromLocalInput, toLocalInput } from "@/lib/format";
import { useAction, useMaster, usePriorities } from "@/lib/hooks";
import type { Task } from "@/lib/types";

const schema = z.object({
  title: z.string().min(1, "Judul wajib diisi").max(200),
  description: z.string().optional(),
  task_type_id: z.string().optional(),
  priority_id: z.string().optional(),
  department_id: z.string().optional(),
  zone_id: z.string().optional(),
  start_at: z.string().optional(),
  due_at: z.string().optional(),
  assignee_ids: z.array(z.string()),
  watcher_ids: z.array(z.string()),
  requires_review: z.boolean(),
});
type V = z.infer<typeof schema>;

export function TaskForm({ open, onClose, task, defaults, onSaved }: {
  open: boolean; onClose: () => void; task?: Task; defaults?: { event_id?: string; zone_id?: string | null; maintenance_ticket_id?: string }; onSaved?: (t: Task) => void;
}) {
  const types = useMaster("task-types");
  const prios = usePriorities();
  const depts = useMaster("departments");
  const zones = useMaster("zones");
  const [checklist, setChecklist] = useState("");
  const { register, handleSubmit, control, formState } = useForm<V>({
    resolver: zodResolver(schema),
    values: {
      title: task?.title ?? "", description: task?.description ?? "", task_type_id: task?.task_type?.id ?? "",
      priority_id: task?.priority?.id ?? prios.data?.find((p) => p.code === "medium")?.id ?? "",
      department_id: task?.department_id ?? "", zone_id: task?.zone_id ?? defaults?.zone_id ?? "",
      start_at: toLocalInput(task?.start_at), due_at: toLocalInput(task?.due_at), assignee_ids: task?.assignees.map((a) => a.id) ?? [],
      watcher_ids: task?.watchers.map((w) => w.id) ?? [], requires_review: task?.requires_review ?? false,
    },
  });
  const save = useAction((v: V) => {
    const body: any = {
      title: v.title, description: v.description || null, task_type_id: v.task_type_id || null, priority_id: v.priority_id || null,
      department_id: v.department_id || null, zone_id: v.zone_id || null, start_at: fromLocalInput(v.start_at), due_at: fromLocalInput(v.due_at),
      requires_review: v.requires_review,
    };
    if (task) return api.patch<Task>(`/tasks/${task.id}`, body);
    return api.post<Task>("/tasks", { ...body, ...defaults, assignee_ids: v.assignee_ids, watcher_ids: v.watcher_ids, checklist: checklist.split("\n").map((s) => s.trim()).filter(Boolean) });
  }, { success: task ? "Tugas diperbarui" : "Tugas dibuat", invalidate: [["tasks"], ["dashboard"]], onSuccess: (t) => { onSaved?.(t); onClose(); } });
  return (
    <Modal open={open} onClose={onClose} title={task ? "Ubah Tugas" : "Tugas Baru"} wide
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>Simpan</Button></>}>
      <form className="grid grid-cols-1 gap-3 sm:grid-cols-2" onSubmit={(e) => e.preventDefault()}>
        <Field label="Judul tugas" error={formState.errors.title?.message} className="sm:col-span-2"><Input {...register("title")} /></Field>
        <Field label="Deskripsi" className="sm:col-span-2"><Textarea {...register("description")} /></Field>
        <Field label="Jenis tugas"><Select {...register("task_type_id")}><option value="">—</option>{types.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></Field>
        <Field label="Prioritas"><Select {...register("priority_id")}><option value="">—</option>{prios.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
        <Field label="Mulai"><Input type="datetime-local" {...register("start_at")} /></Field>
        <Field label="Deadline"><Input type="datetime-local" {...register("due_at")} /></Field>
        <Field label="Departemen"><Select {...register("department_id")}><option value="">—</option>{depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        <Field label="Zona"><Select {...register("zone_id")}><option value="">—</option>{zones.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        <label className="flex items-start gap-2 text-sm sm:col-span-2">
          <input type="checkbox" className="mt-0.5 size-4 accent-brand-600" {...register("requires_review")} />
          <span><b>Perlu review sebelum selesai</b><br /><span className="text-slate-500">Penerima tugas mengirim ke "Menunggu Review"; pembuat tugas atau atasan yang menyetujui.</span></span>
        </label>
        {!task && (
          <>
            <Field label="Ditugaskan kepada" className="sm:col-span-2">
              <Controller control={control} name="assignee_ids" render={({ field }) => <UserMultiSelect value={field.value} onChange={field.onChange} />} />
            </Field>
            <Field label="Bagikan kepada (dapat melihat, tidak mengerjakan)" className="sm:col-span-2">
              <Controller control={control} name="watcher_ids" render={({ field }) => <UserMultiSelect value={field.value} onChange={field.onChange} />} />
            </Field>
            <Field label="Checklist (satu per baris)" className="sm:col-span-2"><Textarea value={checklist} onChange={(e) => setChecklist(e.target.value)} placeholder={"Cek rem\nCek sabuk pengaman"} /></Field>
          </>
        )}
      </form>
    </Modal>
  );
}
