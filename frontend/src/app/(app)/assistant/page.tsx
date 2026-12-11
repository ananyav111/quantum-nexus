"use client";

import * as React from "react";
import {
  BookOpen,
  Bot,
  Database,
  ExternalLink,
  LoaderCircle,
  MessageSquarePlus,
  Plus,
  Search,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type {
  AiAnswer,
  AiCitation,
  AiConversationSummary,
  AiMode,
  AiProposedAction,
  AiStatus,
  AiWorkspaceRef,
} from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Field, Input, Textarea } from "@/components/ui/input";
import { ErrorState, Loading, PageHeader, Section } from "@/components/qn";
import { AiStructuredAnswer } from "@/components/ai-structured-answer";
import { cn, fmt } from "@/lib/utils";

interface ConversationDetail {
  id: number;
  title: string;
  mode: AiMode;
  messages: {
    id: number;
    role: "user" | "assistant";
    content: string;
    channel?: "voice" | "text";
    language?: string;
    mode: AiMode;
    provider: string;
    model: string;
    grounded_data: {
      intent?: string;
      facts?: string[];
      assumptions?: string[];
      predictions?: string[];
      optimisation_results?: string[];
      calculated_results?: string[];
      recommendations?: string[];
      missing_info?: string[];
      learn_more?: { term: string; explanation: string }[];
      citations?: AiCitation[];
      references?: AiWorkspaceRef[];
      proposed_actions?: AiProposedAction[];
      used_fallback?: boolean;
      fallback_reason?: string;
      notice?: string;
    };
    feedback: string;
    created_at: string;
  }[];
}

interface KnowledgeDoc {
  id: number;
  doc_key: string;
  scope: string;
  title: string;
  publisher: string;
  publication_date: string;
  version: string;
  source_url: string;
  domain: string;
  last_verified_at: string;
  ingestion_status: string;
  chunk_count: number;
}

interface KnowledgeResponse {
  documents: KnowledgeDoc[];
  matches: {
    chunk_id: number;
    document_id: number;
    title: string;
    publisher: string;
    version: string;
    source_url: string;
    section: string;
    content: string;
    score: number;
  }[];
}

const MODE_OPTIONS: { key: AiMode; label: string; desc: string }[] = [
  { key: "beginner", label: "Beginner Mode", desc: "Plain English, no jargon, Learn More glossary" },
  { key: "analyst", label: "Analyst Mode", desc: "Technical algorithm detail, weights & standards" },
  { key: "executive", label: "Executive Mode", desc: "Board summary, financial & strategic actions" },
];

export default function AssistantPage() {
  const { data: status, error: statusErr, reload: reloadStatus } = useApi<AiStatus>("/api/ai/status");
  const { data: convs, reload: reloadConvs } = useApi<AiConversationSummary[]>("/api/ai/conversations");
  const [tab, setTab] = React.useState<"chat" | "kb">("chat");
  const [selectedMode, setSelectedMode] = React.useState<AiMode | null>(null);
  const [activeConvId, setActiveConvId] = React.useState<number | null>(null);
  const [convDetail, setConvDetail] = React.useState<ConversationDetail | null>(null);
  const [prompt, setPrompt] = React.useState("");
  const [sending, setSending] = React.useState(false);

  // Knowledge base state
  const [kbQuery, setKbQuery] = React.useState("");
  const [kbSearchTerm, setKbSearchTerm] = React.useState("");
  const { data: kbData, reload: reloadKb } = useApi<KnowledgeResponse>(
    kbSearchTerm ? `/api/ai/knowledge?q=${encodeURIComponent(kbSearchTerm)}` : "/api/ai/knowledge"
  );
  const [showIngest, setShowIngest] = React.useState(false);
  const [ingestForm, setIngestForm] = React.useState({
    title: "",
    publisher: "Organisation PQC Governance",
    version: "1.0",
    source_url: "",
    content: "",
  });
  const [ingesting, setIngesting] = React.useState(false);

  const mode: AiMode = selectedMode ?? status?.preferred_ai_mode ?? "beginner";

  const loadConversation = async (id: number) => {
    setActiveConvId(id);
    try {
      const detail = await api.get<ConversationDetail>(`/api/ai/conversations/${id}`);
      setConvDetail(detail);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not load conversation");
    }
  };

  const handleModeChange = async (m: AiMode) => {
    setSelectedMode(m);
    try {
      await api.put("/api/ai/preferences", { preferred_ai_mode: m });
      toast.success(`Switched to ${m} mode`);
    } catch {
      // non-fatal
    }
  };

  const startNewConversation = () => {
    setActiveConvId(null);
    setConvDetail(null);
  };

  const deleteConv = async (id: number) => {
    try {
      await api.del(`/api/ai/conversations/${id}`);
      if (activeConvId === id) {
        setActiveConvId(null);
        setConvDetail(null);
      }
      reloadConvs();
      toast.success("Conversation deleted");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Delete failed");
    }
  };

  const sendQuestion = async (text: string) => {
    const clean = text.trim();
    if (!clean || sending) return;
    setSending(true);
    try {
      const res = await api.post<AiAnswer>("/api/ai/ask", {
        question: clean,
        mode,
        conversation_id: activeConvId,
      });
      setPrompt("");
      if (res.conversation_id) {
        await loadConversation(res.conversation_id);
        reloadConvs();
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to generate AI response");
    } finally {
      setSending(false);
    }
  };

  const handleFeedback = async (msgId: number, val: "up" | "down") => {
    try {
      await api.post(`/api/ai/messages/${msgId}/feedback`, { feedback: val });
      if (activeConvId) {
        await loadConversation(activeConvId);
      }
    } catch {
      toast.error("Feedback failed");
    }
  };

  const runAction = async (a: AiProposedAction) => {
    try {
      if (a.method === "POST") await api.post(a.endpoint, {});
      toast.success(`Executed: ${a.label}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Action failed");
    }
  };

  const submitIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (ingesting) return;
    setIngesting(true);
    try {
      await api.post("/api/ai/knowledge/ingest", ingestForm);
      toast.success("Document chunked and indexed into workspace knowledge base");
      setShowIngest(false);
      setIngestForm({ title: "", publisher: "Organisation PQC Governance", version: "1.0", source_url: "", content: "" });
      reloadKb();
      reloadStatus();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Ingestion failed");
    } finally {
      setIngesting(false);
    }
  };

  if (statusErr) return <ErrorState error={statusErr} retry={reloadStatus} />;
  if (!status) return <Loading label="Loading AI Knowledge Engine" />;

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="03 · Understand · AI Intelligence & RAG"
        title="Quantum Security Knowledge Assistant"
        description="Ask questions grounded in your organisation's verified posture and authoritative NIST, NSA, CISA, and IETF post-quantum standards. Facts are strictly separated from assumptions and recommendations."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Badge color={status.external_llm_available ? "#22C55E" : "#22D3EE"}>
              {status.external_llm_available ? `Provider: ${status.active_provider}` : "Deterministic Grounded RAG"}
            </Badge>
            <div className="flex rounded-lg border border-line bg-surface p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setTab("chat")}
                className={cn("rounded-md px-3 py-1 font-medium", tab === "chat" ? "bg-surface-2 text-ink" : "text-ink-2 hover:text-ink")}
              >
                Assistant Chat
              </button>
              <button
                type="button"
                onClick={() => setTab("kb")}
                className={cn("rounded-md px-3 py-1 font-medium", tab === "kb" ? "bg-surface-2 text-ink" : "text-ink-2 hover:text-ink")}
              >
                Knowledge Base ({status.kb_documents_global + status.kb_documents_org})
              </button>
            </div>
          </div>
        }
      />

      <div className="rounded-xl border border-line bg-surface/70 px-4 py-2.5 text-xs text-ink-2">
        <span className="font-semibold text-cyan">AI Engine Status:</span> {status.notice}
      </div>

      {tab === "chat" ? (
        <div className="grid gap-5 lg:grid-cols-[280px_1fr]">
          {/* Left rail: Mode & Conversations */}
          <div className="min-w-0 space-y-4">
            <Section title="Explanation Mode" description="Persisted per user across the platform">
              <div className="space-y-1.5">
                {MODE_OPTIONS.map((m) => (
                  <button
                    key={m.key}
                    type="button"
                    onClick={() => handleModeChange(m.key)}
                    className={cn(
                      "w-full rounded-lg border p-2.5 text-left transition-colors",
                      mode === m.key
                        ? "border-cyan/50 bg-cyan/10 text-ink"
                        : "border-line bg-surface-2/40 text-ink-2 hover:border-line hover:text-ink"
                    )}
                  >
                    <div className="text-xs font-semibold">{m.label}</div>
                    <div className="mt-0.5 text-[11px] text-ink-3">{m.desc}</div>
                  </button>
                ))}
              </div>
            </Section>

            <Section
              title="Conversations"
              action={
                <Button size="sm" variant="cyan" onClick={startNewConversation}>
                  <MessageSquarePlus className="size-3.5" /> New
                </Button>
              }
            >
              {!convs?.length ? (
                <p className="text-xs text-ink-3">No saved conversations yet. Ask a question to begin.</p>
              ) : (
                <div className="max-h-[340px] space-y-1.5 overflow-y-auto pr-1">
                  {convs.map((c) => (
                    <div
                      key={c.id}
                      className={cn(
                        "flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-xs transition-colors",
                        activeConvId === c.id ? "border-cyan/50 bg-cyan/10" : "border-line bg-surface-2/40 hover:bg-surface-2"
                      )}
                    >
                      <button
                        type="button"
                        onClick={() => loadConversation(c.id)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <div className="truncate font-medium text-ink">{c.title}</div>
                        <div className="text-[10px] text-ink-3">
                          {fmt.label(c.mode)} · {fmt.date(c.updated_at)}
                        </div>
                      </button>
                      <button
                        type="button"
                        onClick={() => deleteConv(c.id)}
                        className="rounded p-1 text-ink-3 hover:bg-surface hover:text-critical"
                        title="Delete conversation"
                      >
                        <Trash2 className="size-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </Section>
          </div>

          {/* Right main panel: Conversation & Composer */}
          <div className="min-w-0 flex flex-col rounded-[var(--radius-card)] border border-line bg-surface/80 p-4 sm:p-5">
            <div className="mb-4 space-y-2 border-b border-line-soft pb-3">
              <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-ink-3">
                <Sparkles className="size-3.5 text-cyan" /> Suggested Organisation &amp; PQC Questions
              </div>
              <div className="flex flex-wrap gap-1.5">
                {status.suggestions.map((s) => (
                  <button
                    key={s}
                    type="button"
                    disabled={sending}
                    onClick={() => sendQuestion(s)}
                    className="rounded-lg border border-line bg-surface-2/60 px-2.5 py-1.5 text-left text-xs text-ink-2 transition-colors hover:border-cyan/40 hover:text-ink disabled:opacity-50"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>

            <div className="min-h-[340px] flex-1 space-y-4 overflow-y-auto pr-1">
              {!convDetail?.messages?.length ? (
                <div className="flex h-full min-h-[240px] flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-line p-6 text-center">
                  <Bot className="size-7 text-cyan" />
                  <div className="text-sm font-medium">Ask the Quantum Nexus AI Assistant</div>
                  <p className="max-w-md text-xs text-ink-2">
                    Select a suggested prompt above or type your own question about NIST FIPS 203/204/205, HNDL urgency, RSA/ECC inventory, or specific suppliers.
                  </p>
                </div>
              ) : (
                convDetail.messages.map((m) =>
                  m.role === "user" ? (
                    <div key={m.id} className="ml-auto max-w-2xl rounded-xl border border-cyan/30 bg-cyan/10 px-4 py-2.5 text-sm text-ink">
                      {m.channel === "voice" ? (
                        <div className="mb-1 text-[10px] font-medium text-cyan">Voice · {(m.language ?? "en").toUpperCase()}</div>
                      ) : null}
                      {m.content}
                    </div>
                  ) : (
                    <div key={m.id} className="rounded-xl border border-line bg-surface-2/40 p-4">
                      <AiStructuredAnswer
                        answer={m.content}
                        mode={m.mode}
                        provider={m.provider}
                        model={m.model}
                        usedFallback={m.grounded_data?.used_fallback}
                        fallbackReason={m.grounded_data?.fallback_reason}
                        facts={m.grounded_data?.facts}
                        assumptions={m.grounded_data?.assumptions}
                        predictions={m.grounded_data?.predictions}
                        optimisationResults={m.grounded_data?.optimisation_results}
                        calculatedResults={m.grounded_data?.calculated_results}
                        recommendations={m.grounded_data?.recommendations}
                        missingInfo={m.grounded_data?.missing_info}
                        learnMore={m.grounded_data?.learn_more}
                        citations={m.grounded_data?.citations}
                        references={m.grounded_data?.references}
                        proposedActions={m.grounded_data?.proposed_actions}
                        notice={m.grounded_data?.notice}
                        feedback={m.feedback}
                        messageId={m.id}
                        onFeedback={handleFeedback}
                        onRunAction={runAction}
                      />
                    </div>
                  )
                )
              )}
              {sending ? (
                <div className="flex items-center gap-2 rounded-xl border border-line bg-surface-2/60 p-3 text-xs text-ink-2">
                  <LoaderCircle className="size-4 animate-spin text-cyan" /> Querying workspace data &amp; authoritative RAG knowledge…
                </div>
              ) : null}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendQuestion(prompt);
              }}
              className="mt-4 flex gap-2 border-t border-line-soft pt-3"
            >
              <Input
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder={`Ask in ${mode} mode…`}
                disabled={sending}
              />
              <Button type="submit" disabled={sending || !prompt.trim()}>
                <Send className="size-4" /> Ask
              </Button>
            </form>
          </div>
        </div>
      ) : (
        /* Knowledge Base Explorer */
        <div className="space-y-5">
          <Section
            title="Authoritative RAG Knowledge Sources"
            description="Indexed NIST, NSA, CISA, and IETF post-quantum cryptography documents and workspace policies."
            action={
              <Button size="sm" variant="cyan" onClick={() => setShowIngest((v) => !v)}>
                <Plus className="size-3.5" /> {showIngest ? "Cancel" : "Ingest Policy / Guidance"}
              </Button>
            }
          >
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setKbSearchTerm(kbQuery);
              }}
              className="mb-4 flex flex-wrap gap-2"
            >
              <Input
                className="flex-1 min-w-[200px]"
                value={kbQuery}
                onChange={(e) => setKbQuery(e.target.value)}
                placeholder="Search indexed knowledge chunks (e.g., ML-KEM, Shor, HNDL, CNSA 2.0)…"
              />
              <Button type="submit" variant="secondary">
                <Search className="size-3.5" /> Retrieve Chunks
              </Button>
            </form>

            {showIngest ? (
              <form onSubmit={submitIngest} className="mb-5 space-y-3 rounded-xl border border-cyan/30 bg-surface-2/40 p-4">
                <div className="text-xs font-semibold text-cyan">Add Organisation-Scoped Knowledge Document</div>
                <div className="grid gap-3 md:grid-cols-3">
                  <Field label="Document title">
                    <Input required value={ingestForm.title} onChange={(e) => setIngestForm({ ...ingestForm, title: e.target.value })} placeholder="Internal PQC Transition Policy" />
                  </Field>
                  <Field label="Publisher">
                    <Input value={ingestForm.publisher} onChange={(e) => setIngestForm({ ...ingestForm, publisher: e.target.value })} />
                  </Field>
                  <Field label="Reference URL (optional)">
                    <Input value={ingestForm.source_url} onChange={(e) => setIngestForm({ ...ingestForm, source_url: e.target.value })} placeholder="https://…" />
                  </Field>
                </div>
                <Field label="Content (sanitised automatically against prompt injection)">
                  <Textarea
                    required
                    rows={4}
                    value={ingestForm.content}
                    onChange={(e) => setIngestForm({ ...ingestForm, content: e.target.value })}
                    placeholder="Paste guidance paragraphs or internal cryptographic baseline rules (min 20 chars)…"
                  />
                </Field>
                <div className="flex justify-end gap-2">
                  <Button type="submit" disabled={ingesting}>
                    {ingesting ? "Indexing…" : "Chunk & Index Document"}
                  </Button>
                </div>
              </form>
            ) : null}

            {kbData?.matches?.length ? (
              <div className="mb-5 space-y-2">
                <div className="text-xs font-semibold text-cyan">Top Retrieved Chunks for &ldquo;{kbSearchTerm}&rdquo;</div>
                {kbData.matches.map((m) => (
                  <div key={m.chunk_id} className="rounded-lg border border-cyan/25 bg-cyan/5 p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-semibold text-ink">
                      <span>{m.title} — {m.section}</span>
                      <span className="font-mono text-[11px] text-cyan">score {m.score}</span>
                    </div>
                    <p className="mt-1 leading-relaxed text-ink-2">{m.content}</p>
                  </div>
                ))}
              </div>
            ) : null}

            <div className="grid gap-3 md:grid-cols-2">
              {(kbData?.documents ?? []).map((d) => (
                <div key={d.id} className="rounded-xl border border-line bg-surface-2/40 p-3.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-semibold text-ink">{d.title}</div>
                    <Badge color={d.scope === "organisation" ? "#A855F7" : "#22D3EE"}>
                      {d.scope === "organisation" ? "Workspace" : "Authoritative"}
                    </Badge>
                  </div>
                  <div className="mt-1 text-ink-2">
                    <BookOpen className="mr-1 inline size-3 text-ink-3" />
                    {d.publisher} · v{d.version} · Published {d.publication_date || "N/A"}
                  </div>
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-3">
                    <span className="inline-flex items-center gap-1">
                      <Database className="size-3" /> {d.chunk_count} chunks · {d.ingestion_status}
                    </span>
                    {d.source_url ? (
                      <a href={d.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-cyan hover:underline">
                        Source <ExternalLink className="size-3" />
                      </a>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          </Section>
        </div>
      )}
    </div>
  );
}
