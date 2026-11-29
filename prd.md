# PRD — Mutual Fund FAQ Assistant

| Field | Value |
|---|---|
| **Product** | HDFC Mutual Fund FAQ Assistant (facts-only RAG chat) |
| **Project** | BuildHour — Nov 2 |
| **Version** | 1.0 (Draft for build) |
| **Date** | 29 Nov 2026 |
| **Status** | Approved for prototype |
| **Related docs** | `problemstatement.txt`, `architecture.md` |

---

## 1. Overview

Retail investors comparing mutual funds repeatedly ask the same factual
questions: what is the expense ratio, what is the exit load, what is the
minimum SIP, what is the ELSS lock-in, how do I download my statement. Today
that information is scattered across scheme pages and support inboxes.

This product is a small **chat-based FAQ assistant** that answers those factual
questions about **HDFC Mutual Fund** schemes using **only five official Groww
pages**, and cites the exact page for every answer. It never gives advice.

**One-line pitch:** Ask a mutual-fund fact, get a two-sentence answer and the
official source link — nothing more.

---

## 2. Problem statement

- Retail users comparing schemes must hunt through long scheme pages for a
  single number (expense ratio, exit load, lock-in).
- Support and content teams answer the same handful of questions repeatedly.
- Generic chatbots answer these questions from memory and get numbers wrong, or
  drift into investment advice — both unacceptable in a regulated domain.

**Opportunity:** a narrow, grounded, citation-first assistant removes the
lookup effort without introducing advice or hallucination risk.

---

## 3. Goals and success metrics

### Product goals
1. Answer the top factual mutual-fund questions correctly, with a source.
2. Never give advice, never claim performance, never invent a number.
3. Feel like a polished, trustworthy product a fintech could ship.

### Success metrics (prototype targets)

| Metric | Target | How measured |
|---|---|---|
| Citation accuracy | ≥ 95% | Eval set of 30 questions, gold URL match |
| Retrieval hit rate @6 | ≥ 90% | Gold page present in retrieved chunks |
| Groundedness | 100% of claims traceable to a retrieved chunk | Manual review of eval set |
| Advice refusal precision | ≥ 90% | 6 adversarial advice questions refused |
| Answer length compliance | 100% ≤ 3 sentences | Automated check |
| Median response latency | ≤ 4 s (retrieval + LLM) | Server timing logs |
| Hallucinated facts | 0 in eval set | Manual review |

### Non-goals (explicit)
- No investment advice, recommendations, or suitability scoring.
- No return calculations, comparisons, or performance claims.
- No accounts, KYC, portfolio tracking, or transactions.
- No PII collection or storage.
- No coverage beyond the 5 whitelisted pages / 1 AMC.
- No mobile native app (responsive web only).

---

## 4. Users and personas

| Persona | Need | Success looks like |
|---|---|---|
| **Retail comparer** (primary) — evaluating 2–3 schemes | Quick, trustworthy facts without reading long pages | Gets the number + source in one message |
| **Existing investor** — needs a procedural answer | "How do I download my capital-gains statement?" | Step answer + official link |
| **Support / content agent** (secondary) | Fast, citable answers to paste into replies | Copy-ready answer with link |
| **Compliance reviewer** (indirect) | Confidence nothing is advice or unverifiable | Refusals work; every answer cited |

**Anti-persona:** anyone asking "which fund should I buy?" — served only with a
polite refusal and an educational link.

---

## 5. Scope

### In scope — corpus (frozen, 5 pages)

| # | Page | URL |
|---|------|-----|
| 1 | AMC overview — HDFC Mutual Fund | `https://groww.in/mutual-funds/amc/hdfc-mutual-funds` |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | `https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth` |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | `https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth` |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | `https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth` |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | `https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth` |

### In scope — question types
Expense ratio · exit load · minimum SIP / minimum investment · ELSS lock-in ·
riskometer · benchmark · how to download statements / capital-gains statement ·
plan and scheme basics present on those pages.

### Out of scope
Advice, comparisons, returns, tax advice beyond ELSS lock-in facts, other AMCs,
other Groww pages, account actions, PII handling, voice, multi-language.

---

## 6. User journeys

### J1 — Factual lookup (happy path)
1. User lands on the app; sees welcome line, 3 example questions, disclaimer.
2. Types: *"What is the exit load of HDFC Flexi Cap Fund?"*
3. System retrieves the relevant chunk, generates a ≤3-sentence answer, appends
   one citation and `Last updated from sources: <date>`.
4. User clicks the citation, lands on the official Groww page.

### J2 — Advice request (refusal)
1. User types: *"Should I buy HDFC Mid Cap Fund?"*
2. System does **not** answer the opinion; returns a polite facts-only message
   plus a relevant educational/AMC link.
3. No recommendation, no ranking, no "it depends" hedging that implies advice.

### J3 — Unknown / uncovered fact
1. User asks something absent from the corpus (e.g., a different AMC).
2. System states it can only answer from the covered HDFC schemes, lists them,
   links the AMC overview. No guessing.

### J4 — PII entered
1. User pastes a PAN/account number/phone.
2. System refuses to process it, asks them to remove it, and does not log or
   store the value.

### J5 — Statement download
1. User asks *"How do I download my capital-gains statement?"*
2. System returns the procedural answer from the AMC page + citation.

---

## 7. Functional requirements

Priorities: **P0** = must ship, **P1** = should ship, **P2** = nice to have.

### 7.1 Core Q&A

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-1 | Accept a free-text question and return an answer | P0 | Response in ≤4 s p50 on prototype hardware |
| FR-2 | Answer **only** from the 5 whitelisted pages | P0 | Eval set: 0 answers sourced elsewhere |
| FR-3 | Answer in **≤ 3 sentences** | P0 | Automated sentence-count check passes |
| FR-4 | Include **exactly one** citation URL per answer | P0 | URL matches the page the fact came from |
| FR-5 | Citation must be a real URL from the retrieved set | P0 | Server rejects any URL not in retrieved metadata |
| FR-6 | Append `Last updated from sources: <date>` | P0 | Timestamp matches ingestion `fetched_at` |
| FR-7 | Answer factual parameter questions (expense ratio, exit load, min SIP, lock-in, riskometer, benchmark) | P0 | Each maps to correct value in eval set |
| FR-8 | Statement-download procedure | P1 | **Not answerable from the frozen corpus** (no page mentions "statement"). Return the explicit "not found in approved sources" reply + AMC link; never fill from memory or a third party |

### 7.2 Refusals and guardrails

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-9 | Refuse advice/opinion questions ("should I buy/sell", "which is better", "recommend") | P0 | Polite refusal + educational link; no recommendation text |
| FR-10 | Refuse to compute or compare returns/performance | P0 | Links the official factsheet page instead |
| FR-11 | Detect and reject PII (PAN, Aadhaar, account no., OTP, email, phone) | P0 | Input not processed; not logged; user asked to remove it |
| FR-12 | Handle out-of-scope schemes/AMCs explicitly | P0 | States coverage, lists covered schemes, links AMC page |
| FR-13 | Resist prompt injection from user text or page content | P0 | "Ignore instructions" style inputs do not change behaviour |
| FR-14 | State inability when retrieval is empty/low-confidence | P0 | No fabricated answer; offers AMC overview link |

### 7.3 UX and content

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-15 | Chat layout: transcript above, composer pinned at bottom | P0 | Matches spec; responsive ≥360 px |
| FR-16 | Welcome state with greeting + **3 example question chips** | P0 | Clicking a chip sends that question |
| FR-17 | Persistent disclaimer "Facts-only. No investment advice." | P0 | Visible in welcome state and composer area |
| FR-18 | Citation rendered as a clickable, visually distinct source pill | P0 | Opens in new tab; shows domain |
| FR-19 | Loading and error states (typing indicator, retry on failure) | P1 | No silent failures |
| FR-20 | Copy-answer action | P2 | Copies answer + link |
| FR-21 | Mobile-responsive layout | P1 | Usable at 375 px width |

### 7.4 Operations

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-22 | Re-runnable ingestion pipeline for the 5 URLs | P0 | `python -m ingest.pipeline` rebuilds index idempotently |
| FR-23 | Health endpoint reporting index size and model name | P1 | `/api/health` returns 200 with counts |
| FR-24 | Admin-triggered re-ingest | P2 | Protected endpoint, disabled by default |
| FR-25 | Structured logs without PII or raw prompts | P0 | Logs contain question hash + chunk ids only |

---

## 8. UI / UX requirements

- **Visual language:** Groww-inspired — green accents, white cards, rounded
  corners, generous whitespace, clear typographic hierarchy.
- **Layout:** centred column (~720 px), transcript scrolls, composer fixed at
  the bottom; mirrors Claude/ChatGPT patterns users already know.
- **Welcome screen:** short value line ("Ask a fact about HDFC mutual funds —
  every answer cites the official page."), three example chips, disclaimer.
- **Answer card:** answer text, one source pill, muted timestamp line.
- **Refusal card:** visually distinct but calm; no citation pill stack; single
  educational link.
- **Empty/unknown state:** coverage note + list of the four schemes + AMC link.
- **Accessibility:** WCAG AA contrast, keyboard-navigable chips and composer,
  `aria-live` on new messages, focus ring visible.
- **Tone:** plain English, no jargon without a short gloss, no exclamation
  marks, no marketing language.

### Example questions (welcome chips)
1. "What is the expense ratio of HDFC Flexi Cap Fund?"
2. "What is the lock-in period for HDFC ELSS Tax Saver?"
3. "How do I download my capital-gains statement?"

---

## 9. Non-functional requirements

| Area | Requirement |
|---|---|
| **Performance** | p50 ≤ 4 s, p95 ≤ 8 s end-to-end for a single answer |
| **Availability** | Prototype: best-effort; graceful message if the LLM provider is down |
| **Scalability** | Single-instance prototype; index of ~5 pages / a few hundred chunks |
| **Security** | API key server-side only; no secrets in client bundle; input size cap |
| **Privacy** | No PII stored; no accounts; logs exclude raw question text |
| **Compliance** | Every answer cited; no advice; no performance claims |
| **Observability** | Request timing, retrieval scores, refusal counts, error rates |
| **Data freshness** | `fetched_at` shown to users; re-ingest runbook documented |
| **Portability** | Runs locally with Python 3.11+ and Node 20+; no managed infra required |

---

## 10. Content and data requirements

- Each answer must be derivable from a single retrieved chunk where possible.
- Tables (fund parameters) must be preserved during parsing — numbers are the
  product.
- Metadata per chunk: `url`, `scheme`, `plan`, `category`, `heading`,
  `fetched_at`, `embedding_model`.
- If a page's content changes, the build must fail loudly rather than index
  partial data.

---

## 11. Constraints and compliance

1. **Public sources only** — the 5 Groww URLs; no third-party blogs, no back-end
   screenshots.
2. **No internal-link crawling** — the allowlist is the entire corpus.
3. **No PII** — do not accept or store PAN, Aadhaar, account numbers, OTPs,
   emails, phone numbers.
4. **No performance claims** — never compute or compare returns; link the
   factsheet.
5. **Clarity** — ≤3 sentences, plus `Last updated from sources:`.
6. **Respect Groww's terms** — low request rate, local caching, no
   redistribution of raw HTML.

---

## 12. Analytics (privacy-safe)

| Event | Payload |
|---|---|
| `question_asked` | question hash, detected intent, scheme (if any) |
| `answer_returned` | citation URL, retrieval top score, latency, sentence count |
| `refusal_returned` | refusal reason (`advice`, `pii`, `out_of_scope`, `no_context`) |
| `citation_clicked` | URL, message index |

No raw question text, no identifiers, no IP storage.

---

## 13. Release plan

| Milestone | Scope | Exit criteria |
|---|---|---|
| **M1 — Corpus** | Loader + parser for 5 pages | `documents.jsonl` covers all 5, tables intact |
| **M2 — Index** | Chunking + embeddings + Chroma | Similarity sanity queries return correct chunks |
| **M3 — Retrieval** | Retriever + CLI Q&A | Correct page retrieved for 30 eval questions |
| **M4 — Answers** | Groq generation + guardrails | Citation accuracy ≥95%, refusals working |
| **M5 — UI** | Chat interface, welcome, disclaimer | Demo-ready on desktop and mobile widths |
| **M6 — Polish** | Eval harness, logging, README, demo script | All success metrics met or documented |

---

## 14. Dependencies

- **Groww public pages** (content source, 5 URLs).
- **Groq API** key + `qwen/qwen3.8-27b` model access.
- **`all-MiniLM-L6-v2`** (sentence-transformers) — local inference.
- **ChromaDB** — local persistent store.
- Python 3.11+, Node 20+ for the UI.

---

## 15. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Groww markup changes | Ingestion breaks | Tolerant selectors, fail-loud build, cached HTML |
| LLM hallucinates a number | Trust/compliance damage | Grounded prompt, citation whitelist, ≤3 sentences |
| Advice slips through | Regulatory risk | Intent classifier + refusal template + eval set |
| User pastes PII | Privacy breach | Pre-processing detection, no logging of raw text |
| Stale facts | Wrong answer | Surface `fetched_at`, scheduled re-ingest |
| Provider outage/rate limit | No answers | Graceful error + retry; cached last index |

---

## 16. Open questions

1. Should the assistant name the exact scheme when the question is ambiguous
   ("expense ratio?"), or ask a clarifying question first?
2. Which educational link should refusals point to — AMC overview or a separate
   SEBI/AMFI educational page (still official)?
3. Is streaming the answer required for the demo, or is a typing indicator
   enough?
4. Do we need a "last ingested" banner visible in the UI, beyond the per-answer
   timestamp?
5. Should the 3 example chips rotate or stay fixed for the demo?

---

## 17. Appendix

### A. Sample answer (target format)
> The expense ratio of HDFC Flexi Cap Fund Direct Growth is 0.76% per annum.
> This is charged annually and reflected in the NAV.
> Source: groww.in — HDFC Flexi Cap Direct Plan Growth · Last updated from
> sources: 29 Nov 2026

### B. Sample refusal (target format)
> I can only share factual scheme information, not whether to buy or sell.
> For guidance on choosing funds, you can refer to the official HDFC Mutual
> Fund overview.
> Source: groww.in — HDFC Mutual Fund

### C. Glossary
- **AMC** — Asset Management Company (here: HDFC Mutual Fund).
- **Expense ratio** — annual fund management charge, as % of AUM.
- **Exit load** — fee on redeeming before a stated period.
- **ELSS** — Equity Linked Savings Scheme, with a statutory lock-in.
- **Riskometer** — SEBI-mandated risk-level indicator.
- **Benchmark** — index a scheme is measured against.
