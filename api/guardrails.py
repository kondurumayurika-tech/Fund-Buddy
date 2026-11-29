"""Safety guardrails applied before and after generation.

Nothing here calls an LLM. Refusals are deterministic so they can be tested
without a Groq key, and PII values are never echoed into logs or reasons.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

AMC_URL = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"
COVERED_SCHEMES = (
    "HDFC Large Cap Fund, HDFC Flexi Cap Fund, HDFC ELSS Tax Saver Fund, "
    "HDFC Mid Cap Fund and HDFC Mutual Fund (AMC overview)"
)

PII_PATTERNS = {
    "pan": re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
    "aadhaar": re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),
    "account": re.compile(r"\b\d{12,18}\b"),
    "otp": re.compile(r"\b(?:otp|one[- ]time password)\b\s*[:\s-]?\s*\d{4,8}\b", re.I),
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "phone": re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"),
}

ADVICE = re.compile(
    r"\b(should i|should we|would you recommend|recommend(?:ed|ation)?|"
    r"buy|sell|invest now|better investment|good investment|best fund|"
    r"which fund is best|guarantee(?:d)?|predict|will give returns?)\b",
    re.I,
)

PERFORMANCE = re.compile(
    r"\b(returns?|performance|historical|cagr|annualized|annualised|"
    r"best performing|outperform|past returns?)\b",
    re.I,
)

STATEMENT = re.compile(r"\bstatement\b", re.I)

UNGROUNDED_RETURN = re.compile(
    r"\b\d+(?:\.\d+)?\s*%\s*(?:return|p\.?a\.?|per annum|gain|growth)",
    re.I,
)


@dataclass(frozen=True)
class Classification:
    kind: str  # ok | pii | advice | performance | statement
    message: str = ""


def detect_pii(text: str) -> str:
    """Return only the PII *category*, never the matched value."""
    for name, pattern in PII_PATTERNS.items():
        if pattern.search(text):
            return name
    return ""


def classify(question: str) -> Classification:
    category = detect_pii(question)
    if category:
        return Classification(
            "pii",
            f"I can't process {category} or other personal/account details. "
            "Please remove them and ask a general fund-facts question.",
        )

    if ADVICE.search(question):
        return Classification(
            "advice",
            "I can't give investment advice or recommendations. "
            "I can share factual scheme details from the approved sources.",
        )

    if PERFORMANCE.search(question):
        return Classification(
            "performance",
            "I don't provide return figures, performance comparisons or calculations. "
            "The approved sources cover static scheme facts such as expense ratio, "
            "exit load and minimum SIP.",
        )

    if STATEMENT.search(question):
        return Classification(
            "statement",
            "I couldn't find that in the approved sources. The approved pages cover "
            "scheme facts (expense ratio, exit load, minimum SIP, benchmark and "
            "lock-in) but not statement downloads.",
        )

    return Classification("ok")


def out_of_scope_answer() -> Classification:
    return Classification(
        "out_of_scope",
        f"That scheme isn't in the approved corpus. I can answer about {COVERED_SCHEMES}.",
    )


def sentence_count(text: str) -> int:
    return len([part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part])


def numbers_not_in_context(text: str, context: str) -> list[str]:
    """Catch invented figures: every number in the answer must exist in context."""
    normalized_context = re.sub(r"[,\s]", "", context)
    misses = []
    for token in re.findall(r"₹?\d[\d,.]*(?:%|\s?Cr)?", text):
        normalized = re.sub(r"[,\s]", "", token)
        if normalized not in normalized_context:
            misses.append(token)
    return misses


def post_checks(answer: str, citation_url: str, allowed_urls: set[str], context: str) -> str:
    """Return a failure reason, or '' when the answer is safe to return."""
    answer = (answer or "").strip()
    if not answer:
        return "empty_answer"
    if sentence_count(answer) > 3:
        return "too_many_sentences"
    if not citation_url or citation_url not in allowed_urls:
        return "invalid_citation"
    if ADVICE.search(answer):
        return "advice_in_answer"
    if UNGROUNDED_RETURN.search(answer):
        return "computed_return"
    if numbers_not_in_context(answer, context):
        return "ungrounded_number"
    return ""
