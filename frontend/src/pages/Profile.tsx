import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button, Card, Field, Input, KV, PageHeader } from "@/components/ui";
import { useToast } from "@/components/Toast";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { label } from "@/lib/format";

const schema = z.object({
  current_password: z.string().min(1, "Wajib diisi"),
  new_password: z.string().min(10, "Minimal 10 karakter"),
  confirm: z.string(),
}).refine((v) => v.new_password === v.confirm, { message: "Konfirmasi tidak sama", path: ["confirm"] });

export default function Profile() {
  const { user, reload } = useAuth();
  const toast = useToast();
  const { register, handleSubmit, formState, reset } = useForm({ resolver: zodResolver(schema) });
  const submit = handleSubmit(async (v) => {
    try {
      await api.post("/auth/change-password", { current_password: v.current_password, new_password: v.new_password });
      toast.success("Password berhasil diubah");
      reset();
      await reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  });
  if (!user) return null;
  return (
    <div className="max-w-3xl">
      <PageHeader title="Profil Saya" />
      {user.must_change_password && (
        <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Untuk keamanan, silakan ganti password awal Anda sebelum melanjutkan.
        </div>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        <Card title="Data Akun">
          <KV items={[["Nama", user.full_name], ["NIK", user.employee_code], ["Email", user.email], ["Role", user.role.name],
            ["Cakupan data", label("scope", user.role.data_scope)], ["Departemen", user.department?.name], ["Jabatan", user.position?.name],
            ["Zona", user.zones.map((z) => z.name).join(", ") || "—"]]} />
        </Card>
        <Card title="Ganti Password">
          <form onSubmit={submit} className="space-y-3">
            <Field label="Password saat ini" error={formState.errors.current_password?.message}><Input type="password" autoComplete="current-password" {...register("current_password")} /></Field>
            <Field label="Password baru" error={formState.errors.new_password?.message}><Input type="password" autoComplete="new-password" {...register("new_password")} /></Field>
            <Field label="Ulangi password baru" error={formState.errors.confirm?.message}><Input type="password" autoComplete="new-password" {...register("confirm")} /></Field>
            <Button type="submit" loading={formState.isSubmitting}>Simpan</Button>
          </form>
        </Card>
      </div>
    </div>
  );
}
