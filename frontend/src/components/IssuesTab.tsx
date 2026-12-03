import { useEffect, useMemo, useState } from "react";
import type { AuditResult, Issue, Severity } from "../lib/types";
import { Empty, SeverityBadge, SourceBadge, shortUrl } from "./ui";

export default function IssuesTab({ r, initialMetric, focusId }: { r: AuditResult; initialMetric: string; focusId: string | null }) {
  const [metric, setMetric] = useState(initialMetric);
  const [sev, setSev] = useState<Severity | "all">("all");
  const [open, setOpen] = useState<string | null>(focusId ?? r.issues[0]?.id ?? null);
  const list = useMemo(() => r.issues.filter((i) => (metric === "all" || i.metric === metric) && (sev === "all" || i.severity === sev)), [r, metric, sev]);
  const current = r.issues.find((i) => i.id === open) ?? list[0];

  useEffect(() => { if (focusId) setOpen(focusId); }, [focusId]);

  return (
    <div className="space-y-4">
      <div className="no-print flex flex-wrap gap-3">
        <select value={metric} onChange={(e) => setMetric(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm">
          <option value="all">All metrics</option>
          {r.metrics.map((m) => <option key={m.key} value={m.key}>{m.name}</option>)}
        </select>
        <select value={sev} onChange={(e) => setSev(e.target.value as any)} className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm">
          <option value="all">All severities</option>
          {(["critical", "high", "medium", "low"] as Severity[]).map((s) => <option key={s} value={s}>{s} ({r.severity_counts[s]})</option>)}
        </select>
        <span className="self-center text-sm text-slate-500">{list.length} issue(s)</span>
      </div>
      {list.length === 0 ? <Empty>No issues match this filter.</Empty> : (
        <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
          <ul className="card max-h-[75vh] divide-y divide-slate-100 overflow-y-auto">
            {list.map((i) => (
              <li key={i.id}>
                <button onClick={() => setOpen(i.id)} className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${current?.id === i.id ? "bg-brand-50" : ""}`}>
                  <div className="flex items-center gap-2"><SeverityBadge severity={i.severity} /><span className="text-xs text-slate-400">{r.metrics.find((m) => m.key === i.metric)?.name}</span></div>
                  <div className="mt-1 text-sm font-medium text-slate-900">{i.title}</div>
                  <div className="truncate text-xs text-slate-500">{shortUrl(i.page_url)}</div>
                </button>
              </li>
            ))}
          </ul>
          {current && <IssueDetail issue={current} />}
        </div>
      )}
    </div>
  );
}

function Block({ title, children, tone }: { title: string; children: React.ReactNode; tone?: string }) {
  return <div className={`rounded-lg p-4 ${tone ?? "bg-slate-50"}`}><div className="label mb-2">{title}</div><div className="text-sm text-slate-700">{children}</div></div>;
}

export function IssueDetail({ issue: i }: { issue: Issue }) {
  const rec = i.recommendation;
  const ia = i.impact_analysis;
  return (
    <article className="card space-y-5 p-6">
      <header>
        <div className="flex flex-wrap items-center gap-2"><SeverityBadge severity={i.severity} />{rec && <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-semibold text-slate-600">{rec.priority}</span>}</div>
        <h2 className="mt-2 text-xl font-semibold text-slate-900">{i.title}</h2>
        <p className="mt-1 text-sm text-slate-600">{i.description}</p>
        <a href={i.page_url} target="_blank" rel="noreferrer" className="mt-1 block truncate text-sm text-brand-600 hover:underline">{i.page_url}</a>
      </header>

      <div className="grid gap-3 sm:grid-cols-3">
        <Block title="Affected element"><span className="code">{i.element ?? "-"}</span></Block>
        <Block title="Measured value" tone="bg-red-50"><b>{i.measured_value}</b></Block>
        <Block title="Expected" tone="bg-emerald-50"><b>{i.expected_value}</b></Block>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <Block title="Root cause - verified by crawler"><span className="mr-1 text-emerald-600">✔</span>{i.root_cause}</Block>
        <Block title="Possible explanations - NOT verified">
          {i.possible_causes.length ? <ul className="list-inside list-disc space-y-0.5 text-slate-600">{i.possible_causes.map((c) => <li key={c}>{c}</li>)}</ul> : <span className="text-slate-400">None - the verified cause fully explains the issue.</span>}
        </Block>
        <Block title="Possible SEO / user-experience impact">{i.impact}</Block>
        <Block title="Why this severity">{i.severity_reason}</Block>
      </div>

      <div>
        <div className="label mb-2">Supporting evidence</div>
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-left text-slate-500"><tr><th className="px-3 py-2">Page</th><th className="px-3 py-2">Observed</th><th className="px-3 py-2">HTML / detail</th><th className="px-3 py-2">HTTP</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{i.evidence.map((e, n) => (
              <tr key={n}><td className="px-3 py-2"><span className="code">{shortUrl(e.page_url)}</span></td>
                <td className="px-3 py-2">{e.measured_value ?? "-"}{e.expected_value && <div className="text-slate-400">expected {e.expected_value}</div>}</td>
                <td className="max-w-md px-3 py-2">{e.html_snippet && <code className="block whitespace-pre-wrap break-all rounded bg-slate-900 p-2 text-[11px] text-slate-100">{e.html_snippet}</code>}<div className="mt-1 text-slate-500">{e.observation}</div></td>
                <td className="px-3 py-2">{e.http_status ?? "-"}</td></tr>))}</tbody>
          </table>
        </div>
      </div>

      {rec && (
        <div className="rounded-xl border border-violet-200 bg-violet-50/40 p-5">
          <div className="flex items-center justify-between"><h3 className="font-semibold text-slate-900">Recommended solution</h3><SourceBadge source={rec.source} /></div>
          <p className="mt-2 text-sm font-medium text-slate-800">{rec.solution}</p>
          <p className="mt-1 text-sm text-slate-600">{rec.why}</p>
          <ol className="mt-3 list-inside list-decimal space-y-1 text-sm text-slate-700">{rec.steps.map((s) => <li key={s}>{s}</li>)}</ol>
          <p className="mt-3 text-sm text-slate-600"><b>Expected benefit:</b> {rec.expected_benefit}</p>
        </div>
      )}

      <BeforeAfter issue={i} />

      {ia && ia.current_situation && (
        <div>
          <div className="label mb-2">Expected impact if adopted</div>
          <div className="grid gap-3 md:grid-cols-2">
            <Block title="Current situation">{ia.current_situation}</Block>
            <Block title="Proposed improvement">{ia.proposed_improvement}</Block>
            <Block title="Measurable technical improvement" tone="bg-emerald-50">{ia.expected_technical_improvement}</Block>
            <Block title="Potential benefits (not guaranteed)">
              <div><b>SEO:</b> {ia.potential_seo_benefit || "-"}</div><div className="mt-1"><b>Users:</b> {ia.potential_ux_benefit || "-"}</div>
            </Block>
          </div>
          <ul className="mt-2 list-inside list-disc text-xs text-slate-500">{(ia.assumptions ?? []).map((a: string) => <li key={a}>{a}</li>)}<li>{ia.disclaimer}</li></ul>
        </div>
      )}
    </article>
  );
}

export function BeforeAfter({ issue: i }: { issue: Issue }) {
  const rec = i.recommendation;
  const b = i.before ?? {};
  const before: React.ReactNode =
    b.field === "title" || b.field === "meta" ? (b.current ? <><q>{b.current}</q><div className="mt-1 text-xs text-slate-500">{b.length} characters</div></> : <i>Not present</i>)
    : b.field === "alt" ? <div className="space-y-1">{(b.images ?? []).map((im: any) => <code key={im.src} className="block truncate text-xs">{im.snippet}</code>)}</div>
    : b.field === "headings" ? <Outline items={b.outline} />
    : b.field === "link" ? <><span className="code">{b.current}</span><div className="mt-1 text-xs">returns HTTP {b.status}</div></>
    : null;
  const proposal = rec?.proposed_content;
  if (!before && !proposal) return null;
  return (
    <div>
      <div className="label mb-2">Before and after comparison</div>
      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-red-200 bg-red-50/50 p-4 text-sm">
          <div className="mb-2 text-xs font-bold uppercase text-red-700">Before - current website</div>
          {before ?? <span className="text-slate-500">{i.measured_value}</span>}
          <div className="mt-2 text-xs text-red-700">Fails: {i.measured_value} (expected {i.expected_value})</div>
        </div>
        <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-4 text-sm">
          <div className="mb-2 flex items-center justify-between text-xs font-bold uppercase text-emerald-700">
            <span>After - proposed (not yet applied)</span>{rec && <SourceBadge source={b.field === "headings" ? "rule_based" : rec.source} />}
          </div>
          {proposal ? (b.field === "headings" ? <pre className="whitespace-pre-wrap font-mono text-xs">{proposal}</pre> : <q className="whitespace-pre-wrap">{proposal}</q>)
            : <span className="text-slate-500">No specific content proposed - follow the steps above.{b.field === "link" && " No verified replacement page was found."}</span>}
          {rec?.proposed_content_check && (
            <div className={`mt-2 text-xs font-medium ${rec.proposal_valid === false ? "text-red-700" : "text-emerald-700"}`}>
              {rec.proposal_valid === false ? "✗ " : "✓ "}Code check: {rec.proposed_content_check}
            </div>
          )}
        </div>
      </div>
      <p className="mt-2 text-xs text-slate-500">This tool never changes your website. Proposals stay suggestions until the site owner publishes them.</p>
    </div>
  );
}

function Outline({ items }: { items: { level: number; text: string }[] }) {
  if (!items?.length) return <i>No headings</i>;
  return <div className="space-y-0.5 font-mono text-xs">{items.map((h, n) => <div key={n} style={{ paddingLeft: (h.level - 1) * 12 }}>H{h.level}: {h.text || "(empty)"}</div>)}</div>;
}
