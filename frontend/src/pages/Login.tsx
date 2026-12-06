import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";
import { Button, ErrorBox, Field, Input } from "@/components/ui";
import { useAuth } from "@/lib/auth";

const schema = z.object({ email: z.string().min(3, "Email wajib diisi"), password: z.string().min(1, "Password wajib diisi") });

export default function Login() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const loc = useLocation() as { state?: { from?: string } };
  const [err, setErr] = useState<unknown>(null);
  const { register, handleSubmit, formState } = useForm({ resolver: zodResolver(schema) });
  if (user) return <Navigate to="/" replace />;
  const submit = handleSubmit(async (v) => {
    setErr(null);
    try {
      const me = await login(v.email, v.password);
      nav(me.must_change_password ? "/profile" : loc.state?.from ?? "/", { replace: true });
    } catch (e) {
      setErr(e);
    }
  });
  return (
    <div className="grid min-h-dvh place-items-center bg-gradient-to-b from-brand-50 to-slate-50 px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-3">
          <div className="grid size-11 place-items-center rounded-xl bg-brand-600 text-lg font-extrabold text-white">P</div>
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight">PlayOps</h1>
            <p className="text-sm text-slate-500">Sistem Operasional Internal</p>
          </div>
        </div>
        <form onSubmit={submit} className="card space-y-4 p-6">
          <ErrorBox error={err} />
          <Field label="Email" error={formState.errors.email?.message}>
            <Input type="email" autoComplete="username" autoFocus {...register("email")} />
          </Field>
          <Field label="Password" error={formState.errors.password?.message}>
            <Input type="password" autoComplete="current-password" {...register("password")} />
          </Field>
          <Button type="submit" className="w-full" loading={formState.isSubmitting}>Masuk</Button>
          <p className="text-center text-xs text-slate-500">Akun dibuat oleh manajemen. Lupa password? Hubungi atasan Anda.</p>
        </form>
      </div>
    </div>
  );
}
