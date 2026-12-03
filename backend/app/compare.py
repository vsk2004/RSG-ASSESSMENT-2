"""Compare two audits of the same site: score change, metric changes, and which issues
were resolved, are new, or persist (matched by the stable issue fingerprint)."""
from __future__ import annotations


def compare_results(old: dict, new: dict) -> dict:
    if old["started_at"] > new["started_at"]:
        old, new = new, old
    old_fp = {i["fingerprint"]: i for i in old["issues"]}
    new_fp = {i["fingerprint"]: i for i in new["issues"]}
    slim = lambda i: {k: i[k] for k in ("id", "title", "page_url", "severity", "metric")}
    metrics = []
    old_m = {m["key"]: m for m in old["metrics"]}
    for m in new["metrics"]:
        o = old_m.get(m["key"], {})
        delta = None if m["score"] is None or o.get("score") is None else round(m["score"] - o["score"], 1)
        metrics.append({"key": m["key"], "name": m["name"], "old": o.get("score"), "new": m["score"], "delta": delta})
    return {
        "older": {"id": old["id"], "date": old["started_at"], "score": old["score"]["overall"]},
        "newer": {"id": new["id"], "date": new["started_at"], "score": new["score"]["overall"]},
        "score_delta": round(new["score"]["overall"] - old["score"]["overall"], 1),
        "metrics": metrics,
        "resolved": [slim(i) for fp, i in old_fp.items() if fp not in new_fp],
        "new_issues": [slim(i) for fp, i in new_fp.items() if fp not in old_fp],
        "persisting": len(set(old_fp) & set(new_fp)),
        "note": "Pages crawled can differ between audits; an issue may disappear because its page was not crawled.",
    }
