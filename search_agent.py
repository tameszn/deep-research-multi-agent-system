"""Web retrieval. No LLM here: the planner already chose the queries, so we just run them."""
import asyncio
import html
import logging
import os
import random
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

import requests
from ddgs import DDGS

logger = logging.getLogger(__name__)

ENGINE_TIMEOUT = int(os.getenv("ENGINE_TIMEOUT", 4))      # per engine request
SEARCH_TIMEOUT = float(os.getenv("SEARCH_TIMEOUT", 8))    # hard cap per attempt
RESULTS_PER_SEARCH = 6
SEARCH_BACKEND = os.getenv("SEARCH_BACKEND", "duckduckgo,brave,startpage,mojeek")
FALLBACK_BACKEND = "yahoo,wikipedia"                     # engines the first attempt did not try
SNIPPET_CHARS = 450
MAX_PER_DOMAIN = 3

# Matched against the domain and its parents, so "gov" covers every .gov site.
TRUSTED_DOMAINS = (
    "gov", "edu", "int", "gov.in", "nic.in", "ac.in", "gov.uk", "ac.uk",
    "wikipedia.org", "britannica.com", "nature.com", "science.org", "arxiv.org", "acm.org",
    "ieee.org", "oecd.org", "worldbank.org", "reuters.com", "apnews.com", "bbc.com",
    "bbc.co.uk", "economist.com", "ft.com", "nytimes.com",
)
BLOCKED_DOMAINS = (
    "pinterest.com", "quora.com", "facebook.com", "instagram.com", "tiktok.com",
    "x.com", "twitter.com",
)

# A dedicated pool: a timed-out thread cannot be killed, so keep it away from the default executor.
_pool = ThreadPoolExecutor(max_workers=12, thread_name_prefix="search")


@dataclass(frozen=True)
class Source:
    title: str
    url: str
    snippet: str

    @property
    def domain(self) -> str:
        return urlsplit(self.url).netloc.lower().removeprefix("www.")


def _matches(domain: str, listed: tuple[str, ...]) -> bool:
    return any(domain == d or domain.endswith(f".{d}") for d in listed)


def _ddgs(query: str, backend: str) -> list[dict]:
    return DDGS(timeout=ENGINE_TIMEOUT).text(query, max_results=RESULTS_PER_SEARCH, backend=backend)


def _tavily(query: str) -> list[dict]:
    """A keyed search API, far less likely to be blocked than scraping result pages."""
    response = requests.post(
        "https://api.tavily.com/search",
        headers={"Authorization": f"Bearer {os.getenv('TAVILY_API_KEY')}"},
        json={"query": query, "max_results": RESULTS_PER_SEARCH, "search_depth": "basic"},
        timeout=SEARCH_TIMEOUT - 1,
    )
    response.raise_for_status()
    return [
        {"title": r.get("title"), "href": r.get("url"), "body": r.get("content")}
        for r in response.json()["results"]
    ]


def _providers() -> list:
    """Search functions in the order to try them."""
    chain = [partial(_ddgs, backend=SEARCH_BACKEND), partial(_ddgs, backend=FALLBACK_BACKEND)]
    if os.getenv("TAVILY_API_KEY"):
        chain.insert(0, _tavily)
    return chain


def _search_once(provider, query: str) -> list[Source]:
    sources = []
    for row in provider(query):
        url = row.get("href") or ""
        snippet = " ".join((row.get("body") or "").split())[:SNIPPET_CHARS]
        if url.startswith(("http://", "https://")) and snippet:
            title = " ".join((row.get("title") or "").split())[:150] or url
            source = Source(title, url, snippet)
            if not _matches(source.domain, BLOCKED_DOMAINS):
                sources.append(source)
    return sources


async def web_search(query: str) -> list[Source]:
    """Try each provider under a hard timeout. Returns [] if all fail, never raises."""
    loop = asyncio.get_running_loop()
    providers = _providers()
    for attempt, provider in enumerate(providers, 1):
        try:
            job = loop.run_in_executor(_pool, _search_once, provider, query)
            if results := await asyncio.wait_for(job, SEARCH_TIMEOUT):
                return results
        except Exception as e:
            logger.warning("Search attempt %d failed for %r: %r", attempt, query, e)
        if attempt < len(providers):
            await asyncio.sleep(0.5 + random.random())  # jitter, to avoid retrying in lockstep
    return []


def _dedupe_key(url: str) -> str:
    parts = urlsplit(url)
    params = [(k, v) for k, v in parse_qsl(parts.query) if not k.startswith("utm_")]
    host = parts.netloc.lower().removeprefix("www.")
    return f"{host}{parts.path.rstrip('/')}?{urlencode(sorted(params))}"


def pack_sources(batches: list[list[Source]], char_budget: int) -> tuple[list[Source], str]:
    """Pick unique sources round-robin across searches until the prompt budget is full.

    Trusted domains go first within each search.
    A smaller budget always yields a prefix of a larger one, so citation numbers stay stable.
    """
    batches = [sorted(b, key=lambda s: not _matches(s.domain, TRUSTED_DOMAINS)) for b in batches]
    picked: list[Source] = []
    blocks: list[str] = []
    seen: set[str] = set()
    per_domain: dict[str, int] = {}
    used = 0

    for rank in range(max(map(len, batches), default=0)):
        for batch in batches:
            if rank >= len(batch):
                continue
            source = batch[rank]
            key = _dedupe_key(source.url)
            if key in seen or per_domain.get(source.domain, 0) >= MAX_PER_DOMAIN:
                continue
            block = f"[{len(picked) + 1}] {source.title} ({source.domain})\n{source.snippet}"
            if used + len(block) > char_budget:
                return picked, "\n\n".join(blocks)
            seen.add(key)
            per_domain[source.domain] = per_domain.get(source.domain, 0) + 1
            picked.append(source)
            blocks.append(block)
            used += len(block) + 2

    return picked, "\n\n".join(blocks)


def source_list(sources: list[Source]) -> str:
    """Markdown source list built in code, so URLs are never invented by the model."""
    lines = []
    for number, source in enumerate(sources, 1):
        # Titles and URLs are untrusted web content.
        title = html.escape(source.title, quote=False).replace("[", "(").replace("]", ")")
        url = quote(source.url, safe=":/?#@!$&'*+,;=%-._~")
        lines.append(f"{number}. [{title}]({url})")
    return "\n".join(lines)