"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowUpRight,
  Check,
  LoaderCircle,
  Mic,
  MicOff,
  Send,
  Square,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { AiMode, VoiceCommandResponse, VoiceLang } from "@/lib/types";
import {
  VOICE_LANG_BCP47,
  describeSpeechError,
  getSpeechRecognitionCtor,
  isTtsSupported,
  queryMicrophonePermission,
  speakText,
  stopSpeaking,
  type SpeechRecognitionLike,
} from "@/lib/voice";
import { useMe } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

const noopSub = () => () => {};

const LANGS: { code: VoiceLang; short: string; label: string }[] = [
  { code: "en", short: "EN", label: "English" },
  { code: "hi", short: "हिन्दी", label: "Hindi" },
  { code: "kn", short: "ಕನ್ನಡ", label: "Kannada" },
];

export function FloatingVoiceLauncher() {
  const { me } = useMe();
  const router = useRouter();
  const sttSupported = React.useSyncExternalStore(noopSub, () => getSpeechRecognitionCtor() !== null, () => false);
  const ttsSupported = React.useSyncExternalStore(noopSub, () => isTtsSupported(), () => false);

  const [open, setOpen] = React.useState(false);
  const [langOverride, setLangOverride] = React.useState<VoiceLang | null>(null);
  const [modeOverride, setModeOverride] = React.useState<AiMode | null>(null);
  const [voiceEnabledOverride, setVoiceEnabledOverride] = React.useState<boolean | null>(null);

  const [listening, setListening] = React.useState(false);
  const [processing, setProcessing] = React.useState(false);
  const [speaking, setSpeaking] = React.useState(false);
  const [micPerm, setMicPerm] = React.useState<"granted" | "denied" | "prompt" | "unsupported">("prompt");
  const [micError, setMicError] = React.useState("");
  const [transcript, setTranscript] = React.useState("");
  const [convId, setConvId] = React.useState<number | null>(null);
  const [lastRes, setLastRes] = React.useState<VoiceCommandResponse | null>(null);

  const recRef = React.useRef<SpeechRecognitionLike | null>(null);

  const lang: VoiceLang = langOverride ?? me?.preferred_language ?? "en";
  const mode: AiMode = modeOverride ?? me?.preferred_ai_mode ?? "beginner";
  const voiceEnabled = voiceEnabledOverride ?? me?.preferred_voice_enabled ?? true;

  React.useEffect(() => {
    if (!open) return;
    let alive = true;
    queryMicrophonePermission().then((p) => {
      if (alive) setMicPerm(sttSupported ? p : "unsupported");
    });
    return () => {
      alive = false;
    };
  }, [open, sttSupported]);

  React.useEffect(() => {
    return () => {
      recRef.current?.abort();
      stopSpeaking();
    };
  }, []);

  const interruptAudio = () => {
    stopSpeaking();
    setSpeaking(false);
  };

  const submitCommand = async (rawText: string) => {
    const text = rawText.trim();
    if (!text || processing) return;
    interruptAudio();
    setProcessing(true);
    setMicError("");
    try {
      const res = await api.post<VoiceCommandResponse>("/api/voice/command", {
        transcript: text,
        language: lang,
        auto_detect: true,
        mode,
        conversation_id: convId,
        channel: "voice",
      });
      setLastRes(res);
      if (res.conversation_id) setConvId(res.conversation_id);
      if (res.language !== lang) setLangOverride(res.language);

      if (voiceEnabled && ttsSupported && res.spoken_text) {
        speakText({
          text: res.spoken_text,
          lang: res.language,
          onStart: () => setSpeaking(true),
          onEnd: () => setSpeaking(false),
          onError: () => setSpeaking(false),
        });
      }

      if (res.command_type === "navigate" && res.navigation?.authorized && res.navigation.route) {
        const dest = res.navigation.route;
        toast.success(res.spoken_text);
        router.push(dest);
      } else if (res.command_type === "navigate" && !res.navigation?.authorized) {
        toast.error(res.spoken_text);
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Voice command failed";
      toast.error(msg);
      setMicError(msg);
    } finally {
      setProcessing(false);
    }
  };

  const stopListening = (submitCurrent = false) => {
    const r = recRef.current;
    recRef.current = null;
    if (r) {
      try {
        if (submitCurrent) r.stop();
        else r.abort();
      } catch {
        // ignore stop race
      }
    }
    setListening(false);
  };

  const startListening = () => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setMicPerm("unsupported");
      setMicError("Browser Web Speech recognition is unavailable here. Use text input below.");
      return;
    }
    interruptAudio();
    setMicError("");
    try {
      const rec = new Ctor();
      rec.lang = VOICE_LANG_BCP47[lang];
      rec.continuous = false;
      rec.interimResults = true;
      rec.maxAlternatives = 1;
      let latest = "";
      rec.onstart = () => {
        setListening(true);
        setMicPerm("granted");
      };
      rec.onresult = (ev) => {
        let joined = "";
        for (let i = 0; i < ev.results.length; i += 1) {
          joined += ev.results[i][0]?.transcript ?? "";
        }
        latest = joined.trim();
        setTranscript(latest);
      };
      rec.onerror = (ev) => {
        setListening(false);
        recRef.current = null;
        if (ev.error === "not-allowed" || ev.error === "service-not-allowed") {
          setMicPerm("denied");
        }
        if (ev.error !== "aborted") {
          setMicError(describeSpeechError(ev.error));
        }
      };
      rec.onend = () => {
        setListening(false);
        recRef.current = null;
        if (latest) {
          void submitCommand(latest);
        }
      };
      recRef.current = rec;
      rec.start();
    } catch {
      setListening(false);
      setMicError("Could not start microphone capture. Check browser permissions.");
    }
  };

  const changeLang = async (code: VoiceLang) => {
    setLangOverride(code);
    try {
      await api.put("/api/voice/preferences", { preferred_language: code });
    } catch {
      // non-fatal
    }
  };

  const toggleVoiceOut = async () => {
    const next = !voiceEnabled;
    setVoiceEnabledOverride(next);
    if (!next) interruptAudio();
    try {
      await api.put("/api/voice/preferences", { preferred_voice_enabled: next });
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
      toast.error(e instanceof Error ? e.message : "Confirmation rejected");
    }
  };

  return (
    <div className="fixed bottom-5 right-5 z-40">
      {open ? (
        <div className="mb-3 w-[min(370px,calc(100vw-2rem))] rounded-2xl border border-cyan/35 bg-surface/95 p-4 shadow-2xl backdrop-blur-md">
          <div className="flex items-center justify-between gap-2 border-b border-line-soft pb-2.5">
            <div className="flex items-center gap-2">
              <span className={cn("grid size-7 place-items-center rounded-lg bg-cyan/15 text-cyan", listening && "animate-pulse")}>
                <Mic className="size-4" />
              </span>
              <div>
                <div className="text-xs font-semibold">Voice Intelligence</div>
                <div className="text-[10px] text-ink-3">
                  {listening ? "Listening…" : processing ? "Analysing…" : speaking ? "Speaking…" : "Voice & RAG Commands"}
                </div>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <Link
                href="/voice"
                onClick={() => setOpen(false)}
                className="inline-flex items-center gap-1 rounded border border-line bg-surface-2 px-2 py-1 text-[10px] font-medium text-cyan hover:border-cyan/40"
              >
                Workspace <ArrowUpRight className="size-3" />
              </Link>
              <button
                type="button"
                onClick={() => {
                  stopListening(false);
                  interruptAudio();
                  setOpen(false);
                }}
                aria-label="Close voice launcher"
                className="rounded p-1 text-ink-3 hover:bg-surface-2 hover:text-ink"
              >
                <X className="size-4" />
              </button>
            </div>
          </div>

          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex rounded-lg border border-line bg-surface-2 p-0.5 text-[11px]">
              {LANGS.map((l) => (
                <button
                  key={l.code}
                  type="button"
                  onClick={() => changeLang(l.code)}
                  className={cn(
                    "rounded-md px-2 py-0.5 font-medium transition-colors",
                    lang === l.code ? "bg-cyan/15 text-cyan" : "text-ink-2 hover:text-ink"
                  )}
                >
                  {l.short}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-1">
              <select
                aria-label="Quick AI mode"
                value={mode}
                onChange={(e) => setModeOverride(e.target.value as AiMode)}
                className="h-7 rounded-md border border-line bg-surface-2 px-1.5 text-[11px] text-ink"
              >
                <option value="beginner">Beginner</option>
                <option value="analyst">Analyst</option>
                <option value="executive">Executive</option>
              </select>
              <button
                type="button"
                onClick={toggleVoiceOut}
                title={voiceEnabled ? "Mute spoken voice output" : "Enable spoken voice output"}
                className="grid size-7 place-items-center rounded-md border border-line bg-surface-2 text-ink-2 hover:text-cyan"
              >
                {voiceEnabled ? <Volume2 className="size-3.5 text-cyan" /> : <VolumeX className="size-3.5 text-ink-3" />}
              </button>
            </div>
          </div>

          {/* Central mic + controls */}
          <div className="my-3 flex items-center justify-center gap-3">
            <button
              type="button"
              onClick={listening ? () => stopListening(true) : startListening}
              aria-label={listening ? "Stop listening" : "Start microphone"}
              className={cn(
                "relative grid size-14 place-items-center rounded-full border transition-all",
                listening
                  ? "border-critical bg-critical/20 text-critical shadow-[0_0_24px_rgba(239,68,68,0.35)]"
                  : "border-cyan/50 bg-cyan/15 text-cyan hover:bg-cyan/25"
              )}
            >
              {listening ? <Square className="size-5 fill-current" /> : micPerm === "denied" ? <MicOff className="size-6 text-warning" /> : <Mic className="size-6" />}
            </button>
            {speaking ? (
              <Button size="sm" variant="secondary" onClick={interruptAudio}>
                <Square className="size-3 fill-current" /> Stop Audio
              </Button>
            ) : null}
          </div>

          {micError ? (
            <div className="mb-2 rounded-lg border border-warning/35 bg-warning/10 px-2.5 py-1.5 text-[11px] text-warning">
              {micError}
            </div>
          ) : null}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void submitCommand(transcript);
            }}
            className="flex gap-1.5"
          >
            <Input
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder={sttSupported ? "Speak or type command…" : "Type voice command…"}
              disabled={processing}
              className="h-8 text-xs"
            />
            <Button type="submit" size="sm" disabled={processing || !transcript.trim()} aria-label="Send command">
              {processing ? <LoaderCircle className="size-3.5 animate-spin" /> : <Send className="size-3.5" />}
            </Button>
          </form>

          {lastRes ? (
            <div className="mt-3 max-h-[200px] space-y-2 overflow-y-auto rounded-xl border border-line bg-surface-2/60 p-2.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-1">
                <Badge color="#22D3EE">{lastRes.language.toUpperCase()}</Badge>
                <span className="text-[10px] text-ink-3">{lastRes.command_type}</span>
              </div>
              {lastRes.requires_confirmation && lastRes.sensitive_action ? (
                <div className="space-y-2 rounded-lg border border-warning/40 bg-warning/10 p-2">
                  <div className="flex items-start gap-1.5 text-[11px] text-warning">
                    <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
                    <span>{lastRes.answer}</span>
                  </div>
                  <div className="flex gap-1.5">
                    <Button size="sm" variant="cyan" onClick={() => handleConfirmSensitive(true)}>
                      <Check className="size-3" /> Confirm
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => handleConfirmSensitive(false)}>
                      Cancel
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="whitespace-pre-wrap leading-relaxed text-ink">
                  {lastRes.spoken_text || lastRes.answer}
                </div>
              )}
            </div>
          ) : null}
        </div>
      ) : null}

      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label="Toggle Floating Voice Assistant"
        title="Voice Assistant & Multilingual Voice Commands (EN / HI / KN)"
        className={cn(
          "flex size-12 items-center justify-center rounded-full border shadow-xl transition-all",
          listening
            ? "border-critical bg-critical text-white animate-pulse"
            : speaking
              ? "border-low bg-low text-bg"
              : "border-cyan/50 bg-[#0D1729] text-cyan hover:border-cyan hover:bg-cyan/15"
        )}
      >
        <Mic className="size-5" />
      </button>
    </div>
  );
}
