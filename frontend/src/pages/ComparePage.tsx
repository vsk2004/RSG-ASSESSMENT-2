import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import type { HistoryRow } from "../lib/types";
import { Empty, Section, SeverityBadge, shortUrl } from "../components/ui";

export default function ComparePage() {
  const [rows, setRows] = useState<HistoryRow[]>([]);
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { api.history().then((h) => setRows(h.audits.filter((x) => x.status === "completed"))).catch(() => {}); }, []);
  const run = async () => {
    setErr(null); setRes(null);
    try { setRes(await api.compare(a, b)); } catch (e) { setErr(e instanceof ApiError ? e.message : "Comparison failed"); }
  };
  const label = (h: HistoryRow) => `${h.domain} - ${new Date(h.created_at).toLocaleString()} (${h.score})`;

  return (
    <div className="space-y-6">
      <div><h1 className="text-2xl font-bold text-slate-900">Compare audits</h1><p className="text-sm text-slate-500">Compare two audits of the same website to see real improvements after changes.</p></div>
      {rows.length < 2 ? <Empty>You need at least two completed audits. <Link to="/" className="text-brand-600">Run an audit</Link></Empty> : (
        <div className="card flex flex-wrap items-end gap-3 p-4">
          {[[a, setA, "Audit A"], [b, setB, "Audit B"]].map(([v, set, l]: any) => (
            <label key={l} className="flex-1 text-sm"><span className="label">{l}</span>
              <select value={v} onChange={(e) => set(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm">
                <option value="">Select…</option>{rows.map((h) => <option key={h.id} value={h.id}>{label(h)}</option>)}
              </select></label>))}
          <button className="btn-primary" disabled={!a || !b || a === b} onClick={run}>Compare</button>
        </div>)}
      {err && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{err}</div>}
      {res && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Section title={`Score: ${res.older.score} → ${res.newer.score}`} subtitle={`${new Date(res.older.date).toLocaleString()} → ${new Date(res.newer.date).toLocaleString()}`}>
            <p className={`text-2xl font-bold ${res.score_delta >= 0 ? "text-emerald-600" : "text-red-600"}`}>{res.score_delta >= 0 ? "+" : ""}{res.score_delta} points</p>
            <table className="mt-4 w-full text-sm"><tbody className="divide-y divide-slate-100">{res.metrics.map((m: any) => (
              <tr key={m.key}><td className="py-1.5">{m.name}</td><td>{m.old ?? "-"} → {m.new ?? "-"}</td><td className={m.delta > 0 ? "text-emerald-600" : m.delta < 0 ? "text-red-600" : ""}>{m.delta != null && (m.delta > 0 ? "+" : "") + m.delta}</td></tr>))}</tbody></table>
            <p className="mt-3 text-xs text-slate-500">{res.note}</p>
          </Section>
          <Section title={`${res.resolved.length} resolved · ${res.new_issues.length} new · ${res.persisting} persisting`}>
            {[["Resolved", res.resolved], ["Newly detected", res.new_issues]].map(([t, list]: any) => (
              <div key={t} className="mb-4"><div className="label mb-1">{t}</div>
                {list.length === 0 ? <p className="text-sm text-slate-400">None</p> : list.slice(0, 20).map((i: any) => (
                  <div key={i.id} className="flex items-center gap-2 py-1 text-sm"><SeverityBadge severity={i.severity} />{i.title}<span className="text-xs text-slate-400">{shortUrl(i.page_url)}</span></div>))}
              </div>))}
          </Section>
        </div>)}
    </div>
  );
}
