# Mutual Fund FAQ Assistant

A facts-only chat assistant that answers questions about HDFC Mutual Fund
schemes using **25 official HDFC AMC, SEBI, and AMFI pages**, with a source link on every
answer. It never gives investment advice.

Built as a staged RAG pipeline so each step — **Loading → Chunking → Embedding →
Retrieval → Generation** — is visible and demoable on its own.

```
25 HDFC/SEBI/AMFI pages → documents.jsonl → chunks.jsonl → Chroma/MiniLM
             → retrieved hits + one source → guardrails → ≤3-sentence answer
```

---

## Hosted Streamlit UI (Fund Buddy)

**Live app:** [fund-buddy.streamlit.app](https://fund-buddy.streamlit.app/)

The source is published at
[kondurumayurika-tech/Fund-Buddy](https://github.com/kondurumayurika-tech/Fund-Buddy).

Fund Buddy is the public chat UI at `streamlit_app.py`. Viewers open the link in a
browser; they do not need GitHub, Python, or an API key. It is **facts-only. No
investment advice.** The app answers only from the 25 approved HDFC, SEBI, and AMFI pages.

**Milestone scope:** product selected: Groww; AMC: HDFC Mutual Fund; schemes:
HDFC Large Cap Fund, HDFC Flexi Cap Fund, HDFC ELSS - Tax Saver Fund, and HDFC
Mid Cap Fund. Both Regular and Direct plan pages are included.

**UI disclaimer:** “Facts-only. No investment advice.”

### Run the UI locally

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m streamlit run streamlit_app.py
```

For local answers, copy `.env.example` to `.env` and add your own Groq key.
For hosting, add the key in **Streamlit Community Cloud → App settings →
Secrets** as:

```toml
GROQ_API_KEY = "your-new-key"
```

Never commit `.env`, `.streamlit/secrets.toml`, or any API key. The example file
`.streamlit/secrets.toml.example` contains only a placeholder.

### Known limits

- Answers reflect the last time each source HTML page was fetched. Cached HTML
  keeps its original fetch date across re-ingestion.
- HDFC blocks direct command-line page fetches with HTTP 403. Dated, concise
  extracts from its official public pages are stored in
  `config/source_snapshots.yaml`; update those extracts from the official pages
  when refreshing the HDFC scheme facts. SEBI and AMFI pages are fetched directly.
- Free Streamlit apps sleep when idle; the first visit after that is slow.
- The first cloud boot is also slow because the embedding model downloads.
- Advice, PII, performance and unknown questions are refused or shown as not found.

### Hosting fallbacks (only if the deploy log needs them)

- The current deployment uses Python 3.14. `lxml==6.2.0` is pinned because it
  provides a Linux wheel for that runtime; older `lxml` pins may fall back to a
  source build that needs system `libxml2` and `libxslt` development packages.
- If the build runs out of memory during the large `torch` download, put `torch`
  at the top of `requirements.txt` with
  `--extra-index-url https://download.pytorch.org/whl/cpu`. Do not add this now.
- If Chroma fails with an old `sqlite3` version error, add `pysqlite3-binary`
  and a small sqlite shim. Do not add this now unless that error appears.

---

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pip install -r requirements-ml.txt

# Loading -> Chunking -> Embedding -> Chroma index
.\.venv\Scripts\python -m ingest.pipeline

# Inspect what was extracted
.\.venv\Scripts\python -m ingest.inspect
.\.venv\Scripts\python -m ingest.inspect "expense ratio"
.\.venv\Scripts\python -m ingest.chunker --stats

# Check the vector index with a sample query
.\.venv\Scripts\python -m ingest.embedder --query "expense ratio of flexi cap"

# See every stage and run the golden-set evaluation
.\.venv\Scripts\python -m scripts.demo
.\.venv\Scripts\python -m eval.run_eval

# Serve the UI
.\.venv\Scripts\uvicorn api.main:app --reload --port 8000
```

Copy `.env.example` to `.env` and add a Groq key for live answers. `envconfig.py`
loads `.env` automatically at startup, so **restart the server after changing the
key**. Every other stage — including all refusals and the evaluation harness —
works without it.

---

## Project layout

```
architecture.md          design: stages, schema, guardrails
prd.md                   requirements: FR-1..25, metrics, scope
implementation.md        phase plan with acceptance gates
problemstatement.txt     original brief (text)
Problem Statement.docx   original brief

config/corpus.yaml       the 25 allowlisted official URLs - the entire corpus
config/source_snapshots.yaml  dated extracts for HDFC pages that block automated fetches
sources.csv              source inventory (publisher, topic, and URL)
sample_qa.md             sample fact answers with citations and fetch dates
config/retrieval.yaml    retrieval tuning, aliases, out-of-scope terms
ingest/loader.py         Stage 1: fetch (cached) + parse
ingest/pipeline.py       orchestrator (all four ingestion stages)
ingest/inspect.py        corpus outline / keyword search
ingest/chunker.py        Stage 2: chunks + metadata
ingest/embedder.py       Stage 3: MiniLM vectors + Chroma index
retrieval/retriever.py   Stage 4: filter + rank + dedupe hits
retrieval/eval.py        30-question retrieval eval set
generation/answerer.py   Stage 5: Groq call + citation/timestamp
generation/prompts.py    grounded, injection-resistant prompt
api/guardrails.py        PII, advice, performance, out-of-scope checks
envconfig.py             loads .env at startup (GROQ_API_KEY, GROQ_MODEL)
api/main.py              Phase 6: FastAPI health/chat/corpus + static mount
web/                     static chat UI (HTML/CSS/JS, no build step)
eval/questions.jsonl     30 factual + 6 refusal + 3 PII cases
eval/run_eval.py         golden-set runner with dated results
scripts/demo.py          stage-by-stage demo with real artifacts
tests/                   offline tests over cached HTML

requirements-ml.txt      optional Stage 3 dependencies (torch, chromadb)
artifacts/raw/           cached HTML / source snapshots (local only)
artifacts/processed/     versioned corpus, chunks, embeddings, and chunk IDs
artifacts/chroma/        versioned vector store used by the hosted app
```

---

## Status

| Phase | Scope | State |
|---|---|---|
| 0 | Foundation | ✅ |
| 1 | Loading | ✅ done |
| 2 | Chunking | ✅ done |
| 3 | Embedding + index | ✅ done |
| 4 | Retrieval | ✅ done |
| 5 | Generation + guardrails | ✅ implemented; live Groq call still needs a key and smoke check |
| 6 | API | ✅ done (live chat needs key) |
| 7 | UI | ✅ Streamlit + FastAPI interfaces; Lighthouse still unmeasured |
| 8 | Evaluation | ✅ quality checks pass offline; latest p95 latency is over target; live generation unverified |
| 9 | Demo + docs + release | GitHub published; Streamlit app hosted |

See `implementation.md` for tasks, gates and estimates.

---

## Rules the product must keep

- Public sources only — the 25 official URLs in `config/corpus.yaml`, nothing else.
- Every answer carries exactly one citation from the retrieved context.
- General definitions for expense ratio, SIP and exit load use approved AMFI,
  HDFC and SEBI sources respectively.
- Answers ≤ 3 sentences, plus `Last updated from sources: <date>`.
- No advice, no return calculations, no performance claims.
- No PII accepted or stored (PAN, Aadhaar, account numbers, OTPs, emails, phones).

---

## Commands

| Command | Purpose |
|---|---|
| `python -m ingest.pipeline` | Load → chunk → embed → index (`--force`, `--progress`) |
| `python -m ingest.chunker --stats` | Rebuild chunks and print statistics |
| `python -m ingest.embedder` | Rebuild vectors + Chroma index (`--query`, `--progress`) |
| `python -m retrieval.retriever "question"` | Show ranked chunks with scores and URLs |
| `python -m retrieval.eval` | 30-question retrieval eval |
| `python -m generation.answerer "question"` | One grounded answer (needs `GROQ_API_KEY`) |
| `uvicorn api.main:app --reload --port 8000` | Serve API + static UI |
| `python -m ingest.inspect` | Section outline per document |
| `python -m ingest.inspect "<term>"` | Keyword search across sections |
| `python -m eval.run_eval` | Golden-set metrics + dated `eval/results/*.json` |
| `python -m scripts.demo` | Stage-by-stage walkthrough with real data |
| `pytest` | Offline tests (latest: 74 passed, 5 skipped) |
| `RUN_MODEL_TESTS=1 pytest` | Include live index/model integration tests |
| `ruff check .` | Lint |

---

## Limitations (stated plainly)

- **25 pages only.** The corpus is frozen in `config/corpus.yaml`: four HDFC
  schemes (Large Cap, Flexi Cap, ELSS Tax Saver, Mid Cap), plus HDFC AMC,
  SEBI and AMFI reference pages. Other AMCs and third-party sources are excluded.
- **HDFC only.** Questions naming another fund house are refused.
- **Statement downloads are navigational only.** The assistant can point to HDFC's
  statement and capital-gains pages, but it cannot request or handle account details.
- **No advice, returns or calculations.** Performance data is stripped at the
  loader and blocked again by generation guardrails.
- **No PII.** PAN, Aadhaar, account numbers, OTPs, emails and phones are rejected
  before chat history, logging, or model calls.
- **Live Groq call not exercised in the saved evaluation.** `eval/run_eval.py`
  uses a deterministic fake generator; configure `GROQ_API_KEY` and run a live
  smoke check before relying on hosted answers. The model can be changed with
  `GROQ_MODEL` in `.env` or Streamlit secrets.
- **Data is a snapshot.** Re-run `python -m ingest.pipeline --force` to refresh
  sources, then publish the rebuilt artifacts. Fetch dates are shown with answers.
- The latest offline report (`eval/results/2026-12-03.json`) has 100% retrieval,
  citation, sentence, and refusal metrics, with 0 PII leaks and performance
  claims. Its p95 latency is 386.0 ms in the latest local run; timing varies by environment.

---

## Runbook

- **Re-ingest after a page change:**
  `python -m ingest.pipeline --force` (then `--progress` for visibility).
- **Rebuild only the index:** `python -m ingest.embedder`.
- **Rotate the Groq key:** update `GROQ_API_KEY` in `.env`, then restart the
  server; no code change needed.
- **Check retrieval quality:** `python -m retrieval.eval`, then
  `python -m eval.run_eval` for the dated regression log.
- **If a source layout changes:** adjust `config/extract.yaml` selectors or
  `config/labels.yaml` variants; the fact assertion gate fails loudly rather
  than producing a partial corpus.
