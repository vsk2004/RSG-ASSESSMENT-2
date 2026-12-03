"""Pydantic models: the data contract between crawler, analyzers, API and frontend.

The JSON returned by the API is exactly `AuditResult.model_dump()`.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Severity = Literal["critical", "high", "medium", "low"]
SEVERITY_ORDER: dict[str, int] = {"critical": 0, "high": 1, "medium": 2, "low": 3}


# --------------------------------------------------------------------------- input
class AuditRequest(BaseModel):
    url: str = Field(..., description="Website URL to audit, e.g. https://www.example.com")
    max_pages: Optional[int] = Field(None, ge=1, le=100)
    max_depth: Optional[int] = Field(None, ge=0, le=5)
    use_ai: bool = True


class ProjectionRequest(BaseModel):
    issue_ids: Optional[list[str]] = Field(
        None, description="Issues assumed fixed. Omit to use the default selection (fixes with a validated proposal)."
    )


# --------------------------------------------------------------------------- crawl data
class ImageInfo(BaseModel):
    src: str
    alt: Optional[str]  # None = attribute missing, "" = empty (decorative)
    decorative: bool
    snippet: str


class HeadingInfo(BaseModel):
    level: int
    text: str


class LinkInfo(BaseModel):
    url: str
    anchor_text: str
    snippet: str


class PageData(BaseModel):
    """Everything the crawler observed about one URL."""
    url: str
    final_url: Optional[str] = None
    depth: int = 0
    status_code: Optional[int] = None
    redirect_chain: list[str] = []
    content_type: Optional[str] = None
    ttfb_ms: Optional[float] = None
    response_time_ms: Optional[float] = None
    size_bytes: Optional[int] = None
    error: Optional[str] = None  # crawl failure reason (timeout, DNS, non-HTML ...)
    # Extracted HTML facts (only for successfully fetched HTML pages)
    title: Optional[str] = None
    title_count: int = 0
    meta_description: Optional[str] = None
    meta_description_count: int = 0
    headings: list[HeadingInfo] = []
    images: list[ImageInfo] = []
    internal_links: list[LinkInfo] = []
    text_excerpt: str = ""  # first ~400 chars of visible text, used as LLM context

    @property
    def ok(self) -> bool:
        return self.error is None and self.status_code is not None and self.status_code < 400


class LinkCheck(BaseModel):
    url: str
    status_code: Optional[int] = None
    final_url: Optional[str] = None
    redirected: bool = False
    outcome: Literal["ok", "redirect", "broken", "unverified", "skipped"]
    note: str = ""
    found_on: list[str] = []


class CrawlFailure(BaseModel):
    url: str
    reason: str
    status_code: Optional[int] = None


# --------------------------------------------------------------------------- metrics
class CheckUnit(BaseModel):
    """Smallest scorable thing (one page's title, one image, one link...).

    `value` is between 0 and 1 (1 = fully passing). Metric scores are aggregated from
    units, and projections work by setting selected units to 1 and re-aggregating.
    """
    id: str
    page_url: str
    value: float
    label: str


class MetricResult(BaseModel):
    key: str
    name: str
    status: Literal["pass", "warning", "fail", "not_applicable", "unavailable"]
    score: Optional[float]  # 0-100, None when not measurable
    weight: float
    contribution: float = 0.0  # points out of 100 this metric adds to the overall score
    headline: str  # one-line human summary of the measured value
    measured: dict[str, Any] = {}
    thresholds: dict[str, Any] = {}
    how_measured: str
    why_it_matters: str
    limitations: str = ""
    pages: list[dict[str, Any]] = []  # per-page findings table
    units: list[CheckUnit] = []


# --------------------------------------------------------------------------- issues
class Evidence(BaseModel):
    page_url: str
    element: Optional[str] = None
    html_snippet: Optional[str] = None
    measured_value: Optional[str] = None
    expected_value: Optional[str] = None
    http_status: Optional[int] = None
    observation: str = ""


class AIRecommendation(BaseModel):
    source: Literal["ai", "rule_based"]
    solution: str
    why: str
    steps: list[str]
    proposed_content: Optional[str] = None  # e.g. rewritten title / alt text / HTML
    proposed_content_check: Optional[str] = None  # result of deterministic re-check
    proposal_valid: Optional[bool] = None  # True only if proposal passes the metric rule
    expected_benefit: str
    priority: Literal["P1", "P2", "P3"]


class Issue(BaseModel):
    id: str
    fingerprint: str  # stable across audits, used to compare audits
    metric: str
    type: str
    title: str
    description: str
    page_url: str
    element: Optional[str] = None
    measured_value: str
    expected_value: str
    root_cause: str  # verified from crawl data
    possible_causes: list[str] = []  # NOT verified, shown as hypotheses
    impact: str
    severity: Severity
    severity_reason: str
    evidence: list[Evidence]
    unit_ids: list[str] = []  # check units this issue maps to (empty = not score-mapped)
    before: dict[str, Any] = {}
    recommendation: Optional[AIRecommendation] = None
    impact_analysis: dict[str, Any] = {}


# --------------------------------------------------------------------------- score / plan
class ScoreBreakdown(BaseModel):
    overall: float
    status: str
    complete: bool
    metric_scores: dict[str, Optional[float]]
    contributions: dict[str, float]
    notes: list[str] = []
    top_detractors: list[str] = []


class Projection(BaseModel):
    label: str = "Projected score - simulation based on proposed fixes, not a measured result"
    current: ScoreBreakdown
    projected: ScoreBreakdown
    improvement: float
    resolved_issue_ids: list[str]
    remaining_issue_ids: list[str]
    unmapped_issue_ids: list[str]  # selected but no scoring rule to map to


class ActionItem(BaseModel):
    order: int
    bucket: Literal["Fix immediately", "Fix this week", "Plan for improvement"]
    title: str
    metric: str
    severity: Severity
    affected_pages: list[str]
    issue_ids: list[str]
    why: str
    solution: str
    evidence_summary: str
    expected_impact: str
    score_gain: float  # deterministic, from the projection engine
    source: Literal["ai", "rule_based"]


class AuditResult(BaseModel):
    id: str
    url: str
    site_name: str
    domain: str
    started_at: str
    finished_at: Optional[str] = None
    pages_discovered: int
    pages_crawled: int
    crawl_errors: list[CrawlFailure]
    crawl_notes: list[str] = []
    metrics: list[MetricResult]
    score: ScoreBreakdown
    issues: list[Issue]
    severity_counts: dict[str, int]
    projection: Optional[Projection] = None
    action_plan: list[ActionItem] = []
    ai: dict[str, Any] = {}
    pages: list[dict[str, Any]] = []  # slim page inventory
    pagespeed: Optional[dict[str, Any]] = None
