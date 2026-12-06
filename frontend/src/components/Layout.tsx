import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import {
  Bell, BarChart3, Boxes, CalendarDays, CheckSquare, ClipboardList, FileCheck2, LayoutDashboard, LogOut, Megaphone,
  Menu, Settings, ShieldCheck, UserCog, Users, Wrench, X,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, wsUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "./Toast";

type NavItem = { to: string; label: string; icon: ReactNode; perm?: string[] };
const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", icon: <LayoutDashboard className="size-4" /> },
  { to: "/tasks", label: "Tugas", icon: <CheckSquare className="size-4" />, perm: ["task.read"] },
  { to: "/events", label: "Event", icon: <CalendarDays className="size-4" />, perm: ["event.read"] },
  { to: "/inventory", label: "Inventory", icon: <Boxes className="size-4" />, perm: ["inventory.read"] },
  { to: "/operations", label: "Operasional", icon: <ClipboardList className="size-4" />, perm: ["operations.read"] },
  { to: "/maintenance", label: "Maintenance", icon: <Wrench className="size-4" />, perm: ["maintenance.read"] },
  { to: "/announcements", label: "Pengumuman", icon: <Megaphone className="size-4" /> },
  { to: "/approvals", label: "Approval", icon: <FileCheck2 className="size-4" /> },
  { to: "/reports", label: "Laporan", icon: <BarChart3 className="size-4" />, perm: ["reports.view"] },
  { to: "/employees", label: "Karyawan", icon: <Users className="size-4" />, perm: ["users.read"] },
  { to: "/audit", label: "Audit Trail", icon: <ShieldCheck className="size-4" />, perm: ["audit.read"] },
  { to: "/settings", label: "Pengaturan", icon: <Settings className="size-4" />, perm: ["master.manage"] },
];

function useLiveNotifications() {
  const qc = useQueryClient();
  const toast = useToast();
  useEffect(() => {
    let ws: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout>;
    let ping: ReturnType<typeof setInterval>;
    let stopped = false;
    const connect = () => {
      const url = wsUrl();
      if (!url || stopped) return;
      ws = new WebSocket(url);
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        if (msg.kind === "notification") {
          toast.success(msg.title);
          qc.invalidateQueries({ queryKey: ["notifications"] });
          qc.invalidateQueries({ queryKey: ["dashboard"] });
        }
      };
      ws.onopen = () => { ping = setInterval(() => ws?.readyState === 1 && ws.send("ping"), 30_000); };
      ws.onclose = () => { clearInterval(ping); if (!stopped) timer = setTimeout(connect, 10_000); };
    };
    connect();
    return () => { stopped = true; clearTimeout(timer); clearInterval(ping); ws?.close(); };
  }, [qc, toast]);
}

export function Layout() {
  const { user, logout, can } = useAuth();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const nav = useNavigate();
  useLiveNotifications();
  useEffect(() => setOpen(false), [loc.pathname]);
  const { data: unread } = useQuery({ queryKey: ["notifications", "count"], queryFn: () => api.get<{ count: number }>("/notifications/unread-count"), refetchInterval: 60_000 });
  const items = NAV.filter((n) => !n.perm || can(...n.perm));
  const sidebar = (
    <nav className="flex h-full flex-col">
      <div className="flex items-center gap-2 px-5 py-5">
        <div className="grid size-8 place-items-center rounded-lg bg-brand-600 text-sm font-extrabold text-white">P</div>
        <div>
          <div className="text-base font-extrabold tracking-tight text-slate-900">PlayOps</div>
          <div className="text-[11px] text-slate-500">Operasional Wahana</div>
        </div>
      </div>
      <ul className="flex-1 space-y-0.5 overflow-y-auto px-3">
        {items.map((n) => (
          <li key={n.to}>
            <NavLink to={n.to} end={n.to === "/"}
              className={({ isActive }) => clsx("flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-semibold",
                isActive ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-100")}>
              {n.icon}{n.label}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="border-t border-slate-200 p-3">
        <NavLink to="/profile" className="flex items-center gap-2.5 rounded-lg px-2 py-2 hover:bg-slate-100">
          <div className="grid size-8 place-items-center rounded-full bg-slate-200 text-xs font-bold text-slate-700">
            {user?.full_name.split(" ").map((s) => s[0]).slice(0, 2).join("")}
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-semibold">{user?.full_name}</div>
            <div className="truncate text-xs text-slate-500">{user?.role.name}</div>
          </div>
          <UserCog className="size-4 text-slate-400" />
        </NavLink>
        <button onClick={() => logout().then(() => nav("/login"))} className="mt-1 flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-semibold text-slate-600 hover:bg-slate-100">
          <LogOut className="size-4" />Keluar
        </button>
      </div>
    </nav>
  );
  return (
    <div className="min-h-dvh md:pl-64">
      <aside className="fixed inset-y-0 left-0 hidden w-64 border-r border-slate-200 bg-white md:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 md:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-white shadow-xl">
            <button className="absolute top-4 right-3 p-1" onClick={() => setOpen(false)} aria-label="Tutup menu"><X className="size-5" /></button>
            {sidebar}
          </aside>
        </div>
      )}
      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur md:px-8">
        <button className="-ml-1 p-1 md:hidden" onClick={() => setOpen(true)} aria-label="Buka menu"><Menu className="size-5" /></button>
        <div className="font-extrabold md:hidden">PlayOps</div>
        <div className="ml-auto flex items-center gap-2">
          <span className="hidden text-xs text-slate-500 sm:block">{user?.department?.name}{user?.zones.length ? ` · ${user.zones.map((z) => z.name).join(", ")}` : ""}</span>
          <NavLink to="/notifications" className="relative rounded-lg p-2 text-slate-600 hover:bg-slate-100" aria-label="Notifikasi">
            <Bell className="size-5" />
            {!!unread?.count && <span className="absolute top-1 right-1 grid min-w-4 place-items-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">{unread.count > 99 ? "99+" : unread.count}</span>}
          </NavLink>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-5 pb-24 md:px-8 md:py-7 md:pb-10"><Outlet /></main>
      {/* mobile bottom navigation */}
      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden">
        {[NAV[0], NAV[1], NAV[5], NAV[4]].filter((n) => !n.perm || can(...n.perm)).concat(
          [{ to: "/notifications", label: "Notifikasi", icon: <Bell className="size-4" /> }]).slice(0, 4).map((n) => (
          <NavLink key={n.to} to={n.to} end={n.to === "/"}
            className={({ isActive }) => clsx("flex flex-col items-center gap-0.5 py-2 text-[11px] font-semibold", isActive ? "text-brand-700" : "text-slate-500")}>
            {n.icon}{n.label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
