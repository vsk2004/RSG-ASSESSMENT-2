import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { AuditResult, Severity } from "../lib/types";
import { ScoreRing, Section, SeverityBadge, SEVERITY_COLOR, Stat, StatusBadge, SourceBadge, scoreColor, shortUrl } from "./ui";

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];
const SERIES = "#257de0"; // validated single-series hue

export default function OverviewTab({ r, go }: { r: AuditResult; go: (t: string, extra?: Record<string, string>) => void }) {
  const sevData = SEVERITIES.map((s) => ({ name: s, count: r.severity_counts[s] ?? 0 }));
  const contrib = r.metrics.map((m) => ({ name: m.name, points: m.contribution, max: m.weight }));
  const topIssues = r.issues.slice(0, 5);
  const p = r.projection;

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-3">
        <Section title="Overall SEO score" subtitle="Calculated by code from the five metrics (20 points each)">
          <div className="flex items-center gap-6">
            <ScoreRing score={r.score.overall} />
            <div className="space-y-2">
              <div className="text-lg font-semibold" style={{ color: scoreColor(r.score.overall) }}>{r.score.status}</div>
              {!r.score.complete && <div className="text-xs text-amber-700">Incomplete: some metrics could not be measured.</div>}
              {r.score.top_detractors.length > 0 && (
                <div className="text-xs text-slate-600">
                  <div className="label mb-1">Main factors reducing the score</div>
                  <ul className="list-inside list-disc space-y-0.5">{r.score.top_detractors.map((d) => <li key={d}>{d}</li>)}</ul>
                </div>
              )}
            </div>
          </div>
          {p && (
            <button onClick={() => go("projection")} className="mt-5 w-full rounded-lg bg-brand-50 px-4 py-3 text-left text-sm hover:bg-brand-100">
              <span className="font-semibold text-brand-700">Projected: {p.projected.overall}/100 (+{p.improvement})</span>
              <span className="block text-xs text-slate-500">Simulation if proposed fixes are adopted - not a measured result →</span>
            </button>
          )}
        </Section>

        <div className="grid grid-cols-2 content-start gap-4 lg:col-span-2">
          <Stat label="Pages discovered" value={r.pages_discovered} hint="Unique internal URLs found" />
          <Stat label="Pages crawled" value={r.pages_crawled} hint="Fetched & analysed successfully" />
          <Stat label="Crawl errors" value={r.crawl_errors.length} hint="Fetch failures (not SEO issues)" />
          <Stat label="Issues found" value={r.issues.length} hint={`${r.severity_counts.critical} critical · ${r.severity_counts.high} high`} />
        </div>
      </div>

      <div>
        <h2 className="mb-3 text-sm font-semibold text-slate-900">Five SEO metrics <span className="font-normal text-slate-500">- click a metric for page-level findings</span></h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {r.metrics.map((m) => (
            <button key={m.key} onClick={() => go("metrics", { metric: m.key })}
              className="card group p-4 text-left transition hover:border-brand-300 hover:shadow-md">
              <div className="flex items-center justify-between"><StatusBadge status={m.status} /><span className="text-xs text-slate-400">{m.contribution}/{m.weight} pts</span></div>
              <div className="mt-3 text-sm font-semibold text-slate-900">{m.name}</div>
              <div className="mt-1 text-3xl font-bold" style={{ color: scoreColor(m.score) }}>{m.score ?? "-"}</div>
              <div className="mt-1 text-xs text-slate-500">{m.headline}</div>
              <div className="mt-3 h-1.5 rounded-full bg-slate-100">
                <div className="h-full rounded-full" style={{ width: `${m.score ?? 0}%`, background: scoreColor(m.score) }} />
              </div>
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Severity distribution" subtitle="Rule-based classification of every detected issue">
          <div className="h-48">
            <ResponsiveContainer>
              <BarChart data={sevData} layout="vertical" margin={{ left: 10, right: 40 }}>
                <XAxis type="number" hide allowDecimals={false} />
                <YAxis type="category" dataKey="name" width={70} tickLine={false} axisLine={false}
                  tick={{ fontSize: 12, fill: "#475569", textTransform: "capitalize" } as any} />
                <Tooltip cursor={{ fill: "#f1f5f9" }} formatter={(v: number) => [`${v} issues`, "Count"]} />
                <Bar isAnimationActive={false} dataKey="count" radius={[0, 4, 4, 0]} barSize={18}>
                  {sevData.map((d) => <Cell key={d.name} fill={SEVERITY_COLOR[d.name as Severity]} />)}
                  <LabelList dataKey="count" position="right" style={{ fontSize: 12, fill: "#334155" }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Section>
        <Section title="Score contribution by metric" subtitle="Points earned out of 20 per metric">
          <div className="h-48">
            <ResponsiveContainer>
              <BarChart data={contrib} layout="vertical" margin={{ left: 10, right: 40 }}>
                <XAxis type="number" domain={[0, 20]} hide />
                <YAxis type="category" dataKey="name" width={170} tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: "#475569" }} />
                <Tooltip cursor={{ fill: "#f1f5f9" }} formatter={(v: number) => [`${v} / 20 points`, "Contribution"]} />
                <Bar isAnimationActive={false} dataKey="points" fill={SERIES} radius={[0, 4, 4, 0]} barSize={18} background={{ fill: "#f1f5f9", radius: 4 } as any}>
                  <LabelList dataKey="points" position="right" style={{ fontSize: 12, fill: "#334155" }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Section>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Most important findings" right={<button className="text-sm text-brand-600 hover:underline" onClick={() => go("issues")}>All issues →</button>}>
          {topIssues.length === 0 ? <p className="text-sm text-slate-500">No issues detected.</p> : (
            <ul className="divide-y divide-slate-100">
              {topIssues.map((i) => (
                <li key={i.id}>
                  <button onClick={() => go("issues", { issue: i.id })} className="flex w-full items-start gap-3 py-2.5 text-left hover:bg-slate-50">
                    <SeverityBadge severity={i.severity} />
                    <span className="flex-1 text-sm"><span className="font-medium text-slate-900">{i.title}</span>
                      <span className="block text-xs text-slate-500">{shortUrl(i.page_url)}</span></span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Section>
        <Section title="Recommended actions" right={<button className="text-sm text-brand-600 hover:underline" onClick={() => go("plan")}>Action plan →</button>}>
          <ol className="space-y-3">
            {r.action_plan.slice(0, 4).map((a) => (
              <li key={a.order} className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white">{a.order}</span>
                <div className="text-sm">
                  <div className="font-medium text-slate-900">{a.title}</div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <SeverityBadge severity={a.severity} /> {a.bucket} · {a.affected_pages.length} page(s) · +{a.score_gain} pts <SourceBadge source={a.source} />
                  </div>
                </div>
              </li>
            ))}
          </ol>
        </Section>
      </div>

      {(r.crawl_errors.length > 0 || r.crawl_notes.length > 0) && (
        <Section title="Crawl log" subtitle="Crawl failures are shown separately from SEO issues">
          <ul className="mb-3 list-inside list-disc text-sm text-slate-600">{r.crawl_notes.map((n) => <li key={n}>{n}</li>)}</ul>
          {r.crawl_errors.length > 0 && (
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="py-1">URL</th><th>Reason</th></tr></thead>
              <tbody>{r.crawl_errors.map((e) => <tr key={e.url} className="border-t border-slate-100"><td className="py-1.5"><span className="code">{shortUrl(e.url)}</span></td><td className="text-slate-600">{e.reason}</td></tr>)}</tbody>
            </table>
          )}
        </Section>
      )}

      <AiStatus r={r} />
    </div>
  );
}

export function AiStatus({ r }: { r: AuditResult }) {
  const ai = r.ai;
  return (
    <div className={`rounded-lg px-4 py-3 text-sm ${ai.used ? "bg-violet-50 text-violet-900" : "bg-amber-50 text-amber-900"}`}>
      {ai.used
        ? <>✦ AI recommendations generated by <b>{ai.provider}</b> ({Object.keys(ai.models_used ?? {}).join(", ") || ai.model}) for {ai.issues_with_ai} issue(s). {ai.rejected_proposals > 0 && `${ai.rejected_proposals} AI proposal(s) failed the deterministic re-check and were flagged.`} All metric values and scores come from the crawler.</>
        : <>AI recommendations unavailable{ai.errors[0] ? ` (${ai.errors[0].replace(/\.$/, "")})` : ""}. The audit is complete; fixes shown are rule-based.</>}
    </div>
  );
}
