import type { Progress } from "../lib/types";

const STAGES: [string, string][] = [
  ["validating", "Validating URL & homepage"],
  ["crawling", "Crawling internal pages"],
  ["checking_links", "Checking internal links"],
  ["analyzing", "Computing 5 SEO metrics & score"],
  ["ai_recommendations", "Generating AI recommendations"],
  ["finalizing", "Building report"],
];

export default function ProgressView({ progress, url }: { progress?: Progress | null; url?: string }) {
  const idx = progress?.stage_index ?? 0;
  const pct = Math.min(95, Math.round(((idx + 0.5) / STAGES.length) * 100));
  return (
    <div className="mx-auto max-w-2xl">
      <div className="card p-8">
        <div className="flex items-center gap-3">
          <span className="relative flex h-3 w-3">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand-500 opacity-75" />
            <span className="relative inline-flex h-3 w-3 rounded-full bg-brand-600" />
          </span>
          <h1 className="text-xl font-semibold text-slate-900">Auditing {url ?? "website"}</h1>
        </div>
        <p className="mt-1 text-sm text-slate-500">{progress?.message ?? "Starting…"}</p>

        <div className="mt-6 h-2 overflow-hidden rounded-full bg-slate-100">
          <div className="h-full rounded-full bg-brand-600 transition-all duration-700" style={{ width: `${pct}%` }} />
        </div>

        <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-3">
          <div><div className="label">Pages discovered</div><div className="text-2xl font-semibold">{progress?.pages_discovered ?? 0}</div></div>
          <div><div className="label">Pages crawled</div><div className="text-2xl font-semibold">{progress?.pages_crawled ?? 0}</div></div>
          {progress?.links_total ? (
            <div><div className="label">Links checked</div><div className="text-2xl font-semibold">{progress.links_checked}/{progress.links_total}</div></div>
          ) : null}
        </div>
        {progress?.current_url && idx <= 1 && (
          <p className="mt-4 truncate text-xs text-slate-500">Current: <span className="code">{progress.current_url}</span></p>
        )}

        <ol className="mt-8 space-y-3">
          {STAGES.map(([key, label], i) => (
            <li key={key} className="flex items-center gap-3 text-sm">
              <span className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold ${
                i < idx ? "bg-emerald-500 text-white" : i === idx ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-400"}`}>
                {i < idx ? "✓" : i + 1}
              </span>
              <span className={i === idx ? "font-medium text-slate-900" : i < idx ? "text-slate-600" : "text-slate-400"}>{label}</span>
            </li>
          ))}
        </ol>
        <p className="mt-6 text-xs text-slate-400">The crawler waits between requests to avoid overloading the website, so this can take a minute or two.</p>
      </div>
    </div>
  );
}
