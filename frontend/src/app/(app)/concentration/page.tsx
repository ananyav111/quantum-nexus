"use client";

import * as React from "react";
import Link from "next/link";
import { AlertTriangle, Flame, Layers, ShieldAlert } from "lucide-react";
import { useApi } from "@/lib/api";
import type { ConcentrationHeatboardResp } from "@/lib/types";
import { fmt } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Empty, ErrorState, Loading, PageHeader, ScoreBar, Section, StatCard } from "@/components/qn";

export default function ConcentrationPage() {
  const hm = useApi<ConcentrationHeatboardResp>("/api/governance/concentration");

  if (hm.error) return <ErrorState error={hm.error} retry={hm.reload} />;
  if (!hm.data) return <Loading label="Analysing Concentration & SPOFs" />;

  const { summary, bottlenecks, single_supplier_applications, ca_concentration, methodology } = hm.data;

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="05 · Monitor · Feature #37"
        title="Concentration & SPOF Heatboard"
        description={methodology}
        actions={
          <Link href="/alternative-suppliers" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-cyan/40 bg-cyan/10 px-3 text-xs font-medium text-cyan hover:bg-cyan/15">
            Evaluate Backup Suppliers
          </Link>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="SPOF Suppliers" value={summary.spof_suppliers} icon={Flame} accent="#EF4444" />
        <StatCard label="High-Concentration Nodes" value={summary.total_bottlenecks} icon={ShieldAlert} accent="#F59E0B" />
        <StatCard label="Single-Supplier Apps" value={summary.single_supplier_apps} icon={Layers} accent="#22D3EE" />
        <StatCard label="Top Exposed Algo" value={summary.top_vulnerable_algorithms[0]?.algorithm ?? "None"} sub={summary.top_vulnerable_algorithms[0] ? `${summary.top_vulnerable_algorithms[0].open_assets} open assets` : ""} icon={AlertTriangle} accent="#A855F7" />
      </div>

      <Section title="Bottleneck & Single-Point-of-Failure Heatboard" description="Ranked by downstream application reach, affected business services, and propagated blast radius.">
        {!bottlenecks.length ? (
          <Empty title="No supplier bottlenecks detected in dependency graph yet" />
        ) : (
          <div className="space-y-3">
            {bottlenecks.map((b) => (
              <div key={b.supplier_id} className="rounded-xl border border-line bg-surface-2/40 p-4 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Link href={`/suppliers/${b.supplier_id}`} className="text-sm font-medium text-ink hover:text-cyan">
                      {b.name}
                    </Link>
                    <Badge color={b.is_spof ? "#EF4444" : "#F59E0B"}>{b.is_spof ? "Single Point of Failure" : fmt.label(b.category)}</Badge>
                    <Badge color="#22D3EE">{fmt.label(b.dependency_origin)}</Badge>
                  </div>
                  <div className="font-mono text-sm font-semibold text-warning">{b.concentration_score}/100</div>
                </div>
                <ScoreBar value={b.concentration_score} color={b.is_spof ? "#EF4444" : "#F59E0B"} />
                <div className="text-ink-2">
                  Impacts {b.affected_applications_count} application(s) &amp; {b.affected_services_count} service(s)
                  {b.spof_services.length ? ` · Sole provider for: ${b.spof_services.join(", ")}` : ""}
                </div>
                <div className="text-cyan">Mitigation: {b.suggested_mitigation}</div>
              </div>
            ))}
          </div>
        )}
      </Section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Applications With Single Upstream Supplier">
          {!single_supplier_applications.length ? (
            <Empty title="No single-supplier application lock-ins detected" />
          ) : (
            <div className="space-y-2">
              {single_supplier_applications.map((a) => (
                <div key={a.application_entity_id} className="flex items-center justify-between rounded-lg border border-line bg-surface-2/40 px-3 py-2 text-xs">
                  <span className="font-medium text-ink">{a.application_name}</span>
                  <span className="font-mono text-warning">Sole provider: {a.sole_supplier}</span>
                </div>
              ))}
            </div>
          )}
        </Section>

        <Section title="Certificate Authority & Vulnerable Algorithm Clusters">
          <div className="space-y-2 text-xs">
            {ca_concentration.map((ca) => (
              <div key={ca.ca_name} className="flex items-center justify-between rounded-lg border border-line bg-surface-2/40 px-3 py-2">
                <span>CA: <b>{ca.ca_name}</b></span>
                <Badge color="#22D3EE">{ca.downstream_services} downstream services</Badge>
              </div>
            ))}
            {summary.top_vulnerable_algorithms.map((alg) => (
              <div key={alg.algorithm} className="flex items-center justify-between rounded-lg border border-line bg-surface-2/40 px-3 py-2">
                <span className="font-mono text-critical">{alg.algorithm}</span>
                <span className="text-ink-2">{alg.open_assets} open asset(s)</span>
              </div>
            ))}
          </div>
        </Section>
      </div>
    </div>
  );
}
