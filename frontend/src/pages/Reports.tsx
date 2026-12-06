import { useQuery } from "@tanstack/react-query";
import { FileSpreadsheet, FileText } from "lucide-react";
import { useState } from "react";
import { Button, Card, ErrorBox, Input, PageHeader, Spinner, Stat } from "@/components/ui";
import { useToast } from "@/components/Toast";
import { api, download } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, fmtNum, today } from "@/lib/format";

const REPORTS: [string, string][] = [
  ["events", "Event"], ["budget", "Anggaran event"], ["inventory", "Inventaris"], ["tasks", "Tugas"],
  ["operations", "Operasional"], ["maintenance", "Maintenance"], ["employee-activity", "Aktivitas karyawan"],
];

function cell(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Ya" : "Tidak";
  if (typeof v === "number") return fmtNum(v);
  if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}T/.test(v)) return fmtDateTime(v);
  if (typeof v === "string" && /^-?\d+(\.\d+)?$/.test(v)) return fmtNum(v);
  return String(v);
}

export default function Reports() {
  const { can } = useAuth();
  const toast = useToast();
  const [name, setName] = useState("events");
  const [range, setRange] = useState(() => ({ date_from: today().slice(0, 8) + "01", date_to: today() }));
  const [busy, setBusy] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["reports", name, range], queryFn: () => api.get<any>(`/reports/${name}`, { ...range, format: "json" }) });
  const exp = async (format: "xlsx" | "pdf") => {
    setBusy(format);
    try { await download(`/reports/${name}`, { ...range, format }, `playops-${name}.${format}`); }
    catch (e) { toast.error((e as Error).message); }
    finally { setBusy(null); }
  };
  return (
    <div>
      <PageHeader title="Laporan & Analitik" subtitle="Rekap per periode dengan ekspor Excel dan PDF (setiap ekspor tercatat di audit trail)"
        actions={can("reports.export") && <>
          <Button variant="secondary" icon={<FileSpreadsheet className="size-4" />} loading={busy === "xlsx"} onClick={() => exp("xlsx")}>Excel</Button>
          <Button variant="secondary" icon={<FileText className="size-4" />} loading={busy === "pdf"} onClick={() => exp("pdf")}>PDF</Button>
        </>} />
      <div className="mb-4 flex gap-1 overflow-x-auto">
        {REPORTS.map(([k, l]) => (
          <button key={k} onClick={() => setName(k)} className={`rounded-lg px-3 py-2 text-sm font-semibold whitespace-nowrap ${name === k ? "bg-brand-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50"}`}>{l}</button>
        ))}
      </div>
      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <Input type="date" className="w-44!" value={range.date_from} onChange={(e) => setRange({ ...range, date_from: e.target.value })} aria-label="Dari" />
          <span className="text-slate-400">–</span>
          <Input type="date" className="w-44!" value={range.date_to} onChange={(e) => setRange({ ...range, date_to: e.target.value })} aria-label="Sampai" />
        </div>
        {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : q.data && (<>
          <h3 className="font-bold">{q.data.title}</h3>
          <p className="mb-4 text-xs text-slate-500">{q.data.subtitle}</p>
          {q.data.summary && <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-4">
            {Object.entries(q.data.summary).map(([k, v]) => <Stat key={k} label={k} value={cell(v)} />)}
          </div>}
          <div className="overflow-x-auto">
            <table className="w-full min-w-max text-sm">
              <thead><tr>{q.data.columns.map((c: any) => <th key={c.key} className="th">{c.label}</th>)}</tr></thead>
              <tbody>
                {q.data.rows.length === 0 && <tr><td className="td text-slate-500" colSpan={q.data.columns.length}>Tidak ada data pada periode ini</td></tr>}
                {q.data.rows.map((r: any, i: number) => <tr key={i} className="border-t border-slate-100">{q.data.columns.map((c: any) => <td key={c.key} className="td">{cell(r[c.key])}</td>)}</tr>)}
              </tbody>
            </table>
          </div>
        </>)}
      </Card>
    </div>
  );
}
