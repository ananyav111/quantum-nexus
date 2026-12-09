"use client";

import * as React from "react";
import { FileUp } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmt } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";

const TYPES = ["technical_scan", "cryptographic_inventory", "certificate_inspection", "signed_migration_report", "compatibility_test", "independent_audit", "self_declaration"];

interface Discovery { method: string | null; assets_created: number; vulnerable_found?: number; note?: string; error?: string }

export function EvidenceUploadDialog({ open, onOpenChange, supplierId, suppliers, endpoint = "/api/evidence", onDone }: {
  open: boolean; onOpenChange: (o: boolean) => void; supplierId?: number; suppliers?: { id: number; name: string }[]; endpoint?: string; onDone: () => void;
}) {
  const today = new Date().toISOString().slice(0, 10);
  const [picked, setSid] = React.useState<number | undefined>(undefined);
  const sid = picked ?? supplierId;
  const [type, setType] = React.useState("cryptographic_inventory");
  const [title, setTitle] = React.useState("");
  const [issued, setIssued] = React.useState(today);
  const [expires, setExpires] = React.useState("");
  const [claims, setClaims] = React.useState(false);
  const [notes, setNotes] = React.useState("");
  const [file, setFile] = React.useState<File | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [result, setResult] = React.useState<Discovery | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const fd = new FormData();
    if (endpoint === "/api/evidence") {
      if (!sid) return toast.error("Choose a supplier");
      fd.append("supplier_id", String(sid));
    }
    fd.append("evidence_type", type);
    fd.append("title", title || fmt.label(type));
    fd.append("issued_at", issued);
    if (expires) fd.append("expires_at", expires);
    fd.append("claims_pqc_ready", String(claims));
    fd.append("notes", notes);
    if (file) fd.append("file", file);
    setBusy(true);
    try {
      const r = await api.upload<{ discovery: Discovery | null }>(endpoint, fd);
      toast.success("Evidence recorded — confidence and risk recalculated");
      setResult(r.discovery);
      onDone();
      if (!r.discovery) onOpenChange(false);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { onOpenChange(o); if (!o) { setResult(null); setFile(null); setTitle(""); } }}>
      <DialogContent title="Upload evidence" description="Files are stored outside the web root with a SHA-256 fingerprint. CBOMs (CycloneDX JSON), X.509 certificates and source/config files are parsed for real cryptographic discovery." wide>
        {result ? (
          <div className="space-y-3 text-sm">
            <div className="rounded-xl border border-cyan/30 bg-cyan/5 p-4">
              <div className="text-xs font-semibold uppercase tracking-wider text-cyan">Discovery on upload</div>
              {result.error ? <p className="mt-1 text-critical">{result.error}</p> : result.method ? (
                <p className="mt-1">Method <b>{fmt.label(result.method)}</b>: {result.assets_created} asset(s) recorded, {result.vulnerable_found ?? 0} quantum-vulnerable.</p>
              ) : <p className="mt-1">File stored; its format is not parsed for discovery.</p>}
              {result.note ? <p className="mt-1 text-xs text-ink-2">{result.note}</p> : null}
            </div>
            <div className="flex justify-end"><Button onClick={() => onOpenChange(false)}>Done</Button></div>
          </div>
        ) : (
          <form onSubmit={submit} className="grid gap-4 md:grid-cols-2">
            {suppliers ? (
              <Field label="Supplier *" className="md:col-span-2">
                <Select className="w-full" value={sid ?? ""} onChange={(e) => setSid(+e.target.value)} required>
                  <option value="">Select supplier…</option>
                  {suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </Select>
              </Field>
            ) : null}
            <Field label="Evidence type"><Select className="w-full" value={type} onChange={(e) => setType(e.target.value)}>{TYPES.map((t) => <option key={t} value={t}>{fmt.label(t)}</option>)}</Select></Field>
            <Field label="Title"><Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={fmt.label(type)} maxLength={255} /></Field>
            <Field label="Issued"><Input type="date" value={issued} onChange={(e) => setIssued(e.target.value)} required /></Field>
            <Field label="Expires" hint="Defaults to 12 months after issue"><Input type="date" value={expires} onChange={(e) => setExpires(e.target.value)} /></Field>
            <Field label="File (optional, max 10 MB)" className="md:col-span-2" hint=".json (CBOM), .pem/.crt/.cer/.der, .pdf, source/config text files">
              <input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-xs text-ink-2 file:mr-3 file:rounded-md file:border-0 file:bg-surface-3 file:px-3 file:py-1.5 file:text-ink" />
            </Field>
            <Field label="Notes" className="md:col-span-2"><Textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} /></Field>
            <div className="flex items-center gap-3 md:col-span-2">
              <Switch checked={claims} onCheckedChange={setClaims} />
              <span className="text-sm text-ink-2">This evidence claims the service is PQC-ready (checked against inventory for contradictions)</span>
            </div>
            <div className="flex justify-end gap-2 md:col-span-2">
              <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
              <Button type="submit" disabled={busy}><FileUp /> {busy ? "Uploading…" : "Submit evidence"}</Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
