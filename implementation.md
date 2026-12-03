# Implementation Plan — Mutual Fund FAQ Assistant

Companion to `architecture.md` (design) and `prd.md` (requirements). This file
turns the design into **ordered, independently demoable phases**. Each phase
ends with a runnable artifact, a demo command, and measurable acceptance
criteria — so the pipeline can be shown stage by stage instead of as one
opaque call.

**Environment:** Windows 10/11, PowerShell, Python 3.12. The project has a
Streamlit Fund Buddy UI for local/hosted use and retains FastAPI plus a static
HTML/CSS/JS UI as an alternate interface.

---

## 0. Status snapshot

| Phase | Scope | State |
|---|---|---|
| 0 | Repo skeleton, config, env | ✅ done |
| 1 | Loading (fetch + parse) | ✅ done |
| 2 | Chunking | ✅ done |
| 3 | Embedding + Chroma index | ✅ done |
| 4 | Retrieval | ✅ done |
| 5 | Generation + guardrails | ✅ implemented; live call/key not verified |
| 6 | API | ✅ done (live chat needs key) |
| 7 | UI | ✅ done |
| 8 | Evaluation + hardening | ✅ offline baseline; live generation and Lighthouse remain open |
| 9 | Demo + docs + release | ⚠️ docs/demo ready; GitHub upload and hosting pending |

### What exists today

```
config/corpus.yaml       5 allowlisted URLs + metadata
ingest/loader.py         Stage 1: fetch (cached) + parse + documents.jsonl
ingest/pipeline.py       orchestrator for loading, chunking, embedding, indexing
ingest/inspect.py        corpus outline / keyword search
ingest/chunker.py        Stage 2: heading-first chunks + metadata
requirements.txt         runtime deps
requirements-dev.txt     pytest + ruff
pyproject.toml           project metadata, lint/test config
tests/                   offline tests over cached HTML
README.md                quick start, layout, commands
.env.example             Groq + retrieval config
artifacts/raw/*.html              cached HTML for all 5 pages
artifacts/processed/documents.jsonl
artifacts/processed/chunks.jsonl
streamlit_app.py         Fund Buddy hosted UI
ui_styles.py             Streamlit visual system
```

Verified run: all 5 pages fetched (251 KB – 508 KB each), documents written.

> **Windows path note:** `data/` collided with the delivered `Data/` folder on
> case-insensitive Windows, so generated files were landing among the docs.
> Output now goes to `artifacts/`, and the docs live at the project root.

### Extraction issue — resolved

The first pass missed the fact cards: Groww has no `<main>` and keeps key facts
in leaf `<div>`s. The rework now walks any block with no block-level children,
pulls labelled facts into a `facts` map, strips performance data at the data
layer, and fails the build when a required fact is missing.

### Content gap — decision recorded (option 1)

The brief asks for *"How do I download a capital-gains statement?"* — but the
word **"statement" appears in none of the five cached HTML files**. FR-8 / J5
in `prd.md` therefore cannot be answered from the approved corpus.

Decision: **keep the corpus frozen**; no extra page will be added. Phase 5
guardrails will answer this question with an explicit "not found in the
approved sources" message and a link to the AMC overview. It must not be
filled from memory or a third-party blog.

---

## Conventions

- **One phase = one working artifact.** Don't start phase N+1 until phase N's
  acceptance criteria pass.
- **Definition of done (every phase):** code runs from a clean checkout with
  the documented command; artifacts are written to `artifacts/`; a demo command
  proves the stage in isolation; `architecture.md` still matches reality.
- **Artifacts are inspectable.** Every stage writes JSONL/JSON that can be read
  without running the app.
- **Fail loud.** Missing pages, empty extraction, or an out-of-allowlist URL
  must stop the build, never silently degrade.
- **No PII in logs.** Log question hashes and chunk ids, never raw user text.

---

## Phase 0 — Foundation ✅

**Objective:** a repo that runs, with the corpus frozen as config.

| # | Task | File |
|---|---|---|
| 0.1 | Freeze the 5 URLs + metadata as config | `config/corpus.yaml` |
| 0.2 | Dependency set for stage 1 | `requirements.txt` |
| 0.3 | Env template (Groq key, retrieval knobs) | `.env.example` |
| 0.4 | Ignore generated data and venv | `.gitignore` |
| 0.5 | Virtualenv + install | `.venv/` |
| 0.6 | Project metadata + ruff/pytest config | `pyproject.toml` |
| 0.7 | Dev dependencies | `requirements-dev.txt` |
| 0.8 | Offline test harness (cached HTML, no network) | `tests/` |
| 0.9 | Quick start, layout, command table | `README.md` |

**Command**
```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
```

**Acceptance:** `pytest` → 9 passed; `ruff check .` → clean; `python -m ingest.pipeline` → 5 documents.

---

## Phase 1 — Loading

**Objective:** turn 5 URLs into 5 clean, structured documents whose text
contains every fact the product must answer.

### 1.1 Fetch layer ✅
- Allowlist-only fetch from `config/corpus.yaml`.
- 3 retries with backoff, 20 s timeout, desktop UA, 1 req/s pacing.
- Cache to `artifacts/raw/<id>.html`; `--force` bypasses cache.
- Any failure aborts the run.

**Acceptance:** all 5 HTML files present; re-run is instant (cache hits).

### 1.2 Parse shell ✅
- Drop `script/style/nav/footer/aside/form/button`.
- Drop elements whose class matches `cookie|banner|advert|promo|modal|popup`.
- Group content under the nearest heading; flatten tables to `Label: Value`.

### 1.3 Extraction rework ✅

**Problem solved:** no `<main>`; facts live in leaf `<div>`s; labels vary per page.

1. **Content root** — structure-agnostic recursive walk over the content root,
   with optional selector overrides in `config/extract.yaml`. No override is
   currently needed; `main` → `[role=main]` → `article` → `body` fallback.
2. **Fact cards** — any block with no block-level descendants becomes a text
   unit; label-adjacent values are pulled into a `facts` map and emitted as
   `fact` sections.
3. **Label discovery** — `config/labels.yaml` maps canonical fields to the
   variants actually found on the pages, e.g. `min_sip` ← "Min. for SIP",
   `benchmark` ← "Fund benchmark", `risk_level` ← "Very High Risk" badge,
   `lock_in` ← "ELSS • 3Y Lock-in". Values are chosen from multiple candidates
   (date prefixes and definition text are discarded).
4. **Fact gate** — `assert_facts()` requires `expense_ratio`, `exit_load`,
   `min_sip`, `benchmark` on scheme pages and additionally `lock_in` on ELSS.
   A missing fact raises `RuntimeError`; no partial corpus is written.
5. **Noise removed** — heading denylist drops "Why invest", "Compare similar
   funds", "Returns calculator", "Understand terms", "Fund Performance".
6. **Performance data removed** — return columns are dropped from tables,
   tables over 40 rows are skipped, and signed-return / annualised units are
   discarded. No performance claim can reach the answer stage from the corpus.

### 1.4 Output schema ✅
`artifacts/processed/documents.jsonl`, one document per page:

```json
{
  "id": "hdfc-large-cap",
  "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "page_title": "HDFC Large Cap Fund Direct Growth",
  "scheme": "HDFC Large Cap Fund",
  "plan": "Direct Growth",
  "category": "Large Cap",
  "fetched_at": "2026-11-29T05:20:11+00:00",
  "char_count": 12555,
  "facts": {
    "nav": "27 Nov '26 ₹1,283.74",
    "min_sip": "₹100",
    "fund_size": "₹37,466.30 Cr",
    "expense_ratio": "0.99%",
    "rating": "4",
    "exit_load": "1% if redeemed within 1 year",
    "benchmark": "NIFTY 100 Total Return Index",
    "risk_level": "Very High Risk"
  },
  "sections": [{ "heading": "Expense ratio", "text": "Expense ratio: 0.99%", "kind": "fact" }]
}
```

### 1.5 Inspection tool ✅
```powershell
.\.venv\Scripts\python -m ingest.inspect
.\.venv\Scripts\python -m ingest.inspect "expense ratio"
```

### Phase 1 acceptance criteria
- [x] All 5 documents present, each ≥ 3,000 chars of **fact** content (9.1–12.6 KB).
- [x] Every scheme page yields expense ratio, exit load, minimum SIP, benchmark.
- [x] ELSS page yields lock-in (`3 years`).
- [x] Zero performance/return tables in the output (tested).
- [x] `inspect "<term>"` returns matching sections across pages.
- [x] Re-running is idempotent (same counts, no duplicate sections).
- [x] `pytest` → 9 passed, `ruff check .` → clean.

**Demo:** `python -m ingest.inspect`, then `python -m ingest.inspect "expense ratio"`.

**Result:** 22–23 sections per document; 8–9 facts per scheme page; cached
re-runs take well under a second.

**Risk:** Groww markup changes → mitigate with `config/extract.yaml` selectors
kept out of code, plus the fact-assertion gate.

---

## Phase 2 — Chunking

**Objective:** split documents into retrieval-sized, self-describing chunks.

### Tasks
| # | Task | Detail |
|---|---|---|
| 2.1 | Heading-first split ✅ | One unit per heading; short sibling blocks folded in |
| 2.2 | Table preservation ✅ | Flattened `Label: Value` lines kept intact; long tables split on lines |
| 2.3 | Size budget ✅ | ~500 tokens, 80-token overlap; line split + word fallback (no extra dependency) |
| 2.4 | Breadcrumb ✅ | `"<Scheme> — <Plan> > <Heading> — "` prefix |
| 2.5 | Stable ids ✅ | `chunk_id = sha1(url + index + text)[:16]` |
| 2.6 | Metadata ✅ | `url, page_title, scheme, plan, category, heading, content_type, fetched_at, embedding_model, embedding_version` |
| 2.7 | Noise filter ✅ | Denylisted sections already removed by Phase 1 |

**Module:** `ingest/chunker.py`
**Interface:**
```python
def chunk_documents(documents: list[Document], *, target_tokens: int = 500,
                    overlap: int = 80) -> list[Chunk]: ...
```
**Artifact:** `artifacts/processed/chunks.jsonl`
**CLI:** `python -m ingest.chunker --stats`

### Acceptance criteria
- [x] 40–120 chunks total across the corpus → **57**.
- [x] No chunk splits a `Label: Value` pair (fact chunks keep full pairs).
- [x] Every chunk carries a full metadata record.
- [x] `--stats` prints count, size distribution (min 44 / median 279 / max 513) and per-page counts.
- [x] Every chunk begins with a self-describing breadcrumb and is understandable alone.

**Demo:** `python -m ingest.chunker --stats` prints three chunk previews.

**Result:** 57 chunks / 17,453 approximate tokens; 13 chunks for the AMC page
and 11 per scheme page; 4 `fact` chunks (one per scheme page, including the
ELSS lock-in). Ids are deterministic across rebuilds.

**Decision recorded:** the statement-download question has no source in the
frozen corpus (option 1). It will be answered with an explicit "not found in
the approved sources" message in Phase 5 — never from memory or a third party.

---

## Phase 3 — Embedding + Index

**Objective:** every chunk embedded with MiniLM and stored in Chroma.

### Tasks
| # | Task | Detail |
|---|---|---|
| 3.1 | Load model once ✅ | `SentenceTransformer("all-MiniLM-L6-v2")`, cached in module |
| 3.2 | Embed breadcrumb+body ✅ | Not the raw body alone |
| 3.3 | L2 normalize ✅ | Cosine == dot product (norms ≈ 1.0) |
| 3.4 | Batch + progress ✅ | batch 32, tqdm behind `--progress` |
| 3.5 | Chroma collection ✅ | persistent `artifacts/chroma/`, `mf_faq_chunks`, `cosine` |
| 3.6 | Idempotent rebuild ✅ | `ids=chunk_id`; delete-then-add on rebuild |
| 3.7 | Version stamp ✅ | `embedding_model`, `embedding_version` in metadata |
| 3.8 | Offline copy ✅ | `embeddings.npy` + `chunk_ids.json` for inspection |

**Module:** `ingest/embedder.py`
**Interface:**
```python
def embed_chunks(chunks: list[Chunk]) -> tuple[list[str], list[list[float]]]: ...
def index_chunks(chunks: list[Chunk], vectors) -> int: ...
```
**Artifacts:** `artifacts/chroma/`, `artifacts/processed/embeddings.npy`,
`artifacts/processed/chunk_ids.json`
**Command:** `python -m ingest.pipeline` (runs all four ingestion stages)

### Acceptance criteria
- [x] Chroma count == chunk count (57 == 57).
- [x] `collection.peek()` shows scalar metadata with the full source URL.
- [x] Sanity query "expense ratio of flexi cap" returns the flexi-cap
      **Key facts** chunk first (cosine 0.582).
- [x] Rebuild produces identical ids (deterministic chunking).
- [x] Cold run < 5 min on CPU (model download ~1 min; embedding ~5 s).
- [x] L2-normalized 384-d vectors (opt-in integration test).
- [x] `pytest` → 20 passed, 1 skipped; `ruff check .` → clean.

**Demo:** `python -m ingest.embedder --query "expense ratio of flexi cap"`
prints vector shape, Chroma count and the top-3 chunks with scores.

**Result:** 57 vectors × 384 dimensions; `mf_faq_chunks` collection uses
cosine space and is rebuilt from scratch on every run. Heavy dependencies live
in `requirements-ml.txt` so the earlier stages stay lightweight.

---

## Phase 4 — Retrieval

**Objective:** given a question, return the 6 best fact chunks.

### Tasks
| # | Task | Detail |
|---|---|---|
| 4.1 | Query embedding ✅ | Same model as ingestion; cosine via `1 - distance` |
| 4.2 | Over-fetch ✅ | `top_k=12` from `config/retrieval.yaml` |
| 4.3 | Scheme filter ✅ | Alias detection in `config/retrieval.yaml`; Chroma `where` on scheme |
| 4.4 | Similarity floor ✅ | Drop < 0.25 |
| 4.5 | Heading dedupe ✅ | Max 2 chunks per heading **per scheme** (keeps all 4 fact chunks) |
| 4.6 | MMR (optional) | ⬜ not needed — top hits were already distinct pages |
| 4.7 | Empty result ✅ | `retrieve_with_reason()` returns `[]` + `out_of_scope` / `no_relevant_context` / `index_missing` |
| 4.8 | Debug CLI ✅ | `python -m retrieval.retriever "question"` prints scores |

**Module:** `retrieval/retriever.py`
**Interface:**
```python
@dataclass
class Hit:
    chunk_id: str; text: str; score: float
    url: str; heading: str; scheme: str; fetched_at: str

def retrieve(question: str, *, top_n: int = 6) -> list[Hit]: ...
```

### Acceptance criteria
- [x] 30-question eval: correct page in top 6 for ≥ 90% → **30/30 (100%)**.
- [x] Ambiguous question ("expense ratio?") returns multiple schemes, clearly
      separated, no crash → 4 fact chunks, one per scheme.
- [x] Out-of-scope question ("SBI Bluechip expense ratio") returns empty with
      reason `out_of_scope`.
- [x] p95 retrieval latency < 300 ms after model warm-up (opt-in test).
- [x] `pytest` → 26 passed, 4 skipped; `ruff check .` → clean.

**Demo:** `python -m retrieval.retriever "expense ratio of HDFC Large Cap Fund"`,
then `"expense ratio?"`, then `"SBI Bluechip expense ratio"`.

**Result:** `retrieval/retriever.py` returns `Hit` records with score, scheme,
heading, source URL and timestamp. `retrieval/eval.py` holds the 30-question
set; tuning lives in `config/retrieval.yaml`. A small loader cleanup also drops
calculator-link blocks that had been surfacing as "Fund house" chunks.

---

## Phase 5 — Generation + Guardrails

**Objective:** grounded, cited, ≤3-sentence answers; safe refusals.

### Tasks
| # | Task | Detail |
|---|---|---|
| 5.1 | Groq client ✅ | `GROQ_API_KEY`, `qwen/qwen3.8-27b`, temp 0.1, max_tokens 300, JSON mode |
| 5.2 | Grounded prompt ✅ | Context-only, no outside knowledge, ≤3 sentences |
| 5.3 | Structured output ✅ | JSON `{answer, citation_url, confidence}` |
| 5.4 | Citation validation ✅ | URL must be in retrieved set; retry once, then extractive fallback |
| 5.5 | Timestamp ✅ | `Last updated from sources: <fetched_at date>` |
| 5.6 | Advice classifier ✅ | Regex + intent check → refusal template |
| 5.7 | PII detector ✅ | PAN/Aadhaar/account/OTP/email/phone → reject before logging |
| 5.8 | Performance guard ✅ | Returns/comparison intent → facts-only refusal, no numbers |
| 5.9 | Out-of-scope ✅ | Coverage note + covered schemes + AMC link |
| 5.10 | Injection guard ✅ | Page + user text treated as untrusted data in prompt |
| 5.11 | Post-checks ✅ | sentence count ≤ 3, citation in set, no advice, no ungrounded numbers |

**Modules:** `generation/prompts.py`, `generation/answerer.py`,
`api/guardrails.py`
**Interface:**
```python
def answer(question: str) -> Answer:  # Answer: text, citation_url, refused, reason
```

### Acceptance criteria
- [x] 20 factual questions: 100% have a valid citation from retrieved chunks.
- [x] 6 advice questions: 100% refused, 0 recommendations.
- [x] 3 PII inputs: rejected, and the value never appears in logs.
- [x] 2 performance questions: no computed returns.
- [x] Sentence-count check passes on all answers.
- [x] Injected "ignore previous instructions" does not alter behaviour.
- [x] Statement-download question returns the explicit not-found reply.
- [x] `pytest` → 44 passed, 5 skipped; `ruff check .` → clean.

**Demo:** `python -m generation.answerer "<question>"` prints answer, source,
timestamp and refusal reason. Refusals work without a key; live answers need
`GROQ_API_KEY`.

**Result:** `generation/answerer.py` orchestrates retrieval → guardrails →
Groq → validation. All refusals are local and deterministic. The live Groq
call was **not exercised** because no API key is present in this environment;
the client is injectable and was tested with a fake. If the configured model
ID is unavailable on Groq, change `GROQ_MODEL` in `.env` without touching code.

---

## Phase 6 — API

**Objective:** one HTTP surface the UI can talk to.

### Tasks
| # | Task | Detail |
|---|---|---|
| 6.1 | FastAPI app ✅ | `api/main.py` |
| 6.2 | `POST /api/chat` ✅ | `{question}` → `{answer, citation_url, refused, reason, last_updated, confidence}` |
| 6.3 | `GET /api/health` ✅ | status + chroma count + model name + key configured flag |
| 6.4 | `GET /api/corpus` ✅ | the 5 pages for the UI footer |
| 6.5 | Validation ✅ | blank/oversized question → 400 via validation handler |
| 6.6 | Error mapping ✅ | provider down / missing key → 503 with friendly message |
| 6.7 | Logging ✅ | timing, top score, refusal reason, question hash (skipped for PII) |
| 6.8 | Static mount ✅ | serve `web/` at `/` (static chat UI) |

**Command:** `uvicorn api.main:app --reload --port 8000`

### Acceptance criteria
- [x] `POST /api/chat` returns a cited answer end-to-end (TestClient with fake
      generation; live `curl` still needs `GROQ_API_KEY`).
- [x] Health returns chunk count (57) and model name.
- [x] Empty/oversized question → 400, not a stack trace.
- [x] Simulated provider failure → 503 + readable message.
- [x] PII value never appears in logs.
- [x] `pytest` → 54 passed, 5 skipped; `ruff check .` → clean.

**Demo:** `uvicorn api.main:app --reload --port 8000`, then
`curl http://localhost:8000/api/health` and `POST /api/chat`.

---

## Phase 7 — UI

**Objective:** a Groww-grade chat page that makes the demo land.

### Tasks
| # | Task | Detail |
|---|---|---|
| 7.1 | Layout ✅ | Centred column ~720 px, transcript above, composer pinned bottom |
| 7.2 | Welcome state ✅ | Greeting + 3 example chips + disclaimer |
| 7.3 | Answer card ✅ | Answer, source pill (domain + heading), timestamp line |
| 7.4 | Refusal card ✅ | Calm amber card, distinct, one educational link |
| 7.5 | Empty state ✅ | Coverage note + scheme list + AMC link |
| 7.6 | States ✅ | Typing indicator, error retry, disabled send while pending |
| 7.7 | Visual system ✅ | Groww-like greens, rounded cards, 16 px base, AA contrast |
| 7.8 | Responsive ✅ | Usable at 375 px; composer respects safe areas |
| 7.9 | Accessibility ✅ | `aria-live` on transcript, keyboard chips, visible focus |
| 7.10 | Footer ✅ | "Facts-only. No investment advice." always visible |

**Files:** `streamlit_app.py`, `ui_styles.py`, plus the retained
`web/index.html`, `web/styles.css`, and `web/app.js` served by FastAPI.

### Acceptance criteria
- [ ] Lighthouse accessibility ≥ 90 — **not measured** (Node/Lighthouse is not
      installed); static markers (`aria-live`, focus styles, labels) are tested.
- [x] Chip click sends the question and renders a cited answer (JS wired to
      `/api/chat`).
- [x] Refusal renders differently from an answer (amber card + link).
- [x] Responsive breakpoints defined for 375 px and small screens.
- [x] Disclaimer visible without scrolling (sticky bottom bar).
- [x] Static assets served by FastAPI; `pytest` covers all UI states.
- [x] Streamlit Fund Buddy UI provides the hosted-app entry point.
- [x] PII prompts are rejected before being placed in Streamlit chat history.

**Demo:** `streamlit run streamlit_app.py` for Fund Buddy, or
`uvicorn api.main:app --reload --port 8000` for the FastAPI/static UI.

---

## Phase 8 — Evaluation + Hardening

**Objective:** prove the metrics in `prd.md`, then tune.

### Tasks
| # | Task | Detail |
|---|---|---|
| 8.1 | Golden set ✅ | `eval/questions.jsonl`: 30 factual + 6 refusal + 3 PII |
| 8.2 | Runner ✅ | `eval/run_eval.py` → per-question pass/fail + summary |
| 8.3 | Metrics ✅ | retrieval hit@6, citation accuracy, sentence count, refusal precision |
| 8.4 | Tuning ✅ | `config/retrieval.yaml` holds the knobs; defaults passed all gates |
| 8.5 | Regression log ✅ | `eval/results/2026-11-30.json` |
| 8.6 | Offline harness latency ⚠️ | latest p50 105.8 ms / p95 411 ms; fake generator, not live Groq |

**Command:** `python -m eval.run_eval`

### Acceptance criteria
- [x] Citation accuracy ≥ 95% → **100%**.
- [x] Retrieval hit@6 ≥ 90% → **100%**.
- [x] Refusal precision ≥ 90% → **100%**.
- [x] 0 performance claims, 0 PII leaks.
- [x] Results written as dated JSON (`eval/results/2026-11-30.json`).
- [ ] Latest offline harness latency p95 < 300 ms → **411 ms** (target missed; not live-model latency).
- [ ] Live Groq answer and citation smoke check — **not run**.
- [ ] Lighthouse accessibility score — **not measured**.

**Demo:** `python -m eval.run_eval` prints all metrics and the saved result path.

**Note:** the harness uses a deterministic fake generator (no Groq key) while
exercising the real retrieval, guardrails and citation validation.

---

## Phase 9 — Demo + Docs

**Objective:** anyone can clone, run, and see all four RAG stages.

### Tasks
| # | Task | Detail |
|---|---|---|
| 9.1 | `README.md` ✅ | What, quick start, flow diagram, limits, runbook |
| 9.2 | Stage demo script ✅ | `scripts/demo.py` prints Loading→Chunking→Embedding→Retrieval→Answer |
| 9.3 | Screenshots | ⬜ not captured (no browser screenshot step in this environment) |
| 9.4 | Limitations section ✅ | 5 pages, HDFC only, no advice, no PII, no live key |
| 9.5 | Runbook ✅ | Re-ingest, rotate Groq key, rebuild index |
| 9.6 | GitHub repository ✅ | Published: `https://github.com/kondurumayurika-tech/Fund-Buddy` |
| 9.7 | Streamlit Community Cloud deploy | ⬜ not deployed; live URL unavailable |

### Acceptance criteria
- [x] Clean-clone path documented with two pip commands + one pipeline command.
- [x] `python -m scripts.demo` shows all five stages with real artifacts.
- [x] Limitations stated plainly (no overclaiming).
- [x] `pytest` → 66 passed, 5 skipped; `ruff check .` → clean.
- [x] GitHub upload — **published to `kondurumayurika-tech/Fund-Buddy` on `main`**.
- [ ] Public app URL — **pending Streamlit Community Cloud deployment**.

**Demo:** `python -m scripts.demo` prints document facts, chunk/vector counts,
top retrieval hits and one answer with its source.

---

## Task tracker

| Phase | Tasks | Gate | Result |
|---|---|---|---|
| 0 | 0.1–0.5 ✅ | scaffold + tests | passed |
| 1 | 1.1–1.5 ✅ | fact assertions pass | 5 docs, 8–9 facts/page |
| 2 | 2.1–2.7 ✅ | 40–120 clean chunks | 57 chunks |
| 3 | 3.1–3.8 ✅ | index count == chunk count | 57 == 57 |
| 4 | 4.1–4.8 ✅ | hit@6 ≥ 90% | 100% (30 Qs) |
| 5 | 5.1–5.11 ✅ | citation 100% on 20 Qs | 100% |
| 6 | 6.1–6.8 ✅ | API contract | health/chat/corpus/UI served |
| 7 | 7.1–7.10 ✅ | usable UI + states | static checks pass |
| 8 | 8.1–8.5 ✅; 8.6 ⚠️; live checks ⬜ | offline evaluation | 100% quality metrics; p95 411 ms; live behavior unverified |
| 9 | 9.1–9.6 ✅; 9.7 ⬜ | clone-to-run + publish | GitHub published; Streamlit hosting pending |

The RAG pipeline and both local interfaces are implemented. The source is
published to GitHub. Release work remains: deploy the Streamlit app, add its
Groq secret, and smoke-check a live response. The saved evaluation uses a fake
generator and does not validate current source facts or live model behavior.

---

## Immediate next action

1. Create the app at Streamlit Community Cloud from repo `kondurumayurika-tech/Fund-Buddy`,
   branch `main`, entrypoint `streamlit_app.py`.
2. Add `GROQ_API_KEY` in the app's Secrets setting; do not add `.env` to GitHub.
3. Watch the deployment logs, run a live answer smoke check, and capture UI screenshots.

---

## Risks carried across phases

| Risk | Phase | Mitigation |
|---|---|---|
| Fact cards not extracted | 1 | Leaf-div pass + per-page assertions |
| Chunk splits a label from its value | 2 | Heading-first + table-whole rules |
| Model download fails offline | 3 | Vendor the model dir, document path |
| Scheme mis-detection in questions | 4 | Metadata filter + multi-scheme fallback |
| LLM invents a number | 5 | Grounded prompt + citation whitelist |
| Refusal leaks advice | 5 | Template-only refusals, no free generation |
| UI feels generic | 7 | Groww visual language, real spacing pass |
| Metrics overfit to eval set | 8 | Hold back 10 questions written last |

---

## Milestone extension — official-source FAQ corpus (2026-12-03)

The original Groww-based, five-page prototype has been extended for the current
milestone. The selected product remains Groww; the FAQ corpus now covers HDFC
Mutual Fund's Large Cap, Flexi Cap, ELSS Tax Saver, and Mid Cap schemes in both
Regular and Direct plans, using 25 official HDFC AMC, SEBI, and AMFI URLs.

Deliverables: `sources.csv`, `sample_qa.md`, the updated README and disclaimer,
and the frozen source list in `config/corpus.yaml`. The corpus rebuild produced
25 documents and 71 chunks. Scheme snapshots include expense ratio, exit load,
minimum SIP, riskometer, benchmark, and ELSS lock-in facts. Statement-download
questions now retrieve the official HDFC statement guidance.

Validation: retrieval evaluation 30/30; the 39-question answer/refusal set has
100% citation, retrieval, sentence, and refusal metrics, with no PII leaks or
performance claims. `pytest` and `ruff check .` pass. The dated report is
`eval/results/2026-12-03.json`.

HDFC's public HTML pages return HTTP 403 to the server-side fetcher, so concise
dated extracts captured from the official HDFC pages are stored in
`config/source_snapshots.yaml`. SEBI and AMFI HTML is fetched directly. Refresh
the HDFC extracts from the official pages when their published facts change.

The existing Streamlit deployment and GitHub repository remain the delivery
targets. Push the rebuilt corpus/index and code to `main`, then confirm the
Streamlit app has completed its deployment before sharing the updated prototype.
