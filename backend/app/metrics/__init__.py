"""The five SEO metric analyzers. Each returns (MetricResult, list[Issue])."""
from __future__ import annotations

from ..models import CheckUnit, MetricResult
from ..scoring import METRIC_CONFIG, metric_score, metric_status


def build_metric(key: str, units: list[CheckUnit], *, headline: str, measured: dict, thresholds: dict,
                 how_measured: str, why_it_matters: str, limitations: str = "", pages: list | None = None,
                 not_applicable: bool = False) -> MetricResult:
    name, weight, _, _ = METRIC_CONFIG[key]
    score = None if not_applicable else metric_score(key, units)
    status = "not_applicable" if not_applicable else metric_status(key, score)
    return MetricResult(
        key=key, name=name, status=status, score=score, weight=weight, headline=headline,
        measured=measured, thresholds=thresholds, how_measured=how_measured,
        why_it_matters=why_it_matters, limitations=limitations, pages=pages or [], units=units,
    )
