# Running the App

A multi-page **Streamlit** application for projecting Indian retirement-scheme
corpora (PPF, EPF/PF, NPS, APY) and viewing them as a combined portfolio.

## Prerequisites

- **Python 3.14** (the bundled virtual environment was built with 3.14.6)
- macOS / Linux / Windows with a terminal

## 1. Set up the environment

A virtual environment already exists in [.venv/](.venv/). To use it:

```bash
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows (PowerShell: .venv\Scripts\Activate.ps1)
```

To recreate it from scratch:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Dependencies ([requirements.txt](requirements.txt))

| Package      | Purpose                                                    |
|--------------|------------------------------------------------------------|
| `streamlit`  | Web UI / multi-page app framework                          |
| `pdfplumber` | Extract transaction rows from uploaded PDF statements      |
| `pypdf`      | Decrypt password-protected PDFs                            |
| `pandas`     | Tabular display of holdings, projections, milestones       |
| `plotly`     | Interactive charts (maturity/growth curves)                |
| `requests`   | Fetch live NPS scheme NAV/returns for the Scheme Advisor   |

## 2. Run the app

```bash
streamlit run app.py
```

Streamlit opens the app in your browser (default: <http://localhost:8080> or
<http://localhost:8501>). Use the **left sidebar** to switch between calculators —
each file in [pages/](pages/) is registered automatically as a sidebar entry, in
the numeric order of its filename prefix.

To run on a specific port:

```bash
streamlit run app.py --server.port 8501
```

## 3. Available pages

| Sidebar entry              | File                                                   | What it does                                                                 |
|----------------------------|--------------------------------------------------------|-----------------------------------------------------------------------------|
| **PPF Calculator**         | [pages/1_PPF_Calculator.py](pages/1_PPF_Calculator.py) | Maturity projection from a PPF statement (PDF upload or manual entry)        |
| **NPS Scheme Advisor**     | [pages/2_NPS_Scheme_Advisor.py](pages/2_NPS_Scheme_Advisor.py) | Compares your NPS Tier I scheme against alternatives using live returns |
| **APY Calculator**         | [pages/3_APY_Calculator.py](pages/3_APY_Calculator.py) | Atal Pension Yojana corpus & guaranteed-pension projection                  |
| **Retirement Portfolio**   | [pages/4_Portfolio.py](pages/4_Portfolio.py)           | Combined PPF + PF + NPS + APY + LIC value every year up to retirement (2043) |
| **PF (EPF) Calculator**    | [pages/5_PF_Calculator.py](pages/5_PF_Calculator.py)   | EPF corpus from employee + employer contributions (manual entry or **EPF passbook PDF upload**) |
| **Ask the Rules**          | [pages/6_Ask_the_Rules.py](pages/6_Ask_the_Rules.py)   | AI Q&A over scheme rules (optional; needs the AI setup below)                |
| **Wealth Analyser**        | [pages/8_Wealth_Analyser.py](pages/8_Wealth_Analyser.py) | Balances-only goal planner: enter today's balances + a target corpus, get the extra monthly saving required. Includes FDs, Sovereign Gold Bonds, NPS units × live NAV (needs internet) with a Tier I blended return, and LIC policies with monthly / quarterly / half-yearly / annual premiums and a by-name web lookup. |
| **LIC Policy Advisor**     | [pages/7_LIC_Policy_Advisor.py](pages/7_LIC_Policy_Advisor.py) | Look up an LIC plan **by name** for its benefits, sum assured & end-of-term (maturity) value. Searches the web by policy name only — never a personal policy number. Needs internet for the live search; falls back to a built-in reference table offline. |

## Optional AI features (fully local)

Two extra features — an **"Explain this projection"** button on the PPF page and
the **Ask the Rules** page — use a local LLM. They are entirely optional: the
calculators work without them, and nothing is ever sent to a cloud service.

**1. Install a local LLM runtime ([Ollama](https://ollama.com)) — one-time:**

```bash
brew install ollama          # macOS; see ollama.com for Linux/Windows
ollama pull llama3.2         # download a model (the default; overridable)
ollama serve                 # start the local server on http://localhost:11434
```

**2. Install the Python AI extras — one-time:**

```bash
pip install -r requirements-ai.txt   # sentence-transformers + chromadb
```

**3. Build the rules index for "Ask the Rules" — one-time (and after editing `knowledge/`):**

```bash
python rag/ingest.py         # embeds knowledge/*.md into knowledge/.index/
```

That's it — restart the app and the AI features light up. If Ollama isn't
running, the "Explain" button shows a friendly hint on click and everything else
keeps working.

**Config** ([common/config.py](common/config.py)) — all overridable via env vars:
`OLLAMA_MODEL` (default `llama3.2`), `OLLAMA_URL`, `EMBED_MODEL`,
`RAG_MIN_SIMILARITY`. No API keys, ever.

**Running the tests** (optional): `pip install pytest` then `python -m pytest tests/`.
The guardrails test also runs standalone: `python tests/test_guardrails.py`.

## Notes

- **Privacy:** parsers read only financial rows (dates, amounts, NAV, units).
  PRAN, UAN, name, address, account number and nominee details are never
  extracted or stored. The AI layer additionally **redacts any identifier**
  before text reaches the LLM ([common/guardrails.py](common/guardrails.py)).
- **AI stays grounded:** the LLM only explains figures the app already computed —
  it never does the arithmetic. An output guardrail rejects any invented rupee
  figure or advice-like phrasing.
- **Interest rates** default to current government figures (PPF via Min. of
  Finance / NSI; EPF via EPFO), defined in [common/rates.py](common/rates.py)
  and shown with their source and verification date on each page.
- **Live NPS data:** the NPS Scheme Advisor calls out to the network via
  `requests`; it needs internet access to fetch current scheme returns.
