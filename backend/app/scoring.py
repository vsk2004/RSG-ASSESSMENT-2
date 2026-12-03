"""Deterministic scoring engine. The LLM never touches anything in this file.

Each metric is made of CHECK UNITS (one title check per page, one alt check per
image, one status check per link ...). Each unit has a value from 0 to 1.
A metric's score (0-100) is aggregated from its units by the rule below, and the
overall score is the weighted sum of metric scores.

The projected score uses exactly the same functions: it sets the units that the
selected fixes would resolve to 1.0 and re-aggregates. That is why current and
projected scores are directly comparable.
"""
from __future__ import annotations

from typing import Callable, Optional

from .models import CheckUnit, MetricResult, ScoreBreakdown

BROKEN_LINK_PENALTY = 20  # points lost per unique broken internal URL


def _mean_pct(units: list[CheckUnit]) -> float:
    return round(100 * sum(u.value for u in units) / len(units), 1)


def _broken_links(units: list[CheckUnit]) -> float:
    broken = sum(1 for u in units if u.value < 1)
    return float(max(0, 100 - BROKEN_LINK_PENALTY * broken))


# key -> (display name, weight, aggregation, (pass_at, warning_at))
METRIC_CONFIG: dict[str, tuple[str, float, Callable[[list[CheckUnit]], float], tuple[float, float]]] = {
    "titles_meta": ("Title & Meta Description", 20, _mean_pct, (100, 80)),
    "broken_links": ("Broken Internal Links", 20, _broken_links, (100, 100)),  # any broken link = fail (RSG rule)
    "performance": ("Page Response Performance", 20, _mean_pct, (80, 50)),
    "image_alt": ("Image Alt Text Coverage", 20, _mean_pct, (95, 80)),
    "headings": ("Heading Structure", 20, _mean_pct, (90, 70)),
}

STATUS_BANDS = [(90, "Excellent"), (75, "Good"), (50, "Needs improvement"), (0, "Poor")]


def metric_score(key: str, units: list[CheckUnit]) -> Optional[float]:
    if not units:
        return None
    return METRIC_CONFIG[key][2](units)


def metric_status(key: str, score: Optional[float]) -> str:
    if score is None:
        return "unavailable"
    pass_at, warn_at = METRIC_CONFIG[key][3]
    return "pass" if score >= pass_at else "warning" if score >= warn_at else "fail"


def overall_status(score: float) -> str:
    return next(label for threshold, label in STATUS_BANDS if score >= threshold)


def compute_overall(metrics: list[MetricResult], units_override: dict[str, list[CheckUnit]] | None = None) -> ScoreBreakdown:
    """Weighted score.

    - measured metric: contributes score * weight / 100.
    - not_applicable (e.g. the site has no images): its weight is redistributed
      proportionally to the other metrics, because there is nothing to fix.
    - unavailable (we could not measure it): contributes 0 and the score is marked
      incomplete. We never award points for data we failed to collect.
    """
    scores: dict[str, Optional[float]] = {}
    statuses: dict[str, str] = {}
    for m in metrics:
        if m.status == "not_applicable":
            scores[m.key], statuses[m.key] = None, "not_applicable"
            continue
        units = units_override.get(m.key, m.units) if units_override else m.units
        s = metric_score(m.key, units)
        scores[m.key] = s
        statuses[m.key] = "unavailable" if s is None else "measured"

    applicable_weight = sum(METRIC_CONFIG[k][1] for k, st in statuses.items() if st != "not_applicable")
    scale = 100 / applicable_weight if applicable_weight else 0
    contributions: dict[str, float] = {}
    notes: list[str] = []
    for key, st in statuses.items():
        weight = METRIC_CONFIG[key][1] * scale
        if st == "not_applicable":
            contributions[key] = 0.0
            notes.append(f"{METRIC_CONFIG[key][0]}: not applicable, its weight was redistributed.")
        elif st == "unavailable":
            contributions[key] = 0.0
            notes.append(f"{METRIC_CONFIG[key][0]}: could not be measured, contributes 0 points.")
        else:
            contributions[key] = round(scores[key] * weight / 100, 2)

    overall = round(sum(contributions.values()), 1)
    lost = sorted(
        ((METRIC_CONFIG[k][1] * scale - contributions[k], k) for k, st in statuses.items() if st != "not_applicable"),
        reverse=True,
    )
    detractors = [f"{METRIC_CONFIG[k][0]} (-{round(pts, 1)} pts)" for pts, k in lost if pts >= 0.5][:3]
    return ScoreBreakdown(
        overall=overall,
        status=overall_status(overall),
        complete=all(st != "unavailable" for st in statuses.values()),
        metric_scores=scores,
        contributions=contributions,
        notes=notes,
        top_detractors=detractors,
    )


def apply_contributions(metrics: list[MetricResult], breakdown: ScoreBreakdown) -> None:
    for m in metrics:
        m.contribution = breakdown.contributions.get(m.key, 0.0)
