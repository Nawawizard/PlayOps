import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Boxes, CalendarClock, CalendarDays, CheckSquare, Clock, FileCheck2, Wrench } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Badge, Card, Empty, PageHeader, Spinner, Stat, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, fmtNum, label, relTime } from "@/lib/format";

type TaskMini = { id: string; code: string; title: string; due_at: string | null; status: string; status_color: string; is_overdue: boolean; priority: string | null; priority_color: string | null; progress: number };
type EventMini = { id: string; code: string; name: string; status: string; start_at: string; end_at: string; venue: string | null };

function TaskRows({ rows }: { rows: TaskMini[] }) {
  if (!rows.length) return <Empty text="Tidak ada tugas" />;
  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((t) => (
        <li key={t.id}>
          <Link to={`/tasks/${t.id}`} className="flex items-center gap-3 py-2.5 hover:bg-slate-50">
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-semibold">{t.title}</div>
              <div className="text-xs text-slate-500">{t.code} · {t.due_at ? fmtDateTime(t.due_at) : "tanpa deadline"}</div>
            </div>
            {t.priority && <Badge color={t.priority_color ?? undefined}>{t.priority}</Badge>}
            {t.is_overdue ? <Badge tone="red">Terlambat</Badge> : <Badge color={t.status_color}>{t.status}</Badge>}
          </Link>
        </li>
      ))}
    </ul>
  );
}

function EventRows({ rows }: { rows: EventMini[] }) {
  if (!rows.length) return <Empty text="Tidak ada event" />;
  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((e) => (
        <li key={e.id}>
          <Link to={`/events/${e.id}`} className="flex items-center gap-3 py-2.5 hover:bg-slate-50">
            <div className="grid w-12 shrink-0 place-items-center rounded-lg bg-brand-50 py-1 text-brand-700">
              <span className="text-lg leading-none font-extrabold">{new Date(e.start_at).getDate()}</span>
              <span className="text-[10px] font-bold uppercase">{new Date(e.start_at).toLocaleString("id-ID", { month: "short" })}</span>
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-semibold">{e.name}</div>
              <div className="text-xs text-slate-500">{fmtDateTime(e.start_at)}{e.venue ? ` · ${e.venue}` : ""}</div>
            </div>
            <StatusBadge value={e.status} text={label("event", e.status)} />
          </Link>
        </li>
      ))}
    </ul>
  );
}

function ManagerDashboard() {
  const nav = useNavigate();
  const { data, isLoading } = useQuery({ queryKey: ["dashboard", "manager"], queryFn: () => api.get("/dashboard/manager"), refetchInterval: 60_000 });
  if (isLoading || !data) return <Spinner />;
  const k = data.kpi;
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Event berlangsung" value={k.active_events} tone="blue" icon={<CalendarDays className="size-5" />} onClick={() => nav("/events?status=ongoing")} />
        <Stat label="Event 30 hari ke depan" value={k.upcoming_events} icon={<CalendarClock className="size-5" />} onClick={() => nav("/events")} />
        <Stat label="Tugas tertunda" value={k.pending_tasks} icon={<CheckSquare className="size-5" />} onClick={() => nav("/tasks")} />
        <Stat label="Tugas terlambat" value={k.overdue_tasks} tone={k.overdue_tasks ? "red" : "slate"} icon={<Clock className="size-5" />} onClick={() => nav("/tasks?overdue=1")} />
        <Stat label="Stok kritis" value={k.critical_stock} tone={k.critical_stock ? "amber" : "slate"} icon={<Boxes className="size-5" />} onClick={() => nav("/inventory?low=1")} />
        <Stat label="Maintenance terbuka" value={k.open_maintenance} tone={k.open_maintenance ? "amber" : "slate"} icon={<Wrench className="size-5" />} onClick={() => nav("/maintenance")} />
        <Stat label="Approval pending" value={k.pending_approvals} tone={k.pending_approvals ? "blue" : "slate"} icon={<FileCheck2 className="size-5" />} onClick={() => nav("/approvals")} />
        <Stat label="Work order aktif" value={k.open_work_orders} icon={<Wrench className="size-5" />} onClick={() => nav("/maintenance?tab=wo")} />
      </div>
      <Card title="Ringkasan per Zona" bodyClass="p-0">
        {!data.zones.length ? <Empty text="Belum ada zona. Tambahkan di Pengaturan." /> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100">
              <thead className="bg-slate-50/70"><tr>
                {["Zona", "Kondisi hari ini", "Pengunjung", "Tugas terbuka", "Terlambat", "Tiket maintenance", "Event hari ini"].map((h) => <th key={h} className="th">{h}</th>)}
              </tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data.zones.map((z: any) => (
                  <tr key={z.id}>
                    <td className="td font-semibold">{z.name}</td>
                    <td className="td">{z.today_condition ? <StatusBadge value={z.today_condition} text={label("condition", z.today_condition)} /> : <span className="text-xs text-slate-400">Belum ada laporan</span>}</td>
                    <td className="td">{fmtNum(z.today_visitors)}</td>
                    <td className="td">{z.open_tasks}</td>
                    <td className="td">{z.overdue_tasks ? <span className="font-bold text-red-600">{z.overdue_tasks}</span> : 0}</td>
                    <td className="td">{z.open_tickets}</td>
                    <td className="td">{z.events_today}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Event berlangsung & mendatang"><EventRows rows={[...data.active_events, ...data.upcoming_events]} /></Card>
        <Card title="Tugas terlambat"><TaskRows rows={data.overdue_tasks} /></Card>
        <Card title="Stok kritis" actions={<Link className="text-xs font-semibold text-brand-700" to="/inventory?low=1">Lihat semua</Link>}>
          {!data.critical_stock.length ? <Empty text="Semua stok aman" /> : (
            <ul className="divide-y divide-slate-100">
              {data.critical_stock.map((i: any) => (
                <li key={i.id} className="flex items-center justify-between py-2 text-sm">
                  <Link to={`/inventory/items/${i.id}`} className="font-semibold hover:underline">{i.name} <span className="text-xs font-normal text-slate-400">{i.sku}</span></Link>
                  <span className="flex items-center gap-1 text-amber-700"><AlertTriangle className="size-4" />{fmtNum(i.on_hand)} / min {fmtNum(i.min_stock)} {i.unit}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Aktivitas karyawan (7 hari)" actions={<Link className="text-xs font-semibold text-brand-700" to="/audit">Audit trail</Link>}>
          {data.inactive_employees_7d > 0 && <p className="mb-2 text-xs text-amber-700">{data.inactive_employees_7d} karyawan aktif tanpa aktivitas tercatat minggu ini.</p>}
          <ul className="space-y-2">
            {data.employee_activity.map((a: any) => {
              const max = data.employee_activity[0]?.actions || 1;
              return (
                <li key={a.user_id} className="text-sm">
                  <div className="flex justify-between"><Link to={`/audit?actor=${a.user_id}`} className="font-semibold hover:underline">{a.name}</Link><span className="text-slate-500">{a.actions}</span></div>
                  <div className="mt-1 h-1.5 rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-brand-500" style={{ width: `${(a.actions / max) * 100}%` }} /></div>
                </li>
              );
            })}
          </ul>
        </Card>
      </div>
      <Card title="Aktivitas terbaru">
        <ul className="divide-y divide-slate-100">
          {data.recent_activity.map((a: any) => (
            <li key={a.id} className="flex flex-wrap justify-between gap-2 py-2 text-sm">
              <span><b>{a.actor ?? "Sistem"}</b> {label("action", a.action).toLowerCase()} <span className="text-slate-500">{a.entity_type.replaceAll("_", " ")}</span></span>
              <span className="text-xs text-slate-400">{relTime(a.occurred_at)}</span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

function StaffDashboard() {
  const nav = useNavigate();
  const { data, isLoading } = useQuery({ queryKey: ["dashboard", "staff"], queryFn: () => api.get("/dashboard/staff"), refetchInterval: 60_000 });
  if (isLoading || !data) return <Spinner />;
  const k = data.kpi;
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Tugas saya" value={k.open_tasks} tone="blue" onClick={() => nav("/tasks?mine=1")} />
        <Stat label="Deadline ≤ 3 hari" value={k.due_soon} tone={k.due_soon ? "amber" : "slate"} />
        <Stat label="Terlambat" value={k.overdue} tone={k.overdue ? "red" : "slate"} />
        <Stat label="Selesai minggu ini" value={k.done_this_week} tone="green" />
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Tugas saya" actions={<Link className="text-xs font-semibold text-brand-700" to="/tasks?mine=1">Semua</Link>}><TaskRows rows={data.my_tasks} /></Card>
        <div className="space-y-5">
          {data.announcements.length > 0 && (
            <Card title="Pengumuman">
              <ul className="space-y-3">
                {data.announcements.map((a: any) => (
                  <li key={a.id}>
                    <div className="flex items-center gap-2 text-sm font-semibold">{a.is_pinned && <Badge tone="blue">Penting</Badge>}{a.title}</div>
                    <p className="mt-0.5 line-clamp-3 text-sm text-slate-600">{a.body}</p>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          <Card title="Jadwal event relevan"><EventRows rows={data.events} /></Card>
          {data.my_tickets.length > 0 && (
            <Card title="Tiket maintenance saya">
              <ul className="divide-y divide-slate-100">
                {data.my_tickets.map((t: any) => (
                  <li key={t.id}><Link to={`/maintenance/tickets/${t.id}`} className="flex justify-between py-2 text-sm"><span className="font-semibold">{t.code} {t.title}</span><StatusBadge value={t.status} text={label("ticket", t.status)} /></Link></li>
                ))}
              </ul>
            </Card>
          )}
          <Card title="Notifikasi terbaru" actions={<Link className="text-xs font-semibold text-brand-700" to="/notifications">Semua</Link>}>
            {!data.notifications.length ? <Empty text="Tidak ada notifikasi" /> : (
              <ul className="divide-y divide-slate-100">
                {data.notifications.map((n: any) => (
                  <li key={n.id} className="py-2 text-sm">
                    <button className="text-left" onClick={() => n.link && nav(n.link)}><span className={n.read_at ? "" : "font-semibold"}>{n.title}</span></button>
                    <div className="text-xs text-slate-400">{relTime(n.created_at)}</div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const { user, can } = useAuth();
  const hour = new Date().getHours();
  const greet = hour < 11 ? "Selamat pagi" : hour < 15 ? "Selamat siang" : hour < 18 ? "Selamat sore" : "Selamat malam";
  return (
    <div>
      <PageHeader title={`${greet}, ${user?.full_name.split(" ")[0]}`} subtitle={new Date().toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", year: "numeric" })} />
      {can("dashboard.manager") ? <ManagerDashboard /> : <StaffDashboard />}
    </div>
  );
}
