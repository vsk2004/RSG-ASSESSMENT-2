// Small reusable presentational components.
import type { ReactNode } from "react";
import type { MetricStatus, Severity } from "../lib/types";

export const SEVERITY_STYLE: Record<Severity, string> = {
  critical: "bg-red-100 text-red-800 ring-red-200",
  high: "bg-orange-100 text-orange-800 ring-orange-200",
  medium: "bg-amber-100 text-amber-800 ring-amber-200",
  low: "bg-sky-100 text-sky-800 ring-sky-200",
};
export const SEVERITY_COLOR: Record<Severity, string> = {
  critical: "#dc2626", high: "#ea580c", medium: "#d97706", low: "#0284c7",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold capitalize ring-1 ring-inset ${SEVERITY_STYLE[severity]}`}>
      {severity}
    </span>
  );
}

const STATUS_STYLE: Record<MetricStatus, [string, string]> = {
  pass: ["bg-emerald-100 text-emerald-800", "Pass"],
  warning: ["bg-amber-100 text-amber-800", "Needs work"],
  fail: ["bg-red-100 text-red-800", "Fail"],
  not_applicable: ["bg-slate-100 text-slate-600", "N/A"],
  unavailable: ["bg-slate-200 text-slate-700", "Not measured"],
};

export function StatusBadge({ status }: { status: MetricStatus }) {
  const [cls, label] = STATUS_STYLE[status];
  return <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${cls}`}>{label}</span>;
}

export function SourceBadge({ source }: { source: "ai" | "rule_based" }) {
  return source === "ai" ? (
    <span className="inline-flex items-center gap-1 rounded-full bg-violet-100 px-2 py-0.5 text-xs font-semibold text-violet-800">✦ AI-generated</span>
  ) : (
    <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">Rule-based</span>
  );
}

export function scoreColor(score: number | null | undefined) {
  if (score == null) return "#94a3b8";
  return score >= 90 ? "#059669" : score >= 75 ? "#65a30d" : score >= 50 ? "#d97706" : "#dc2626";
}

export function ScoreRing({ score, size = 140, label }: { score: number; size?: number; label?: string }) {
  const r = size / 2 - 10;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#e2e8f0" strokeWidth={10} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={scoreColor(score)} strokeWidth={10} fill="none"
          strokeDasharray={c} strokeDashoffset={c * (1 - score / 100)} strokeLinecap="round" />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-3xl font-bold" style={{ color: scoreColor(score) }}>{Math.round(score)}</span>
        <span className="text-xs text-slate-500">{label ?? "/ 100"}</span>
      </div>
    </div>
  );
}

export function Section({ title, subtitle, children, right }: { title: string; subtitle?: string; children: ReactNode; right?: ReactNode }) {
  return (
    <section className="card p-5">
      <div className="mb-4 flex items-start justify-between gap-4">
        <div>
          <h3 className="text-base font-semibold text-slate-900">{title}</h3>
          {subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}
        </div>
        {right}
      </div>
      {children}
    </section>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="card p-4">
      <div className="label">{label}</div>
      <div className="mt-1 text-2xl font-semibold text-slate-900">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function shortUrl(url: string) {
  try {
    const u = new URL(url);
    return (u.pathname + u.search) || "/";
  } catch {
    return url;
  }
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">{children}</div>;
}
