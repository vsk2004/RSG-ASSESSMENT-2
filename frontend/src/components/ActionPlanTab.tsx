import type { ActionItem, AuditResult } from "../lib/types";
import { Empty, SeverityBadge, SourceBadge, shortUrl } from "./ui";

const BUCKETS: [ActionItem["bucket"], string, string][] = [
  ["Fix immediately", "border-red-300", "Critical issues on key pages or affecting crawling"],
  ["Fix this week", "border-orange-300", "High-severity issues"],
  ["Plan for improvement", "border-sky-300", "Medium and low-severity optimisations"],
];

export default function ActionPlanTab({ r, go }: { r: AuditResult; go?: (t: string, extra?: Record<string, string>) => void }) {
  if (r.action_plan.length === 0) return <Empty>No actions needed - no issues were detected.</Empty>;
  return (
    <div className="space-y-6">
      <p className="text-sm text-slate-600">
        Actions are grouped and ordered by code (severity, then simulated score gain). {r.ai.used ? "The AI wrote the wording and may reorder actions within a group; it cannot change severity, buckets or numbers." : "AI was unavailable, so wording is rule-based."}
      </p>
      {BUCKETS.map(([bucket, border, hint]) => {
        const items = r.action_plan.filter((a) => a.bucket === bucket);
        if (!items.length) return null;
        return (
          <section key={bucket}>
            <h3 className="font-semibold text-slate-900">{bucket} <span className="text-sm font-normal text-slate-500">- {hint}</span></h3>
            <div className="mt-3 space-y-3">
              {items.map((a) => (
                <div key={a.order} className={`card border-l-4 ${border} p-5`}>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-900 text-sm font-bold text-white">{a.order}</span>
                      <div>
                        <h4 className="font-semibold text-slate-900">{a.title}</h4>
                        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500"><SeverityBadge severity={a.severity} /> {a.metric} · {a.affected_pages.length} page(s) <SourceBadge source={a.source} /></div>
                      </div>
                    </div>
                    <div className="text-right"><div className="text-lg font-bold text-emerald-700">+{a.score_gain}</div><div className="text-xs text-slate-500">simulated pts</div></div>
                  </div>
                  <div className="mt-4 grid gap-3 text-sm md:grid-cols-3">
                    <div><div className="label">Why</div><p className="mt-1 text-slate-700">{a.why}</p></div>
                    <div><div className="label">What to do</div><p className="mt-1 text-slate-700">{a.solution}</p></div>
                    <div><div className="label">Expected impact</div><p className="mt-1 text-slate-700">{a.expected_impact}</p></div>
                  </div>
                  <div className="mt-3 text-xs text-slate-500"><b>Evidence:</b> {a.evidence_summary}</div>
                  <div className="mt-1 flex flex-wrap gap-1">{a.affected_pages.slice(0, 8).map((p) => <span key={p} className="code">{shortUrl(p)}</span>)}{a.affected_pages.length > 8 && <span className="text-xs text-slate-400">+{a.affected_pages.length - 8} more</span>}</div>
                  {go && <button className="no-print mt-3 text-sm text-brand-600 hover:underline" onClick={() => go("issues", { issue: a.issue_ids[0] })}>See issue details →</button>}
                </div>
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
