# AI_USAGE

## Tools used and for what

- **Claude Code (Claude Opus 5.5)** in VS Code: proposed the architecture and wrote most of the backend, frontend, tests and first drafts of the docs. It also ran the tests, ran real audits of notion.com, and took screenshots of the UI to review it.
- **Gemini (in the product):** writes fix suggestions and action-plan wording (`gemini-flash-latest`, with Flash-Lite models as fallbacks).

## Cases where the AI was wrong, and how it was caught

1. **SSRF check silently disabled (security bug).** The URL validator wrapped `ipaddress.ip_address(host)` in `try/except ValueError` and raised `URLValidationError` inside the `try` block. Because `URLValidationError` subclasses `ValueError`, the rejection was swallowed and `http://127.0.0.1/` and `169.254.169.254` were *accepted*. **Caught by** the parametrised URL tests (4 failures). **Fixed** by parsing the IP first and judging it outside the `try`.
2. **False "broken links" on the real site.** The link checker trusted a `HEAD` response. On notion.com, 2 of the 3 reported broken links returned **404 for HEAD but 200 for GET**. **Caught by** checking each reported broken link with `curl` before writing RESULTS.md. **Fixed** by confirming any HEAD error with GET, plus a regression test.
3. **Valid public sites rejected.** On a DNS64/NAT64 network, sites resolve to `64:ff9b::/96` addresses, which Python marks as "reserved", so `books.toscrape.com` was blocked. **Caught by** the first smoke test against a live site. **Fixed** by judging the embedded IPv4 address.
4. **Rules contradicting each other.** (a) One broken link gave the metric status "warning", although the RSG rule says zero broken links = pass. (b) Broken links on the homepage were never raised to critical because one file passed `on_home` and the other read `on_homepage`. (c) Skipped heading levels were "low" severity yet zeroed the whole page. (a) and (b) were caught by tests; (c) was caught by reading the smoke-test output. Fixed in each case.
5. **Weak tests written by the AI.** The malformed-HTML test left `<title>` unclosed. Browsers also treat the rest of the page as title text, so the parser was right and the *test* was wrong.
6. **Outdated model knowledge.** Claude chose `gemini-2.5-flash`, which Google had retired for new keys (HTTP 404). Its replacement then returned 503 "high demand". **Caught by** the first real API calls. **Fixed** with retries plus a fallback model list.
7. **Gemini over-generalised a number.** The action plan said "three pages ... with a 1302 ms TTFB", but 1302 ms was one page's value. **Caught by** reading the AI output against the evidence. **Fixed** by labelling the example as one page in the prompt. Numbers shown in the plan come from code, not the AI text.

**Lesson:** AI-written code looked correct and was confidently explained. The mistakes surfaced only through tests, running against a real site, and independent checks (curl) of the output.

## One part written or checked without AI, and why

> **Student - fill this in honestly before submitting.** It must describe something *you* did yourself.
> Good candidates: (1) open 3-4 pages from RESULTS.md in a browser, use *View Source* to check the title/meta lengths
> and H1s by hand, and record what you found; (2) work through `scoring.py` with the numbers in RESULTS.md on paper
> (e.g. 57.1 x 20 / 100 = 11.42) to confirm the overall score; (3) re-derive the severity of two issues from
> `severity.py`. Choose the scoring/severity rules or the evidence if you want to show you own the judgement calls.

## What I would improve with one more day

- Review every AI proposal against its page (tone, accuracy), and let users accept or edit proposals before export.
- Optional headless-browser rendering for pages whose server HTML has no title/H1.
- Median of 3 TTFB samples, plus PageSpeed Insights (Core Web Vitals) for the top pages.
- Server-sent events instead of polling for progress; a job queue so audits survive restarts.
- Frontend tests (Vitest) for the projection selector and error states.
