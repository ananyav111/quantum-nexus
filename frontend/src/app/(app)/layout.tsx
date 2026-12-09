import { Suspense } from "react";
import { AppShell } from "@/components/app-shell";
import { Loading } from "@/components/qn";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<Loading label="Loading Quantum Nexus" />}>
      <AppShell>
        <Suspense fallback={<Loading />}>{children}</Suspense>
      </AppShell>
    </Suspense>
  );
}
