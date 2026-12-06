import { Plus } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { DataTable, FilterBar, Pager } from "@/components/DataTable";
import { Badge, Button, Card, Input, PageHeader, Select, StatusBadge } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, label, LABELS } from "@/lib/format";
import { nameOf, useMaster, usePaged } from "@/lib/hooks";
import type { EventT } from "@/lib/types";
import { EventForm } from "./EventForm";

export default function EventList() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const [f, setF] = useState({ q: "", status: sp.get("status") ?? "", event_type_id: "", zone_id: "", mine: false, upcoming: false, archived: false });
  const [creating, setCreating] = useState(false);
  const types = useMaster("event-types");
  const zones = useMaster("zones");
  const q = usePaged<EventT>(["events"], "/events", f);
  const set = (k: string, v: unknown) => { setF((x) => ({ ...x, [k]: v })); q.setPage(1); };
  return (
    <div>
      <PageHeader title="Event" subtitle="Perencanaan, persiapan dan pelaksanaan event"
        actions={can("event.create") && <Button icon={<Plus className="size-4" />} onClick={() => setCreating(true)}>Event baru</Button>} />
      <Card>
        <FilterBar>
          <Input placeholder="Cari nama / kode" value={f.q} onChange={(e) => set("q", e.target.value)} />
          <Select value={f.status} onChange={(e) => set("status", e.target.value)}><option value="">Semua status</option>{Object.entries(LABELS.event).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
          <Select value={f.event_type_id} onChange={(e) => set("event_type_id", e.target.value)}><option value="">Semua jenis</option>{types.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select>
          <Select value={f.zone_id} onChange={(e) => set("zone_id", e.target.value)}><option value="">Semua zona</option>{zones.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select>
          <div className="flex gap-3 text-sm sm:w-auto!">
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.upcoming} onChange={(e) => set("upcoming", e.target.checked)} />Mendatang</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.mine} onChange={(e) => set("mine", e.target.checked)} />Tim saya</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.archived} onChange={(e) => set("archived", e.target.checked)} />Arsip</label>
          </div>
        </FilterBar>
        <DataTable rows={q.data?.items} loading={q.isLoading} onRowClick={(e) => nav(`/events/${e.id}`)} columns={[
          { key: "name", header: "Event", primary: true, render: (e) => <div><div className="font-semibold">{e.name}</div><div className="text-xs text-slate-500">{e.code}{e.event_type ? ` · ${e.event_type.name}` : ""}</div></div> },
          { key: "status", header: "Status", render: (e) => <span className="flex flex-wrap gap-1"><StatusBadge value={e.status} text={label("event", e.status)} />{e.pending_approval && <Badge tone="amber">Menunggu approval</Badge>}</span> },
          { key: "start", header: "Mulai", render: (e) => fmtDateTime(e.start_at) },
          { key: "end", header: "Selesai", hideOnMobile: true, render: (e) => fmtDateTime(e.end_at) },
          { key: "zone", header: "Zona", render: (e) => nameOf(zones.data, e.zone_id) },
          { key: "pic", header: "PIC", render: (e) => e.pic?.full_name ?? "—" },
        ]} />
        {q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}
      </Card>
      <EventForm open={creating} onClose={() => setCreating(false)} onSaved={(e) => nav(`/events/${e.id}`)} />
    </div>
  );
}
