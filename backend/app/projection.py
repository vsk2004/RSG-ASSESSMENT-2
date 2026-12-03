"""Projected score simulation.

"If these issues were fixed, what would the score be?"
1. Take the check units of every metric.
2. A unit is set to 1.0 only if ALL issues mapped to it are in the selected set
   (fixing a missing H1 does not help if the same page also skips heading levels).
3. Re-run the SAME scoring engine (scoring.compute_overall).

This is a simulation - it is always labelled as such and never stored as a real result.
"""
from __future__ import annotations

from .models import Issue, MetricResult, Projection
from .scoring import compute_overall


def default_selection(issues: list[Issue]) -> list[str]:
    """Fixes we can reasonably assume are achievable:
    - issues with a proposal that passed the deterministic re-check, or
    - structural issues whose fix is fully specified (headings, broken links, missing alt).
    Performance fixes are excluded by default: their outcome cannot be predicted."""
    selected = []
    for i in issues:
        if not i.unit_ids or i.metric == "performance":
            continue
        rec = i.recommendation
        if rec and rec.proposal_valid is False:
            continue
        selected.append(i.id)
    return selected


def project(metrics: list[MetricResult], issues: list[Issue], selected_ids: list[str] | None = None) -> Projection:
    if selected_ids is None:
        selected_ids = default_selection(issues)
    selected = set(selected_ids)
    valid_ids = {i.id for i in issues}
    selected &= valid_ids

    unit_to_issues: dict[str, set[str]] = {}
    for i in issues:
        for u in i.unit_ids:
            unit_to_issues.setdefault(u, set()).add(i.id)

    overrides = {}
    for m in metrics:
        new_units = []
        for u in m.units:
            owners = unit_to_issues.get(u.id)
            if owners and owners <= selected:
                new_units.append(u.model_copy(update={"value": 1.0}))
            else:
                new_units.append(u)
        overrides[m.key] = new_units

    current = compute_overall(metrics)
    projected = compute_overall(metrics, units_override=overrides)
    return Projection(
        current=current,
        projected=projected,
        improvement=round(projected.overall - current.overall, 1),
        resolved_issue_ids=[i.id for i in issues if i.id in selected and i.unit_ids],
        remaining_issue_ids=[i.id for i in issues if i.id not in selected],
        unmapped_issue_ids=[i.id for i in issues if i.id in selected and not i.unit_ids],
    )
