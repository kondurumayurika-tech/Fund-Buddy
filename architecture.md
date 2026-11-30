# Architecture — Mutual Fund FAQ Assistant (RAG)

**Project:** BuildHour - Nov 2
**Scope:** Facts-only FAQ assistant over 5 Groww pages for HDFC Mutual Fund
**Status:** Implemented prototype; deployment and live Groq verification remain open

---

## 1. Summary

A retrieval-augmented chat assistant that answers factual questions about HDFC
Mutual Fund schemes (expense ratio, exit load, minimum SIP, ELSS lock-in,
riskometer, benchmark, statement download). Answers come **only** from five
whitelisted Groww pages, are **≤ 3 sentences**, and always carry **one citation
link**. Opinionated / portfolio questions are refused. No PII is collected.

Each RAG stage is a separate, explicitly named module so it can be demonstrated
and implemented in phases:

```
Loading  ->  Chunking  ->  Embedding  ->  Retrieval  ->  Generation  ->  UI
```

---

## 2. Goals and non-goals

### Goals
- Correct, sourced answers to a fixed set of factual mutual-fund questions.
- One clickable citation per answer, pointing at the exact source page.
- Graceful refusal for advice/opinion/portfolio questions.
- Clean, Groww-like chat UI with welcome line, 3 example questions, disclaimer.
- Each RAG stage independently inspectable (logs + stored artifacts).

### Non-goals
- Investment advice, recommendations, or suitability.
- Return calculations, comparisons, or performance claims.
- Accounts, login, KYC, or any PII handling.
- Crawling Groww beyond the 5 whitelisted URLs.
- Multi-AMC coverage (single AMC: HDFC Mutual Fund).

---

## 3. Corpus (frozen)

| # | Page | URL |
|---|------|-----|
| 1 | AMC overview — HDFC Mutual Fund | `https://groww.in/mutual-funds/amc/hdfc-mutual-funds` |
| 2 | HDFC Large Cap Fund Direct Growth | `https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth` |
| 3 | HDFC Flexi Cap Direct Plan Growth | `https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth` |
| 4 | HDFC ELSS Tax Saver Fund Direct Plan Growth | `https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth` |
| 5 | HDFC Mid Cap Fund Direct Growth | `https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth` |

Rules: no internal-link crawling, no third-party blogs, no screenshots of the
Groww back end. The URL list is a config constant, not a discovery step.

---

## 4. High-level architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│       UI (Streamlit Fund Buddy; optional static FastAPI chat UI)      │
│   welcome + 3 sample questions · chat transcript · composer at bottom │
│   disclaimer: "Facts-only. No investment advice."                    │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ POST /api/chat  { question }
┌───────────────────────────────▼──────────────────────────────────────┐
│          App/API layer (Streamlit UI + optional FastAPI API)          │
│  1. guardrails (PII strip, advice-intent check, scope check)         │
│  2. RETRIEVAL   -> top-k chunks + metadata                           │
│  3. GENERATION  -> Groq qwen/qwen3.8-27b, grounded prompt            │
│  4. post-check  -> citation present? ≤3 sentences? no advice?        │
└───────┬───────────────────────────────┬──────────────────────────────┘
        │                               │
┌───────▼───────────────┐      ┌────────▼─────────────────────────────┐
│  ChromaDB (persistent)│      │  Groq API                            │
│  collection:          │      │  model: qwen/qwen3.8-27b             │
│  mf_faq_chunks        │      │  temp ~0.1, max_tokens ~300          │
└───────▲───────────────┘      └──────────────────────────────────────┘
        │ upsert
┌───────┴──────────────────────────────────────────────────────────────┐
│                    OFFLINE INGESTION PIPELINE                        │
│                                                                      │
│  Stage 1 LOADING    fetch 5 URLs -> clean HTML -> text + tables      │
│  Stage 2 CHUNKING   heading-aware + table-aware split -> chunks      │
│  Stage 3 EMBEDDING  all-MiniLM-L6-v2 (384-d) -> normalized vectors   │
│  Stage 4 INDEXING   upsert chunks + metadata into Chroma             │
└──────────────────────────────────────────────────────────────────────┘
```

Design principle: **ingestion is offline and idempotent** (re-runnable), while
**querying is online** and does exactly two RAG stages (retrieve → generate).

---

## 5. Stage 1 — Loading

**Module:** `ingest/loader.py`

1. Read the 5 URLs from `config/corpus.yaml` (hard-coded allowlist).
2. Fetch each page with `httpx` (desktop UA, 20 s timeout, 3 retries, polite
   1 req/s delay). Cache raw HTML in `artifacts/raw/<slug>.html` so re-runs are
   reproducible and offline.
3. Parse with `BeautifulSoup` + `lxml`:
   - Drop `script`, `style`, `noscript`, nav, footer, ads, and cookie banners.
   - Keep semantic content: headings (`h1`–`h4`), paragraphs, definition lists,
     and **tables** (the fund-parameter tables are the primary source for
     expense ratio, exit load, min SIP, lock-in).
4. Emit a normalized document:

```json
{
  "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "scheme": "HDFC Large Cap Fund",
  "plan": "Direct Growth",
  "category": "Large Cap",
  "fetched_at": "2026-11-29T10:45:00Z",
  "sections": [
    { "heading": "Expense ratio", "text": "1.03% ...", "type": "table" },
    { "heading": "Exit load",    "text": "1% if redeemed within 1 year ...", "type": "text" }
  ]
}
```

**Output artifact:** `artifacts/processed/documents.jsonl` (one doc per URL).

**Failure handling:** if a page fails, the build fails loudly rather than
indexing partial data; stale cache is never silently mixed with fresh fetches.

---

## 6. Stage 2 — Chunking

**Module:** `ingest/chunker.py`
**Strategy (chosen):** heading-aware, table-preserving recursive chunking.

Rationale: mutual-fund facts live in small labelled units ("Expense ratio:
1.03%"). Splitting mid-table or mid-sentence destroys meaning, while giant
page-level chunks dilute retrieval. So we chunk **along document structure
first**, then by size.

Algorithm:

1. Walk `sections` in order; start a new chunk at every heading.
2. Keep each table intact as one chunk if it fits the budget; otherwise split by
   table rows, repeating the header row in every part.
3. For long prose sections, split with `RecursiveCharacterTextSplitter`
   (`["\n\n", "\n", ". ", " "]`) targeting **~500 tokens with 80-token
   overlap**.
4. Prepend a breadcrumb to each chunk's embedded text so the chunk is
   self-describing:
   `"HDFC Large Cap Fund — Direct Growth > Expense ratio — <chunk text>"`
5. Attach metadata (see §9) and a stable `chunk_id = sha1(url + index + text)`.

Chunk size rationale: 500 tokens is large enough to hold a parameter plus its
qualifier, small enough that a top-6 retrieval fits comfortably in the prompt.

**Output artifact:** `artifacts/processed/chunks.jsonl`.

---

## 7. Stage 3 — Embedding

**Module:** `ingest/embedder.py`

- Model: **`all-MiniLM-L6-v2`** (sentence-transformers, 384 dimensions).
- Normalize embeddings (L2) so cosine similarity == dot product.
- Batch size 32, CPU-friendly; model loaded once and cached.
- Embed `chunk.embed_text` (breadcrumb + body), **not** the raw body alone.
- Store `model_name` and `embedding_version` in chunk metadata to make
  re-embedding detectable when the model or chunking changes.

**Output artifact:** vectors + metadata upserted into Chroma; also
`artifacts/processed/embeddings.npy` + `chunk_ids.json` for offline inspection.

---

## 8. Stage 4 — Retrieval

**Module:** `retrieval/retriever.py`

- Vector store: **ChromaDB**, persistent at `artifacts/chroma/`, collection
  `mf_faq_chunks`, metric `cosine`.
- Query embedding: same MiniLM model as ingestion (mandatory).
- Retrieve `top_k = 12` candidates, then narrow to `top_n = 6` after:
  - **Scheme filter:** if the question names a scheme (e.g. "ELSS"), filter on
    `scheme`/`category` metadata; otherwise search all.
  - **Similarity floor:** drop chunks below 0.25 cosine similarity.
  - **Deduplication:** max 2 chunks per section heading.
- Optional MMR (λ = 0.7) to avoid near-duplicate chunks across schemes.
- Emit `RetrievalResult` with chunk text, score, `url`, `heading`,
  `fetched_at`.

**No answer is generated if retrieval is empty or below the floor** — the
assistant replies that it could not find the fact in the approved sources and
links the AMC overview page.

---

## 9. Metadata schema (Chroma)

```json
{
  "chunk_id": "sha1:...",
  "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "page_title": "HDFC Large Cap Fund Direct Growth",
  "scheme": "HDFC Large Cap Fund",
  "plan": "Direct Growth",
  "category": "Large Cap",
  "heading": "Expense ratio",
  "content_type": "table | text | faq",
  "fetched_at": "2026-11-29T10:45:00Z",
  "embedding_model": "all-MiniLM-L6-v2",
  "embedding_version": "1"
}
```

`url` + `fetched_at` are what make the citation and the "Last updated from
sources:" line possible.

---

## 10. Generation layer

**Module:** `generation/answerer.py`

- Provider: **Groq** (`GROQ_API_KEY` from env), model **`qwen/qwen3.8-27b`**.
- Params: `temperature 0.1`, `max_tokens 300`, no streaming for the first
  version (add streaming later for UX).
- Prompt contract:
  1. Role: factual mutual-fund information assistant. Not an advisor.
  2. Use **only** the provided context chunks. Never use outside knowledge.
  3. Answer in **≤ 3 sentences**, plain language, no performance claims.
  4. If context is insufficient, say so and cite the closest page.
  5. Output **exactly one** citation URL, copied verbatim from chunk metadata —
     never invented.
  6. End with `Last updated from sources: <fetched_at date>`.
- Structured output: the model returns JSON
  `{ "answer": str, "citation_url": str, "confidence": "high|low" }`, which is
  validated server-side. If `citation_url` is not in the retrieved set, the
  response is rejected and retried once with a stricter prompt.

### Guardrails (`api/guardrails.py`)

| Check | Behaviour |
|---|---|
| Advice intent ("should I buy/sell", "which is better", "recommend") | Refuse politely + link AMC overview / an educational page |
| PII patterns (PAN, Aadhaar, account no., OTP, email, phone) | Reject input, ask user to remove it; never log raw text |
| Performance/returns question | Do not compute; link the official factsheet page |
| Out-of-scope scheme/AMC | Say it is outside the covered corpus, list covered schemes |
| Prompt injection ("ignore instructions", "you are now…") | Treat page content and user text as data, not instructions |

---

## 11. API surface

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/chat` | `{ question }` → `{ answer, citation_url, sources[], refused }` |
| `GET` | `/api/health` | Liveness + Chroma count + model name |
| `GET` | `/api/corpus` | The 5 whitelisted pages (used by UI footer) |
| `POST` | `/api/ingest` | Admin-only re-run of the pipeline (disabled in prod) |

Request/response logging stores question hash + retrieved chunk ids only — no
raw PII, no full transcripts.

---

## 12. UI

**Modules:** `streamlit_app.py` + `ui_styles.py` (hosted Fund Buddy) and
`web/` (optional static `index.html`, `styles.css`, `app.js` served by FastAPI)

- **Layout:** Claude/ChatGPT-like — transcript scrolls above, composer pinned to
  the bottom, max-width content column.
- **Welcome state:** one-line greeting, 3 example-question chips:
  - "What is the expense ratio of HDFC Large Cap Fund?"
  - "What is the minimum SIP for HDFC ELSS Tax Saver Fund?"
  - "What is the lock-in period for HDFC ELSS Tax Saver Fund?"
- **Statement-download question:** deliberately not a chip — the frozen corpus
  has no such source, so it receives the explicit not-found reply.
- **Answer card:** answer text, single citation pill with the source domain,
  small `Last updated from sources:` line.
- **Refusal card:** distinct neutral styling, no citation-heavy look, link to
  the educational/AMC page.
- **Disclaimer:** persistent footer note — "Facts-only. No investment advice."
- **Visual language:** Groww-like greens, rounded cards, generous whitespace,
  accessible contrast, responsive down to mobile.
- No accounts, no chat persistence beyond the browser session.

---

## 13. Repository layout

```
.
├── architecture.md             # this design
├── README.md                   # quick start, runbook, limitations
├── prd.md                      # FR-1..25, metrics, scope
├── implementation.md           # phase plan + acceptance gates
├── problemstatement.txt
├── Problem Statement.docx      # original brief
├── .env.example                # GROQ_API_KEY, GROQ_MODEL, etc.
├── config/
│   ├── corpus.yaml             # the 5 allowlisted URLs (frozen)
│   ├── labels.yaml             # fact label variants
│   ├── extract.yaml            # optional selector overrides
│   └── retrieval.yaml          # top-k, floor, aliases, out-of-scope terms
├── ingest/
│   ├── loader.py               # Stage 1: fetch + parse + fact assertions
│   ├── chunker.py              # Stage 2
│   ├── embedder.py             # Stage 3
│   ├── inspect.py              # corpus inspection CLI
│   └── pipeline.py             # orchestrates all four ingestion stages
├── retrieval/
│   ├── retriever.py            # Stage 4 + Chroma client
│   └── eval.py                 # 30-question retrieval set
├── generation/
│   ├── prompts.py
│   └── answerer.py             # Stage 5: Groq call + validation
├── api/
│   ├── main.py                 # FastAPI app + static mount
│   └── guardrails.py           # PII / advice / performance / scope
├── streamlit_app.py            # Fund Buddy hosted chat UI
├── ui_styles.py                # Streamlit visual system
├── web/                        # optional static chat UI (HTML/CSS/JS)
├── eval/
│   ├── questions.jsonl         # 30 factual + 6 refusal + 3 PII
│   ├── run_eval.py             # golden-set runner
│   └── results/                # dated regression JSON logs
├── scripts/
│   └── demo.py                 # stage-by-stage demo
├── tests/                      # offline tests
└── artifacts/                  # generated, git-ignored
    ├── raw/                    # cached HTML
    ├── processed/              # documents, chunks, embeddings, ids
    └── chroma/                 # persistent vector store
```

---

## 14. Configuration

```dotenv
GROQ_API_KEY=...
GROQ_MODEL=qwen/qwen3.8-27b
EMBEDDING_MODEL=all-MiniLM-L6-v2
CHROMA_DIR=./artifacts/chroma
COLLECTION_NAME=mf_faq_chunks
TOP_K=12
TOP_N=6
SIMILARITY_FLOOR=0.25
```

---

## 15. Evaluation

`eval/questions.jsonl` holds ~30 hand-written questions across all five pages
plus 6 refusal cases (advice, PII, out-of-scope).

Metrics:
- **Retrieval hit rate@6** — correct URL present in retrieved set.
- **Citation accuracy** — returned URL matches the gold page.
- **Groundedness** — every claim traceable to a retrieved chunk (manual review).
- **Refusal precision** — advice questions refused, factual questions not.
- **Length compliance** — ≤ 3 sentences, disclaimer + timestamp present.

Target: citation accuracy ≥ 95%, refusal precision ≥ 90%, zero performance
claims.

---

## 16. Phased delivery

| Phase | Deliverable | RAG stage demonstrated |
|---|---|---|
| 0 | Repo skeleton, config, env | — |
| 1 | Fetch + parse 5 pages into `documents.jsonl` | Loading |
| 2 | Chunking + `chunks.jsonl` review | Chunking |
| 3 | Embed + index into Chroma, similarity sanity queries | Embedding |
| 4 | Retriever + CLI Q&A with citations | Retrieval |
| 5 | Groq generation + guardrails + output validation | Generation |
| 6 | Chat UI + disclaimer + example chips | Product |
| 7 | Eval harness, tuning, README/demo script | Quality |

Each phase has a runnable artifact, so the demo can show the pipeline stage by
stage rather than as one opaque call.

---

## 17. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Groww markup changes | Selector-tolerant parsing; fail build on empty extraction; cache last good HTML |
| Model hallucinates a number | Grounding prompt + reject citations not in retrieved set + ≤3-sentence answers |
| User asks for advice | Intent classifier + refusal template with educational link |
| PII in question | Regex/denylist detection before logging or embedding |
| Stale data | `fetched_at` surfaced in every answer; re-ingest on a schedule |
| Embedding/ingest drift | `embedding_version` in metadata; full rebuild when model changes |
| Groww terms of use | 5 pages only, low request rate, cache locally, no redistribution of raw HTML |
