import * as React from "react";
import { cn } from "@/lib/utils";

export function Badge({ className, color, children, dot = true, ...props }: React.HTMLAttributes<HTMLSpanElement> & { color?: string; dot?: boolean }) {
  return (
    <span
      className={cn("inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap", !color && "border-line bg-surface-2 text-ink-2", className)}
      style={color ? { color, borderColor: `${color}55`, backgroundColor: `${color}1A` } : undefined}
      {...props}
    >
      {dot && color ? <span className="size-1.5 rounded-full" style={{ backgroundColor: color }} /> : null}
      {children}
    </span>
  );
}
