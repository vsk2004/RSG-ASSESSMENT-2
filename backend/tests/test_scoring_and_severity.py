from app.issues import make_issue
from app.models import CheckUnit, Evidence, MetricResult
from app.projection import project
from app.scoring import compute_overall, metric_status
from app.severity import classify


def metric(key, values, status=None):
    units = [CheckUnit(id=f"{key}-{n}", page_url="https://a.test/", value=v, label="x") for n, v in enumerate(values)]
    return MetricResult(key=key, name=key, status=status or "pass", score=None, weight=20, headline="",
                        how_measured="", why_it_matters="", units=units)


def test_equal_weight_scoring():
    ms = [metric("titles_meta", [1, 0]),        # 50  -> 10 pts
          metric("broken_links", [1, 1, 0]),    # 80  -> 16 pts (one broken URL = -20)
          metric("performance", [1, 0.5]),      # 75  -> 15 pts
          metric("image_alt", [1, 1, 1, 0]),    # 75  -> 15 pts
          metric("headings", [1])]              # 100 -> 20 pts
    s = compute_overall(ms)
    assert s.metric_scores == {"titles_meta": 50.0, "broken_links": 80.0, "performance": 75.0,
                               "image_alt": 75.0, "headings": 100.0}
    assert s.overall == 76.0 and s.status == "Good" and s.complete
    assert s.top_detractors[0].startswith("Title & Meta")


def test_not_applicable_redistributes_and_unavailable_scores_zero():
    ms = [metric("titles_meta", [1]), metric("broken_links", [1]), metric("performance", []),
          metric("image_alt", [], status="not_applicable"), metric("headings", [1])]
    s = compute_overall(ms)
    # 4 applicable metrics x 25 pts; performance unavailable -> 0, never rewarded
    assert s.contributions["performance"] == 0 and s.overall == 75.0
    assert s.complete is False


def test_metric_status_thresholds():
    assert metric_status("image_alt", 95) == "pass"
    assert metric_status("image_alt", 85) == "warning"
    assert metric_status("image_alt", 50) == "fail"
    assert metric_status("headings", None) == "unavailable"


def test_severity_rules():
    assert classify("title_missing", is_homepage=True)[0] == "critical"
    assert classify("title_missing")[0] == "high"
    assert classify("title_too_long", ctx={"distance": 4})[0] == "low"     # near miss lowered
    assert classify("title_too_long", ctx={"distance": 40})[0] == "medium"
    assert classify("broken_link", ctx={"found_on_count": 3})[0] == "critical"
    assert classify("broken_link", ctx={"found_on_count": 1})[0] == "high"
    assert classify("img_alt_missing", ctx={"coverage": 30})[0] == "high"


def _issue(type_, unit_ids):
    return make_issue(metric="headings", type=type_, title=type_, description="", page_url="https://a.test/p",
                      measured_value="", expected_value="", root_cause="", impact="",
                      evidence=[Evidence(page_url="https://a.test/p")], unit_ids=unit_ids, key=type_)


def test_projection_uses_same_engine_and_needs_all_issues_on_a_unit():
    ms = [metric("titles_meta", [1]), metric("broken_links", [1]), metric("performance", [1]),
          metric("image_alt", [1]), metric("headings", [0])]
    h1 = _issue("h1_missing", ["headings-0"])
    skip = _issue("heading_skip", ["headings-0"])
    only_one = project(ms, [h1, skip], [h1.id])
    assert only_one.improvement == 0  # same page still has skipped levels
    both = project(ms, [h1, skip], [h1.id, skip.id])
    assert both.current.overall == 80 and both.projected.overall == 100 and both.improvement == 20
    assert "simulation" in both.label.lower()
