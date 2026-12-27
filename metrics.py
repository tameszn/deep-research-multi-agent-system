"""Deterministic search metrics. No model calls."""
import html
import re
from urllib.parse import urlsplit

STOP = set("a an and are as at be by do does for from how in is it of on or that the this to what when which who why with".split())


def terms(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9][a-z0-9\-]*", text.lower()) if w not in STOP]


def specificity(raw: str) -> int:
    words = raw.split()
    rules = (len(words) > 4,
             bool(re.search(r"\d", raw)),
             bool(re.search(r"\b(vs|versus|benchmarks?|latency|architecture|pricing)\b", raw, re.I)),
             any(w.isupper() and len(w) > 1 for w in words) or any(w[0].isupper() for w in words[1:]))
    return 25 * sum(rules)


def compute(raw: str, refined: str, report: str, fetched_urls: set[str], searches: int) -> dict:
    body, _, listed = report.partition("\n## Sources\n")
    urls = dict(re.findall(r"^(\d+)\. \[.*\]\((\S+)\)$", listed, re.M))
    cited = {urls[n] for n in re.findall(r"\[(\d+)\]", body) if n in urls}
    total = max(len(fetched_urls), len(urls))
    return {"raw": raw, "addedTerms": sorted(set(terms(refined)) - set(terms(raw)))[:8],
            "specificityScore": specificity(raw),
            "hitRate": round(100 * len(cited) / total) if total else None,
            "retryCount": searches,
            "domains": sorted({urlsplit(u).hostname.removeprefix("www.") for u in cited})}


def strip(m: dict, query: str) -> str:
    text = html.escape(m["raw"])
    if m["raw"] != query:
        text += f" → {html.escape(query)}"
    pills = "".join(f"<code>+{html.escape(t)}</code>" for t in m["addedTerms"])
    signal = f"Signal: {m['hitRate']}% · " if m["hitRate"] is not None else ""
    note = "<small>terms added to narrow retrieval scope.</small>" if pills else ""
    return (f'<div class="dr-strip"><div><span>{text} {pills}</span>'
            f'<span class="dr-mono">{signal}Searches: {m["retryCount"]}</span></div>{note}</div>')