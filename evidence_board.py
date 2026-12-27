"""A briefing built from search snippets in plain code. No model calls, so no rate limits."""
import html
import re

from search_agent import TRUSTED_DOMAINS, _matches

_FIGURE = re.compile(r"[$€£₹]?\d[\d,.]*\s?(?:%|percent\b|million\b|billion\b|trillion\b)")


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if len(s) > 30]


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 2}


def _best(snippet: str, query: set[str]) -> str:
    """The sentence sharing the most words with the query, favouring ones with figures."""
    found = _sentences(snippet) or [snippet]
    return max(found, key=lambda s: len(query & _words(s)) + bool(_FIGURE.search(s)))


def _link(source) -> str:
    return (f'<a href="{html.escape(source.url)}" target="_blank" rel="noopener noreferrer">'
            f'{html.escape(source.domain)}</a>')


def _group(domain: str) -> str:
    if _matches(domain, ("gov", "edu", "int", "gov.in", "nic.in", "ac.in", "gov.uk", "ac.uk",
                         "arxiv.org", "nature.com", "science.org", "acm.org", "ieee.org")):
        return "Official and academic"
    return "News and reference" if _matches(domain, TRUSTED_DOMAINS) else "Elsewhere on the web"


def board(query: str, sources: list) -> str:
    words = _words(query)
    groups: dict[str, list[str]] = {}
    figures: dict[str, str] = {}
    for s in sources:
        quote = _best(s.snippet, words)
        groups.setdefault(_group(s.domain), []).append(
            f'<div class="dr-ev"><strong>{html.escape(s.title)}</strong>'
            f'<p>{html.escape(quote)}</p>{_link(s)}</div>')
        match = _FIGURE.search(quote)
        if match and len(figures) < 4:
            value = match[0].rstrip(".,")
            figures.setdefault(value, f'<div class="dr-ev"><b>{html.escape(value)}</b>{_link(s)}</div>')
    parts = [f'<div class="dr-grid">{"".join(figures.values())}</div>'] if figures else []
    for name in ("Official and academic", "News and reference", "Elsewhere on the web"):
        if name in groups:
            parts.append(f'<h3>{name}</h3><div class="dr-grid">{"".join(groups[name])}</div>')
    return "".join(parts)

