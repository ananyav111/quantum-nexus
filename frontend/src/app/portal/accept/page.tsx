"use client";

import * as React from "react";
import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Atom, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { ErrorState, Loading } from "@/components/qn";

function AcceptInner() {
  const sp = useSearchParams();
  const router = useRouter();
  const token = sp.get("token") ?? "";
  const [info, setInfo] = React.useState<{ email: string; supplier_name: string; organisation_name: string; expires_at: string } | null>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const [name, setName] = React.useState("");
  const [pw, setPw] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  React.useEffect(() => {
    if (!token) return;
    api.get<typeof info>(`/api/auth/invite/${encodeURIComponent(token)}`).then(setInfo).catch((e) => setErr(e.message));
  }, [token]);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post("/api/auth/accept-invite", { token, name, password: pw });
      router.replace("/portal");
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed");
    } finally {
      setBusy(false);
    }
  };
  if (!token) return <div className="mx-auto max-w-md p-10"><ErrorState error="Missing invitation token" /></div>;
  if (err) return <div className="mx-auto max-w-md p-10"><ErrorState error={err} /></div>;
  if (!info) return <Loading label="Validating invitation" />;
  return (
    <div className="grid min-h-screen place-items-center p-6">
      <div className="w-full max-w-md rounded-2xl border border-line bg-surface p-6">
        <div className="mb-4 flex items-center gap-2"><Atom className="size-5 text-cyan" /><span className="text-xs font-bold tracking-[0.2em]">QUANTUM NEXUS</span></div>
        <h1 className="text-xl font-semibold">Supplier invitation</h1>
        <p className="mt-1 text-sm text-ink-2"><b>{info.organisation_name}</b> invites <b>{info.supplier_name}</b> to complete a post-quantum readiness assessment.</p>
        <p className="mt-2 text-xs text-ink-3">Your account is scoped to {info.supplier_name} only. You will see only your own records.</p>
        <form onSubmit={submit} className="mt-5 space-y-3">
          <Field label="Email"><Input value={info.email} disabled /></Field>
          <Field label="Your name"><Input required minLength={2} value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="Choose a password" hint="At least 10 characters"><Input type="password" required minLength={10} value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
          <Button type="submit" className="w-full" disabled={busy}><ShieldCheck /> Accept & continue</Button>
        </form>
      </div>
    </div>
  );
}

export default function AcceptPage() {
  return <Suspense fallback={<Loading />}><AcceptInner /></Suspense>;
}
