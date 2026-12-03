import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import type { AuditResult, Projection } from "../lib/types";
import { ScoreRing, Section, SeverityBadge, shortUrl } from "./ui";

// Validated two-series palette (dataviz validator: all checks pass on white)
const CURRENT = "#257de0";
const PROJECTED = "#f47230";

export default function ProjectionTab({ r }: { r: AuditResult }) {
  const scorable = useMemo(() => r.issues.filter((i) => i.unit_ids.length > 0), [r]);
  const [selected, setSelected] = useState<Set<string>>(new Set(r.projection?.resolved_issue_ids ?? []));
  const [proj, setProj] = useState<Projection | null>(r.projection ?? null);
  const [loading, setLoading] = useState(false);

  // Re-run the backend's deterministic engine whenever the selection changes (debounced).
  useEffect(() => {
    const t = setTimeout(() => {
      setLoading(true);
      api.projection(r.id, [...selected]).then(setProj).catch(() => {}).finally(() => setLoading(false));
    }, 300);
    return () => clearTimeout(t);
  }, [selected, r.id]);

  if (!proj) return null;
  const toggle = (id: string) => setSelected((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const SHORT: Record<string, string> = { titles_meta: "Title & meta", broken_links: "Links", performance: "Speed", image_alt: "Alt text", headings: "Headings" };
  const chart = r.metrics.map((m) => ({ name: SHORT[m.key] ?? m.name,
    Current: proj.current.metric_scores[m.key] ?? 0, Projected: proj.projected.metric_scores[m.key] ?? 0 }));

  return (
    <div className="space-y-6">
      <p className="flex items-center gap-2 text-sm text-slate-600">
        <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-slate-200 text-xs font-bold text-slate-600">i</span>
        Projected score - simulation based on proposed fixes, not a measured result.
      </p>
      <div className="grid gap-6 lg:grid-cols-3">
        <Section title="Current vs projected">
          <div className="flex items-center justify-around">
            <div className="text-center"><ScoreRing score={proj.current.overall} size={120} /><div className="mt-1 text-xs font-semibold text-slate-500">Current (measured)</div></div>
            <div className="text-2xl text-slate-300">→</div>
            <div className="text-center"><ScoreRing score={proj.projected.overall} size={120} label="projected" /><div className="mt-1 text-xs font-semibold text-slate-500">Projected (simulated)</div></div>
          </div>
          <div className="mt-4 text-center text-lg font-semibold text-emerald-700">{proj.improvement >= 0 ? "+" : ""}{proj.improvement} points {loading && <span className="text-xs text-slate-400">updating…</span>}</div>
          <div className="mt-2 text-center text-xs text-slate-500">{proj.resolved_issue_ids.length} fixes assumed · {proj.remaining_issue_ids.length} issues remaining</div>
        </Section>
        <Section title="Metric-level improvement" subtitle="Score out of 100 per metric">
          <div className="h-64 lg:col-span-2">
            <ResponsiveContainer>
              <BarChart data={chart} margin={{ top: 5, right: 5, bottom: 5, left: -20 }} barGap={2}>
                <CartesianGrid vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#64748b" }} interval={0} tickLine={false} axisLine={{ stroke: "#e2e8f0" }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#64748b" }} tickLine={false} axisLine={false} />
                <Tooltip cursor={{ fill: "#f8fafc" }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar isAnimationActive={false} dataKey="Current" fill={CURRENT} radius={[4, 4, 0, 0]} barSize={14} />
                <Bar isAnimationActive={false} dataKey="Projected" fill={PROJECTED} radius={[4, 4, 0, 0]} barSize={14} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Section>
        <Section title="Metric table">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="py-1">Metric</th><th>Now</th><th>Proj.</th><th>Δ</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{r.metrics.map((m) => {
              const c = proj.current.metric_scores[m.key], p = proj.projected.metric_scores[m.key];
              return <tr key={m.key}><td className="py-1.5">{m.name}</td><td>{c ?? "-"}</td><td>{p ?? "-"}</td>
                <td className="font-semibold text-emerald-700">{c != null && p != null && p - c > 0 ? `+${(p - c).toFixed(1)}` : ""}</td></tr>;
            })}</tbody>
          </table>
        </Section>
      </div>

      <Section title="Select fixes to simulate" subtitle="Only issues that map to a scoring rule are listed. Pre-selected: fixes whose proposal passed the code check (performance fixes are excluded by default because their outcome is unpredictable)."
        right={<div className="flex gap-2"><button className="btn-secondary" onClick={() => setSelected(new Set(scorable.map((i) => i.id)))}>Select all</button><button className="btn-secondary" onClick={() => setSelected(new Set())}>Clear</button></div>}>
        <ul className="max-h-[480px] divide-y divide-slate-100 overflow-y-auto">
          {scorable.map((i) => (
            <li key={i.id}>
              <label className="flex cursor-pointer items-center gap-3 py-2 text-sm hover:bg-slate-50">
                <input type="checkbox" checked={selected.has(i.id)} onChange={() => toggle(i.id)} className="rounded text-brand-600" />
                <SeverityBadge severity={i.severity} />
                <span className="flex-1"><span className="font-medium">{i.title}</span> <span className="text-xs text-slate-500">{shortUrl(i.page_url)}</span></span>
                <span className="text-xs text-emerald-700" title="Score gain if only this fix is applied. 0 means another issue affects the same check on this page, so both must be fixed.">
                  +{i.impact_analysis?.score_gain ?? 0} alone{!i.impact_analysis?.score_gain && <span className="text-slate-400"> (needs other fixes on page)</span>}</span>
                {i.recommendation?.proposal_valid === false && <span className="text-xs text-red-600">AI proposal failed check</span>}
              </label>
            </li>
          ))}
        </ul>
        {proj.unmapped_issue_ids.length > 0 && <p className="mt-2 text-xs text-slate-500">{proj.unmapped_issue_ids.length} selected issue(s) are not part of the score formula.</p>}
      </Section>
    </div>
  );
}
