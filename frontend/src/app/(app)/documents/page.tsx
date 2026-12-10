"use client";

import * as React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileCheck2,
  FileSearch,
  FileWarning,
  LoaderCircle,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type { DocumentAnalysisRow, SupplierRow } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section } from "@/components/qn";
import { cn, fmt } from "@/lib/utils";

export default function DocumentsPage() {
  const { data: docs, error, reload } = useApi<DocumentAnalysisRow[]>("/api/documents");
  const { data: supData } = useApi<{ items: SupplierRow[] }>("/api/suppliers?limit=100");
  const suppliers = supData?.items ?? [];

  const [selectedId, setSelectedId] = React.useState<number | null>(null);
  const [uploadSupId, setUploadSupId] = React.useState("");
  const [importSupId, setImportSupId] = React.useState("");
  const [selectedFindings, setSelectedFindings] = React.useState<number[]>([]);
  const [uploading, setUploading] = React.useState(false);
  const [importing, setImporting] = React.useState(false);
  const [dragging, setDragging] = React.useState(false);
  const fileRef = React.useRef<HTMLInputElement | null>(null);

  const activeDoc = React.useMemo(() => {
    if (!docs?.length) return null;
    return docs.find((d) => d.id === selectedId) ?? docs[0];
  }, [docs, selectedId]);

  const selectDoc = (doc: DocumentAnalysisRow) => {
    setSelectedId(doc.id);
    setSelectedFindings((doc.findings ?? []).map((f) => f.id));
    setImportSupId(String(doc.supplier_id ?? suppliers[0]?.id ?? ""));
  };

  const handleFile = async (file: File) => {
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      if (uploadSupId) fd.append("supplier_id", uploadSupId);
      const res = await api.upload<DocumentAnalysisRow>("/api/documents/analyze", fd);
      await reload();
      selectDoc(res);
      if (res.status === "failed") {
        toast.error(res.error_message || "Document could not be parsed");
      } else {
        toast.success(`Analysed ${res.file_name}: ${res.findings.length} finding(s)`);
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handleImport = async () => {
    if (!activeDoc || importing) return;
    const targetSup = Number(importSupId || activeDoc.supplier_id || suppliers[0]?.id);
    if (!targetSup) {
      toast.error("Please select or create a supplier first");
      return;
    }
    const indices = selectedFindings.length ? selectedFindings : activeDoc.findings.map((f) => f.id);
    setImporting(true);
    try {
      const r = await api.post<{ imported: number; skipped_verified: number; skipped_duplicate: number; supplier_name: string }>(
        `/api/documents/${activeDoc.id}/import`,
        { supplier_id: targetSup, finding_indices: indices }
      );
      toast.success(
        `Imported ${r.imported} asset(s) to ${r.supplier_name}` +
          (r.skipped_verified ? ` · preserved ${r.skipped_verified} verified asset(s)` : "")
      );
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Import failed");
    } finally {
      setImporting(false);
    }
  };

  const toggleFinding = (fid: number) => {
    setSelectedFindings((prev) => (prev.includes(fid) ? prev.filter((x) => x !== fid) : [...prev, fid]));
  };

  if (error) return <ErrorState error={error} retry={reload} />;
  if (!docs) return <Loading label="Loading Document Intelligence" />;

  const certs = (activeDoc?.extracted_metadata?.certificates as Record<string, unknown>[] | undefined) ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="01 · Discover · Document Intelligence"
        title="AI Document Intelligence"
        description="Safely extract cryptographic algorithms, certificates, expiration dates, and supplier dependencies from PDF, DOCX, CSV, XLSX, CycloneDX CBOM JSON, and X.509 certificate files."
      />

      {/* Upload Dropzone */}
      <Section
        title="Upload & Extract Cryptographic Evidence"
        description="Files are validated for extension and size, sanitised against prompt injection, and stored outside web roots. Authorised reviewers confirm before importing findings."
      >
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const f = e.dataTransfer.files?.[0];
            if (f) handleFile(f);
          }}
          className={cn(
            "flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed p-6 text-center transition-colors",
            dragging ? "border-cyan bg-cyan/10" : "border-line bg-surface-2/40"
          )}
        >
          <input
            ref={fileRef}
            type="file"
            className="hidden"
            accept=".pdf,.docx,.csv,.xlsx,.json,.pem,.crt,.cer,.der,.txt,.conf,.yaml,.yml,.log,.md"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleFile(f);
            }}
          />
          {uploading ? <LoaderCircle className="size-8 animate-spin text-cyan" /> : <Upload className="size-8 text-cyan" />}
          <div>
            <div className="text-sm font-medium">Drop PDF, DOCX, CSV, XLSX, CBOM JSON, or X.509 Certificate here</div>
            <p className="mt-1 text-xs text-ink-2">
              Supported: .pdf, .docx, .csv, .xlsx, .json (CycloneDX CBOM), .pem, .crt, .cer, .der, .txt
            </p>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-2">
            <Select
              aria-label="Optional linked supplier"
              value={uploadSupId}
              onChange={(e) => setUploadSupId(e.target.value)}
              className="text-xs"
            >
              <option value="">Auto / assign supplier later…</option>
              {suppliers.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
            <Button type="button" disabled={uploading} onClick={() => fileRef.current?.click()}>
              <FileSearch className="size-4" /> Select &amp; Analyse File
            </Button>
          </div>
        </div>
      </Section>

      {/* Main Split: History + Inspector */}
      <div className="grid gap-5 lg:grid-cols-[320px_1fr]">
        <Section title="Document Processing History" description={`${docs.length} workspace upload(s)`}>
          {!docs.length ? (
            <Empty title="No documents analysed yet">Upload any supported document above to inspect cryptographic findings.</Empty>
          ) : (
            <div className="max-h-[560px] space-y-2 overflow-y-auto pr-1">
              {docs.map((d) => {
                const isSelected = activeDoc?.id === d.id;
                return (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => selectDoc(d)}
                    className={cn(
                      "w-full rounded-xl border p-3 text-left text-xs transition-colors",
                      isSelected ? "border-cyan/50 bg-cyan/10" : "border-line bg-surface-2/40 hover:bg-surface-2"
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-semibold text-ink">{d.file_name}</span>
                      <Badge color={d.status === "failed" ? "#EF4444" : d.status === "imported" ? "#22C55E" : "#22D3EE"}>
                        {d.status}
                      </Badge>
                    </div>
                    <div className="mt-1 flex items-center justify-between text-[11px] text-ink-3">
                      <span>{d.file_ext.toUpperCase()} · {d.findings.length} finding(s)</span>
                      <span>{fmt.date(d.created_at)}</span>
                    </div>
                    {d.status === "failed" && d.error_message ? (
                      <div className="mt-1 truncate text-[11px] text-critical">{d.error_message}</div>
                    ) : null}
                  </button>
                );
              })}
            </div>
          )}
        </Section>

        <div className="min-w-0 space-y-4">
          {!activeDoc ? (
            <Section title="Extraction Inspector">
              <Empty title="Select a document">Choose an uploaded file from history to review findings and import verified assets.</Empty>
            </Section>
          ) : (
            <>
              <Section
                title={activeDoc.file_name}
                description={activeDoc.summary}
                action={
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge color={activeDoc.confidence_level === "high" ? "#22C55E" : activeDoc.confidence_level === "medium" ? "#22D3EE" : "#F59E0B"}>
                      {fmt.label(activeDoc.confidence_level)} confidence
                    </Badge>
                    <Badge color={activeDoc.status === "failed" ? "#EF4444" : "#3B82F6"}>{activeDoc.status}</Badge>
                  </div>
                }
              >
                {activeDoc.status === "failed" ? (
                  <div className="flex items-start gap-2.5 rounded-xl border border-critical/35 bg-critical/10 p-3.5 text-xs text-critical">
                    <FileWarning className="mt-0.5 size-4 shrink-0" />
                    <div>
                      <div className="font-semibold">Parsing Error</div>
                      <div className="mt-0.5 text-ink-2">{activeDoc.error_message || "Malformed file structure."}</div>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <div className="grid gap-2 text-xs sm:grid-cols-3">
                      <div className="rounded-lg border border-line bg-surface-2/50 p-2.5">
                        <div className="text-[10px] uppercase tracking-wider text-ink-3">Format</div>
                        <div className="mt-0.5 font-mono text-ink">{String(activeDoc.extracted_metadata?.format ?? activeDoc.file_ext)}</div>
                      </div>
                      <div className="rounded-lg border border-line bg-surface-2/50 p-2.5">
                        <div className="text-[10px] uppercase tracking-wider text-ink-3">SHA-256 Digest</div>
                        <div className="mt-0.5 truncate font-mono text-ink-2" title={activeDoc.file_sha256}>{activeDoc.file_sha256.slice(0, 18)}…</div>
                      </div>
                      <div className="rounded-lg border border-line bg-surface-2/50 p-2.5">
                        <div className="text-[10px] uppercase tracking-wider text-ink-3">Imported to Inventory</div>
                        <div className="mt-0.5 font-mono text-ink">{activeDoc.imported_count} asset(s)</div>
                      </div>
                    </div>

                    {certs.length > 0 ? (
                      <div className="rounded-xl border border-cyan/30 bg-cyan/5 p-3.5 text-xs">
                        <div className="mb-2 flex items-center gap-1.5 font-semibold text-cyan">
                          <FileCheck2 className="size-4" /> X.509 Certificate Metadata ({certs.length})
                        </div>
                        <div className="space-y-2">
                          {certs.map((c, idx) => (
                            <div key={idx} className="grid gap-2 rounded-lg border border-line bg-surface/80 p-3 sm:grid-cols-2">
                              <div><span className="text-ink-3">Subject:</span> <span className="font-mono text-ink">{String(c.subject)}</span></div>
                              <div><span className="text-ink-3">Issuer:</span> <span className="font-mono text-ink">{String(c.issuer)}</span></div>
                              <div><span className="text-ink-3">Public Key:</span> <span className="font-mono text-ink">{String(c.public_key_algorithm)} {c.key_size ? `(${c.key_size}-bit)` : ""}</span></div>
                              <div><span className="text-ink-3">Signature:</span> <span className="font-mono text-ink">{String(c.signature_algorithm)}</span></div>
                              <div><span className="text-ink-3">Valid Until:</span> <span className="font-mono text-ink">{fmt.date(String(c.not_valid_after))} {c.expired ? "(EXPIRED)" : ""}</span></div>
                              <div><span className="text-ink-3">Serial:</span> <span className="font-mono text-ink-2">{String(c.serial_number).slice(0, 22)}</span></div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ) : null}

                    {/* Extracted Cryptographic Findings Table */}
                    <div>
                      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                        <h4 className="text-xs font-semibold uppercase tracking-wider text-ink-2">
                          Extracted Cryptographic Findings ({activeDoc.findings.length})
                        </h4>
                        {activeDoc.findings.length > 0 && suppliers.length > 0 ? (
                          <div className="flex flex-wrap items-center gap-2">
                            <Select
                              aria-label="Import target supplier"
                              value={importSupId || String(activeDoc.supplier_id ?? suppliers[0]?.id ?? "")}
                              onChange={(e) => setImportSupId(e.target.value)}
                              className="h-8 text-xs"
                            >
                              {suppliers.map((s) => (
                                <option key={s.id} value={s.id}>
                                  {s.name}
                                </option>
                              ))}
                            </Select>
                            <Button size="sm" variant="cyan" disabled={importing} onClick={handleImport}>
                              <Download className="size-3.5" /> {importing ? "Importing…" : "Import Confirmed / Selected"}
                            </Button>
                          </div>
                        ) : null}
                      </div>

                      {!activeDoc.findings.length ? (
                        <div className="rounded-lg border border-dashed border-line p-4 text-xs text-ink-2">
                          No cryptographic findings detected in this document.
                        </div>
                      ) : (
                        <div className="overflow-x-auto rounded-xl border border-line">
                          <table className="w-full text-left text-xs">
                            <thead className="border-b border-line bg-surface-2/80 text-[11px] uppercase tracking-wider text-ink-3">
                              <tr>
                                <th className="p-2.5">Pick</th>
                                <th className="p-2.5">Asset / Component</th>
                                <th className="p-2.5">Algorithm</th>
                                <th className="p-2.5">Quantum Risk</th>
                                <th className="p-2.5">Certainty</th>
                                <th className="p-2.5">Evidence</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-line-soft">
                              {activeDoc.findings.map((f) => {
                                const checked = selectedFindings.length ? selectedFindings.includes(f.id) : true;
                                return (
                                  <tr key={f.id} className="hover:bg-surface-2/40">
                                    <td className="p-2.5">
                                      <input
                                        type="checkbox"
                                        checked={checked}
                                        onChange={() => toggleFinding(f.id)}
                                        aria-label={`Select ${f.asset_name}`}
                                      />
                                    </td>
                                    <td className="p-2.5 font-medium text-ink">
                                      {f.asset_name}
                                      <div className="text-[11px] text-ink-3">{f.location}</div>
                                    </td>
                                    <td className="p-2.5 font-mono text-ink">
                                      {f.algorithm}
                                      {f.key_size ? ` · ${f.key_size}b` : ""}
                                    </td>
                                    <td className="p-2.5">
                                      {f.quantum_vulnerable ? (
                                        <span className="inline-flex items-center gap-1 text-critical">
                                          <ShieldAlert className="size-3.5" /> Vulnerable
                                        </span>
                                      ) : (
                                        <span className="inline-flex items-center gap-1 text-low">
                                          <ShieldCheck className="size-3.5" /> PQC / Safe
                                        </span>
                                      )}
                                    </td>
                                    <td className="p-2.5">
                                      <Badge color={f.certainty === "confirmed" ? "#22C55E" : "#F59E0B"}>
                                        {f.certainty}
                                      </Badge>
                                    </td>
                                    <td className="max-w-[260px] truncate p-2.5 text-ink-2" title={f.evidence}>
                                      {f.evidence}
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>

                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="rounded-xl border border-line bg-surface-2/40 p-3.5 text-xs">
                        <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-warning">
                          <AlertTriangle className="size-3.5" /> Missing Information
                        </div>
                        {activeDoc.missing_info.length ? (
                          <ul className="space-y-1 text-ink-2">
                            {activeDoc.missing_info.map((m, i) => (
                              <li key={i}>• {m}</li>
                            ))}
                          </ul>
                        ) : (
                          <p className="text-ink-3">No obvious metadata gaps flagged.</p>
                        )}
                      </div>
                      <div className="rounded-xl border border-line bg-surface-2/40 p-3.5 text-xs">
                        <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-cyan">
                          <CheckCircle2 className="size-3.5" /> Recommended Actions
                        </div>
                        <ul className="space-y-1 text-ink-2">
                          {activeDoc.recommendations.map((r, i) => (
                            <li key={i}>• {r}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                )}
              </Section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
