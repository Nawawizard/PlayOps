import clsx from "clsx";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { Empty, Spinner } from "./ui";

export type Column<T> = {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  className?: string;
  /** shown as the title line on mobile cards */
  primary?: boolean;
  hideOnMobile?: boolean;
};

/** Desktop: table. Mobile: stacked cards (card-based layout for smartphones). */
export function DataTable<T extends { id: string }>({ rows, columns, loading, onRowClick, empty }: {
  rows?: T[]; columns: Column<T>[]; loading?: boolean; onRowClick?: (r: T) => void; empty?: string;
}) {
  if (loading) return <Spinner />;
  if (!rows?.length) return <Empty text={empty} />;
  const primary = columns.find((c) => c.primary) ?? columns[0];
  return (
    <>
      <div className="hidden overflow-x-auto md:block">
        <table className="min-w-full divide-y divide-slate-100">
          <thead className="bg-slate-50/70">
            <tr>{columns.map((c) => <th key={c.key} className={clsx("th", c.className)}>{c.header}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => (
              <tr key={r.id} onClick={onRowClick ? () => onRowClick(r) : undefined}
                className={clsx(onRowClick && "cursor-pointer hover:bg-brand-50/40")}>
                {columns.map((c) => <td key={c.key} className={clsx("td", c.className)}>{c.render(r)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="divide-y divide-slate-100 md:hidden">
        {rows.map((r) => (
          <li key={r.id} onClick={onRowClick ? () => onRowClick(r) : undefined}
            className={clsx("px-1 py-3", onRowClick && "cursor-pointer active:bg-slate-50")}>
            <div className="font-semibold text-slate-900">{primary.render(r)}</div>
            <dl className="mt-1.5 grid grid-cols-2 gap-x-3 gap-y-1">
              {columns.filter((c) => c !== primary && !c.hideOnMobile).map((c) => (
                <div key={c.key} className="min-w-0">
                  <dt className="text-[11px] font-semibold text-slate-400">{c.header}</dt>
                  <dd className="truncate text-sm">{c.render(r)}</dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>
    </>
  );
}

export function Pager({ page, size, total, onChange }: { page: number; size: number; total: number; onChange: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (total <= size) return total ? <div className="px-1 pt-3 text-xs text-slate-500">{total} data</div> : null;
  return (
    <div className="flex items-center justify-between px-1 pt-3 text-sm text-slate-600">
      <span className="text-xs">{total} data · hal. {page}/{pages}</span>
      <div className="flex gap-1">
        <button className="rounded-md border border-slate-200 p-1.5 disabled:opacity-40" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Sebelumnya">
          <ChevronLeft className="size-4" />
        </button>
        <button className="rounded-md border border-slate-200 p-1.5 disabled:opacity-40" disabled={page >= pages} onClick={() => onChange(page + 1)} aria-label="Berikutnya">
          <ChevronRight className="size-4" />
        </button>
      </div>
    </div>
  );
}

export function FilterBar({ children }: { children: ReactNode }) {
  return <div className="mb-3 grid grid-cols-1 gap-2 sm:flex sm:flex-wrap sm:items-end [&>*]:sm:w-48">{children}</div>;
}
