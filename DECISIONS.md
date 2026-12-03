# DECISIONS

## Assumptions (and why)

- **Page = internal HTML URL on the same site.** `www.` and the bare domain are the same site; sub-domains (`app.notion.com`) are external. This matches how a marketing team sees "our website".
- **Crawl is a sample:** 30 pages, depth 3, 150 extra link checks (all configurable). A full crawl is slow and impolite for a 4-6 hour task. Skipped URLs are counted, never hidden.
- **Length = characters a reader sees** (entities decoded, whitespace collapsed). An empty tag counts as missing.
- **Broken = confirmed 4xx/5xx.** Timeouts and 429 are "unverified"; 5xx is retried; a HEAD error is confirmed with GET.
- **Server-rendered HTML only** (no headless browser): simpler, faster, and close to what many AI crawlers see. The trade-off is shown in RESULTS.md.
- **The three chosen metrics:** response time (speed affects every visit), image alt-text coverage (accessibility, plus image context for search and AI engines), and heading structure (the outline AI answer engines use to quote sections).
- **Severity is rule-based** (`severity.py`) and the **LLM never sets numbers**. AI proposals are re-measured by code (title length, verified replacement URL) before they count.

## Unclear or missing in the brief, and how I resolved it

| Ambiguity | Resolution |
|---|---|
| Title/meta rule is per page, but we need one metric | Metric score = % of (title, meta) checks that pass across crawled pages. |
| "Zero broken links" rule vs a 0-100 score | Status = fail on any broken link; score = 100 - 20 per unique broken URL. |
| How to build the "overall SEO score" | Equal weights, 20 points each (`scoring.py`). Nothing to measure (no images) = not applicable, weight redistributed. Failed to measure = 0 points and score marked incomplete; missing data is never rewarded. |
| What is an "internal link"? | `<a href>` links only - what visitors click. |
| Duplicates: part of the pass rule? | Reported as issues, not scored (the rule covers presence and length only). |
| LLM writes the action list, but values must not come from it | Code groups issues and sets severity, buckets and simulated score gain; the LLM writes the wording and may reorder within a bucket. |
| Multiple H1s are valid HTML5 | Followed the SEO convention of one H1; one H1 with skipped levels = 0.5 credit. |
| "Projected" improvement | Same scoring engine on "check units"; always labelled a simulation; performance fixes excluded by default. |

## The three choices I would most want to revisit

1. **No JavaScript rendering.** Optional headless rendering (Playwright) for pages whose server HTML is nearly empty would remove the biggest source of false "missing title/H1" findings on modern sites.
2. **Performance = one TTFB sample from one location.** Averages varied from 326 to 629 ms across runs. I would use the median of 3 samples and enable PageSpeed Insights (Core Web Vitals) for key pages by default.
3. **Equal 20-point weights and the 20-point broken-link penalty.** They are transparent but arbitrary. With real traffic data I would weight issues by business impact and make the weights editable in the UI.
