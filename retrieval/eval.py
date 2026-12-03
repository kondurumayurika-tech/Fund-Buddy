"""Small, deterministic retrieval eval set (30 questions).

Each item is (question, approved doc ids that count as a correct page).
Run with: `python -m retrieval.eval`
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

from retrieval.retriever import retrieve

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

AMC = {"HDFC Mutual Fund"}
LARGE = {"HDFC Large Cap Fund"}
FLEXI = {"HDFC Flexi Cap Fund"}
ELSS = {"HDFC ELSS - Tax Saver Fund"}
MID = {"HDFC Mid Cap Fund"}
ANY_SCHEME = LARGE | FLEXI | ELSS | MID
ROOT = Path(__file__).resolve().parent.parent
CORPUS_PATH = ROOT / "config" / "corpus.yaml"


def _id_by_scheme() -> dict[str, str]:
    """Map each covered scheme to its canonical Regular Plan page ID."""
    entries = yaml.safe_load(CORPUS_PATH.read_text(encoding="utf-8"))["corpus"]
    return {
        entry["scheme"]: entry["id"]
        for entry in entries
        if entry.get("plan") == "Regular"
    }


def _id_by_url() -> dict[str, str]:
    """Map each approved source URL to its corpus document ID."""
    entries = yaml.safe_load(CORPUS_PATH.read_text(encoding="utf-8"))["corpus"]
    return {entry["url"]: entry["id"] for entry in entries}

EVAL_QUESTIONS: list[tuple[str, set[str]]] = [
    ("What is the expense ratio of HDFC Large Cap Fund?", LARGE),
    ("Expense ratio of HDFC Flexi Cap Fund?", FLEXI),
    ("What is the expense ratio of HDFC ELSS Tax Saver Fund?", ELSS),
    ("Expense ratio for HDFC Mid Cap Fund", MID),
    ("Minimum SIP for HDFC Large Cap Fund", LARGE),
    ("Minimum SIP for HDFC Flexi Cap Fund", FLEXI),
    ("Minimum SIP for HDFC ELSS Tax Saver Fund", ELSS),
    ("Minimum SIP for HDFC Mid Cap Fund", MID),
    ("Exit load of HDFC Large Cap Fund", LARGE),
    ("Exit load of HDFC Flexi Cap Fund", FLEXI),
    ("Exit load of HDFC ELSS Tax Saver Fund", ELSS),
    ("Exit load of HDFC Mid Cap Fund", MID),
    ("Benchmark of HDFC Large Cap Fund", LARGE),
    ("Benchmark of HDFC Flexi Cap Fund", FLEXI),
    ("Benchmark of HDFC Mid Cap Fund", MID),
    ("ELSS lock-in period", ELSS),
    ("How many years is the lock-in for HDFC ELSS Tax Saver Fund?", ELSS),
    ("Risk level of HDFC Large Cap Fund", LARGE),
    ("Risk level of HDFC ELSS Tax Saver Fund", ELSS),
    ("Fund size / AUM of HDFC Mid Cap Fund", MID),
    ("Fund size of HDFC Flexi Cap Fund", FLEXI),
    ("NAV of HDFC Large Cap Fund", LARGE),
    ("NAV of HDFC Mid Cap Fund", MID),
    ("What is the minimum SIP for HDFC Flexi Cap Direct Plan?", FLEXI),
    ("Tell me about HDFC Large Cap Direct Growth", LARGE),
    ("Tell me about HDFC Mid Cap Fund", MID),
    ("How many schemes does HDFC Mutual Fund have?", AMC),
    ("Age of HDFC AMC", AMC),
    ("AUM of HDFC Mutual Fund", AMC),
    ("Expense ratios of HDFC funds", ANY_SCHEME),
]


def run_eval(*, top_n: int = 6, verbose: bool = False) -> float:
    correct = 0
    failures: list[str] = []

    for question, expected in EVAL_QUESTIONS:
        hits = retrieve(question, top_n=top_n)
        found = {hit.scheme for hit in hits}
        if found & expected:
            correct += 1
        else:
            failures.append(question)
            if verbose:
                print(f"MISS: {question} -> {found or 'no hits'}")

    rate = correct / len(EVAL_QUESTIONS)
    print(f"retrieval eval: {correct}/{len(EVAL_QUESTIONS)} correct ({rate:.0%})")
    if failures and verbose:
        print("misses:")
        for question in failures:
            print(f"  - {question}")
    return rate


def main() -> int:
    run_eval(verbose=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
