import { Megaphone, Pin, Plus } from "lucide-react";
import { useState } from "react";
import { Pager } from "@/components/DataTable";
import { ReasonDialog } from "@/components/shared";
import { Badge, Button, Card, Empty, Field, Input, Modal, PageHeader, Select, Spinner, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, fromLocalInput, toLocalInput } from "@/lib/format";
import { nameOf, useAction, useMaster, usePaged } from "@/lib/hooks";

function AnnouncementForm({ row, onClose }: { row?: any; onClose: () => void }) {
  const deps = useMaster("departments");
  const zones = useMaster("zones");
  const [v, setV] = useState({ title: row?.title ?? "", body: row?.body ?? "", audience: row?.audience ?? "all", department_id: row?.department_id ?? "", zone_id: row?.zone_id ?? "",
    is_pinned: row?.is_pinned ?? false, publish_at: toLocalInput(row?.publish_at), expires_at: toLocalInput(row?.expires_at) });
  const save = useAction(() => {
    const body = { ...v, department_id: v.audience === "department" ? v.department_id || null : null, zone_id: v.audience === "zone" ? v.zone_id || null : null,
      publish_at: fromLocalInput(v.publish_at), expires_at: fromLocalInput(v.expires_at) };
    return row ? api.put(`/announcements/${row.id}`, body) : api.post("/announcements", body);
  }, { success: "Pengumuman disimpan", invalidate: [["announcements"]], onSuccess: onClose });
  const invalid = !v.title.trim() || !v.body.trim() || (v.audience === "department" && !v.department_id) || (v.audience === "zone" && !v.zone_id);
  return (
    <Modal open onClose={onClose} title={row ? "Ubah pengumuman" : "Pengumuman baru"}
      footer={<><Button variant="secondary" onClick={onClose}>Batal</Button><Button disabled={invalid} loading={save.isPending} onClick={() => save.mutate()}>Simpan</Button></>}>
      <div className="space-y-3">
        <Field label="Judul"><Input value={v.title} onChange={(e) => setV({ ...v, title: e.target.value })} /></Field>
        <Field label="Isi"><Textarea rows={5} value={v.body} onChange={(e) => setV({ ...v, body: e.target.value })} /></Field>
        <Field label="Ditujukan ke"><Select value={v.audience} onChange={(e) => setV({ ...v, audience: e.target.value })}><option value="all">Semua karyawan</option><option value="department">Departemen</option><option value="zone">Zona</option></Select></Field>
        {v.audience === "department" && <Field label="Departemen"><Select value={v.department_id} onChange={(e) => setV({ ...v, department_id: e.target.value })}><option value="">—</option>{deps.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>}
        {v.audience === "zone" && <Field label="Zona"><Select value={v.zone_id} onChange={(e) => setV({ ...v, zone_id: e.target.value })}><option value="">—</option>{zones.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>}
        <Field label="Terbit pada" hint="Kosongkan untuk terbit sekarang"><Input type="datetime-local" value={v.publish_at} onChange={(e) => setV({ ...v, publish_at: e.target.value })} /></Field>
        <Field label="Berakhir pada"><Input type="datetime-local" value={v.expires_at} onChange={(e) => setV({ ...v, expires_at: e.target.value })} /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={v.is_pinned} onChange={(e) => setV({ ...v, is_pinned: e.target.checked })} /> Sematkan di atas</label>
      </div>
    </Modal>
  );
}

export default function Announcements() {
  const { can } = useAuth();
  const manage = can("announcement.manage");
  const deps = useMaster("departments");
  const zones = useMaster("zones");
  const q = usePaged<any>(["announcements"], "/announcements", { include_scheduled: manage });
  const [edit, setEdit] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const remove = useAction((r: string) => api.del(`/announcements/${del.id}`, r), { success: "Pengumuman dihapus", invalidate: [["announcements"]], onSuccess: () => setDel(null) });
  const [now] = useState(() => Date.now());
  return (
    <div>
      <PageHeader title="Pengumuman" subtitle="Informasi resmi untuk karyawan, departemen atau zona"
        actions={manage && <Button icon={<Plus className="size-4" />} onClick={() => setEdit("new")}>Pengumuman</Button>} />
      {q.isLoading ? <Spinner /> : !q.data?.items.length ? <Card><Empty text="Belum ada pengumuman" icon={<Megaphone className="size-8" />} /></Card> : (
        <div className="space-y-3">
          {q.data.items.map((a: any) => {
            const scheduled = new Date(a.publish_at).getTime() > now;
            return (
              <Card key={a.id}>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="flex items-center gap-2 font-bold">{a.is_pinned && <Pin className="size-4 text-brand-600" />}{a.title}</h3>
                    <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                      {a.author_name} · {fmtDateTime(a.publish_at)}
                      <Badge tone="slate">{a.audience === "all" ? "Semua" : a.audience === "department" ? nameOf(deps.data, a.department_id) : nameOf(zones.data, a.zone_id)}</Badge>
                      {scheduled && <Badge tone="amber">Terjadwal</Badge>}
                      {a.expires_at && <span>berakhir {fmtDateTime(a.expires_at)}</span>}
                    </div>
                  </div>
                  {manage && <div className="flex gap-1"><Button size="sm" variant="ghost" onClick={() => setEdit(a)}>Ubah</Button><Button size="sm" variant="ghost" onClick={() => setDel(a)}>Hapus</Button></div>}
                </div>
                <p className="mt-3 text-sm whitespace-pre-wrap">{a.body}</p>
              </Card>
            );
          })}
          <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />
        </div>
      )}
      {edit && <AnnouncementForm row={edit === "new" ? undefined : edit} onClose={() => setEdit(null)} />}
      <ReasonDialog open={!!del} onClose={() => setDel(null)} title="Hapus pengumuman" danger requireReason confirmLabel="Hapus" loading={remove.isPending} onConfirm={(r) => remove.mutate(r)} />
    </div>
  );
}
