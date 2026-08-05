"""Web search for LIC policy details, by policy NAME only.

Uses DuckDuckGo's keyless HTML endpoint (no API key, same "just ``requests``"
approach as ``nps_engine.market_data``) to find official/authoritative pages
describing a plan's benefits and sum assured, and pulls readable text from the
top result so the advisor can show real, sourced detail.

Privacy: the query is built from the policy *name* only and passed through
``lic_engine.privacy.sanitize_name`` first, so a personal policy number can
never be placed on the network. Callers should additionally run the raw user
input through ``ensure_name_only`` and refuse on failure.

Graceful degradation: if the network is unavailable or DuckDuckGo returns
nothing parseable, ``web_search`` returns an empty list and the advisor falls
back to its curated registry — exactly like the rest of the app degrades when
an optional online source is down.
"""

import html
import re
import urllib.parse
from dataclasses import dataclass

import requests

from .privacy import sanitize_name

_HTML_ENDPOINT = "https://html.duckduckgo.com/html/"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}

SOURCE_NOTE = (
    "Details fetched via a web search (DuckDuckGo) by policy name only. "
    "Always confirm on the official LIC site, licindia.in."
)

# Domains we trust most for authoritative benefit descriptions, best first.
_PREFERRED_DOMAINS = ("licindia.in", "licindia.com")

# DuckDuckGo wraps outbound links as //duckduckgo.com/l/?uddg=<url-encoded>.
_RESULT_RE = re.compile(
    r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.S | re.I
)
_UDDG_RE = re.compile(r"[?&]uddg=([^&]+)")
_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)
_WS_RE = re.compile(r"\s+")


@dataclass
class SearchResult:
    title: str
    url: str


def _unwrap(href: str) -> str:
    """Turn a DuckDuckGo redirect link into the real destination URL."""
    m = _UDDG_RE.search(href)
    if m:
        return urllib.parse.unquote(m.group(1))
    if href.startswith("//"):
        return "https:" + href
    return href


def _strip_tags(fragment: str) -> str:
    return html.unescape(_TAG_RE.sub("", fragment)).strip()


def build_query(policy_name: str) -> str:
    """Build a benefits-focused search query from a policy NAME only.

    Sanitises the name (removes any stray identifier) and scopes the search to
    LIC benefit/maturity/sum-assured pages.
    """
    clean = sanitize_name(policy_name)
    return f"LIC {clean} plan benefits sum assured maturity licindia.in"


def web_search(policy_name: str, max_results: int = 6,
               session: requests.Session | None = None) -> list[SearchResult]:
    """Search the web for a policy by name; return ranked results (may be empty).

    licindia.in results are floated to the top. Never raises on network trouble —
    returns ``[]`` so the caller can fall back to the curated registry.
    """
    sess = session or requests
    query = build_query(policy_name)
    try:
        resp = sess.post(_HTML_ENDPOINT, data={"q": query},
                         headers=_HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException:
        return []

    # Only keep results that actually look LIC/insurance related, so stray
    # keyword-matches ("official", brand pages) don't leak into the list.
    name_tokens = {t for t in sanitize_name(policy_name).lower().split() if len(t) > 2}
    relevance = {"lic", "licindia", "insurance", "policy", "plan", "jeevan", "bima"} | name_tokens

    results: list[SearchResult] = []
    seen: set[str] = set()
    for href, title_html in _RESULT_RE.findall(resp.text):
        url = _unwrap(href)
        if not url.startswith("http") or url in seen:
            continue
        title = _strip_tags(title_html)
        haystack = (title + " " + url).lower()
        if not any(tok in haystack for tok in relevance):
            continue
        seen.add(url)
        results.append(SearchResult(title=title, url=url))

    def rank(r: SearchResult) -> int:
        host = urllib.parse.urlparse(r.url).netloc.lower()
        return 0 if any(d in host for d in _PREFERRED_DOMAINS) else 1

    results.sort(key=rank)
    return results[:max_results]


def fetch_page_text(url: str, max_chars: int = 4000,
                    session: requests.Session | None = None) -> str:
    """Fetch a page and return readable plain text (scripts/markup stripped).

    Returns an empty string on any network/parse failure. Capped at
    ``max_chars`` so a large page can't blow up the UI or an LLM prompt.
    """
    sess = session or requests
    try:
        resp = sess.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException:
        return ""
    # Only extract readable text from HTML. PDFs and other binaries stay in the
    # source list as clickable links but aren't stripped into garbage here.
    ctype = resp.headers.get("Content-Type", "").lower()
    if "html" not in ctype:
        return ""
    body = _SCRIPT_STYLE_RE.sub(" ", resp.text)
    text = _WS_RE.sub(" ", _strip_tags(body)).strip()
    return text[:max_chars]
