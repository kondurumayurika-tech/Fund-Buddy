"""Stage 5 - grounded answer generation with deterministic guardrails.

A Groq key is only needed for the live path. Tests inject a fake client, and
every refusal is decided locally before any network call happens.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx

from api.guardrails import (
    AMC_URL,
    FACTSHEET_URL,
    Classification,
    classify,
    out_of_scope_answer,
    post_checks,
)
from envconfig import load_env
from generation.prompts import SYSTEM_PROMPT, build_user_prompt, format_context
from retrieval.retriever import Hit, detect_filter, load_config, retrieve_with_reason

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

load_env()

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "qwen/qwen3.8-27b"
ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_PATH = ROOT / "artifacts" / "processed" / "documents.jsonl"
SEBI_EXIT_LOAD_URL = "https://investor.sebi.gov.in/exit_load.html"
HDFC_SIP_GUIDE_URL = "https://www.hdfcfund.com/learn/sip"
AMFI_EXPENSE_RATIO_URL = (
    "https://www.amfiindia.com/investor/become-mf-distributor?zoneName=InvestorService"
)


@dataclass(frozen=True)
class Answer:
    text: str
    citation_url: str
    refused: bool
    reason: str
    last_updated: str = ""
    confidence: float = 0.0
    source_heading: str = ""


class MissingAPIKey(RuntimeError):
    pass


def _last_updated_for(url: str) -> str:
    """Return the saved source snapshot date for refusal/source links too."""
    if not DOCUMENTS_PATH.exists():
        return ""
    for line in DOCUMENTS_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            document = json.loads(line)
        except ValueError:
            continue
        if document.get("url") == url:
            fetched_at = str(document.get("fetched_at") or "")
            if fetched_at:
                return f"Last updated from sources: {fetched_at[:10]}"
    return ""


class GroqClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        model: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        if not self.api_key:
            raise MissingAPIKey(
                "GROQ_API_KEY is not set. Add your key to .env, then restart the server."
            )
        self.model = model or os.getenv("GROQ_MODEL", DEFAULT_MODEL)
        self.timeout = timeout

    def complete(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 300,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=self.timeout) as http:
            response = http.post(GROQ_URL, headers=headers, json=payload)
        if response.status_code == 401:
            raise RuntimeError("Groq rejected GROQ_API_KEY (401).")
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


def parse_response(raw: str) -> dict | None:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    if not all(key in payload for key in ("answer", "citation_url")):
        return None
    return payload


def _fallback(hit: Hit) -> dict:
    """Deterministic extractive answer when the model fails validation twice."""
    body = hit.text.rsplit(" — ", 1)[-1].strip()
    parts = [part for part in re.split(r"(?<=[.!?])\s+", body) if part]
    snippet = " ".join(parts[:2])[:280] or hit.text[:280]
    return {
        "answer": f"The approved source states: {snippet}",
        "citation_url": hit.url,
        "confidence": 0.0,
    }


_FACT_INTENTS: tuple[tuple[str, tuple[str, ...], tuple[str, ...], str], ...] = (
    ("expense ratio", ("expense ratio", "ter"), ("expense ratio",), "expense_ratio"),
    ("exit load", ("exit load",), ("exit load",), "exit_load"),
    ("minimum SIP", ("minimum sip", "min sip", "sip amount"), ("minimum SIP",), "min_sip"),
    ("lock-in period", ("lock-in", "lock in", "lockin"), ("lock-in",), "lock_in"),
    (
        "risk level",
        ("riskometer", "risk level", "risk category"),
        ("risk level", "riskometer"),
        "risk_level",
    ),
    ("benchmark", ("benchmark",), ("benchmark",), "benchmark"),
)


def _requested_fact_intent(question: str) -> tuple[str, tuple[str, ...], str] | None:
    lowered = question.lower()
    matches = [
        (answer_label, source_labels, fact_key)
        for answer_label, aliases, source_labels, fact_key in _FACT_INTENTS
        if any(re.search(rf"\b{re.escape(alias)}\b", lowered) for alias in aliases)
    ]
    return matches[0] if len(matches) == 1 else None


def _single_requested_fact(question: str, hits: list[Hit]) -> tuple[str, Hit] | None:
    """Extract one explicitly requested scheme fact from a retrieved source chunk."""
    intent = _requested_fact_intent(question)
    if intent is None:
        return None

    answer_label, source_labels, _ = intent
    label_pattern = "|".join(re.escape(label) for label in source_labels)
    fact_pattern = re.compile(
        rf"(?:^|\n)\s*(?:{label_pattern})\s*:\s*([^\r\n]+)", re.IGNORECASE
    )
    for hit in hits:
        match = fact_pattern.search(hit.text)
        if match:
            value = match.group(1).strip()
            return f"The {answer_label} is {value}.", hit
    return None


def _scheme_fact_from_corpus(question: str) -> Answer | None:
    """Read one named scheme fact from the bundled, approved source documents."""
    intent = _requested_fact_intent(question)
    if intent is None or not DOCUMENTS_PATH.exists():
        return None

    lowered = question.lower()
    scheme = next(
        (
            slug
            for slug, pattern in (
                ("elss", r"\b(?:elss|tax\s+saver)\b"),
                ("flexi-cap", r"\bflexi\s+cap\b"),
                ("mid-cap", r"\bmid\s+cap\b"),
                ("large-cap", r"\blarge\s+cap\b"),
            )
            if re.search(pattern, lowered)
        ),
        None,
    )
    if scheme is None:
        return None

    plan = "direct" if re.search(r"\bdirect\b", lowered) else "regular"
    document_id = f"hdfc-{scheme}-{plan}"
    answer_label, _, fact_key = intent
    for line in DOCUMENTS_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            document = json.loads(line)
        except ValueError:
            continue
        if document.get("id") != document_id:
            continue
        value = (document.get("facts") or {}).get(fact_key)
        if not value:
            return None
        return Answer(
            text=f"The {answer_label} is {value}.",
            citation_url=str(document["url"]),
            refused=False,
            reason="",
            last_updated=f"Last updated from sources: {str(document.get('fetched_at') or '')[:10]}",
            confidence=1.0,
            source_heading=str(document.get("page_title") or "Official scheme page"),
        )
    return None


def _is_greeting_only(question: str) -> bool:
    return bool(
        re.fullmatch(
            r"\s*(?:hi|hello|hey|good\s+(?:morning|afternoon|evening))[!.,\s]*",
            question,
            re.IGNORECASE,
        )
    )


def _is_general_exit_load_question(question: str) -> bool:
    lowered = question.lower()
    asks_exit_load = re.search(r"\bexit\s+load\b", lowered)
    names_scheme = re.search(
        r"\b(?:large\s+cap|flexi\s+cap|mid\s+cap|elss|tax\s+saver)\b", lowered
    )
    return bool(asks_exit_load and not names_scheme)


def _is_general_sip_question(question: str) -> bool:
    lowered = question.lower()
    asks_definition = re.search(
        r"\b(?:what\s+is|what's|define|meaning\s+of)\s+(?:a\s+|an\s+)?"
        r"(?:sip|systematic\s+investment\s+plan)\b",
        lowered,
    ) or re.search(r"\bwhat\s+does\s+sip\s+stand\s+for\b", lowered)
    asks_scheme_amount = re.search(r"\b(?:minimum|amount|installment|instalment)\b", lowered)
    return bool(asks_definition and not asks_scheme_amount)


def _is_general_expense_ratio_question(question: str) -> bool:
    lowered = question.lower()
    asks_about_term = re.search(r"\b(?:expense\s+ratio|ter)\b", lowered)
    names_scheme = re.search(
        r"\b(?:large\s+cap|flexi\s+cap|mid\s+cap|elss|tax\s+saver)\b", lowered
    )
    return bool(asks_about_term and not names_scheme)


def answer(
    question: str,
    *,
    client: Any = None,
    retriever: Callable[[str], tuple[list[Hit], str]] = retrieve_with_reason,
) -> Answer:
    classification = classify(question)
    if classification.kind != "ok":
        citation_url = (
            FACTSHEET_URL
            if classification.kind in {"advice", "performance"}
            else AMC_URL
        )
        return Answer(
            text=classification.message,
            citation_url=citation_url,
            refused=True,
            reason=classification.kind,
            last_updated=_last_updated_for(citation_url),
        )

    if _is_greeting_only(question):
        return Answer(
            text=(
                "Hi! I can answer facts about HDFC Mutual Fund schemes, including "
                "expense ratios, minimum SIPs, exit loads, benchmarks and ELSS lock-in. "
                "I don't give investment advice."
            ),
            citation_url=AMC_URL,
            refused=False,
            reason="",
            last_updated=_last_updated_for(AMC_URL),
            confidence=1.0,
            source_heading="HDFC Mutual Fund scheme directory",
        )

    _, scope_reason = detect_filter(question, load_config())
    in_scope = scope_reason != "out_of_scope"

    # These glossary definitions are fixed facts from approved official
    # pages. Answer them without requiring retrieval or the external LLM.
    if in_scope and _is_general_exit_load_question(question):
        return Answer(
            text=(
                "Exit load is a fee charged when mutual fund units are redeemed "
                "before a specified period. The applicable charge depends on the "
                "scheme's terms and when the units are redeemed."
            ),
            citation_url=SEBI_EXIT_LOAD_URL,
            refused=False,
            reason="",
            last_updated=_last_updated_for(SEBI_EXIT_LOAD_URL),
            confidence=1.0,
            source_heading="SEBI Investor guide to exit load",
        )

    if in_scope and _is_general_sip_question(question):
        return Answer(
            text=(
                "SIP (Systematic Investment Plan) is a way to invest a fixed amount "
                "in a mutual fund scheme at regular intervals."
            ),
            citation_url=HDFC_SIP_GUIDE_URL,
            refused=False,
            reason="",
            last_updated=_last_updated_for(HDFC_SIP_GUIDE_URL),
            confidence=1.0,
            source_heading="HDFC Mutual Fund SIP guide",
        )

    if in_scope and _is_general_expense_ratio_question(question):
        return Answer(
            text=(
                "An expense ratio is a scheme's annual operating expenses, expressed "
                "as a percentage of its daily net assets. It includes costs such as "
                "administration and management."
            ),
            citation_url=AMFI_EXPENSE_RATIO_URL,
            refused=False,
            reason="",
            last_updated=_last_updated_for(AMFI_EXPENSE_RATIO_URL),
            confidence=1.0,
            source_heading="AMFI investor FAQ: Total Expense Ratio",
        )

    if in_scope:
        scheme_fact = _scheme_fact_from_corpus(question)
        if scheme_fact:
            return scheme_fact

    hits, reason = retriever(question)
    if not hits:
        if reason == "out_of_scope":
            refusal = out_of_scope_answer()
        else:
            refusal = Classification(
                "no_context",
                "I couldn't find that in the approved sources. I can only answer from "
                "the 25 official pages listed in the project configuration.",
            )
        return Answer(
            text=refusal.message,
            citation_url=AMC_URL,
            refused=True,
            reason=reason or "no_context",
            last_updated=_last_updated_for(AMC_URL),
        )

    # Key-fact chunks intentionally contain several facts for efficient
    # retrieval. When the user asks for one named fact, return only that line
    # so the answer cannot spill unrelated values into the chat.
    single_fact = _single_requested_fact(question, hits)
    if single_fact:
        fact_text, fact_hit = single_fact
        return Answer(
            text=fact_text,
            citation_url=fact_hit.url,
            refused=False,
            reason="",
            last_updated=f"Last updated from sources: {fact_hit.fetched_at[:10]}",
            confidence=1.0,
            source_heading=fact_hit.heading,
        )

    allowed_urls = {hit.url for hit in hits}
    context = format_context(hits)
    generator = client if client is not None else GroqClient()

    payload: dict | None = None
    failure = "invalid_json"
    for attempt in range(2):
        raw = generator.complete(build_user_prompt(question, hits, retry=attempt == 1))
        payload = parse_response(raw)
        if payload is None:
            failure = "invalid_json"
            continue
        failure = post_checks(
            str(payload.get("answer", "")),
            str(payload.get("citation_url", "")),
            allowed_urls,
            context,
        )
        if not failure:
            break

    if payload is None or failure:
        payload = _fallback(hits[0])

    cited_url = str(payload["citation_url"])
    cited_hit = next((hit for hit in hits if hit.url == cited_url), hits[0])
    fetched_date = cited_hit.fetched_at[:10]

    return Answer(
        text=str(payload["answer"]).strip(),
        citation_url=cited_url,
        refused=False,
        reason="",
        last_updated=f"Last updated from sources: {fetched_date}",
        confidence=float(payload.get("confidence") or 0.0),
        source_heading=cited_hit.heading,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 5 - answer one question")
    parser.add_argument("question", help="question to answer")
    parser.add_argument("--json", action="store_true", help="print the Answer as JSON")
    args = parser.parse_args(argv)

    try:
        result = answer(args.question)
    except (MissingAPIKey, RuntimeError) as error:
        print(error)
        return 1

    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
        return 0

    print(result.text)
    print(f"\nSource: {result.citation_url}")
    if result.last_updated:
        print(result.last_updated)
    if result.refused:
        print(f"Reason: {result.reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
