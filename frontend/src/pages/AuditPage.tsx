import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import type { AuditStatus } from "../lib/types";
import ProgressView from "../components/ProgressView";
import OverviewTab from "../components/OverviewTab";
import MetricsTab from "../components/MetricsTab";
import IssuesTab from "../components/IssuesTab";
import ProjectionTab from "../components/ProjectionTab";
import ActionPlanTab from "../components/ActionPlanTab";
import ReportTab from "../components/ReportTab";

const TABS = [
  ["overview", "Dashboard"],
  ["metrics", "Five metrics"],
  ["issues", "Issues & fixes"],
  ["projection", "Projected score"],
  ["plan", "Action plan"],
  ["report", "Full report"],
] as const;

export default function AuditPage() {
  const { id = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState<AuditStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const tab = params.get("tab") ?? "overview";

  // Poll the backend every 1.5s while the audit is running.
  useEffect(() => {
    let stop = false;
    let timer: number;
    const load = async () => {
      try {
        const d = await api.getAudit(id);
        if (stop) return;
        setData(d);
        if (d.status === "running") timer = window.setTimeout(load, 1500);
      } catch (e) {
        if (!stop) setError(e instanceof ApiError ? e.message : "Failed to load audit.");
      }
    };
    load();
    return () => { stop = true; clearTimeout(timer); };
  }, [id]);

  const go = (t: string, extra: Record<string, string> = {}) => setParams({ tab: t, ...extra });

  if (error) return <ErrorBox message={error} />;
  if (!data) return <div className="py-20 text-center text-slate-500">Loading…</div>;
  if (data.status === "failed") return <ErrorBox message={data.error ?? data.progress?.message ?? "The audit failed."} />;
  if (data.status === "running" || !data.result) return <ProgressView progress={data.progress} url={data.progress?.url} />;

  const r = data.result;
  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="label">SEO audit</p>
          <h1 className="text-2xl font-bold text-slate-900">{r.site_name}</h1>
          <a href={r.url} target="_blank" rel="noreferrer" className="text-sm text-brand-600 hover:underline">{r.url}</a>
        </div>
        <div className="text-right text-xs text-slate-500">
          Audited {new Date(r.started_at).toLocaleString()}
          <br />ID {r.id}
        </div>
      </div>
      <nav className="no-print flex gap-1 overflow-x-auto border-b border-slate-200">
        {TABS.map(([key, label]) => (
          <button key={key} onClick={() => go(key)}
            className={`whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-medium transition ${
              tab === key ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
            {label}
            {key === "issues" && <span className="ml-1.5 rounded-full bg-slate-100 px-1.5 text-xs">{r.issues.length}</span>}
          </button>
        ))}
      </nav>
      {tab === "overview" && <OverviewTab r={r} go={go} />}
      {tab === "metrics" && <MetricsTab r={r} selected={params.get("metric") ?? r.metrics[0].key} go={go} />}
      {tab === "issues" && <IssuesTab r={r} initialMetric={params.get("metric") ?? "all"} focusId={params.get("issue")} />}
      {tab === "projection" && <ProjectionTab r={r} />}
      {tab === "plan" && <ActionPlanTab r={r} go={go} />}
      {tab === "report" && <ReportTab r={r} />}
    </div>
  );
}

function ErrorBox({ message }: { message: string }) {
  return (
    <div className="mx-auto max-w-xl card p-8 text-center">
      <div className="text-3xl">⚠</div>
      <h1 className="mt-2 text-lg font-semibold text-slate-900">Audit could not be completed</h1>
      <p className="mt-2 text-sm text-slate-600">{message}</p>
      <Link to="/" className="btn-primary mt-6">Start a new audit</Link>
    </div>
  );
}
