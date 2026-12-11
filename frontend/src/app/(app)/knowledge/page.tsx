"use client";

import * as React from "react";
import { BookOpen, ExternalLink, HelpCircle, Search } from "lucide-react";
import { useApi } from "@/lib/api";
import type { AiMode, KnowledgeCentreResp } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Empty, ErrorState, Loading, PageHeader, Section } from "@/components/qn";

export default function KnowledgePage() {
  const [q, setQ] = React.useState("");
  const [mode, setMode] = React.useState<AiMode>("beginner");
  const path = React.useMemo(() => {
    const p = new URLSearchParams({ mode });
    if (q.trim()) p.set("q", q.trim());
    return `/api/governance/knowledge?${p.toString()}`;
  }, [q, mode]);

  const kc = useApi<KnowledgeCentreResp>(path);

  if (kc.error) return <ErrorState error={kc.error} retry={kc.reload} />;
  if (!kc.data) return <Loading label="Loading Quantum Security Knowledge Centre" />;

  const { topics, faqs, authoritative_kb } = kc.data;

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="07 · Learn & Compare · Feature #34"
        title="Quantum Security Knowledge Centre"
        description="Structured educational reference connecting NIST FIPS 203/204/205, HNDL, Mosca urgency, and supplier risk concepts across Beginner, Analyst, and Executive explanations."
        actions={
          <div className="flex rounded-lg border border-line bg-surface p-0.5 text-xs">
            {(["beginner", "analyst", "executive"] as AiMode[]).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMode(m)}
                className={`rounded-md px-3 py-1 capitalize font-medium ${mode === m ? "bg-cyan/15 text-cyan" : "text-ink-2"}`}
              >
                {m}
              </button>
            ))}
          </div>
        }
      />

      <div className="relative max-w-md">
        <Search className="pointer-events-none absolute left-3 top-2.5 size-4 text-ink-3" />
        <Input className="pl-9" placeholder="Search PQC topics (ML-KEM, HNDL, CBOM, RSA)…" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>

      <Section title={`Core PQC & Risk Concepts (${mode.toUpperCase()} Level)`} description="Switch modes above to toggle between plain-English fundamentals, cryptographic engineering details, and executive summaries.">
        {!topics.length ? (
          <Empty title="No matching topics" />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {topics.map((t) => (
              <div key={t.id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-ink">{t.title}</span>
                  <Badge color="#22D3EE">{t.category}</Badge>
                </div>
                <p className="leading-relaxed text-ink-2">{t[mode]}</p>
                <div className="text-[11px] text-ink-3">Source: {t.source}</div>
              </div>
            ))}
          </div>
        )}
      </Section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Frequently Asked Questions">
          <div className="space-y-3">
            {faqs.map((f, i) => (
              <div key={i} className="rounded-lg border border-line bg-surface-2/40 p-3 text-xs">
                <div className="flex items-center gap-1.5 font-medium text-cyan">
                  <HelpCircle className="size-3.5" /> {f.q}
                </div>
                <p className="mt-1.5 text-ink-2">{f.a}</p>
              </div>
            ))}
          </div>
        </Section>

        <Section title="Authoritative RAG Knowledge Sources">
          <div className="space-y-3">
            {authoritative_kb.map((k) => (
              <div key={k.chunk_id} className="rounded-lg border border-line bg-surface-2/40 p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 font-medium text-ink"><BookOpen className="size-3.5 text-cyan" /> {k.title}</span>
                  {k.source_url ? (
                    <a href={k.source_url} target="_blank" rel="noreferrer" className="text-cyan hover:underline inline-flex items-center gap-1">
                      Ref <ExternalLink className="size-3" />
                    </a>
                  ) : null}
                </div>
                <div className="text-[11px] text-ink-3">{k.publisher} · {k.section} ({k.version})</div>
                <p className="mt-1.5 text-ink-2">{k.excerpt}</p>
              </div>
            ))}
          </div>
        </Section>
      </div>
    </div>
  );
}
