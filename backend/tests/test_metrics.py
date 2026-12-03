"""Extraction + metric analyzers on controlled HTML."""
from app.extractor import extract_page
from app.metrics import headings, image_alt, titles_meta
from app.models import PageData


def page_from(html: str, url: str = "https://acme.test/") -> PageData:
    facts = extract_page(html, url, "acme.test")
    facts.pop("crawlable_links")
    return PageData(url=url, status_code=200, content_type="text/html", **facts)


def test_title_and_meta_extraction_and_lengths():
    p = page_from('<html><head><title>  Acme &amp; Co —   Analytics for Teams  </title>'
                  '<meta name="Description" content="Short"></head><body></body></html>')
    assert p.title == "Acme & Co — Analytics for Teams"  # entities decoded, whitespace collapsed
    assert len(p.title) == 31
    assert p.meta_description == "Short"
    metric, issues = titles_meta.analyze([p], p.url)
    row = metric.pages[0]
    assert row["title_pass"] is True and row["meta_pass"] is False and row["meta_reason"] == "too_short"
    assert metric.score == 50.0
    assert [i.type for i in issues] == ["meta_too_short"]


def test_missing_title_and_duplicate_meta_detected():
    a = page_from('<head><meta name="description" content="Same Text"></head>', "https://acme.test/a")
    b = page_from('<head><meta name="description" content="same text"></head>', "https://acme.test/b")
    _, issues = titles_meta.analyze([a, b], "https://acme.test/")
    types = sorted(i.type for i in issues)
    assert types.count("title_missing") == 2
    assert "meta_duplicate" in types
    dup = next(i for i in issues if i.type == "meta_duplicate")
    assert dup.before["current"] == "Same Text"  # original casing shown, not the lowercase grouping key


def test_svg_title_is_not_the_page_title():
    p = page_from('<body><svg><title>icon</title></svg></body>')
    assert p.title is None


def test_image_alt_coverage_and_decorative_images():
    p = page_from('<body><img src="a.png" alt="Dashboard screenshot"><img src="b.png">'
                  '<img src="c.png" alt=""><img src="d.png" role="presentation"></body>')
    metric, issues = image_alt.analyze([p], p.url)
    assert metric.measured["total_images"] == 4
    assert metric.measured["missing_alt"] == 1
    assert metric.measured["decorative"] == 2
    assert metric.score == 75.0 and metric.status == "fail"
    assert issues[0].type == "img_alt_missing" and "b.png" in issues[0].evidence[0].html_snippet


def test_no_images_is_not_applicable():
    metric, _ = image_alt.analyze([page_from("<body><p>text</p></body>")], "https://acme.test/")
    assert metric.status == "not_applicable"


def test_heading_structure_rules():
    good = page_from("<h1>Main</h1><h2>A</h2><h3>B</h3><h2>C</h2>", "https://acme.test/good")
    skip = page_from("<h1>Main</h1><h2>A</h2><h4>Skipped</h4>", "https://acme.test/skip")
    multi = page_from("<h1>One</h1><h1>Two</h1>", "https://acme.test/multi")
    none = page_from("<h2>No h1</h2>", "https://acme.test/none")
    metric, issues = headings.analyze([good, skip, multi, none], "https://acme.test/")
    values = {u.page_url.rsplit("/", 1)[1]: u.value for u in metric.units}
    assert values == {"good": 1.0, "skip": 0.5, "multi": 0.0, "none": 0.0}
    assert metric.score == 37.5
    assert {i.type for i in issues} == {"heading_skip", "h1_multiple", "h1_missing"}
    # deterministic proposed outline demotes the second H1
    multi_issue = next(i for i in issues if i.type == "h1_multiple")
    assert [h["level"] for h in multi_issue.before["proposed_outline"]] == [1, 2]


def test_malformed_html_does_not_crash():
    # unclosed tags, stray closing tags, unquoted attributes, missing </html>
    p = page_from("<html><head><title>Malformed page title</title><body><h1>Hi<h2>there</h3>"
                  "<img src=x.png><p><a href=/next>next</div></p></span><table><tr><td>cell")
    assert p.title is not None
    assert any(h.level == 1 for h in p.headings)
    assert p.internal_links[0].url == "https://acme.test/next"
