"use client";

import type { Factor } from "@/lib/types";
import { Tip } from "@/components/ui/tooltip";

/** Waterfall-style explanation of a risk score: each factor's contribution in points. */
export function FactorBars({ factors, total }: { factors: Factor[]; total: number }) {
  const max = Math.max(...factors.map((f) => f.weight * 100), 1);
  return (
    <div className="space-y-2.5">
      {factors.map((f) => (
        <Tip key={f.key} content={<span>value {f.value.toFixed(2)} × weight {f.weight} × 100 = <b>{f.contribution.toFixed(1)} pts</b><br />{f.note}</span>}>
          <div className="cursor-help">
            <div className="mb-1 flex items-center justify-between text-xs">
              <span className="text-ink-2">{f.label}</span>
              <span className="font-mono tabular text-ink">+{f.contribution.toFixed(1)}</span>
            </div>
            <div className="relative h-2 w-full overflow-hidden rounded-full bg-surface-3">
              <div className="absolute h-full rounded-full bg-surface-2" style={{ width: `${(f.weight * 100 * 100) / max}%` }} />
              <div className="absolute h-full rounded-full bg-gradient-to-r from-primary to-cyan" style={{ width: `${(f.contribution * 100) / max}%` }} />
            </div>
            <div className="mt-0.5 truncate text-[11px] text-ink-3">{f.note}</div>
          </div>
        </Tip>
      ))}
      <div className="flex items-center justify-between border-t border-line pt-2 text-xs">
        <span className="text-ink-2">Total (normalised 0–100)</span>
        <span className="font-mono text-base font-semibold text-ink">{total.toFixed(1)}</span>
      </div>
      <p className="text-[11px] text-ink-3">Grey track = factor&apos;s maximum possible contribution (its weight). Configurable model — not an official NIST formula.</p>
    </div>
  );
}
