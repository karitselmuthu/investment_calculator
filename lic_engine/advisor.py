"""Look up an LIC policy by name and assemble its benefits / sum-assured /
end-of-term (maturity) details.

Combines two sources, in the same spirit as the rest of the app (a grounded
deterministic core, augmented by an optional online layer):

1. **Curated registry** (``lic_engine.registry``) — the stable benefit
   *structure* of well-known plans. Always available, even offline.
2. **Web search** (``lic_engine.search``) — authoritative live links from
   licindia.in, fetched by policy *name only*, to confirm and add detail.

The entry point ``lookup_policy`` refuses up front if the query contains a
policy number or other identifier (``lic_engine.privacy``), so nothing personal
is ever searched.
"""

from dataclasses import dataclass, field

from . import registry, search
from .privacy import ensure_name_only  # noqa: F401 (re-exported for callers)
from .registry import LICPolicy
from .search import SearchResult


@dataclass
class LookupResult:
    query: str
    matched: LICPolicy | None            # None if no registry match
    sources: list[SearchResult] = field(default_factory=list)
    page_excerpt: str = ""               # readable text from the top source
    used_web: bool = False               # did a web search actually run/succeed?
    web_note: str = ""                   # user-facing note about the web layer

    @property
    def found(self) -> bool:
        return self.matched is not None or bool(self.sources)


def lookup_policy(policy_name: str, *, use_web: bool = True,
                  fetch_excerpt: bool = True) -> LookupResult:
    """Resolve ``policy_name`` to benefits + sum-assured + maturity details.

    Raises ``lic_engine.privacy.PolicyNumberError`` if the query contains a
    policy number or other PII — this is enforced *before* any network call.

    ``use_web`` toggles the online layer (off = registry only, fully offline).
    """
    ensure_name_only(policy_name)  # refuses on any embedded identifier

    matched = registry.match_policy(policy_name)
    result = LookupResult(query=policy_name.strip(), matched=matched)

    if not use_web:
        result.web_note = "Web search disabled — showing curated reference details only."
        return result

    sources = search.web_search(policy_name)
    result.sources = sources
    result.used_web = bool(sources)
    if not sources:
        result.web_note = (
            "Couldn't reach the web search just now — showing curated reference "
            "details. Confirm current terms on licindia.in."
        )
        return result

    result.web_note = search.SOURCE_NOTE
    if fetch_excerpt:
        # Pull readable text from the best (licindia-preferred) result.
        for src in sources:
            excerpt = search.fetch_page_text(src.url)
            if excerpt:
                result.page_excerpt = excerpt
                break
    return result
