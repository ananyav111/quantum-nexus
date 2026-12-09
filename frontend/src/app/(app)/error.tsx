"use client";

export default function Error({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="flex min-h-[300px] flex-col items-center justify-center gap-3 rounded-xl border border-critical/30 bg-critical/5 p-8 text-center">
      <h2 className="text-lg font-semibold">Something went wrong on this page</h2>
      <p className="max-w-lg text-sm text-ink-2">{error.message || "Unexpected error"}</p>
      <button onClick={reset} className="rounded-lg border border-line px-4 py-2 text-sm hover:bg-surface-2">Try again</button>
    </div>
  );
}
