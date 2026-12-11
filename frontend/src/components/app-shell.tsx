"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity, Atom, Award, Bell, BookOpen, Bot, Briefcase, Building2, ChevronDown, ChevronLeft, ChevronRight, ClipboardCheck, DollarSign, FileText, Flame, FlaskConical, Gauge, Hourglass,
  LayoutDashboard,
  FileSearch,
  BrainCircuit,
  Mic,
  Compass,
  Radar, ListOrdered, LogOut, Menu, Network, Route, Scale, ScrollText, Settings, ShieldCheck, SlidersHorizontal, TrendingUp, Layers, Users, History, X, KeyRound,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";
import { cn } from "@/lib/utils";
import { TooltipProvider } from "@/components/ui/tooltip";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown";
import { AnalystPanel } from "@/components/analyst-panel";
import { FloatingVoiceLauncher } from "@/components/floating-voice-launcher";
import { useUxMode } from "@/components/glossary-tip";
import { Loading } from "@/components/qn";

export const MeContext = React.createContext<{ me: Me | null; refresh: () => Promise<void> }>({ me: null, refresh: async () => {} });
export const useMe = () => React.useContext(MeContext);

const NAV: { group: string; badge?: string; collapsible?: boolean; items: { href: string; label: string; icon: React.ElementType; n?: number }[] }[] = [
  {
    group: "Executive",
    items: [{ href: "/", label: "Overview", icon: LayoutDashboard }],
  },
  {
    group: "01 · Discover",
    items: [
      { href: "/onboarding", label: "Guided Onboarding", icon: Compass },
      { href: "/discovery", label: "Smart Discovery", icon: Radar },
      { href: "/suppliers", label: "Partner Readiness", icon: ShieldCheck, n: 1 },
      { href: "/evidence", label: "Evidence & Discovery", icon: FileText },
      { href: "/documents", label: "Document Intelligence", icon: FileSearch },
    ],
  },
  {
    group: "02 · Assess",
    items: [
      { href: "/confidence", label: "Confidence", icon: Gauge, n: 2 },
      { href: "/record-lifetime", label: "Record Lifetime", icon: Hourglass, n: 3 },
    ],
  },
  {
    group: "03 · Understand",
    items: [
      { href: "/network", label: "Network View", icon: Network, n: 4 },
      { href: "/twin", label: "Digital Twin", icon: Layers },
      { href: "/risk", label: "Risk Ranking", icon: ListOrdered, n: 5 },
      { href: "/assistant", label: "AI Assistant", icon: BrainCircuit },
      { href: "/voice", label: "Voice Assistant", icon: Mic },
    ],
  },
  {
    group: "04 · Act",
    items: [
      { href: "/copilot", label: "Migration Copilot", icon: Bot },
      { href: "/budget", label: "Budget Simulator", icon: DollarSign },
      { href: "/upgrade-priorities", label: "Upgrade Priorities", icon: Route, n: 6 },
      { href: "/procurement", label: "PQC Procurement Clauses", icon: Scale },
      { href: "/financial", label: "Financial Exposure", icon: DollarSign },
      { href: "/simulator", label: "What-If Simulator", icon: FlaskConical },
    ],
  },
  {
    group: "05 · Monitor",
    items: [
      { href: "/scorecard", label: "Readiness Scorecard", icon: Award },
      { href: "/certificates", label: "Certificate Watchboard", icon: KeyRound },
      { href: "/concentration", label: "SPOF Heatboard", icon: Flame },
      { href: "/predictive", label: "Predictive & Warnings", icon: TrendingUp },
      { href: "/webhooks", label: "Alert Webhooks", icon: Bell },
      { href: "/drift", label: "Drift Monitoring", icon: Activity },
    ],
  },
  {
    group: "06 · Govern",
    items: [
      { href: "/decisions", label: "Decision Centre", icon: ShieldCheck },
      { href: "/compliance", label: "Compliance Intelligence", icon: ClipboardCheck },
      { href: "/slas", label: "Remediation SLAs", icon: Activity },
      { href: "/collaboration", label: "Supplier Collaboration", icon: Users },
      { href: "/attestations", label: "Attestation Ledger", icon: ScrollText },
      { href: "/audit", label: "Audit Trail Explorer", icon: History },
    ],
  },
  {
    group: "07 · Learn & Compare",
    items: [
      { href: "/knowledge", label: "Knowledge Centre", icon: BookOpen },
      { href: "/alternative-suppliers", label: "Alternative Suppliers", icon: Scale },
    ],
  },
  {
    group: "Advanced & Governance",
    collapsible: true,
    items: [
      { href: "/settings", label: "Settings & Models", icon: Settings },
      { href: "/brief", label: "Product Brief", icon: Briefcase },
    ],
  },
];

function Logo({ collapsed }: { collapsed: boolean }) {
  return (
    <Link href="/" className="flex items-center gap-2.5 px-1">
      <div className="relative grid size-8 place-items-center rounded-lg border border-cyan/40 bg-gradient-to-br from-primary/30 to-cyan/20">
        <Atom className="size-4.5 text-cyan" />
      </div>
      {!collapsed ? (
        <div className="leading-tight">
          <div className="text-[13px] font-bold tracking-[0.2em]">QUANTUM</div>
          <div className="text-[10px] font-semibold tracking-[0.42em] text-cyan">NEXUS</div>
        </div>
      ) : null}
    </Link>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [me, setMe] = React.useState<Me | null>(null);
  const [collapsed, setCollapsed] = React.useState(false);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [analystOpen, setAnalystOpen] = React.useState(false);
  const [advOpen, setAdvOpen] = React.useState(false);
  const [uxMode, setUxMode] = useUxMode();
  const pathname = usePathname();
  const router = useRouter();

  const refresh = React.useCallback(async () => {
    try {
      const m = await api.get<Me>("/api/auth/me");
      if (m.role === "supplier_user") {
        router.replace("/portal");
        return;
      }
      if (!m.organisation) {
        router.replace("/welcome");
        return;
      }
      setMe(m);
    } catch {
      router.replace("/login");
    }
  }, [router]);

  React.useEffect(() => {
    let alive = true;
    api.get<Me>("/api/auth/me").then(
      (m) => {
        if (!alive) return;
        if (m.role === "supplier_user") router.replace("/portal");
        else if (!m.organisation) router.replace("/welcome");
        else setMe(m);
      },
      () => router.replace("/login")
    );
    return () => {
      alive = false;
    };
  }, [router]);

  const switchWorkspace = async (id: number) => {
    try {
      await api.post("/api/auth/switch-workspace", { organisation_id: id });
      toast.success("Workspace switched");
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload intentionally resets client state after a session/workspace change
      window.location.assign("/");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not switch workspace");
    }
  };

  const logout = async () => {
    await api.post("/api/auth/logout");
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload intentionally resets client state after a session/workspace change
    window.location.assign("/login");
  };

  const enterDemo = async () => {
    try {
      await api.post("/api/auth/enter-demo");
      toast.success("Entered demonstration workspace (Apex National Bank · DEMO DATA)");
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload intentionally resets client state after a session/workspace change
      window.location.assign("/");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not enter demonstration workspace");
    }
  };

  if (!me || !me.organisation) return <div className="grid min-h-screen place-items-center"><Loading label="Loading workspace" /></div>;

  const sidebar = (
    <nav className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between px-4">
        <Logo collapsed={collapsed} />
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto px-3 py-2">
        {NAV.map((g) => {
          const hasActive = g.items.some((it) => (it.href === "/" ? pathname === "/" : pathname.startsWith(it.href)));
          const showGroup = !g.collapsible || collapsed || advOpen || hasActive;
          return (
            <div key={g.group}>
              {!collapsed ? (
                g.collapsible ? (
                  <button
                    type="button"
                    onClick={() => setAdvOpen((o) => !o)}
                    className="mb-1 flex w-full items-center justify-between px-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-ink-3 hover:text-ink-2"
                  >
                    <span>{g.group}</span>
                    {showGroup ? <ChevronDown className="size-3" /> : <ChevronRight className="size-3" />}
                  </button>
                ) : (
                  <div className="mb-1.5 px-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-ink-3">{g.group}</div>
                )
              ) : (
                <div className="mx-2 mb-2 h-px bg-line" />
              )}
              {showGroup ? (
                <div className="space-y-0.5">
                  {g.items.map((it) => {
                    const active = it.href === "/" ? pathname === "/" : pathname.startsWith(it.href);
                    const Icon = it.icon;
                    return (
                      <Link
                        key={it.href}
                        href={it.href}
                        onClick={() => setMobileOpen(false)}
                        title={collapsed ? it.label : undefined}
                        className={cn(
                          "group relative flex items-center gap-3 rounded-lg px-2.5 py-2 text-[13px] transition-colors",
                          active ? "bg-gradient-to-r from-primary/20 to-transparent text-ink" : "text-ink-2 hover:bg-surface-2 hover:text-ink"
                        )}
                      >
                        {active ? <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-cyan" /> : null}
                        <Icon className={cn("size-4 shrink-0", active ? "text-cyan" : "text-ink-3 group-hover:text-ink-2")} />
                        {!collapsed ? <span className="flex-1 truncate">{it.label}</span> : null}
                        {!collapsed && it.n !== undefined ? <span className="rounded border border-line px-1 font-mono text-[9px] text-ink-3">0{it.n}</span> : null}
                      </Link>
                    );
                  })}
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
      <div className="border-t border-line p-3">
        <button
          type="button"
          onClick={() => setUxMode(uxMode === "guided" ? "technical" : "guided")}
          className="mb-1 flex w-full items-center justify-between rounded-lg border border-line bg-surface-2/60 px-2.5 py-2 text-xs text-ink-2 hover:border-cyan/40 hover:text-ink sm:hidden"
        >
          <span className="flex items-center gap-2"><SlidersHorizontal className="size-3.5 text-cyan" /> View mode</span>
          <span className="font-medium text-cyan">{uxMode === "guided" ? "Guided" : "Technical"}</span>
        </button>
        <button onClick={() => setCollapsed((c) => !c)} className="hidden w-full items-center justify-center gap-2 rounded-lg py-1.5 text-xs text-ink-3 hover:bg-surface-2 hover:text-ink lg:flex">
          {collapsed ? <ChevronRight className="size-4" /> : <><ChevronLeft className="size-4" /> Collapse</>}
        </button>
      </div>
    </nav>
  );

  return (
    <MeContext.Provider value={{ me, refresh }}>
      <TooltipProvider>
        <div className="flex min-h-screen overflow-x-clip">
          <aside className={cn("sticky top-0 hidden h-screen shrink-0 border-r border-line bg-surface/60 backdrop-blur transition-[width] lg:block", collapsed ? "w-[68px]" : "w-60")}>{sidebar}</aside>
          {mobileOpen ? (
            <div className="fixed inset-0 z-40 overflow-hidden lg:hidden">
              <div className="absolute inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
              <aside className="absolute left-0 top-0 h-full w-64 max-w-[85vw] overflow-x-hidden border-r border-line bg-surface">{sidebar}</aside>
            </div>
          ) : null}
          <div className="flex min-w-0 flex-1 flex-col">
            <header className="sticky top-0 z-30 flex h-16 items-center gap-2 sm:gap-3 border-b border-line bg-bg/80 px-3 backdrop-blur md:px-6">
              <button className="rounded-lg p-2 text-ink-2 hover:bg-surface-2 lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open navigation">
                {mobileOpen ? <X className="size-5" /> : <Menu className="size-5" />}
              </button>
              <DropdownMenu>
                <DropdownMenuTrigger className="flex items-center gap-2 rounded-lg border border-line bg-surface-2/60 px-2.5 py-1.5 text-left hover:bg-surface-2 sm:px-3">
                  <Building2 className="size-4 shrink-0 text-cyan" />
                  <div className="leading-tight">
                    <div className="text-[10px] uppercase tracking-wider text-ink-3">Workspace</div>
                    <div className="max-w-[125px] truncate text-sm font-medium sm:max-w-[180px]">{me.organisation?.name ?? "Select"}</div>
                  </div>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start">
                  <DropdownMenuLabel>Switch workspace</DropdownMenuLabel>
                  {me.workspaces.map((w) => (
                    <DropdownMenuItem key={w.id} onSelect={() => switchWorkspace(w.id)}>
                      <Building2 /> <span className="flex-1">{w.name}</span>
                      {w.id === me.organisation?.id ? <span className="text-[10px] text-cyan">active</span> : null}
                    </DropdownMenuItem>
                  ))}
                  {["consultant", "platform_admin", "org_admin", "ciso"].includes(me.role) ? (
                    <>
                      <DropdownMenuSeparator />
                      <DropdownMenuItem onSelect={() => router.push("/welcome?mode=new")}>
                        <Briefcase /> Set up new organisation
                      </DropdownMenuItem>
                    </>
                  ) : null}
                  {me.has_demo && !me.organisation?.is_demo ? (
                    <DropdownMenuItem onSelect={enterDemo}>
                      <FlaskConical /> Explore demo (Apex Bank)
                    </DropdownMenuItem>
                  ) : null}
                </DropdownMenuContent>
              </DropdownMenu>
              {me.organisation?.is_demo ? <span className="hidden rounded-md border border-warning/30 bg-warning/10 px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-warning sm:inline">Demo data</span> : null}
              <div className="flex-1" />
              <button
                type="button"
                onClick={() => setUxMode(uxMode === "guided" ? "technical" : "guided")}
                title="Switch between beginner-friendly plain language and full technical methodology"
                className="hidden items-center gap-1.5 rounded-lg border border-line bg-surface-2/60 px-2.5 py-1.5 text-xs text-ink-2 hover:border-cyan/40 hover:text-ink sm:flex"
              >
                <SlidersHorizontal className="size-3.5 text-cyan" />
                <span>{uxMode === "guided" ? "Guided view" : "Technical view"}</span>
              </button>
              <button onClick={() => setAnalystOpen(true)} className="flex items-center gap-2 rounded-lg border border-cyan/30 bg-cyan/10 px-3 py-1.5 text-sm text-cyan hover:bg-cyan/20">
                <Bot className="size-4" /> <span className="hidden sm:inline">AI Analyst</span>
              </button>
              <DropdownMenu>
                <DropdownMenuTrigger className="flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-surface-2">
                  <div className="grid size-8 place-items-center rounded-full bg-gradient-to-br from-primary to-cyan text-xs font-bold text-bg">
                    {me.name.split(" ").map((p) => p[0]).slice(0, 2).join("")}
                  </div>
                  <div className="hidden text-left leading-tight md:block">
                    <div className="text-sm font-medium">{me.name}</div>
                    <div className="text-[11px] text-ink-3">{me.role_label}</div>
                  </div>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuLabel>{me.email}</DropdownMenuLabel>
                  <DropdownMenuItem onSelect={() => router.push("/settings")}><Settings /> Settings</DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem onSelect={logout}><LogOut /> Sign out</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </header>
            <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-6 md:px-8">{children}</main>
            <footer className="border-t border-line px-8 py-3 text-[11px] text-ink-3">
              Quantum Nexus · Unisys CODE RED 2026 · PS-03 prototype. Models are configurable and documented; no quantum advantage is claimed. Not endorsed by Unisys.
            </footer>
          </div>
        </div>
        <AnalystPanel open={analystOpen} onOpenChange={setAnalystOpen} />
        <FloatingVoiceLauncher />
      </TooltipProvider>
    </MeContext.Provider>
  );
}
