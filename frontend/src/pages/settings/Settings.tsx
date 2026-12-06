import { Plus } from "lucide-react";
import { useState } from "react";
import { DataTable } from "@/components/DataTable";
import { ReasonDialog, UserSelect } from "@/components/shared";
import { Badge, Button, Card, Field, Input, Modal, PageHeader, Select, StatusBadge, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useMaster, useUsers, nameOf } from "@/lib/hooks";

type FieldDef = { key: string; label: string; type: "text" | "textarea" | "number" | "color" | "user" | "select" | "ref"; options?: [string, string][]; ref?: string; required?: boolean };

const BASE: FieldDef[] = [{ key: "code", label: "Kode", type: "text", required: true }, { key: "name", label: "Nama", type: "text", required: true }];
const DESC: FieldDef = { key: "description", label: "Deskripsi", type: "textarea" };
const MODULES: [string, string][] = [["task", "Tugas"], ["event", "Event"], ["maintenance", "Maintenance"], ["work_order", "Work order"], ["operational_report", "Laporan operasional"]];
const CATEGORIES: [string, string][] = [["open", "Terbuka"], ["in_progress", "Berjalan"], ["on_hold", "Tertunda"], ["done", "Selesai"], ["cancelled", "Batal"]];

const SECTIONS: { path: string; title: string; fields: FieldDef[] }[] = [
  { path: "departments", title: "Departemen", fields: [...BASE, DESC, { key: "head_user_id", label: "Kepala departemen", type: "user" }] },
  { path: "positions", title: "Jabatan", fields: [...BASE, { key: "department_id", label: "Departemen", type: "ref", ref: "departments" }, { key: "level", label: "Level", type: "number" }] },
  { path: "zones", title: "Zona", fields: [...BASE, DESC, { key: "supervisor_user_id", label: "Supervisor zona", type: "user" }] },
  { path: "item-categories", title: "Kategori barang", fields: [...BASE, DESC] },
  { path: "units", title: "Satuan", fields: BASE },
  { path: "storage-locations", title: "Lokasi penyimpanan", fields: [...BASE, { key: "zone_id", label: "Zona", type: "ref", ref: "zones" }, DESC] },
  { path: "event-types", title: "Jenis event", fields: [...BASE, DESC] },
  { path: "task-types", title: "Jenis tugas", fields: [...BASE, DESC] },
  { path: "priorities", title: "Prioritas", fields: [...BASE, { key: "level", label: "Level (makin tinggi makin penting)", type: "number" }, { key: "color", label: "Warna", type: "color" }] },
  { path: "statuses", title: "Status", fields: [{ key: "module", label: "Modul", type: "select", options: MODULES, required: true }, { key: "code", label: "Kode", type: "text", required: true },
    { key: "name", label: "Nama", type: "text", required: true }, { key: "category", label: "Kategori", type: "select", options: CATEGORIES, required: true },
    { key: "color", label: "Warna", type: "color" }, { key: "sort_order", label: "Urutan", type: "number" }] },
];

function RefSelect({ path, value, onChange }: { path: string; value: string; onChange: (v: string) => void }) {
  const q = useMaster(path);
  return <Select value={value} onChange={(e) => onChange(e.target.value)}><option value="">—</option>{q.data?.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>;
}

function MasterForm({ section, row, onClose }: { section: (typeof SECTIONS)[number]; row?: any; onClose: () => void }) {
  const init: Record<string, any> = { is_active: true };
  section.fields.forEach((f) => { init[f.key] = row?.[f.key] ?? (f.type === "number" ? 0 : f.type === "color" ? "#64748b" : f.type === "select" ? f.options![0][0] : ""); });
  if (section.path === "statuses") init.is_default = row?.is_default ?? false;
  if (row) init.is_active = row.is_active;
  const [v, setV] = useState<Record<string, any>>(init);
  const [confirm, setConfirm] = useState(false);
  const sys = row?.is_system;
  const save = useAction((reason: string) => {
    const body: Record<string, any> = { ...v };
    section.fields.forEach((f) => {
      if (["user", "ref", "textarea"].includes(f.type) && body[f.key] === "") body[f.key] = null;
      if (f.type === "number") body[f.key] = Number(body[f.key] || 0);
    });
    return row ? api.put(`/master/${section.path}/${row.id}`, body, reason) : api.post(`/master/${section.path}`, body, reason);
  }, { success: "Master data disimpan", invalidate: [["master"]], onSuccess: onClose });
  const missing = section.fields.some((f) => f.required && !String(v[f.key] ?? "").trim());
  return (
    <Modal open onClose={onClose} title={`${row ? "Ubah" : "Tambah"} ${section.title.toLowerCase()}`}
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button disabled={missing} onClick={() => row ? setConfirm(true) : save.mutate("")} loading={save.isPending}>Simpan</Button></>}>
      <div className="space-y-3">
        {sys && <p className="rounded-lg bg-amber-50 p-2 text-xs text-amber-800">Status sistem: kode dan modul dipakai oleh alur kerja sehingga tidak dapat diubah; nama dan warna boleh diubah.</p>}
        {section.fields.map((f) => {
          const set = (x: any) => setV((s) => ({ ...s, [f.key]: x }));
          const locked = sys && ["code", "module", "category"].includes(f.key);
          return (
            <Field key={f.key} label={f.label}>
              {f.type === "textarea" ? <Textarea value={v[f.key] ?? ""} onChange={(e) => set(e.target.value)} />
                : f.type === "user" ? <UserSelect value={v[f.key] || null} onChange={(x) => set(x ?? "")} />
                : f.type === "ref" ? <RefSelect path={f.ref!} value={v[f.key] ?? ""} onChange={set} />
                : f.type === "select" ? <Select value={v[f.key]} disabled={locked} onChange={(e) => set(e.target.value)}>{f.options!.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
                : f.type === "color" ? <div className="flex items-center gap-2"><input type="color" value={v[f.key]} onChange={(e) => set(e.target.value)} className="h-10 w-14 rounded border border-slate-200" /><Input value={v[f.key]} onChange={(e) => set(e.target.value)} /></div>
                : <Input type={f.type === "number" ? "number" : "text"} value={v[f.key] ?? ""} disabled={locked || (!!row && f.key === "code" && section.path === "statuses")} onChange={(e) => set(e.target.value)} />}
            </Field>
          );
        })}
        {section.path === "statuses" && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!v.is_default} onChange={(e) => setV({ ...v, is_default: e.target.checked })} /> Status awal default</label>}
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!v.is_active} onChange={(e) => setV({ ...v, is_active: e.target.checked })} /> Aktif</label>
      </div>
      <ReasonDialog open={confirm} onClose={() => setConfirm(false)} title="Simpan perubahan" message="Perubahan master data dicatat di audit trail." loading={save.isPending} onConfirm={(r) => save.mutate(r)} />
    </Modal>
  );
}

function Section({ section }: { section: (typeof SECTIONS)[number] }) {
  const { can } = useAuth();
  const q = useMaster(section.path, true);
  const users = useUsers();
  const [edit, setEdit] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const remove = useAction((reason: string) => api.del(`/master/${section.path}/${del.id}`, reason), { success: "Data dihapus / dinonaktifkan", invalidate: [["master"]], onSuccess: () => setDel(null) });
  const manage = can("master.manage");
  const extra = section.fields.filter((f) => !["code", "name", "description"].includes(f.key)).slice(0, 2);
  return (
    <Card title={section.title} actions={manage && <Button size="sm" icon={<Plus className="size-4" />} onClick={() => setEdit("new")}>Tambah</Button>}>
      <DataTable rows={q.data} loading={q.isLoading} onRowClick={manage ? (r) => setEdit(r) : undefined} columns={[
        { key: "n", header: "Nama", primary: true, render: (r: any) => <div className="flex items-center gap-2">{r.color && <span className="size-3 rounded-full" style={{ background: r.color }} />}<span className="font-semibold">{r.name}</span><span className="text-xs text-slate-500">{r.code}</span>{r.is_system && <Badge tone="slate">sistem</Badge>}</div> },
        ...extra.map((f) => ({ key: f.key, header: f.label, render: (r: any) => f.type === "user" ? nameOf(users.data, r[f.key]) : f.type === "select" ? (f.options!.find((o) => o[0] === r[f.key])?.[1] ?? r[f.key]) : f.type === "ref" ? <RefName path={f.ref!} id={r[f.key]} /> : String(r[f.key] ?? "—") })),
        { key: "a", header: "Status", render: (r: any) => <StatusBadge value={r.is_active ? "active" : "inactive"} text={r.is_active ? "Aktif" : "Nonaktif"} /> },
        { key: "x", header: "", render: (r: any) => manage && !r.is_system && r.is_active ? <Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); setDel(r); }}>Hapus</Button> : null },
      ]} />
      {edit && <MasterForm section={section} row={edit === "new" ? undefined : edit} onClose={() => setEdit(null)} />}
      <ReasonDialog open={!!del} onClose={() => setDel(null)} title={`Hapus ${del?.name ?? ""}`} danger requireReason confirmLabel="Hapus"
        message="Jika data sudah dipakai, data akan dinonaktifkan (bukan dihapus) agar histori tetap utuh." loading={remove.isPending} onConfirm={(r) => remove.mutate(r)} />
    </Card>
  );
}

function RefName({ path, id }: { path: string; id: string | null }) {
  const q = useMaster(path, true);
  return <>{nameOf(q.data, id)}</>;
}

export default function Settings() {
  const [sel, setSel] = useState(SECTIONS[0].path);
  const section = SECTIONS.find((s) => s.path === sel)!;
  return (
    <div>
      <PageHeader title="Pengaturan & Master Data" subtitle="Semua data referensi dikelola dari sini — tidak ada master data yang ditanam di kode" />
      <div className="grid gap-5 lg:grid-cols-[220px_1fr]">
        <nav className="flex gap-1 overflow-x-auto lg:flex-col">
          {SECTIONS.map((s) => (
            <button key={s.path} onClick={() => setSel(s.path)}
              className={`rounded-lg px-3 py-2 text-left text-sm font-semibold whitespace-nowrap ${sel === s.path ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-100"}`}>{s.title}</button>
          ))}
        </nav>
        <Section key={section.path} section={section} />
      </div>
    </div>
  );
}
