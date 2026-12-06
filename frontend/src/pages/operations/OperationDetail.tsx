import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AuditHistory, Attachments, Comments, ReasonDialog } from "@/components/shared";
import { Button, Card, Empty, KV, PageHeader, Select, Spinner, StatusBadge, Tabs } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtDateTime, fmtNum, label, LABELS } from "@/lib/format";
import { nameOf, useAction, useMaster } from "@/lib/hooks";

export default function OperationDetail() {
  const { id = "" } = useParams();
  const { user, can } = useAuth();
  const key = ["operations", id];
  const { data: r, isLoading } = useQuery({ queryKey: key, queryFn: () => api.get<any>(`/operations/reports/${id}`) });
  const depts = useMaster("departments");
  const [tab, setTab] = useState("issues");
  const [reviewing, setReviewing] = useState(false);
  const inv = [["operations"]];
  const submit = useAction(() => api.post(`/operations/reports/${id}/submit`), { success: "Laporan dikirim", invalidate: inv });
  const review = useAction((note: string) => api.post(`/operations/reports/${id}/review`, { note: note || null }), { success: "Laporan ditinjau", invalidate: inv, onSuccess: () => setReviewing(false) });
  const updIssue = useAction((v: { id: string; status: string }) => api.patch(`/operations/issues/${v.id}`, { status: v.status }), { invalidate: inv });
  const toTask = useAction((iid: string) => api.post(`/operations/issues/${iid}/task`, {}), { success: "Tugas tindak lanjut dibuat", invalidate: [...inv, ["tasks"]] });
  const escalate = useAction((iid: string) => api.post(`/operations/issues/${iid}/escalate`), { success: "Diteruskan ke maintenance", invalidate: inv });
  if (isLoading || !r) return <Spinner />;
  const mine = r.created_by === user?.id;
  return (
    <div>
      <PageHeader title={`Laporan ${r.zone_name} — ${fmtDate(r.report_date)}`}
        subtitle={<span className="flex flex-wrap items-center gap-2">{label("shift", r.shift)}<StatusBadge value={r.status} text={label("report", r.status)} /><StatusBadge value={r.condition} text={label("condition", r.condition)} /></span>}
        actions={<>
          {mine && r.status === "draft" && <Button loading={submit.isPending} onClick={() => submit.mutate()}>Kirim laporan</Button>}
          {!mine && r.status === "submitted" && can("operations.review") && <Button onClick={() => setReviewing(true)}>Tinjau</Button>}
        </>} />
      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Ringkasan" className="lg:col-span-1">
          <KV items={[["Departemen", nameOf(depts.data, r.department_id)], ["Perlu tindak lanjut", r.follow_up_required ? "Ya" : "Tidak"], ["Pengunjung", fmtNum(r.visitor_count)], ["Petugas", fmtNum(r.staff_on_duty)], ["Pelapor", r.created_by_name],
            ["Dikirim", fmtDateTime(r.submitted_at)], ["Ditinjau", fmtDateTime(r.reviewed_at)], ["Catatan peninjau", r.review_note]]} />
          <p className="mt-4 text-sm whitespace-pre-wrap">{r.summary}</p>
          {r.notes && <p className="mt-2 text-sm whitespace-pre-wrap text-slate-600">{r.notes}</p>}
        </Card>
        <Card className="lg:col-span-2">
          <Tabs value={tab} onChange={setTab} tabs={[{ key: "issues", label: "Kendala", count: r.issues.length }, { key: "docs", label: "Dokumentasi" }, { key: "discussion", label: "Diskusi" }, { key: "audit", label: "Riwayat" }]} />
          {tab === "issues" && (!r.issues.length ? <Empty text="Tidak ada kendala" /> : (
            <ul className="divide-y divide-slate-100">
              {r.issues.map((i: any) => (
                <li key={i.id} className="py-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="text-sm font-semibold">{i.description}</div>
                      <div className="text-xs text-slate-500">Tingkat: {label("severity", i.severity)}{i.follow_up_action ? ` · Tindak lanjut: ${i.follow_up_action}` : ""}</div>
                      <div className="flex gap-3">
                        {i.maintenance_ticket_id && <Link className="text-xs text-brand-700 hover:underline" to={`/maintenance/tickets/${i.maintenance_ticket_id}`}>Tiket maintenance →</Link>}
                        {i.task_id && <Link className="text-xs text-brand-700 hover:underline" to={`/tasks/${i.task_id}`}>Tugas tindak lanjut →</Link>}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <Select className="w-40!" value={i.status} onChange={(e) => updIssue.mutate({ id: i.id, status: e.target.value })}>
                        {Object.entries(LABELS.issue).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </Select>
                      {!i.task_id && can("task.create") && <Button size="sm" variant="secondary" loading={toTask.isPending && toTask.variables === i.id} onClick={() => toTask.mutate(i.id)}>Jadikan tugas</Button>}
                      {!i.maintenance_ticket_id && can("maintenance.report") && <Button size="sm" variant="secondary" onClick={() => escalate.mutate(i.id)}>Ke maintenance</Button>}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          ))}
          {tab === "docs" && <Attachments entityType="operational_report" entityId={r.id} />}
          {tab === "discussion" && <Comments entityType="operational_report" entityId={r.id} />}
          {tab === "audit" && <AuditHistory entityType="operational_reports" entityId={r.id} />}
        </Card>
      </div>
      <ReasonDialog open={reviewing} onClose={() => setReviewing(false)} title="Tinjau laporan" confirmLabel="Tandai ditinjau" loading={review.isPending} onConfirm={(n) => review.mutate(n)} />
    </div>
  );
}
