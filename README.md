# Investment Calculator

A multi-page **Streamlit** app for projecting Indian retirement-scheme corpora and
viewing them as one combined portfolio. Feed it your statements (or a few numbers)
and see where each scheme lands at retirement.

Covers **PPF**, **EPF/PF**, **NPS (Tier I)** and **APY**, plus a combined
**Retirement Portfolio** view.

## Features

- **PPF Calculator** — maturity projection from a PPF statement (PDF upload or manual entry)
- **NPS Scheme Advisor** — compares your NPS Tier I scheme against alternatives using **live** scheme returns
- **APY Calculator** — Atal Pension Yojana corpus & guaranteed-pension projection
- **PF (EPF) Calculator** — EPF corpus from employee + employer contributions
- **Retirement Portfolio** — combined PPF + PF + NPS + APY + LIC value every year up to retirement (2043, age 60)
- **Wealth Analyser** *(new)* — enter today's balances (no statements), LIC policies (monthly / quarterly / half-yearly / annual premiums, per-policy outcomes, web plan lookup) and a target corpus; also FDs, Sovereign Gold Bonds, NPS holdings valued as units × live NAV (with a blended Tier I return); get the extra monthly saving needed
- **LIC Policy Advisor** — look up an LIC plan **by name** for its benefits, sum assured & end-of-term (maturity) value, and add your own policies to the portfolio (searches the web by policy name only — never a personal policy number)
- **AI (optional, fully local)** — an "Explain this projection" button and an **Ask the Rules** Q&A page, powered by a local LLM ([Ollama](https://ollama.com)) with PII redaction and anti-hallucination guardrails. No cloud, no API keys.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Then use the **left sidebar** to switch between calculators. Full setup and run
details are in **[RUNNING.md](RUNNING.md)**.

### Enabling the optional AI features

Fully local — no cloud, no API keys:

```bash
# 1. Local LLM runtime (https://ollama.com)
brew install ollama && ollama pull llama3.2 && ollama serve
# 2. Python AI extras + build the rules index
pip install -r requirements-ai.txt
python rag/ingest.py
```

The calculators work with or without this. See [RUNNING.md](RUNNING.md) for details.

## Privacy

Parsers read **only financial rows** — dates, amounts, NAV, units. PRAN, UAN,
name, address, account number and nominee details are never extracted or stored.
When the AI features are enabled, a guardrail additionally **redacts any stray
identifier before text reaches the LLM**, and rejects any figure the model
invents (it may only explain numbers the app already computed).

## Interest rates

Government rates (PPF via Min. of Finance / NSI; EPF via EPFO) are defined in
[common/rates.py](common/rates.py) and shown with their source and verification
date on each page.

## Documentation

| Document | Contents |
|----------|----------|
| **[RUNNING.md](RUNNING.md)** | Prerequisites, environment setup, dependencies, how to run, page reference |
| **[STRUCTURE.md](STRUCTURE.md)** | Directory tree, architecture (parser → models → calculator), data-flow diagrams, key entry points |

## Tech stack

Python 3.14 · Streamlit · pandas · plotly · pdfplumber · pypdf · requests
**Optional AI:** Ollama (local LLM) · sentence-transformers · ChromaDB

## Architecture

![Architecture: Streamlit pages call pure calculation engines, which read government rates, a local LIC store and live NPS NAVs](docs/architecture.png)

Pages hold UI only; all maths lives in the engines. The Wealth engine reuses the
portfolio aggregator, which calls the per-scheme engines. Only an NPS scheme code
is ever sent to the network (npsnav.in); your balances and units stay local.
Source: [`docs/architecture.html`](docs/architecture.html) (editable; `architecture.svg` alongside).

### How the Wealth Analyser solves for the extra monthly saving

![Flowchart: value holdings, project, then return zero, unreachable, or the bisected extra monthly saving](docs/wealth-flow.png)

### How the NPS Tier I expected return is blended

![Data flow: units × live NAV, value-weighted past return, typed-rate fallback for schemes without history](docs/nps-blended-return.png)

### What stays on your machine

![Privacy boundary: only an NPS scheme code and an LIC plan name leave the machine](docs/privacy-boundary.png)

Each diagram has an editable `.html` and a `.svg` next to its `.png` in [`docs/`](docs/).

## Project layout

```
app.py            # Landing page
pages/            # Streamlit sidebar pages (UI only)
ppf_engine/       # PPF logic       (parser → models → calculator)
pf_engine/        # EPF/PF logic
apy_engine/       # APY logic
nps_engine/       # NPS logic + live market data + advisor
portfolio_engine/ # Combines all schemes into one projection
wealth_engine/    # Goal solver: required monthly saving (Wealth Analyser)
common/           # Government rates + PDF decryption + AI (config/guardrails/llm)
rag/              # Optional: retrieval-augmented Q&A (ingest + retriever)
knowledge/        # Scheme-rule docs that feed the RAG index
tests/            # Guardrail + RAG tests
```

See [STRUCTURE.md](STRUCTURE.md) for the full annotated tree.
