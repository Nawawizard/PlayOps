import clsx from "clsx";
import { useNavigate } from "react-router-dom";
import { Pager } from "@/components/DataTable";
import { Button, Card, Empty, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtDateTime, relTime } from "@/lib/format";
import { useAction, usePaged } from "@/lib/hooks";

type N = { id: string; title: string; body: string | null; link: string | null; created_at: string; read_at: string | null };

export default function Notifications() {
  const nav = useNavigate();
  const q = usePaged<N>(["notifications", "list"], "/notifications", {});
  const readAll = useAction(() => api.post("/notifications/read-all"), { invalidate: [["notifications"]] });
  const read = useAction((id: string) => api.post(`/notifications/${id}/read`), { invalidate: [["notifications"]] });
  return (
    <div className="max-w-3xl">
      <PageHeader title="Notifikasi" actions={<Button variant="secondary" onClick={() => readAll.mutate()}>Tandai semua dibaca</Button>} />
      <Card bodyClass="p-0">
        {q.isLoading ? <Spinner /> : !q.data?.items.length ? <Empty text="Tidak ada notifikasi" /> : (
          <ul className="divide-y divide-slate-100">
            {q.data.items.map((n) => (
              <li key={n.id}>
                <button className={clsx("flex w-full gap-3 px-4 py-3 text-left hover:bg-slate-50", !n.read_at && "bg-brand-50/40")}
                  onClick={() => { if (!n.read_at) read.mutate(n.id); if (n.link) nav(n.link); }}>
                  <span className={clsx("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-brand-600")} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold">{n.title}</span>
                    {n.body && <span className="block truncate text-sm text-slate-600">{n.body}</span>}
                    <span className="text-xs text-slate-400" title={fmtDateTime(n.created_at)}>{relTime(n.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="px-4 pb-3">{q.data && <Pager page={q.page} size={q.data.size} total={q.data.total} onChange={q.setPage} />}</div>
      </Card>
    </div>
  );
}
