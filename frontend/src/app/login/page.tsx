"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Atom, KeyRound, LoaderCircle, ShieldCheck } from "lucide-react";
import { motion } from "framer-motion";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";

const DEMO = [
  { email: "ciso@apexbank.demo", role: "CISO (primary persona)" },
  { email: "cio@apexbank.demo", role: "CIO" },
  { email: "tprm@apexbank.demo", role: "Third-Party Risk Manager" },
  { email: "architect@apexbank.demo", role: "Security Architect" },
  { email: "consultant@nexus.demo", role: "Consultant (2 workspaces)" },
  { email: "supplier@secureid.demo", role: "Supplier user (SecureID)" },
];
const DEMO_PW = "QuantumNexus#2026";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = React.useState("ciso@apexbank.demo");
  const [password, setPassword] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<{ user: Me }>("/api/auth/login", { email, password });
      router.replace(r.user.role === "supplier_user" ? "/portal" : "/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden overflow-hidden border-r border-line lg:block">
        <div className="grid-bg absolute inset-0 opacity-60" />
        <div className="absolute -left-20 top-1/3 size-[520px] rounded-full bg-primary/10 blur-3xl" />
        <div className="absolute right-0 top-0 size-[380px] rounded-full bg-cyan/10 blur-3xl" />
        <div className="relative flex h-full flex-col justify-between p-12">
          <div className="flex items-center gap-3">
            <div className="grid size-10 place-items-center rounded-xl border border-cyan/40 bg-gradient-to-br from-primary/30 to-cyan/20">
              <Atom className="size-5 text-cyan" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-[0.25em]">QUANTUM NEXUS</div>
              <div className="text-[11px] text-ink-3">Ecosystem quantum-readiness & supplier risk intelligence</div>
            </div>
          </div>
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}>
            <h1 className="max-w-xl text-4xl font-semibold leading-tight tracking-tight">
              Discover the exposure. Understand the impact. <span className="bg-gradient-to-r from-cyan to-primary bg-clip-text text-transparent">Prioritise the migration. Prove the readiness.</span>
            </h1>
            <p className="mt-5 max-w-lg text-sm leading-relaxed text-ink-2">
              Your own cryptography can be post-quantum ready while you remain exposed through identity providers, certificate authorities, cloud
              platforms and their sub-suppliers. Quantum Nexus maps that exposure, weighs the evidence behind it and turns it into a dependency-aware migration roadmap.
            </p>
            <div className="mt-8 grid max-w-lg grid-cols-3 gap-3 text-xs">
              {["Partner readiness", "Evidence confidence", "Record lifetime", "Network blast radius", "Risk ranking", "Upgrade priorities"].map((x, i) => (
                <div key={x} className="rounded-lg border border-line bg-surface/60 px-3 py-2">
                  <span className="font-mono text-cyan">0{i + 1}</span> <span className="text-ink-2">{x}</span>
                </div>
              ))}
            </div>
          </motion.div>
          <p className="text-[11px] text-ink-3">Unisys CODE RED 2026 · Problem Statement 03 · prototype. Not endorsed by Unisys.</p>
        </div>
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <div className="text-sm font-bold tracking-[0.25em]">QUANTUM NEXUS</div>
          </div>
          <h2 className="text-xl font-semibold">Sign in</h2>
          <p className="mt-1 text-sm text-ink-2">Access your quantum-readiness workspace.</p>
          <form onSubmit={submit} className="mt-6 space-y-4">
            <Field label="Email">
              <Input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </Field>
            <Field label="Password">
              <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </Field>
            {error ? <p className="rounded-lg border border-critical/30 bg-critical/10 px-3 py-2 text-xs text-critical">{error}</p> : null}
            <Button type="submit" className="w-full" disabled={busy}>
              {busy ? <LoaderCircle className="animate-spin" /> : <KeyRound />} Sign in
            </Button>
          </form>
          <div className="mt-8 rounded-xl border border-line bg-surface/70 p-4">
            <div className="mb-2 flex items-center gap-2 text-xs font-medium"><ShieldCheck className="size-3.5 text-cyan" /> Demo accounts (fictional data)</div>
            <p className="mb-3 text-[11px] text-ink-3">
              Password for all demo accounts: <code className="font-mono text-ink-2">{DEMO_PW}</code>
            </p>
            <div className="space-y-1">
              {DEMO.map((d) => (
                <button
                  key={d.email}
                  type="button"
                  onClick={() => {
                    setEmail(d.email);
                    setPassword(DEMO_PW);
                  }}
                  className="flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left text-xs hover:bg-surface-2"
                >
                  <span className="font-mono text-ink-2">{d.email}</span>
                  <span className="text-ink-3">{d.role}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
