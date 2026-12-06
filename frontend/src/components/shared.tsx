import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Download, FileText, History, Paperclip, Send, Trash2, X } from "lucide-react";
import { useRef, useState } from "react";
import { api, openBlob } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, label, relTime } from "@/lib/format";
import { useAction, useUsers } from "@/lib/hooks";
import { Button, Empty, Field, Modal, Spinner, Textarea } from "./ui";

/** Multi-select employee picker with search (assignments). */
export function UserMultiSelect({ value, onChange, placeholder = "Cari karyawan…" }: { value: string[]; onChange: (v: string[]) => void; placeholder?: string }) {
  const { data: users } = useUsers();
  const [q, setQ] = useState("");
  const selected = users?.filter((u) => value.includes(u.id)) ?? [];
  const matches = q ? (users ?? []).filter((u) => !value.includes(u.id) && (u.full_name + u.employee_code).toLowerCase().includes(q.toLowerCase())).slice(0, 8) : [];
  return (
    <div>
      <div className="mb-1.5 flex flex-wrap gap-1.5">
        {selected.map((u) => (
          <span key={u.id} className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-1 text-xs font-semibold text-brand-700">
            {u.full_name}
            <button type="button" onClick={() => onChange(value.filter((v) => v !== u.id))} aria-label={`Hapus ${u.full_name}`}><X className="size-3" /></button>
          </span>
        ))}
      </div>
      <div className="relative">
        <input className="input" placeholder={placeholder} value={q} onChange={(e) => setQ(e.target.value)} />
        {matches.length > 0 && (
          <ul className="absolute z-10 mt-1 max-h-56 w-full overflow-auto rounded-lg border border-slate-200 bg-white shadow-lg">
            {matches.map((u) => (
              <li key={u.id}>
                <button type="button" className="w-full px-3 py-2 text-left text-sm hover:bg-slate-50" onClick={() => { onChange([...value, u.id]); setQ(""); }}>
                  {u.full_name} <span className="text-xs text-slate-400">{u.employee_code}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

export function UserSelect({ value, onChange, allowEmpty = true, ...rest }: { value?: string | null; onChange: (v: string | null) => void; allowEmpty?: boolean; id?: string }) {
  const { data: users } = useUsers();
  return (
    <select className="input" value={value ?? ""} onChange={(e) => onChange(e.target.value || null)} {...rest}>
      {allowEmpty && <option value="">— Pilih karyawan —</option>}
      {users?.map((u) => <option key={u.id} value={u.id}>{u.full_name} ({u.employee_code})</option>)}
    </select>
  );
}

type CommentT = { id: string; body: string; author_name: string | null; created_at: string; created_by: string | null; is_deleted: boolean };

/** Discussion thread for any entity (task, event, ticket…). */
export function Comments({ entityType, entityId }: { entityType: string; entityId: string }) {
  const { user } = useAuth();
  const key = ["comments", entityType, entityId];
  const { data, isLoading } = useQuery({ queryKey: key, queryFn: () => api.get<CommentT[]>("/comments", { entity_type: entityType, entity_id: entityId }), refetchInterval: 30_000 });
  const [body, setBody] = useState("");
  const add = useAction(() => api.post("/comments", { entity_type: entityType, entity_id: entityId, body }), { invalidate: [key], onSuccess: () => setBody("") });
  const del = useAction((id: string) => api.del(`/comments/${id}`), { invalidate: [key] });
  return (
    <div>
      {isLoading ? <Spinner /> : !data?.length ? <Empty text="Belum ada diskusi" /> : (
        <ul className="mb-4 space-y-3">
          {data.map((c) => (
            <li key={c.id} className="rounded-lg bg-slate-50 px-3 py-2.5">
              <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
                <span className="font-semibold text-slate-700">{c.author_name ?? "—"}</span>
                <span className="flex items-center gap-2" title={fmtDateTime(c.created_at)}>
                  {relTime(c.created_at)}
                  {!c.is_deleted && c.created_by === user?.id && (
                    <button onClick={() => del.mutate(c.id)} aria-label="Hapus komentar"><Trash2 className="size-3.5" /></button>
                  )}
                </span>
              </div>
              <p className={clsx("mt-1 text-sm whitespace-pre-wrap", c.is_deleted && "italic text-slate-400")}>{c.body}</p>
            </li>
          ))}
        </ul>
      )}
      <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (body.trim()) add.mutate(); }}>
        <Textarea rows={2} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Tulis komentar…" />
        <Button type="submit" loading={add.isPending} icon={<Send className="size-4" />} aria-label="Kirim" />
      </form>
    </div>
  );
}

type Att = { id: string; file_name: string; content_type: string; size_bytes: number; uploader_name: string | null; created_at: string; created_by: string | null };

export function Attachments({ entityType, entityId, canUpload = true }: { entityType: string; entityId: string; canUpload?: boolean }) {
  const { user } = useAuth();
  const key = ["attachments", entityType, entityId];
  const { data, isLoading } = useQuery({ queryKey: key, queryFn: () => api.get<Att[]>("/attachments", { entity_type: entityType, entity_id: entityId }) });
  const ref = useRef<HTMLInputElement>(null);
  const up = useAction((f: File) => {
    const fd = new FormData();
    fd.append("entity_type", entityType);
    fd.append("entity_id", entityId);
    fd.append("file", f);
    return api.upload("/attachments", fd);
  }, { invalidate: [key], success: "Lampiran diunggah" });
  const del = useAction((id: string) => api.del(`/attachments/${id}`), { invalidate: [key] });
  return (
    <div>
      {isLoading ? <Spinner /> : !data?.length ? <Empty text="Belum ada lampiran" icon={<Paperclip className="size-5" />} /> : (
        <ul className="mb-3 divide-y divide-slate-100">
          {data.map((a) => (
            <li key={a.id} className="flex items-center gap-3 py-2">
              <FileText className="size-5 shrink-0 text-slate-400" />
              <div className="min-w-0 flex-1">
                <button className="truncate text-left text-sm font-semibold text-brand-700 hover:underline" onClick={() => openBlob(`/attachments/${a.id}/download`)}>{a.file_name}</button>
                <div className="text-xs text-slate-500">{(a.size_bytes / 1024).toFixed(0)} KB · {a.uploader_name} · {relTime(a.created_at)}</div>
              </div>
              <button onClick={() => openBlob(`/attachments/${a.id}/download`)} aria-label="Unduh"><Download className="size-4 text-slate-500" /></button>
              {a.created_by === user?.id && <button onClick={() => del.mutate(a.id)} aria-label="Hapus"><Trash2 className="size-4 text-slate-400" /></button>}
            </li>
          ))}
        </ul>
      )}
      {canUpload && (
        <>
          <input ref={ref} type="file" className="hidden" accept="image/*,application/pdf,.doc,.docx,.xls,.xlsx,.csv,.txt" capture={undefined}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) up.mutate(f); e.target.value = ""; }} />
          <Button variant="secondary" size="sm" loading={up.isPending} icon={<Paperclip className="size-4" />} onClick={() => ref.current?.click()}>Unggah lampiran / foto</Button>
        </>
      )}
    </div>
  );
}

type LogT = { id: string; action: string; actor_name: string | null; occurred_at: string; reason: string | null; before_json: any; after_json: any };

export function DiffView({ before, after }: { before: any; after: any }) {
  const keys = Array.from(new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])).filter((k) => !["id"].includes(k));
  if (!keys.length) return null;
  const show = (v: any) => (v === null || v === undefined ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v));
  return (
    <table className="mt-1 w-full text-xs">
      <tbody>
        {keys.map((k) => (
          <tr key={k} className="border-t border-slate-100">
            <td className="py-1 pr-2 font-mono text-slate-500">{k}</td>
            {before && <td className="py-1 pr-2 break-all text-red-700 line-through decoration-red-300">{show(before?.[k])}</td>}
            <td className="py-1 break-all text-emerald-700">{show(after?.[k])}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Change history of one record (who/when/what/why). Visible to audit.read holders. */
export function AuditHistory({ entityType, entityId }: { entityType: string; entityId: string }) {
  const { can } = useAuth();
  const { data, isLoading } = useQuery({
    queryKey: ["audit", entityType, entityId],
    queryFn: () => api.get<LogT[]>(`/audit-logs/entity/${entityType}/${entityId}`),
    enabled: can("audit.read"),
  });
  if (!can("audit.read")) return <Empty text="Riwayat perubahan hanya dapat dilihat oleh manajemen" icon={<History className="size-5" />} />;
  if (isLoading) return <Spinner />;
  if (!data?.length) return <Empty text="Belum ada riwayat" />;
  return (
    <ol className="space-y-3">
      {data.map((l) => (
        <li key={l.id} className="rounded-lg border border-slate-100 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span><b className="text-slate-800">{l.actor_name ?? "Sistem"}</b> · {label("action", l.action)}</span>
            <span className="text-slate-500">{fmtDateTime(l.occurred_at)}</span>
          </div>
          {l.reason && <div className="mt-1 text-xs text-amber-700">Alasan: {l.reason}</div>}
          {l.action === "update" && <DiffView before={l.before_json} after={l.after_json} />}
        </li>
      ))}
    </ol>
  );
}

/** Confirmation dialog that can require a reason (audited). */
export function ReasonDialog({ open, title, message, requireReason, confirmLabel = "Konfirmasi", danger, loading, onClose, onConfirm }: {
  open: boolean; title: string; message?: string; requireReason?: boolean; confirmLabel?: string; danger?: boolean; loading?: boolean;
  onClose: () => void; onConfirm: (reason: string) => void;
}) {
  const [reason, setReason] = useState("");
  return (
    <Modal open={open} onClose={onClose} title={title} footer={<>
      <Button variant="secondary" onClick={onClose}>Batal</Button>
      <Button variant={danger ? "danger" : "primary"} loading={loading} disabled={requireReason && !reason.trim()} onClick={() => onConfirm(reason)}>{confirmLabel}</Button>
    </>}>
      {message && <p className="mb-3 text-sm text-slate-600">{message}</p>}
      <Field label={requireReason ? "Alasan (wajib)" : "Catatan (opsional)"}>
        <Textarea value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
    </Modal>
  );
}
