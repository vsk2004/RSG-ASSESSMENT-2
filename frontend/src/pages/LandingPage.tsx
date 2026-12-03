import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import type { HistoryRow } from "../lib/types";
import { scoreColor } from "../components/ui";

const STEPS = [
  ["Crawl", "Discovers internal pages (robots.txt respected, rate-limited, max 30 pages by default)."],
  ["Measure", "Five SEO metrics computed by code: titles & meta, broken links, response time, alt text, headings."],
  ["Score", "Deterministic 0-100 score, 20 points per metric. The AI never calculates scores."],
  ["Explain & fix", "Every issue gets evidence, a severity rule, and an AI-assisted fix that code re-checks."],
];

// Client-side check for instant feedback; the server re-validates everything (incl. SSRF rules).
function quickValidate(raw: string): string | null {
  const v = raw.trim();
  if (!v) return "Please enter a website URL.";
  try {
    const u = new URL(v.includes("://") ? v : `https://${v}`);
    if (!["http:", "https:"].includes(u.protocol)) return "Only http and https URLs are supported.";
    if (!u.hostname.includes(".")) return "Enter a full domain, e.g. www.example.com";
  } catch {
    return "That does not look like a valid URL.";
  }
  return null;
}

export default function LandingPage() {
  const navigate = useNavigate();
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState(30);
  const [useAi, setUseAi] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [llm, setLlm] = useState<{ configured: boolean; provider: string; model: string | null } | null>(null);

  useEffect(() => {
    api.history().then((h) => setHistory(h.audits)).catch(() => {});
    api.health().then((h) => setLlm(h.llm)).catch(() => {});
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const problem = quickValidate(url);
    if (problem) return setError(problem);
    setBusy(true);
    setError(null);
    try {
      const { audit_id } = await api.startAudit(url.trim(), maxPages, useAi);
      navigate(`/audits/${audit_id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unexpected error starting the audit.");
      setBusy(false);
    }
  }

  return (
    <div className="space-y-10">
      <section className="rounded-2xl bg-gradient-to-br from-brand-900 via-brand-700 to-brand-500 px-6 py-12 text-white shadow-lg sm:px-12">
        <p className="text-sm font-medium uppercase tracking-widest text-brand-100">AI Marketing Intelligence Assistant</p>
        <h1 className="mt-3 max-w-3xl text-3xl font-bold leading-tight sm:text-4xl">
          Find out how well your product website is set up for search, and exactly what to fix first.
        </h1>
        <p className="mt-3 max-w-2xl text-brand-100">
          Evidence-based SEO audit: measured by a crawler, scored by transparent rules, explained and improved with AI.
        </p>
        <form onSubmit={submit} className="mt-8 max-w-3xl">
          <div className="flex flex-col gap-3 sm:flex-row">
            <input
              value={url}
              onChange={(e) => { setUrl(e.target.value); setError(null); }}
              placeholder="https://www.example.com"
              aria-label="Website URL"
              className="flex-1 rounded-lg border-0 px-4 py-3 text-slate-900 shadow-sm ring-1 ring-white/20 focus:ring-2 focus:ring-white"
            />
            <button className="btn-primary bg-white px-6 py-3 text-brand-700 hover:bg-brand-50" disabled={busy}>
              {busy ? "Checking site…" : "Start SEO audit"}
            </button>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-5 text-sm text-brand-100">
            <label className="flex items-center gap-2">
              Max pages
              <select value={maxPages} onChange={(e) => setMaxPages(+e.target.value)} className="rounded bg-white/10 px-2 py-1 text-white">
                {[10, 20, 30, 50].map((n) => <option key={n} value={n} className="text-slate-900">{n}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} /> Use AI recommendations
            </label>
            {llm && (
              <span className={`rounded-full px-2 py-0.5 text-xs ${llm.configured ? "bg-emerald-400/20 text-emerald-100" : "bg-amber-400/20 text-amber-100"}`}>
                {llm.configured ? `LLM: ${llm.provider} · ${llm.model}` : "LLM not configured - rule-based fallback will be used"}
              </span>
            )}
          </div>
          {error && <div role="alert" className="mt-4 rounded-lg bg-red-500/20 px-4 py-3 text-sm text-white ring-1 ring-red-300/40">⚠ {error}</div>}
        </form>
      </section>

      <section>
        <h2 className="mb-4 text-lg font-semibold text-slate-900">How the audit works</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(([t, d], i) => (
            <div key={t} className="card p-5">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-50 text-sm font-bold text-brand-700">{i + 1}</div>
              <h3 className="mt-3 font-semibold text-slate-900">{t}</h3>
              <p className="mt-1 text-sm text-slate-600">{d}</p>
            </div>
          ))}
        </div>
      </section>

      <section>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900">Audit history</h2>
          {history.length > 1 && <Link to="/compare" className="text-sm font-medium text-brand-600 hover:underline">Compare two audits →</Link>}
        </div>
        {history.length === 0 ? (
          <div className="card p-6 text-sm text-slate-500">No audits yet. Run your first audit above.</div>
        ) : (
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                <tr><th className="px-4 py-2">Website</th><th className="px-4 py-2">Date</th><th className="px-4 py-2">Status</th><th className="px-4 py-2 text-right">Score</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {history.map((h) => (
                  <tr key={h.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2"><Link to={`/audits/${h.id}`} className="font-medium text-brand-700 hover:underline">{h.domain}</Link></td>
                    <td className="px-4 py-2 text-slate-500">{new Date(h.created_at).toLocaleString()}</td>
                    <td className="px-4 py-2 capitalize text-slate-600" title={h.error ?? ""}>{h.status}</td>
                    <td className="px-4 py-2 text-right font-semibold" style={{ color: scoreColor(h.score) }}>{h.score ?? "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
