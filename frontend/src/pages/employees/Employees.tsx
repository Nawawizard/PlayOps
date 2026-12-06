import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { DataTable, FilterBar, Pager } from "@/components/DataTable";
import { AuditHistory, ReasonDialog } from "@/components/shared";
import { Badge, Button, Card, Field, Input, KV, Modal, PageHeader, Select, StatusBadge, Tabs, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtDateTime, label, LABELS } from "@/lib/format";
import { useAction, useMaster, usePaged } from "@/lib/hooks";

const useRoles = () => useQuery({ queryKey: ["roles"], queryFn: () => api.get<any[]>("/roles") });

const empSchema = z.object({
  employee_code: z.string().min(1, "Wajib").max(30), full_name: z.string().min(1, "Wajib").max(150), email: z.email("Email tidak valid"),
  phone: z.string().optional(), department_id: z.string(), position_id: z.string(), role_id: z.string().min(1, "Pilih role"),
  zone_ids: z.array(z.string()), join_date: z.string().optional(), password: z.string().optional(),
});
type EV = z.infer<typeof empSchema>;

function EmployeeForm({ user, onClose }: { user?: any; onClose: () => void }) {
  const roles = useRoles();
  const deps = useMaster("departments");
  const pos = useMaster("positions");
  const zones = useMaster("zones");
  const { register, handleSubmit, formState, watch, setValue, setError } = useForm<EV>({
    resolver: zodResolver(empSchema),
    defaultValues: user ? {
      employee_code: user.employee_code, full_name: user.full_name, email: user.email, phone: user.phone ?? "", department_id: user.department?.id ?? "",
      position_id: user.position?.id ?? "", role_id: user.role.id, zone_ids: user.zones.map((z: any) => z.id), join_date: user.join_date?.slice(0, 10) ?? "",
    } : { employee_code: "", full_name: "", email: "", phone: "", department_id: "", position_id: "", role_id: "", zone_ids: [], join_date: "", password: "" },
  });
  const zoneIds = watch("zone_ids");
  const save = useAction((v: EV) => {
    const body: any = { ...v, phone: v.phone || null, department_id: v.department_id || null, position_id: v.position_id || null, join_date: v.join_date ? `${v.join_date}T00:00:00` : null };
    if (user) { delete body.password; return api.patch(`/users/${user.id}`, body); }
    return api.post("/users", body);
  }, { success: "Data karyawan disimpan", invalidate: [["users"], ["users-lookup"]], onSuccess: onClose });
  const submit = handleSubmit((v) => {
    if (!user && (v.password ?? "").length < 10) { setError("password", { message: "Minimal 10 karakter" }); return; }
    save.mutate(v);
  });
  return (
    <Modal open onClose={onClose} title={user ? "Ubah karyawan" : "Karyawan baru"}
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button loading={save.isPending} onClick={submit}>Simpan</Button></>}>
      <div className="space-y-3">
        <Field label="Kode karyawan" error={formState.errors.employee_code?.message}><Input {...register("employee_code")} /></Field>
        <Field label="Nama lengkap" error={formState.errors.full_name?.message}><Input {...register("full_name")} /></Field>
        <Field label="Email" error={formState.errors.email?.message}><Input type="email" autoComplete="off" {...register("email")} /></Field>
        <Field label="Telepon"><Input type="tel" {...register("phone")} /></Field>
        <Field label="Departemen"><Select {...register("department_id")}><option value="">—</option>{deps.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        <Field label="Jabatan"><Select {...register("position_id")}><option value="">—</option>{pos.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        <Field label="Role" error={formState.errors.role_id?.message}><Select {...register("role_id")}><option value="">—</option>{roles.data?.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</Select></Field>
        <Field label="Zona kerja">
          <div className="flex flex-wrap gap-2">
            {zones.data?.map((z) => {
              const on = zoneIds.includes(z.id);
              return <button type="button" key={z.id} onClick={() => setValue("zone_ids", on ? zoneIds.filter((x) => x !== z.id) : [...zoneIds, z.id])}
                className={`rounded-full border px-3 py-1 text-xs font-semibold ${on ? "border-brand-600 bg-brand-50 text-brand-700" : "border-slate-200 text-slate-600"}`}>{z.name}</button>;
            })}
          </div>
        </Field>
        <Field label="Tanggal bergabung"><Input type="date" {...register("join_date")} /></Field>
        {!user && <Field label="Password awal" hint="Karyawan wajib mengganti password saat login pertama" error={formState.errors.password?.message}><Input type="password" autoComplete="new-password" {...register("password")} /></Field>}
      </div>
    </Modal>
  );
}

function EmployeeDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { can, user: me } = useAuth();
  const nav = useNavigate();
  const { data: u } = useQuery({ queryKey: ["users", id], queryFn: () => api.get<any>(`/users/${id}`) });
  const sessions = useQuery({ queryKey: ["users", id, "sessions"], queryFn: () => api.get<any[]>(`/users/${id}/sessions`), enabled: can("users.manage") });
  const [edit, setEdit] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [pwOpen, setPwOpen] = useState(false);
  const [pw, setPw] = useState("");
  const inv = [["users"]];
  const changeStatus = useAction((reason: string) => api.post(`/users/${id}/status`, { status, reason }), { success: "Status akun diperbarui", invalidate: inv, onSuccess: () => setStatus(null) });
  const reset = useAction(() => api.post(`/users/${id}/reset-password`, { new_password: pw }), { success: "Password direset; sesi lama dicabut", invalidate: inv, onSuccess: () => { setPwOpen(false); setPw(""); } });
  if (!u) return null;
  const manage = can("users.manage") && u.id !== me?.id;
  return (
    <Modal open onClose={onClose} title={u.full_name} wide>
      <div className="mb-4 flex flex-wrap gap-2">
        {can("users.manage") && <Button size="sm" variant="secondary" onClick={() => setEdit(true)}>Ubah data</Button>}
        {manage && u.status !== "active" && <Button size="sm" variant="secondary" onClick={() => setStatus("active")}>Aktifkan</Button>}
        {manage && u.status === "active" && <Button size="sm" variant="secondary" onClick={() => setStatus("suspended")}>Tangguhkan</Button>}
        {manage && u.status !== "inactive" && <Button size="sm" variant="danger" onClick={() => setStatus("inactive")}>Nonaktifkan</Button>}
        {manage && <Button size="sm" variant="secondary" onClick={() => setPwOpen(true)}>Reset password</Button>}
        {can("audit.read") && <Button size="sm" variant="ghost" onClick={() => nav(`/audit?actor=${u.id}`)}>Aktivitas karyawan</Button>}
      </div>
      <KV items={[["Kode", u.employee_code], ["Email", u.email], ["Telepon", u.phone ?? "—"], ["Departemen", u.department?.name ?? "—"], ["Jabatan", u.position?.name ?? "—"],
        ["Role", u.role.name], ["Zona", u.zones.map((z: any) => z.name).join(", ") || "—"], ["Status", <StatusBadge key="s" value={u.status} text={label("user", u.status)} />],
        ["Bergabung", fmtDate(u.join_date)], ["Login terakhir", fmtDateTime(u.last_login_at)]]} />
      {sessions.data && <>
        <h4 className="mt-5 mb-2 text-sm font-bold">Sesi login</h4>
        <ul className="space-y-1 text-xs text-slate-600">
          {sessions.data.slice(0, 8).map((s) => <li key={s.id}>{fmtDateTime(s.created_at)} · {s.ip_address ?? "—"} · {s.revoked_at ? "dicabut" : "aktif"} · <span className="text-slate-400">{s.user_agent?.slice(0, 60)}</span></li>)}
        </ul>
      </>}
      <h4 className="mt-5 mb-2 text-sm font-bold">Riwayat perubahan</h4>
      <AuditHistory entityType="users" entityId={u.id} />
      {edit && <EmployeeForm user={u} onClose={() => setEdit(false)} />}
      <ReasonDialog open={!!status} onClose={() => setStatus(null)} title={`Ubah status menjadi ${status ? label("user", status) : ""}`} requireReason danger={status !== "active"}
        loading={changeStatus.isPending} onConfirm={(r) => changeStatus.mutate(r)} />
      <Modal open={pwOpen} onClose={() => setPwOpen(false)} title="Reset password"
        footer={<><Button variant="secondary" onClick={() => setPwOpen(false)}>Batal</Button><Button disabled={pw.length < 10} loading={reset.isPending} onClick={() => reset.mutate()}>Reset</Button></>}>
        <Field label="Password sementara" hint="Minimal 10 karakter. Karyawan wajib menggantinya saat login."><Input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
      </Modal>
    </Modal>
  );
}

function Staff() {
  const { can } = useAuth();
  const [sp, setSp] = useSearchParams();
  const deps = useMaster("departments");
  const roles = useRoles();
  const [f, setF] = useState({ q: "", department_id: "", role_id: "", status: "active" });
  const [creating, setCreating] = useState(false);
  const q = usePaged<any>(["users"], "/users", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  const sel = sp.get("id");
  return (
    <>
      <FilterBar>
        <Input placeholder="Cari nama / kode / email" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <Select value={f.department_id} onChange={(e) => set("department_id", e.target.value)}><option value="">Semua departemen</option>{deps.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select>
        <Select value={f.role_id} onChange={(e) => set("role_id", e.target.value)}><option value="">Semua role</option>{roles.data?.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</Select>
        <Select value={f.status} onChange={(e) => set("status", e.target.value)}><option value="">Semua status</option>{Object.entries(LABELS.user).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        {can("users.manage") && <Button icon={<Plus className="size-4" />} onClick={() => setCreating(true)}>Karyawan</Button>}
      </FilterBar>
      <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={(r) => setSp({ id: r.id })} columns={[
        { key: "n", header: "Nama", primary: true, render: (r) => <div><div className="font-semibold">{r.full_name}</div><div className="text-xs text-slate-500">{r.employee_code} · {r.email}</div></div> },
        { key: "d", header: "Departemen", render: (r) => r.department?.name ?? "—" },
        { key: "p", header: "Jabatan", hideOnMobile: true, render: (r) => r.position?.name ?? "—" },
        { key: "r", header: "Role", render: (r) => r.role.name },
        { key: "z", header: "Zona", hideOnMobile: true, render: (r) => r.zones.map((z: any) => z.name).join(", ") || "—" },
        { key: "s", header: "Status", render: (r) => <StatusBadge value={r.status} text={label("user", r.status)} /> },
      ]} />
      {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      {creating && <EmployeeForm onClose={() => setCreating(false)} />}
      {sel && <EmployeeDetail id={sel} onClose={() => setSp({})} />}
    </>
  );
}

function RoleEditor({ role, onClose }: { role?: any; onClose: () => void }) {
  const cat = useQuery({ queryKey: ["perm-catalogue"], queryFn: () => api.get<Record<string, { code: string; description: string }[]>>("/users-meta/permission-catalogue") });
  const [form, setForm] = useState({ code: role?.code ?? "", name: role?.name ?? "", description: role?.description ?? "", data_scope: role?.data_scope ?? "own",
    permission_codes: (role?.permissions ?? []).map((p: any) => p.code) as string[] });
  const locked = role?.code === "manager";
  const save = useAction((reason: string) => role
    ? api.patch(`/roles/${role.id}`, { name: form.name, description: form.description || null, data_scope: form.data_scope, permission_codes: form.permission_codes }, reason)
    : api.post("/roles", { ...form, description: form.description || null }, reason), { success: "Role disimpan", invalidate: [["roles"]], onSuccess: onClose });
  const [confirm, setConfirm] = useState(false);
  const toggle = (c: string) => setForm((f) => ({ ...f, permission_codes: f.permission_codes.includes(c) ? f.permission_codes.filter((x) => x !== c) : [...f.permission_codes, c] }));
  return (
    <Modal open onClose={onClose} title={role ? `Role: ${role.name}` : "Role baru"} wide
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button>{!locked && <Button onClick={() => setConfirm(true)}>Simpan</Button>}</>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Kode"><Input value={form.code} disabled={!!role} onChange={(e) => setForm({ ...form, code: e.target.value })} /></Field>
        <Field label="Nama"><Input value={form.name} disabled={locked} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="Cakupan data"><Select value={form.data_scope} disabled={locked} onChange={(e) => setForm({ ...form, data_scope: e.target.value })}>{Object.entries(LABELS.scope).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Deskripsi"><Textarea rows={1} value={form.description} disabled={locked} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
      </div>
      {locked && <p className="mt-2 text-xs text-amber-700">Role Manager selalu memiliki seluruh permission dan tidak dapat dikurangi.</p>}
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        {Object.entries(cat.data ?? {}).map(([mod, perms]) => (
          <div key={mod} className="rounded-lg border border-slate-200 p-3">
            <div className="mb-2 text-xs font-bold text-slate-500 uppercase">{mod}</div>
            {perms.map((p) => (
              <label key={p.code} className="flex items-start gap-2 py-1 text-sm">
                <input type="checkbox" className="mt-1" disabled={locked} checked={locked || form.permission_codes.includes(p.code)} onChange={() => toggle(p.code)} />
                <span><span className="font-mono text-xs text-slate-500">{p.code}</span><br />{p.description}</span>
              </label>
            ))}
          </div>
        ))}
      </div>
      <ReasonDialog open={confirm} onClose={() => setConfirm(false)} title="Simpan perubahan role" message="Perubahan hak akses dicatat di audit trail." requireReason loading={save.isPending} onConfirm={(r) => save.mutate(r)} />
    </Modal>
  );
}

function Roles() {
  const { can } = useAuth();
  const roles = useRoles();
  const [edit, setEdit] = useState<any>(null);
  return (
    <>
      <DataTable rows={roles.data} loading={roles.isLoading} onRowClick={can("roles.manage") ? (r) => setEdit(r) : undefined} columns={[
        { key: "n", header: "Role", primary: true, render: (r) => <div><div className="font-semibold">{r.name}</div><div className="text-xs text-slate-500">{r.code}{r.is_system ? " · sistem" : ""}</div></div> },
        { key: "s", header: "Cakupan data", render: (r) => label("scope", r.data_scope) },
        { key: "p", header: "Permission", render: (r) => <Badge tone="blue">{r.permissions.length}</Badge> },
      ]} />
      {can("roles.manage") && <Button className="mt-3" size="sm" variant="secondary" icon={<Plus className="size-4" />} onClick={() => setEdit("new")}>Role baru</Button>}
      {edit && <RoleEditor role={edit === "new" ? undefined : edit} onClose={() => setEdit(null)} />}
    </>
  );
}

export default function Employees() {
  const [tab, setTab] = useState("staff");
  return (
    <div>
      <PageHeader title="Karyawan" subtitle="Data karyawan, jabatan, departemen, zona, role dan status akun" />
      <Card>
        <Tabs value={tab} onChange={setTab} tabs={[{ key: "staff", label: "Karyawan" }, { key: "roles", label: "Role & permission" }]} />
        {tab === "staff" ? <Staff /> : <Roles />}
      </Card>
    </div>
  );
}
