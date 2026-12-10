"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  Check,
  Globe,
  LoaderCircle,
  Lock,
  MessageSquare,
  MessageSquarePlus,
  Mic,
  MicOff,
  Navigation,
  Pause,
  Play,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  Volume2,
  VolumeX,
} from "lucide-react";
import { toast } from "sonner";
import { api, useApi } from "@/lib/api";
import type {
  AiCitation,
  AiConversationSummary,
  AiMode,
  AiProposedAction,
  AiWorkspaceRef,
  VoiceCommandResponse,
  VoiceLang,
  VoiceStatusResponse,
} from "@/lib/types";
import {
  VOICE_LANG_BCP47,
  VOICE_LANG_LABELS,
  describeSpeechError,
  getSpeechRecognitionCtor,
  getVoicesForLanguage,
  isTtsSupported,
  pauseSpeaking,
  queryMicrophonePermission,
  resumeSpeaking,
  speakText,
  stopSpeaking,
  type SpeechRecognitionLike,
} from "@/lib/voice";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, Select } from "@/components/ui/input";
import { ErrorState, Loading, PageHeader, Section } from "@/components/qn";
import { AiStructuredAnswer } from "@/components/ai-structured-answer";
import { cn, fmt } from "@/lib/utils";

const noopSub = () => () => {};

interface ConversationDetail {
  id: number;
  title: string;
  mode: AiMode;
  messages: {
    id: number;
    role: "user" | "assistant";
    content: string;
    channel?: "voice" | "text";
    language?: VoiceLang;
    mode: AiMode;
    provider: string;
    model: string;
    grounded_data: {
      intent?: string;
      command_type?: string;
      facts?: string[];
      assumptions?: string[];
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

export default function VoicePage() {
  const router = useRouter();
  const sttSupported = React.useSyncExternalStore(noopSub, () => getSpeechRecognitionCtor() !== null, () => false);
  const ttsSupported = React.useSyncExternalStore(noopSub, () => isTtsSupported(), () => false);

  const { data: status, error: statusErr, reload: reloadStatus } = useApi<VoiceStatusResponse>("/api/voice/status");
  const { data: convs, reload: reloadConvs } = useApi<AiConversationSummary[]>("/api/ai/conversations");

  const [langOverride, setLangOverride] = React.useState<VoiceLang | null>(null);
  const [modeOverride, setModeOverride] = React.useState<AiMode | null>(null);
  const [voiceEnabledOverride, setVoiceEnabledOverride] = React.useState<boolean | null>(null);
  const [autoDetect, setAutoDetect] = React.useState(true);

  const [activeConvId, setActiveConvId] = React.useState<number | null>(null);
  const [convDetail, setConvDetail] = React.useState<ConversationDetail | null>(null);

  // Speech capture & playback states
  const [micState, setMicState] = React.useState<"idle" | "listening" | "paused">("idle");
  const [micPerm, setMicPerm] = React.useState<"granted" | "denied" | "prompt" | "unsupported">("prompt");
  const [micError, setMicError] = React.useState("");
  const [transcript, setTranscript] = React.useState("");
  const [processing, setProcessing] = React.useState(false);

  const [speakState, setSpeakState] = React.useState<"idle" | "speaking" | "paused">("idle");
  const [rate, setRate] = React.useState(1.0);
  const [volume, setVolume] = React.useState(1.0);
  const [selectedVoiceURI, setSelectedVoiceURI] = React.useState("");
  const [browserVoices, setBrowserVoices] = React.useState<{ voices: SpeechSynthesisVoice[]; exactMatchCount: number }>({
    voices: [],
    exactMatchCount: 0,
  });

  const [lastRes, setLastRes] = React.useState<VoiceCommandResponse | null>(null);
  const [pendingNav, setPendingNav] = React.useState<{ route: string; label: string } | null>(null);

  const recRef = React.useRef<SpeechRecognitionLike | null>(null);
  const navTimerRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);
  const pausedBufferRef = React.useRef("");

  const lang: VoiceLang = langOverride ?? status?.preferred_language ?? "en";
  const mode: AiMode = modeOverride ?? status?.preferred_ai_mode ?? "beginner";
  const voiceEnabled = voiceEnabledOverride ?? status?.preferred_voice_enabled ?? true;

  React.useEffect(() => {
    let alive = true;
    queryMicrophonePermission().then((p) => {
      if (alive) setMicPerm(sttSupported ? p : "unsupported");
    });
    return () => {
      alive = false;
    };
  }, [sttSupported]);

  React.useEffect(() => {
    if (!ttsSupported) return;
    const refreshVoices = () => setBrowserVoices(getVoicesForLanguage(lang));
    refreshVoices();
    window.speechSynthesis.onvoiceschanged = refreshVoices;
    return () => {
      window.speechSynthesis.onvoiceschanged = null;
    };
  }, [lang, ttsSupported]);

  React.useEffect(() => {
    return () => {
      recRef.current?.abort();
      stopSpeaking();
      if (navTimerRef.current) clearTimeout(navTimerRef.current);
    };
  }, []);

  const loadConversation = async (id: number) => {
    setActiveConvId(id);
    try {
      const detail = await api.get<ConversationDetail>(`/api/ai/conversations/${id}`);
      setConvDetail(detail);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not load conversation");
    }
  };

  const playSpeech = (text: string, targetLang: VoiceLang) => {
    if (!voiceEnabled || !ttsSupported || !text.trim()) return;
    speakText({
      text,
      lang: targetLang,
      rate,
      volume,
      voiceURI: selectedVoiceURI || undefined,
      onStart: () => setSpeakState("speaking"),
      onEnd: () => setSpeakState("idle"),
      onError: () => setSpeakState("idle"),
    });
  };

  const interruptAudio = () => {
    stopSpeaking();
    setSpeakState("idle");
  };

  const cancelPendingNav = () => {
    if (navTimerRef.current) {
      clearTimeout(navTimerRef.current);
      navTimerRef.current = null;
    }
    setPendingNav(null);
    toast.info("Navigation cancelled");
  };

  const submitTranscript = async (rawText: string) => {
    const clean = rawText.trim();
    if (!clean || processing) return;
    interruptAudio();
    if (navTimerRef.current) clearTimeout(navTimerRef.current);
    setPendingNav(null);
    setProcessing(true);
    setMicError("");
    try {
      const res = await api.post<VoiceCommandResponse>("/api/voice/command", {
        transcript: clean,
        language: lang,
        auto_detect: autoDetect,
        mode,
        conversation_id: activeConvId,
        channel: "voice",
      });
      setLastRes(res);
      setTranscript("");
      pausedBufferRef.current = "";
      if (res.language !== lang) setLangOverride(res.language);
      if (res.conversation_id) {
        await loadConversation(res.conversation_id);
        reloadConvs();
      }
      if (voiceEnabled && res.spoken_text) {
        playSpeech(res.spoken_text, res.language);
      }
      if (res.command_type === "navigate" && res.navigation?.authorized && res.navigation.route) {
        const dest = res.navigation.route;
        const label = res.navigation.label;
        setPendingNav({ route: dest, label });
        navTimerRef.current = setTimeout(() => {
          setPendingNav(null);
          router.push(dest);
        }, 1600);
      } else if (res.command_type === "navigate" && !res.navigation?.authorized) {
        toast.error(res.answer);
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Voice command failed");
    } finally {
      setProcessing(false);
    }
  };

  const startRecognition = (keepBuffer = false) => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setMicPerm("unsupported");
      setMicError("Web Speech recognition is not supported by this browser. Use the command bar below.");
      return;
    }
    interruptAudio();
    setMicError("");
    if (!keepBuffer) {
      pausedBufferRef.current = "";
      setTranscript("");
    }
    try {
      const rec = new Ctor();
      rec.lang = VOICE_LANG_BCP47[lang];
      rec.continuous = true;
      rec.interimResults = true;
      rec.maxAlternatives = 1;
      rec.onstart = () => {
        setMicState("listening");
        setMicPerm("granted");
      };
      rec.onresult = (ev) => {
        let finalPart = pausedBufferRef.current;
        let interim = "";
        for (let i = ev.resultIndex; i < ev.results.length; i += 1) {
          const piece = ev.results[i][0]?.transcript ?? "";
          if (ev.results[i].isFinal) {
            finalPart = `${finalPart} ${piece}`.trim();
          } else {
            interim += piece;
          }
        }
        pausedBufferRef.current = finalPart;
        setTranscript(`${finalPart} ${interim}`.trim());
      };
      rec.onerror = (ev) => {
        if (ev.error === "not-allowed" || ev.error === "service-not-allowed") {
          setMicPerm("denied");
        }
        if (ev.error !== "aborted") {
          setMicError(describeSpeechError(ev.error));
        }
        setMicState("idle");
        recRef.current = null;
      };
      rec.onend = () => {
        recRef.current = null;
        setMicState((cur) => (cur === "paused" ? "paused" : "idle"));
      };
      recRef.current = rec;
      rec.start();
    } catch {
      setMicState("idle");
      setMicError("Unable to access microphone.");
    }
  };

  const pauseMic = () => {
    setMicState("paused");
    try {
      recRef.current?.stop();
    } catch {
      // ignore
    }
    recRef.current = null;
  };

  const stopAndSubmitMic = () => {
    try {
      recRef.current?.stop();
    } catch {
      // ignore
    }
    recRef.current = null;
    setMicState("idle");
    const captured = transcript.trim() || pausedBufferRef.current.trim();
    if (captured) {
      void submitTranscript(captured);
    }
  };

  const abortMic = () => {
    try {
      recRef.current?.abort();
    } catch {
      // ignore
    }
    recRef.current = null;
    pausedBufferRef.current = "";
    setMicState("idle");
    setTranscript("");
  };

  const updatePref = async (patch: { preferred_language?: VoiceLang; preferred_ai_mode?: AiMode; preferred_voice_enabled?: boolean }) => {
    if (patch.preferred_language) {
      setLangOverride(patch.preferred_language);
      setSelectedVoiceURI("");
    }
    if (patch.preferred_ai_mode) setModeOverride(patch.preferred_ai_mode);
    if (patch.preferred_voice_enabled !== undefined) {
      setVoiceEnabledOverride(patch.preferred_voice_enabled);
      if (!patch.preferred_voice_enabled) interruptAudio();
    }
    try {
      await api.put("/api/voice/preferences", patch);
    } catch {
      // non-fatal
    }
  };

  const handleConfirmSensitive = async (confirmed: boolean) => {
    if (!lastRes?.sensitive_action) return;
    try {
      const r = await api.post<{ confirmed: boolean; executed: boolean; message: string }>("/api/voice/confirm", {
        action_type: lastRes.sensitive_action.action_type,
        summary: lastRes.sensitive_action.summary,
        confirmed,
      });
      toast[confirmed ? "success" : "info"](r.message);
      setLastRes(null);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Action blocked");
    }
  };

  const handleFeedback = async (msgId: number, val: "up" | "down") => {
    try {
      await api.post(`/api/ai/messages/${msgId}/feedback`, { feedback: val });
      if (activeConvId) await loadConversation(activeConvId);
    } catch {
      toast.error("Feedback failed");
    }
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

  if (statusErr) return <ErrorState error={statusErr} retry={reloadStatus} />;
  if (!status) return <Loading label="Loading Voice Intelligence" />;

  const lastAssistantMsg = convDetail?.messages.filter((m) => m.role === "assistant").slice(-1)[0];

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="03 · Understand · Multilingual Voice Intelligence"
        title="Voice Assistant & Hands-Free Navigation"
        description="Speak naturally in English, Hindi, or Kannada to query Quantum Nexus RAG intelligence or navigate authorised routes. Sensitive commands always require explicit confirmation."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Badge color="#22C55E">
              <ShieldCheck className="mr-1 size-3" /> Raw Audio Not Stored
            </Badge>
            <Button
              size="sm"
              variant={voiceEnabled ? "cyan" : "secondary"}
              onClick={() => updatePref({ preferred_voice_enabled: !voiceEnabled })}
            >
              {voiceEnabled ? <Volume2 className="size-3.5" /> : <VolumeX className="size-3.5" />}
              {voiceEnabled ? "Voice Output On" : "Text-Only Mode"}
            </Button>
          </div>
        }
      />

      <div className="grid gap-5 lg:grid-cols-[310px_1fr]">
        {/* Left column: Language, AI Mode, History, Authorised Routes */}
        <div className="min-w-0 space-y-4">
          <Section title="Language & Voice Settings" description="Technical terms (RSA, ECC, ML-KEM, ML-DSA, HNDL, TLS) stay preserved">
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-3 gap-1.5">
                {status.languages.map((l) => (
                  <button
                    key={l.code}
                    type="button"
                    onClick={() => updatePref({ preferred_language: l.code })}
                    className={cn(
                      "rounded-lg border px-2 py-2 text-center transition-colors",
                      lang === l.code ? "border-cyan/50 bg-cyan/10 text-ink" : "border-line bg-surface-2/40 text-ink-2 hover:text-ink"
                    )}
                  >
                    <div className="font-semibold">{l.native_label}</div>
                    <div className="text-[10px] text-ink-3">{l.label}</div>
                  </button>
                ))}
              </div>

              <label className="flex cursor-pointer items-center justify-between rounded-lg border border-line bg-surface-2/40 px-2.5 py-2">
                <span className="flex items-center gap-1.5 text-ink-2">
                  <Globe className="size-3.5 text-cyan" /> Auto-detect script
                </span>
                <input type="checkbox" checked={autoDetect} onChange={(e) => setAutoDetect(e.target.checked)} />
              </label>

              <div>
                <div className="mb-1 text-[11px] font-medium text-ink-2">AI Explanation Mode</div>
                <Select
                  aria-label="Voice AI mode"
                  value={mode}
                  onChange={(e) => updatePref({ preferred_ai_mode: e.target.value as AiMode })}
                  className="w-full text-xs"
                >
                  <option value="beginner">Beginner Mode (Plain English + glossary)</option>
                  <option value="analyst">Analyst Mode (Technical &amp; NIST FIPS)</option>
                  <option value="executive">Executive Mode (Concise business impact)</option>
                </Select>
              </div>

              <div>
                <div className="mb-1 text-[11px] font-medium text-ink-2">Browser TTS Voice ({VOICE_LANG_LABELS[lang].label})</div>
                <Select
                  aria-label="Browser TTS voice"
                  value={selectedVoiceURI}
                  onChange={(e) => setSelectedVoiceURI(e.target.value)}
                  className="w-full text-xs"
                >
                  <option value="">
                    {browserVoices.exactMatchCount > 0 ? "Default OS Voice for Language" : "OS Default Fallback Voice"}
                  </option>
                  {browserVoices.voices.map((v) => (
                    <option key={v.voiceURI} value={v.voiceURI}>
                      {v.name} ({v.lang})
                    </option>
                  ))}
                </Select>
                {ttsSupported && browserVoices.exactMatchCount === 0 ? (
                  <p className="mt-1 text-[10px] text-warning">
                    This OS/browser has no dedicated {VOICE_LANG_LABELS[lang].label} voice pack installed; text replies remain full {VOICE_LANG_LABELS[lang].native}.
                  </p>
                ) : null}
              </div>
            </div>
          </Section>

          <Section
            title="Unified History"
            description="Shared across text & voice sessions"
            action={
              <Button
                size="sm"
                variant="cyan"
                onClick={() => {
                  setActiveConvId(null);
                  setConvDetail(null);
                  setLastRes(null);
                }}
              >
                <MessageSquarePlus className="size-3.5" /> New
              </Button>
            }
          >
            {!convs?.length ? (
              <p className="text-xs text-ink-3">No saved conversations yet.</p>
            ) : (
              <div className="max-h-[240px] space-y-1.5 overflow-y-auto pr-1">
                {convs.map((c) => (
                  <div
                    key={c.id}
                    className={cn(
                      "flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-xs",
                      activeConvId === c.id ? "border-cyan/50 bg-cyan/10" : "border-line bg-surface-2/40 hover:bg-surface-2"
                    )}
                  >
                    <button type="button" onClick={() => loadConversation(c.id)} className="min-w-0 flex-1 text-left">
                      <div className="truncate font-medium text-ink">{c.title}</div>
                      <div className="text-[10px] text-ink-3">
                        {fmt.label(c.mode)} · {fmt.date(c.updated_at)}
                      </div>
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteConv(c.id)}
                      className="rounded p-1 text-ink-3 hover:text-critical"
                      title="Delete conversation"
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </Section>

          <Section title="Authorised Voice Routes" description="Allow-listed targets enforced by RBAC">
            <div className="max-h-[200px] space-y-1 overflow-y-auto pr-1 text-[11px]">
              {status.authorised_routes.map((r) => (
                <div key={r.key} className="flex items-center justify-between gap-2 rounded border border-line-soft bg-surface-2/30 px-2 py-1.5">
                  <span className={cn(r.authorized ? "text-ink" : "text-ink-3")}>{r.label}</span>
                  {r.authorized ? (
                    <span className="font-mono text-[10px] text-cyan">{r.route}</span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[10px] text-warning">
                      <Lock className="size-2.5" /> Restricted
                    </span>
                  )}
                </div>
              ))}
            </div>
          </Section>
        </div>

        {/* Right column: Animated Mic, Transcription, Navigation/Confirmation Gate, Conversation Timeline */}
        <div className="min-w-0 space-y-4">
          <Section
            title="Voice Control & Live Transcription"
            description={status.privacy.statement}
            action={
              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                <Badge color={micPerm === "granted" ? "#22C55E" : micPerm === "denied" ? "#EF4444" : "#F59E0B"}>
                  Mic: {sttSupported ? micPerm : "Browser STT unsupported"}
                </Badge>
                <Badge color={status.ai_provider_status.external_llm_available ? "#22C55E" : "#22D3EE"}>
                  {status.ai_provider_status.active_provider}
                </Badge>
              </div>
            }
          >
            <div className="flex flex-col items-center gap-4 rounded-xl border border-line bg-surface-2/40 p-5">
              {/* Central animated microphone ring */}
              <div className="flex flex-wrap items-center justify-center gap-4">
                <button
                  type="button"
                  onClick={() => {
                    if (micState === "listening") pauseMic();
                    else if (micState === "paused") startRecognition(true);
                    else startRecognition(false);
                  }}
                  aria-label={micState === "listening" ? "Pause microphone" : "Activate microphone"}
                  className={cn(
                    "relative grid size-20 place-items-center rounded-full border-2 transition-all",
                    micState === "listening"
                      ? "border-cyan bg-cyan/20 text-cyan shadow-[0_0_32px_rgba(34,211,238,0.45)] animate-pulse"
                      : micState === "paused"
                        ? "border-warning bg-warning/15 text-warning"
                        : "border-cyan/40 bg-surface text-cyan hover:border-cyan hover:bg-cyan/10"
                  )}
                >
                  {micPerm === "denied" ? <MicOff className="size-8 text-warning" /> : <Mic className="size-8" />}
                </button>

                <div className="space-y-2 text-xs">
                  <div className="font-semibold text-ink">
                    {micState === "listening"
                      ? `Listening in ${VOICE_LANG_LABELS[lang].label}…`
                      : micState === "paused"
                        ? "Microphone paused (resume or send)"
                        : processing
                          ? "Processing RAG query…"
                          : speakState === "speaking"
                            ? "Speaking AI response…"
                            : "Ready for voice command"}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {micState === "idle" ? (
                      <Button size="sm" variant="cyan" onClick={() => startRecognition(false)}>
                        <Mic className="size-3.5" /> Start Listening
                      </Button>
                    ) : null}
                    {micState === "listening" ? (
                      <>
                        <Button size="sm" variant="secondary" onClick={pauseMic}>
                          <Pause className="size-3.5" /> Pause
                        </Button>
                        <Button size="sm" variant="cyan" onClick={stopAndSubmitMic}>
                          <Square className="size-3.5 fill-current" /> Stop &amp; Send
                        </Button>
                      </>
                    ) : null}
                    {micState === "paused" ? (
                      <>
                        <Button size="sm" variant="cyan" onClick={() => startRecognition(true)}>
                          <Play className="size-3.5" /> Resume
                        </Button>
                        <Button size="sm" variant="secondary" onClick={stopAndSubmitMic}>
                          <Send className="size-3.5" /> Submit
                        </Button>
                      </>
                    ) : null}
                    {micState !== "idle" ? (
                      <Button size="sm" variant="secondary" onClick={abortMic}>
                        Cancel Mic
                      </Button>
                    ) : null}
                  </div>
                </div>
              </div>

              {micError ? (
                <div className="w-full rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning">
                  {micError}
                </div>
              ) : null}

              {/* Audio Playback Controls Bar */}
              <div className="flex w-full flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-surface/80 px-3 py-2 text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-medium text-ink-2">Audio Output:</span>
                  {speakState === "idle" ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={!ttsSupported || !voiceEnabled || !(lastRes?.spoken_text || lastAssistantMsg?.content)}
                      onClick={() => playSpeech(lastRes?.spoken_text || lastAssistantMsg?.content || "", lastRes?.language || lang)}
                    >
                      <Play className="size-3" /> Play Reply
                    </Button>
                  ) : speakState === "speaking" ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        pauseSpeaking();
                        setSpeakState("paused");
                      }}
                    >
                      <Pause className="size-3" /> Pause Audio
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      variant="cyan"
                      onClick={() => {
                        resumeSpeaking();
                        setSpeakState("speaking");
                      }}
                    >
                      <Play className="size-3" /> Resume Audio
                    </Button>
                  )}
                  {speakState !== "idle" ? (
                    <Button size="sm" variant="secondary" onClick={interruptAudio}>
                      <Square className="size-3 fill-current" /> Interrupt / Stop
                    </Button>
                  ) : null}
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  <label className="flex items-center gap-1.5 text-ink-2">
                    <span>Speed</span>
                    <select
                      aria-label="Speech playback speed"
                      value={rate}
                      onChange={(e) => setRate(Number(e.target.value))}
                      className="h-7 rounded border border-line bg-surface-2 px-1.5 text-xs text-ink"
                    >
                      <option value={0.8}>0.8x</option>
                      <option value={1.0}>1.0x</option>
                      <option value={1.25}>1.25x</option>
                      <option value={1.5}>1.5x</option>
                    </select>
                  </label>
                  <label className="flex items-center gap-1.5 text-ink-2">
                    <span>Vol</span>
                    <input
                      aria-label="Speech playback volume"
                      type="range"
                      min={0}
                      max={1}
                      step={0.1}
                      value={volume}
                      onChange={(e) => setVolume(Number(e.target.value))}
                      className="w-20 accent-cyan"
                    />
                  </label>
                </div>
              </div>

              {/* Live Transcription & Direct Command Input */}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void submitTranscript(transcript);
                }}
                className="flex w-full gap-2"
              >
                <Input
                  value={transcript}
                  onChange={(e) => setTranscript(e.target.value)}
                  placeholder={`Live transcription or type a ${VOICE_LANG_LABELS[lang].label} voice command…`}
                  disabled={processing}
                />
                <Button type="submit" disabled={processing || !transcript.trim()}>
                  {processing ? <LoaderCircle className="size-4 animate-spin" /> : <Send className="size-4" />} Send
                </Button>
              </form>

              {/* Suggested Voice Prompts in active language */}
              <div className="w-full space-y-1.5">
                <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-ink-3">
                  <Sparkles className="size-3 text-cyan" /> Try Voice Commands ({VOICE_LANG_LABELS[lang].native})
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(status.suggestions[lang] ?? []).map((s) => (
                    <button
                      key={s}
                      type="button"
                      disabled={processing}
                      onClick={() => void submitTranscript(s)}
                      className="rounded-lg border border-line bg-surface px-2.5 py-1.5 text-left text-xs text-ink-2 hover:border-cyan/40 hover:text-ink disabled:opacity-50"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </Section>

          {/* Pending Authorised Navigation Banner */}
          {pendingNav ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-cyan/50 bg-cyan/10 px-4 py-3 text-xs">
              <div className="flex items-center gap-2 text-ink">
                <Navigation className="size-4 text-cyan" />
                <span>
                  Recognised voice navigation: opening <b>{pendingNav.label}</b> (<span className="font-mono text-cyan">{pendingNav.route}</span>)…
                </span>
              </div>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="cyan"
                  onClick={() => {
                    if (navTimerRef.current) clearTimeout(navTimerRef.current);
                    const dest = pendingNav.route;
                    setPendingNav(null);
                    router.push(dest);
                  }}
                >
                  Open Now
                </Button>
                <Button size="sm" variant="secondary" onClick={cancelPendingNav}>
                  Cancel
                </Button>
              </div>
            </div>
          ) : null}

          {/* Sensitive Action Confirmation Gate */}
          {lastRes?.requires_confirmation && lastRes.sensitive_action ? (
            <div className="space-y-3 rounded-xl border border-warning/50 bg-warning/10 p-4 text-xs">
              <div className="flex items-start gap-2 text-warning">
                <AlertTriangle className="mt-0.5 size-4 shrink-0" />
                <div>
                  <div className="font-semibold">Explicit Confirmation Required</div>
                  <div className="mt-0.5 text-ink">{lastRes.answer}</div>
                </div>
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="cyan" onClick={() => handleConfirmSensitive(true)}>
                  <Check className="size-3.5" /> Confirm Action
                </Button>
                <Button size="sm" variant="secondary" onClick={() => handleConfirmSensitive(false)}>
                  Cancel
                </Button>
              </div>
            </div>
          ) : null}

          {/* Conversation Output */}
          <Section title="Voice & Grounded AI Transcript">
            {!convDetail?.messages?.length ? (
              <div className="rounded-xl border border-dashed border-line p-6 text-center text-xs text-ink-2">
                Activate the microphone or select a prompt above. All voice replies preserve the verified Facts, Assumptions, and Recommendations contract.
              </div>
            ) : (
              <div className="space-y-3">
                {convDetail.messages.map((m) =>
                  m.role === "user" ? (
                    <div key={m.id} className="ml-auto max-w-2xl rounded-xl border border-cyan/30 bg-cyan/10 px-4 py-2.5 text-xs">
                      <div className="mb-1 flex items-center justify-between gap-3 text-[10px] text-ink-3">
                        <span className="inline-flex items-center gap-1 text-cyan">
                          {m.channel === "voice" ? <Mic className="size-3" /> : <MessageSquare className="size-3" />}
                          {m.channel === "voice" ? "Voice Input" : "Text Input"} · {(m.language ?? "en").toUpperCase()}
                        </span>
                        <span>{fmt.datetime(m.created_at)}</span>
                      </div>
                      <div className="text-sm text-ink">{m.content}</div>
                    </div>
                  ) : (
                    <div key={m.id} className="rounded-xl border border-line bg-surface-2/40 p-4">
                      <div className="mb-2 flex items-center justify-between text-[10px] text-ink-3">
                        <span className="inline-flex items-center gap-1.5">
                          <Badge color="#22D3EE">{(m.language ?? "en").toUpperCase()}</Badge>
                          <span>{m.channel === "voice" ? "Voice Reply" : "Text Reply"}</span>
                        </span>
                        <span>{fmt.datetime(m.created_at)}</span>
                      </div>
                      <AiStructuredAnswer
                        answer={m.content}
                        mode={m.mode}
                        provider={m.provider}
                        model={m.model}
                        usedFallback={m.grounded_data?.used_fallback}
                        fallbackReason={m.grounded_data?.fallback_reason}
                        facts={m.grounded_data?.facts}
                        assumptions={m.grounded_data?.assumptions}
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
                      />
                    </div>
                  )
                )}
              </div>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}
