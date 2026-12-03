// TypeScript mirror of backend/app/models.py (the API JSON contract).

export type Severity = "critical" | "high" | "medium" | "low";
export type MetricStatus = "pass" | "warning" | "fail" | "not_applicable" | "unavailable";

export interface CheckUnit { id: string; page_url: string; value: number; label: string }

export interface MetricResult {
  key: string;
  name: string;
  status: MetricStatus;
  score: number | null;
  weight: number;
  contribution: number;
  headline: string;
  measured: Record<string, any>;
  thresholds: Record<string, any>;
  how_measured: string;
  why_it_matters: string;
  limitations: string;
  pages: Record<string, any>[];
  units: CheckUnit[];
}

export interface Evidence {
  page_url: string;
  element?: string | null;
  html_snippet?: string | null;
  measured_value?: string | null;
  expected_value?: string | null;
  http_status?: number | null;
  observation: string;
}

export interface Recommendation {
  source: "ai" | "rule_based";
  solution: string;
  why: string;
  steps: string[];
  proposed_content?: string | null;
  proposed_content_check?: string | null;
  proposal_valid?: boolean | null;
  expected_benefit: string;
  priority: "P1" | "P2" | "P3";
}

export interface Issue {
  id: string;
  fingerprint: string;
  metric: string;
  type: string;
  title: string;
  description: string;
  page_url: string;
  element?: string | null;
  measured_value: string;
  expected_value: string;
  root_cause: string;
  possible_causes: string[];
  impact: string;
  severity: Severity;
  severity_reason: string;
  evidence: Evidence[];
  unit_ids: string[];
  before: Record<string, any>;
  recommendation?: Recommendation | null;
  impact_analysis: Record<string, any>;
}

export interface ScoreBreakdown {
  overall: number;
  status: string;
  complete: boolean;
  metric_scores: Record<string, number | null>;
  contributions: Record<string, number>;
  notes: string[];
  top_detractors: string[];
}

export interface Projection {
  label: string;
  current: ScoreBreakdown;
  projected: ScoreBreakdown;
  improvement: number;
  resolved_issue_ids: string[];
  remaining_issue_ids: string[];
  unmapped_issue_ids: string[];
}

export interface ActionItem {
  order: number;
  bucket: "Fix immediately" | "Fix this week" | "Plan for improvement";
  title: string;
  metric: string;
  severity: Severity;
  affected_pages: string[];
  issue_ids: string[];
  why: string;
  solution: string;
  evidence_summary: string;
  expected_impact: string;
  score_gain: number;
  source: "ai" | "rule_based";
}

export interface AuditResult {
  id: string;
  url: string;
  site_name: string;
  domain: string;
  started_at: string;
  finished_at?: string;
  pages_discovered: number;
  pages_crawled: number;
  crawl_errors: { url: string; reason: string; status_code?: number | null }[];
  crawl_notes: string[];
  metrics: MetricResult[];
  score: ScoreBreakdown;
  issues: Issue[];
  severity_counts: Record<Severity, number>;
  projection?: Projection | null;
  action_plan: ActionItem[];
  ai: { provider: string; model: string | null; configured: boolean; used: boolean; issues_with_ai: number; errors: string[]; rejected_proposals: number; models_used?: Record<string, number> };
  pages: { url: string; final_url?: string; status?: number; depth: number; ttfb_ms?: number; title?: string; error?: string }[];
  pagespeed?: Record<string, any> | null;
}

export interface Progress {
  stage: string;
  stage_index?: number;
  message?: string;
  pages_discovered?: number;
  pages_crawled?: number;
  current_url?: string;
  links_checked?: number;
  links_total?: number;
  url?: string;
}

export interface AuditStatus {
  id: string;
  status: "running" | "completed" | "failed";
  error?: string | null;
  progress?: Progress | null;
  result?: AuditResult | null;
}

export interface HistoryRow {
  id: string; url: string; domain: string; status: string; score: number | null; created_at: string; error?: string | null;
}
