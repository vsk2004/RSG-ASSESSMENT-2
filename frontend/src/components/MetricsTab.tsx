import type { AuditResult, MetricResult } from "../lib/types";
import { Empty, Section, StatusBadge, scoreColor, shortUrl } from "./ui";

export default function MetricsTab({ r, selected, go }: { r: AuditResult; selected: string; go: (t: string, extra?: Record<string, string>) => void }) {
  const m = r.metrics.find((x) => x.key === selected) ?? r.metrics[0];
  const issueCount = r.issues.filter((i) => i.metric === m.key).length;
  return (
    <div className="grid gap-6 lg:grid-cols-[240px_1fr]">
      <div className="space-y-1">
        {r.metrics.map((x) => (
          <button key={x.key} onClick={() => go("metrics", { metric: x.key })}
            className={`flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-left text-sm ${x.key === m.key ? "bg-white font-semibold shadow-sm ring-1 ring-slate-200" : "text-slate-600 hover:bg-white"}`}>
            <span>{x.name}</span><span style={{ color: scoreColor(x.score) }}>{x.score ?? "-"}</span>
          </button>
        ))}
      </div>
      <div className="space-y-6">
        <Section title={m.name} subtitle={m.headline}
          right={<div className="text-right"><StatusBadge status={m.status} /><div className="mt-1 text-2xl font-bold" style={{ color: scoreColor(m.score) }}>{m.score ?? "-"}<span className="text-sm text-slate-400">/100</span></div><div className="text-xs text-slate-500">{m.contribution} of {m.weight} points</div></div>}>
          <div className="grid gap-4 text-sm md:grid-cols-2">
            <Info title="Why it matters">{m.why_it_matters}</Info>
            <Info title="How it is measured">{m.how_measured}</Info>
            <Info title="Thresholds">
              <ul className="space-y-0.5">{Object.entries(m.thresholds).map(([k, v]) => <li key={k}><span className="text-slate-500">{k.replace(/_/g, " ")}:</span> {String(v)}</li>)}</ul>
            </Info>
            <Info title="Limitations">{m.limitations || "-"}</Info>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {Object.entries(m.measured).filter(([, v]) => typeof v !== "object" || v === null).map(([k, v]) => (
              <span key={k} className="rounded-md bg-slate-100 px-2 py-1 text-xs"><span className="text-slate-500">{k.replace(/_/g, " ")}:</span> <b>{v === null ? "-" : String(v)}</b></span>
            ))}
          </div>
          {issueCount > 0 && <button className="btn-secondary mt-4" onClick={() => go("issues", { metric: m.key })}>View {issueCount} issue(s) with fixes →</button>}
        </Section>
        <Section title="Page-level findings"><MetricDetail m={m} /></Section>
      </div>
    </div>
  );
}

function Info({ title, children }: { title: string; children: React.ReactNode }) {
  return <div><div className="label mb-1">{title}</div><div className="text-slate-700">{children}</div></div>;
}

const Pass = ({ ok }: { ok: boolean }) => <span className={ok ? "font-semibold text-emerald-600" : "font-semibold text-red-600"}>{ok ? "Pass" : "Fail"}</span>;
const th = "px-3 py-2 text-left text-xs font-semibold uppercase text-slate-500";
const td = "px-3 py-2 align-top";

export function MetricDetail({ m }: { m: MetricResult }) {
  if (m.status === "not_applicable") return <Empty>Not applicable for this site (nothing to measure).</Empty>;
  if (m.key === "titles_meta") return (
    <div className="overflow-x-auto"><table className="w-full text-sm">
      <thead className="bg-slate-50"><tr><th className={th}>Page</th><th className={th}>Title</th><th className={th}>Len</th><th className={th}></th><th className={th}>Meta description</th><th className={th}>Len</th><th className={th}></th></tr></thead>
      <tbody className="divide-y divide-slate-100">{m.pages.map((p) => (
        <tr key={p.url}><td className={td}><span className="code">{shortUrl(p.url)}</span></td>
          <td className={`${td} max-w-xs`}>{p.title ?? <i className="text-slate-400">missing</i>}</td><td className={td}>{p.title_length}</td><td className={td}><Pass ok={p.title_pass} /></td>
          <td className={`${td} max-w-sm text-slate-600`}>{p.meta_description || <i className="text-slate-400">missing</i>}</td><td className={td}>{p.meta_length}</td><td className={td}><Pass ok={p.meta_pass} /></td></tr>))}
      </tbody></table></div>);
  if (m.key === "broken_links") {
    const d = m.pages[0] ?? { broken: [], redirects: [], unverified: [] };
    return (<div className="space-y-5 text-sm">
      <div><div className="label mb-2">Broken links (4xx / 5xx)</div>{d.broken.length === 0 ? <Empty>No broken internal links found ✓</Empty> : (
        <table className="w-full"><thead className="bg-slate-50"><tr><th className={th}>Broken URL</th><th className={th}>Status</th><th className={th}>Found on</th></tr></thead>
          <tbody className="divide-y divide-slate-100">{d.broken.map((b: any) => <tr key={b.url}><td className={td}><span className="code">{shortUrl(b.url)}</span></td><td className={`${td} font-semibold text-red-600`}>{b.status}</td><td className={td}>{b.found_on.map((f: string) => <div key={f} className="text-xs">{shortUrl(f)}</div>)}</td></tr>)}</tbody></table>)}</div>
      <div><div className="label mb-2">Redirecting links (working, not broken) - {d.redirects.length}</div>
        {d.redirects.slice(0, 15).map((x: any) => <div key={x.url} className="text-xs"><span className="code">{shortUrl(x.url)}</span> → {x.status} → <span className="code">{shortUrl(x.final_url ?? "")}</span></div>)}</div>
      {d.unverified.length > 0 && <div><div className="label mb-2">Unverified (timeouts / rate-limited) - not counted as broken</div>
        {d.unverified.map((x: any) => <div key={x.url} className="text-xs"><span className="code">{shortUrl(x.url)}</span> - {x.note}</div>)}</div>}
    </div>);
  }
  if (m.key === "performance") return (
    <div className="overflow-x-auto"><table className="w-full text-sm">
      <thead className="bg-slate-50"><tr><th className={th}>Page (slowest first)</th><th className={th}>TTFB</th><th className={th}>Full HTML</th><th className={th}>Size</th><th className={th}>Grade</th></tr></thead>
      <tbody className="divide-y divide-slate-100">{m.pages.map((p) => (
        <tr key={p.url}><td className={td}><span className="code">{shortUrl(p.url)}</span>{p.redirects > 0 && <span className="ml-1 text-xs text-slate-400">({p.redirects} redirect)</span>}</td>
          <td className={`${td} font-semibold`}>{Math.round(p.ttfb_ms)} ms</td><td className={td}>{Math.round(p.response_time_ms)} ms</td><td className={td}>{p.size_kb} KB</td>
          <td className={td}><span className={p.grade === "good" ? "text-emerald-600" : p.grade === "poor" ? "text-red-600" : "text-amber-600"}>{p.grade.replace("_", " ")}</span></td></tr>))}
      </tbody></table>
      <p className="mt-3 text-xs text-slate-500">⚠ Server response time from the audit server - not a Core Web Vitals (LCP/INP/CLS) assessment.</p></div>);
  if (m.key === "image_alt") return (
    <div className="space-y-3">{m.pages.map((p) => (
      <div key={p.url} className="rounded-lg border border-slate-200 p-3 text-sm">
        <div className="flex justify-between"><span className="code">{shortUrl(p.url)}</span><span><b style={{ color: scoreColor(p.coverage) }}>{p.coverage}%</b> <span className="text-slate-500">({p.images - p.missing_alt}/{p.images})</span></span></div>
        {p.missing.slice(0, 5).map((im: any, n: number) => <div key={n} className="mt-1 truncate font-mono text-xs text-slate-500">{im.snippet}</div>)}
      </div>))}</div>);
  if (m.key === "headings") return (
    <div className="space-y-3">{m.pages.map((p) => (
      <details key={p.url} className="rounded-lg border border-slate-200 p-3 text-sm">
        <summary className="flex cursor-pointer items-center justify-between gap-2">
          <span className="code">{shortUrl(p.url)}</span>
          <span className="text-xs">H1: <b>{p.h1_count}</b> · skips: <b>{p.skips}</b> · <span className={p.pass ? "text-emerald-600" : p.value > 0 ? "text-amber-600" : "text-red-600"}>{p.pass ? "Pass" : p.value > 0 ? "Partial" : "Fail"}</span></span>
        </summary>
        <div className="mt-2 space-y-0.5 font-mono text-xs">{p.outline.map((h: any, n: number) => (
          <div key={n} style={{ paddingLeft: (h.level - 1) * 16 }} className={h.level === 1 ? "font-bold text-slate-900" : "text-slate-600"}>H{h.level} {h.text || <i>(empty)</i>}</div>))}
          {p.outline.length === 0 && <i className="text-slate-400">No headings found</i>}</div>
      </details>))}</div>);
  return null;
}
