# Project Structure

A Streamlit multi-page app. Each **page** in [pages/](pages/) is a thin UI layer;
all financial logic lives in a per-scheme **engine** package. Shared helpers
(government rates, PDF decryption) live in [common/](common/), and
[portfolio_engine/](portfolio_engine/) combines the individual engines into one
retirement projection.

```
Investment_Calculator/
├── app.py                     # Landing page (title + sidebar description)
├── requirements.txt           # Python dependencies
├── RUNNING.md                 # How to set up and run
├── STRUCTURE.md               # This file
│
├── pages/                     # Streamlit sidebar pages (auto-registered by prefix)
│   ├── 1_PPF_Calculator.py    #   PPF maturity UI (+ AI "Explain" button)
│   ├── 2_NPS_Scheme_Advisor.py#   NPS scheme comparison UI
│   ├── 3_APY_Calculator.py    #   Atal Pension Yojana UI
│   ├── 4_Portfolio.py         #   Combined retirement portfolio UI
│   ├── 5_PF_Calculator.py     #   EPF corpus UI
│   ├── 6_Ask_the_Rules.py     #   AI Q&A over scheme rules (RAG)
│   ├── 7_LIC_Policy_Advisor.py#   LIC plan benefits/sum-assured/maturity lookup (by name, web-augmented)
│   └── 8_Wealth_Analyser.py   #   Balances-only (no PDFs) goal planner: extra monthly saving to hit a target
│
├── ppf_engine/                # Public Provident Fund logic
│   ├── models.py              #   Transaction, FY helpers, maturity-date math
│   ├── parser.py              #   parse_statement() — reads rows from PPF PDF
│   └── calculator.py          #   project() — year-by-year interest & corpus
│
├── pf_engine/                 # Employees' Provident Fund (EPF) logic
│   ├── models.py              #   PFAccount, PFContribution, EPS split constants
│   ├── parser.py              #   parse_pf_statement() — reads an EPF passbook PDF
│   └── calculator.py          #   project_pf() — monthly corpus projection
│
├── apy_engine/                # Atal Pension Yojana logic
│   ├── models.py              #   PENSION_SLABS, contribution & corpus tables
│   ├── parser.py              #   parse_apy_statement() — reads APY PDF
│   └── calculator.py          #   project_apy() — corpus & guaranteed pension
│
├── nps_engine/                # National Pension System (Tier I) logic
│   ├── models.py              #   Holding, ChangeEvent, NPSStatement
│   ├── parser.py              #   parse_nps_statement() — reads CRA PDF
│   ├── pfm_registry.py        #   Known Pension Fund Managers
│   ├── market_data.py         #   Fetch live retail Tier I scheme returns
│   ├── rules.py               #   Scheme/PFM switch eligibility rules
│   ├── advisor.py             #   compare() — current vs. alternative schemes
│   └── projection.py          #   project_nps_value() — corpus projection
│
├── lic_engine/                # LIC insurance-plan lookup (by policy NAME only)
│   ├── registry.py            #   Curated benefit structure of well-known LIC plans + matcher
│   ├── search.py              #   Keyless web search (DuckDuckGo) + page-text fetch
│   ├── privacy.py             #   Refuses any policy number/PII before it hits the network
│   └── advisor.py             #   lookup_policy() — registry + web, returns LookupResult
│
├── portfolio_engine/          # Cross-scheme aggregation
│   └── aggregator.py          #   build_portfolio(), MILESTONE_YEARS, *Spec types
│
├── wealth_engine/             # Wealth Analyser goal solving (pure math)
│   ├── planner.py             #   required_monthly() — bisection over build_portfolio()
│   ├── assets.py              #   fd_value(), sgb_value() — FD and Sovereign Gold Bond maths
│   └── nav.py                 #   NPS units x live NAV: fetch_scheme_list(), fetch_quote(), holdings_values(), blended_return()
│
├── common/                    # Shared utilities
│   ├── rates.py               #   GovtRate + get_rate() (PPF/EPF gov. rates)
│   ├── pdf_utils.py           #   decrypt_if_needed() for protected PDFs
│   ├── config.py              #   AI-feature settings (Ollama URL/model, RAG paths)
│   ├── guardrails.py          #   PII redaction + LLM output validation
│   └── llm.py                 #   Local Ollama client ("Explain" generation)
│
├── rag/                       # Optional AI: retrieval-augmented Q&A
│   ├── ingest.py              #   Build the ChromaDB index from knowledge/*.md
│   └── retriever.py           #   search() + answer() (grounded, guardrailed)
│
├── knowledge/                 # Scheme-rule source docs (committed; feed the RAG index)
│   ├── ppf_rules.md
│   ├── epf_rules.md
│   ├── nps_rules.md
│   ├── apy_rules.md
│   ├── lic_rules.md
│   └── .index/                #   Built ChromaDB index (git-ignored, rebuildable)
│
├── tests/                     # test_guardrails.py, test_rag.py
│
└── .venv/                     # Local virtual environment (not source)
```

## Optional AI layer

Three AI features sit **on top of** the deterministic calculators — the app runs
fully without them. All run locally: text generation via a local **Ollama**
server, retrieval via a local **sentence-transformers** embedding model and an
on-disk **ChromaDB** index. Nothing is sent to a cloud API.

| Feature | Files | What it does |
|---|---|---|
| **Guardrails** | [common/guardrails.py](common/guardrails.py) | Redacts PII before it reaches the model; rejects any LLM-invented rupee figure or advice phrasing on the way out |
| **Explain** | [common/llm.py](common/llm.py), [pages/1_PPF_Calculator.py](pages/1_PPF_Calculator.py) | A button that asks a local LLM to narrate the already-computed PPF projection (never recompute it) |
| **Ask the Rules** | [rag/](rag/), [knowledge/](knowledge/), [pages/6_Ask_the_Rules.py](pages/6_Ask_the_Rules.py) | RAG Q&A over the scheme-rule docs, with cited sources and a grounded refusal for out-of-scope questions |

**Design rule:** the LLM only *explains* numbers the engines already produced; it
never does arithmetic. The output guardrail enforces this by rejecting any figure
not in the computed result set. See [RUNNING.md](RUNNING.md) for how to enable it.

## Architecture

Each scheme follows the same **parser → models → calculator** split:

- **`models.py`** — dataclasses and pure domain constants/helpers (dates,
  contribution slabs, statutory caps). No I/O.
- **`parser.py`** — turns an uploaded PDF into structured model objects using
  `pdfplumber` (and [common/pdf_utils.py](common/pdf_utils.py) for decryption).
  Each defines its own `*ParseError`.
- **`calculator.py` / `projection.py`** — pure projection functions that take
  models plus a rate and return a result dataclass (e.g. `ProjectionResult`,
  `PFProjection`, `APYProjection`, `NPSProjection`).

The **UI never does math.** A page collects input (upload or form), calls the
engine, and renders the returned dataclass with `pandas`/`plotly`.

### Key entry points

| Concern                    | Location                                                    |
|----------------------------|------------------------------------------------------------|
| Government interest rates  | [common/rates.py](common/rates.py) — `get_rate()`, `VERIFIED_ON` |
| PDF decryption             | [common/pdf_utils.py](common/pdf_utils.py) — `decrypt_if_needed()` |
| PPF projection             | [ppf_engine/calculator.py](ppf_engine/calculator.py) — `project()` |
| PF projection              | [pf_engine/calculator.py](pf_engine/calculator.py) — `project_pf()` |
| APY projection             | [apy_engine/calculator.py](apy_engine/calculator.py) — `project_apy()` |
| NPS projection & advice    | [nps_engine/projection.py](nps_engine/projection.py), [nps_engine/advisor.py](nps_engine/advisor.py) |
| Combined portfolio         | [portfolio_engine/aggregator.py](portfolio_engine/aggregator.py) — `build_portfolio()` |
| NPS units x NAV            | [wealth_engine/nav.py](wealth_engine/nav.py) — `holdings_values()`, `blended_return()` |
| FD / SGB                   | [wealth_engine/assets.py](wealth_engine/assets.py) — `fd_value()`, `sgb_value()` |
| Required monthly saving    | [wealth_engine/planner.py](wealth_engine/planner.py) — `required_monthly()` |
| AI guardrails              | [common/guardrails.py](common/guardrails.py) — `redact_pii()`, `validate_llm_output()` |
| Local LLM client           | [common/llm.py](common/llm.py) — `is_available()`, `generate()`, `explain_ppf()` |
| RAG retrieval / answer     | [rag/retriever.py](rag/retriever.py) — `search()`, `answer()` |

### Data flow (single scheme)

```
PDF upload / form input
        │
        ▼
  parser.py ──> models (dataclasses)
        │
        ▼
  calculator.py + get_rate()  ──> ProjectionResult
        │
        ▼
  pages/*.py  ──> pandas table + plotly chart
```

### Wealth Analyser (branch `wealth-analyser`)

[pages/8_Wealth_Analyser.py](pages/8_Wealth_Analyser.py) takes **today's balances**
instead of statements: PPF/PF/NPS/APY balance + current monthly contribution, a
retirement year and a target corpus. It wraps `build_portfolio()` in a closure
`final_total(extra_monthly)` and `required_monthly()` bisects for the smallest
extra monthly saving (into NPS or PPF) that reaches the target.

**LIC (implemented):** the LIC table adds three columns to the shared
`PORTFOLIO_COLUMNS` in [lic_engine/holdings.py](lic_engine/holdings.py): premium
per instalment, frequency (`FREQUENCIES`: monthly 12 / quarterly 4 / half-yearly 2 / annual 1)
and last premium year. `LICPortfolioPolicy` normalises these to `annual_premium`,
`monthly_premium_in(year)` and `premiums_remaining(year)`. Each policy keeps its
own outcome (maturity lump sum or yearly income), which flows into
`build_portfolio()` via `LICSpec`, so the target solver includes LIC value, and
monthly LIC premiums are added to "your own monthly savings". A lookup expander
calls `lookup_policy()` by **plan name only** and shows registry terms + web
sources. The web returns plan *terms*, not a personal bonus-inclusive maturity
amount, so that figure is still typed in from the LIC illustration. Policies are
saved to the git-ignored `user_data/lic_policies.json` (shared with the
Portfolio page); old saved files load unchanged. With nothing saved, the table starts
with `DEFAULT_LIC_ROWS` (the user's two plans: Jeevan Utsav, half-yearly premium, and
New Jeevan Anand, annual premium); amounts are filled in by the user. `store.load_policies()`/`save_policies()` never load or store a blank row
(`holdings.is_blank_row()`), so empty rows from any page disappear on the next load. Rows
that can't be valued yet (no maturity year, or income without a start year) are flagged
on the page and left out of the totals. All three LIC pages (Portfolio, LIC Policy Advisor, Wealth Analyser) share one session copy via
`store.session_rows()` / `store.save_session()`, which re-read the file whenever it changed since
the session last read or wrote it — so a page's stale in-memory copy can never be written back
over a cleaned file (this used to resurrect deleted rows). Figures read off the user's own policy statements live in a git-ignored
`policy_details.local.json` (rows keyed like the LIC table; `store.load_local_details()`); the
**Keep only my two policies** button lays them over the matching rows via
`keep_only(rows, details=...)` — statement values win, the user's own plan name and any premium
amount they typed in are kept. Screenshots (`*.jpeg`, `WhatsApp Image*`) and `*.local.json` are
git-ignored. A **Keep only my two policies** button
(`keep_only()` + `store.backup_policies()`) drops every other row — blank and test rows
included — sets the two frequencies, and first copies the saved file to
`user_data/lic_policies.json.bak`.

**Other investments (implemented):** the page also takes **FDs** (amount + rate,
quarterly compounding, assumed rolled over), **Sovereign Gold Bonds** (grams, issue
price, maturity year; 2.5% coupon + an assumed gold-price growth; the *gold price
today* is a typed input, not fetched) and a **separate NPS pension account**
(NPS Tier I Pension Scheme under the Multiple Scheme Framework, MSF: monthly contribution + months contributed so far). Their values at the retirement
year are added to `build_portfolio()`'s total inside `final_total()`, so the solver
accounts for them. FD/SGB/NPS-account inputs
are session-only (not persisted). All figures are pre-tax projections.

**NPS units × NAV (implemented):** an optional table of (account, scheme, units)
values each holding at the scheme's latest NAV from npsnav.in (the same source as
the NPS Scheme Advisor, via `nps_engine.market_data`). Rows for **Tier I** replace
the typed Tier I value; rows for **MSF** replace the contribution × months
estimate of the MSF starting balance. Only the scheme name/code is sent; units
stay local. The scheme list (~300 schemes, including Tier II and the named
equity/balanced funds) and NAVs are cached for an hour; if the service is
unreachable the page warns and falls back to the typed balances. The NAV service
does not label which schemes are MSF — pick the scheme named on your statement.

**Blended Tier I return (implemented):** when Tier I holdings are entered, the page
replaces the typed Tier I expected return with `blended_return()` — each scheme's
past 5-year (else 3-year) return weighted by its current value. Schemes younger
than 3 years (e.g. new MSF schemes) have no usable history, so the MSF account
keeps its own typed return. Past returns are not a guarantee.

### Data flow (portfolio)

[pages/4_Portfolio.py](pages/4_Portfolio.py) gathers a `PPFSpec` / `PFSpec` /
`NPSSpec` / `APYSpec` / `LICSpec` for whichever schemes the user holds, passes
them to `build_portfolio()`, and receives a `PortfolioResult` with one
`MilestoneRow` per year in `MILESTONE_YEARS` — every year from 2026 to
`RETIREMENT_YEAR` (2043, age 60) — evaluated at each financial-year end
(31 March).
