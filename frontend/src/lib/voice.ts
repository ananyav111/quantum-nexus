/** Browser-native STT (SpeechRecognition) & TTS (SpeechSynthesis) provider abstraction.
 *  Never fakes speech recognition or audio playback: reports real browser capability & OS voices honestly.
 */
"use client";

export type VoiceLangCode = "en" | "hi" | "kn";

export const VOICE_LANG_BCP47: Record<VoiceLangCode, string> = {
  en: "en-US",
  hi: "hi-IN",
  kn: "kn-IN",
};

export const VOICE_LANG_LABELS: Record<VoiceLangCode, { label: string; native: string }> = {
  en: { label: "English", native: "English" },
  hi: { label: "Hindi", native: "हिन्दी" },
  kn: { label: "Kannada", native: "ಕನ್ನಡ" },
};

export interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      [alt: number]: { transcript: string; confidence: number };
    };
  };
}

export interface SpeechRecognitionErrorLike {
  error: string;
  message?: string;
}

export interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onstart: (() => void) | null;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: ((ev: SpeechRecognitionErrorLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechCtor = new () => SpeechRecognitionLike;

export function getSpeechRecognitionCtor(): SpeechCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechCtor;
    webkitSpeechRecognition?: SpeechCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export function isTtsSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined";
}

export async function queryMicrophonePermission(): Promise<"granted" | "denied" | "prompt" | "unsupported"> {
  if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
    return "unsupported";
  }
  try {
    if (navigator.permissions?.query) {
      const res = await navigator.permissions.query({ name: "microphone" as PermissionName });
      if (res.state === "granted" || res.state === "denied" || res.state === "prompt") {
        return res.state;
      }
    }
  } catch {
    // Some browsers disallow querying microphone permission directly via Permissions API
  }
  return "prompt";
}

export function describeSpeechError(code: string): string {
  switch (code) {
    case "not-allowed":
    case "service-not-allowed":
      return "Microphone permission was denied. Allow microphone access in browser settings or type your query below.";
    case "audio-capture":
      return "No active microphone device was detected on this system.";
    case "no-speech":
      return "No speech was detected before timeout. Try speaking clearly closer to the microphone.";
    case "network":
      return "Browser speech recognition service encountered a network error.";
    case "aborted":
      return "Speech capture stopped.";
    default:
      return `Speech recognition error (${code}).`;
  }
}

export function getVoicesForLanguage(lang: VoiceLangCode): { voices: SpeechSynthesisVoice[]; exactMatchCount: number } {
  if (!isTtsSupported()) return { voices: [], exactMatchCount: 0 };
  const all = window.speechSynthesis.getVoices();
  const prefix = lang === "en" ? "en" : lang === "hi" ? "hi" : "kn";
  const exact = all.filter((v) => v.lang.toLowerCase().startsWith(prefix));
  return { voices: exact.length ? exact : all, exactMatchCount: exact.length };
}

export interface SpeakOptions {
  text: string;
  lang: VoiceLangCode;
  rate?: number;
  volume?: number;
  voiceURI?: string;
  onStart?: () => void;
  onEnd?: () => void;
  onError?: (reason: string) => void;
}

export function speakText(opts: SpeakOptions): boolean {
  if (!isTtsSupported() || !opts.text.trim()) {
    opts.onEnd?.();
    return false;
  }
  try {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(opts.text.trim());
    utter.lang = VOICE_LANG_BCP47[opts.lang] ?? "en-US";
    utter.rate = Math.max(0.6, Math.min(1.8, opts.rate ?? 1.0));
    utter.volume = Math.max(0, Math.min(1.0, opts.volume ?? 1.0));

    const { voices, exactMatchCount } = getVoicesForLanguage(opts.lang);
    if (opts.voiceURI) {
      const chosen = voices.find((v) => v.voiceURI === opts.voiceURI);
      if (chosen) utter.voice = chosen;
    } else if (exactMatchCount > 0) {
      utter.voice = voices[0];
    }

    utter.onstart = () => opts.onStart?.();
    utter.onend = () => opts.onEnd?.();
    utter.onerror = (ev) => opts.onError?.(ev.error || "speech_synthesis_error");
    window.speechSynthesis.speak(utter);
    return true;
  } catch {
    opts.onError?.("Browser speech synthesis failed.");
    return false;
  }
}

export function stopSpeaking(): void {
  if (isTtsSupported()) {
    window.speechSynthesis.cancel();
  }
}

export function pauseSpeaking(): void {
  if (isTtsSupported()) {
    window.speechSynthesis.pause();
  }
}

export function resumeSpeaking(): void {
  if (isTtsSupported()) {
    window.speechSynthesis.resume();
  }
}
