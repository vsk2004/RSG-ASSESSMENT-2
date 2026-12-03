// Printable final report in the 13-section order. "Export PDF" uses the browser's
// print-to-PDF (print CSS hides navigation). "Download JSON" saves the raw API result.
import type { AuditResult } from "../lib/types";
import ActionPlanTab from "./ActionPlanTab";
import { MetricDetail } from "./MetricsTab";
import { BeforeAfter } from "./IssuesTab";
import { AiStatus } from "./OverviewTab";
import { SeverityBadge, SourceBadge, StatusBadge, shortUrl } from "./ui";

function H({ n, children }: { n: number; children: React.ReactNode }) {
  return <h2 className="mb-3 mt-10 border-b border-slate-200 pb-2 text-lg font-bold text-slate-900">{n}. {children}</h2>;
}

export default function ReportTab({ r }: { r: AuditResult }) {
  const download = () => {
    const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `seo-audit-${r.domain}-${r.started_at.slice(0, 10)}.json`;
    a.click();
  };
  const p = r.projection;
  const top = r.issues.slice(0, 15);
  return (
    <div>
      <div className="no-print mb-6 flex flex-wrap gap-3">
        <button className="btn-primary" onClick={() => window.print()}>Export PDF (print)</button>
        <button className="btn-secondary" onClick={download}>Download JSON</button>
      </div>
      <article className="card p-8 text-sm leading-relaxed">
        <header className="border-b border-slate-200 pb-6">
          <p className="label">SEO audit report</p>
          <h1 className="text-2xl font-bold text-slate-900">{r.site_name}</h1>
          <p className="text-slate-500">{r.url} · {new Date(r.started_at).toLocaleString()}</p>
        </header>

        <H n={1}>Website overview</H>
        <table className="text-sm"><tbody>
          {[["Website", r.site_name], ["URL", r.url], ["Domain", r.domain], ["Audit date", new Date(r.started_at).toLocaleString()],
            ["Pages discovered", r.pages_discovered], ["Pages crawled", r.pages_crawled], ["Crawl errors", r.crawl_errors.length], ["Issues", r.issues.length]]
            .map(([k, v]) => <tr key={k as string}><td className="pr-6 text-slate-500">{k}</td><td className="font-medium">{v}</td></tr>)}
        </tbody></table>

        <H n={2}>Overall SEO score</H>
        <p className="text-3xl font-bold">{r.score.overall}/100 <span className="text-base font-medium text-slate-500">- {r.score.status}</span></p>
        <p className="mt-1 text-slate-600">Five metrics x 20 points, calculated by code. Main factors reducing the score: {r.score.top_detractors.join(", ") || "none"}.</p>
        {r.score.notes.map((n) => <p key={n} className="text-xs text-slate-500">{n}</p>)}

        <H n={3}>SEO metric performance summary</H>
        <table className="w-full"><thead className="text-left text-xs uppercase text-slate-500"><tr><th>Metric</th><th>Status</th><th>Score</th><th>Points</th><th>Result</th></tr></thead>
          <tbody className="divide-y divide-slate-100">{r.metrics.map((m) => <tr key={m.key}><td className="py-1.5 font-medium">{m.name}</td><td><StatusBadge status={m.status} /></td><td>{m.score ?? "-"}</td><td>{m.contribution}/{m.weight}</td><td className="text-slate-600">{m.headline}</td></tr>)}</tbody></table>

        <H n={4}>Detailed five-metric analysis</H>
        {r.metrics.map((m) => (
          <div key={m.key} className="mb-6">
            <h3 className="font-semibold">{m.name} - {m.score ?? "-"}/100</h3>
            <p className="text-slate-600"><b>Why it matters:</b> {m.why_it_matters}</p>
            <p className="text-slate-600"><b>How measured:</b> {m.how_measured}</p>
            <p className="text-slate-600"><b>Thresholds:</b> {Object.entries(m.thresholds).map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`).join("; ")}</p>
            {m.limitations && <p className="text-xs text-slate-500"><b>Limitations:</b> {m.limitations}</p>}
            <div className="mt-2"><MetricDetail m={m} /></div>
          </div>
        ))}

        <H n={5}>Identified problems</H>
        <table className="w-full"><tbody className="divide-y divide-slate-100">{r.issues.map((i) => <tr key={i.id}><td className="py-1 pr-2"><SeverityBadge severity={i.severity} /></td><td className="font-medium">{i.title}</td><td className="text-xs text-slate-500">{shortUrl(i.page_url)}</td></tr>)}</tbody></table>

        <H n={6}>Root cause explanations</H>
        {top.map((i) => <p key={i.id} className="mb-2"><b>{i.title}</b> ({shortUrl(i.page_url)}): {i.root_cause} {i.possible_causes.length > 0 && <span className="text-slate-500">Possible (unverified): {i.possible_causes.join(" ")}</span>}</p>)}

        <H n={7}>Severity classification</H>
        <p>{(["critical", "high", "medium", "low"] as const).map((s) => `${s}: ${r.severity_counts[s]}`).join(" · ")}</p>
        <p className="mt-1 text-slate-600">Severity uses fixed rules per issue type, raised one level for homepage issues, raised to critical for broken links on the homepage or 3+ pages, and lowered for near-miss lengths.</p>
        {top.slice(0, 8).map((i) => <p key={i.id} className="text-xs text-slate-600"><b>{i.title}:</b> {i.severity_reason}</p>)}

        <H n={8}>Supporting evidence</H>
        {top.slice(0, 10).map((i) => (
          <div key={i.id} className="mb-3"><b>{i.title}</b> - measured {i.measured_value}, expected {i.expected_value}
            {i.evidence.slice(0, 2).map((e, n) => <div key={n} className="text-xs text-slate-600">{shortUrl(e.page_url)} {e.http_status ? `· HTTP ${e.http_status}` : ""} {e.html_snippet && <code className="code">{e.html_snippet}</code>} {e.observation}</div>)}
          </div>))}

        <H n={9}>AI-generated solutions</H>
        <AiStatus r={r} />
        {top.map((i) => i.recommendation && (
          <div key={i.id} className="mt-3"><b>{i.title}</b> <SourceBadge source={i.recommendation.source} /><p>{i.recommendation.solution} {i.recommendation.why}</p>
            <ol className="list-inside list-decimal text-slate-600">{i.recommendation.steps.map((s) => <li key={s}>{s}</li>)}</ol></div>))}

        <H n={10}>Before-and-after comparisons</H>
        {top.filter((i) => i.recommendation?.proposed_content).slice(0, 8).map((i) => <div key={i.id} className="mb-4"><b>{i.title}</b> - {shortUrl(i.page_url)}<BeforeAfter issue={i} /></div>)}
        {!top.some((i) => i.recommendation?.proposed_content) && <p className="text-slate-500">No content proposals were generated for the top issues (AI unavailable or not applicable).</p>}

        <H n={11}>Expected impact analysis</H>
        {top.slice(0, 10).map((i) => <p key={i.id} className="mb-1"><b>{i.title}:</b> {i.impact_analysis.expected_technical_improvement} {i.impact_analysis.potential_seo_benefit}</p>)}
        <p className="text-xs text-slate-500">Potential benefits are not guaranteed; rankings, traffic and conversions depend on many factors outside this audit.</p>

        <H n={12}>Current versus projected SEO score</H>
        {p && <><p className="text-lg"><b>Current: {p.current.overall}/100</b> → <b>Projected: {p.projected.overall}/100</b> (+{p.improvement})</p>
          <p className="text-xs text-slate-500">{p.label}. Assumes {p.resolved_issue_ids.length} fixes; {p.remaining_issue_ids.length} issues remain.</p></>}

        <H n={13}>Final prioritised action plan</H>
        <ActionPlanTab r={r} />
      </article>
    </div>
  );
}
