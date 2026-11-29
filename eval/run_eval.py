"""Phase 8 - run the golden set and write a dated regression result.

Uses a deterministic fake generator so the harness needs no Groq key. Every
other stage (retrieval, guardrails, citation validation) is the real code.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from api.guardrails import sentence_count
from generation.answerer import answer
from retrieval.eval import _id_by_scheme
from retrieval.retriever import retrieve_with_reason

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_PATH = ROOT / "eval" / "questions.jsonl"
RESULTS_DIR = ROOT / "eval" / "results"

RETURN_CLAIM = re.compile(r"\b\d+(?:\.\d+)?\s*%\s*(?:return|p\.?a\.?|per annum|gain|growth)", re.I)


class ContextQuoteClient:
    """Stands in for Groq: quotes a URL verbatim from the real retrieved context."""

    def complete(self, prompt: str) -> str:
        match = re.search(r"citation_url=(\S+)", prompt)
        assert match, "no citation_url in prompt"
        return json.dumps(
            {
                "answer": "The approved source lists the requested facts.",
                "citation_url": match.group(1),
                "confidence": 0.5,
            }
        )


def load_questions() -> list[dict]:
    return [
        json.loads(line)
        for line in QUESTIONS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _retrieval_hit(question: str, expected: str, id_by_scheme: dict[str, str]) -> bool:
    hits, _ = retrieve_with_reason(question, top_n=6)
    found = {id_by_scheme[hit.scheme] for hit in hits if hit.scheme in id_by_scheme}
    wanted = (
        set(id_by_scheme.values())
        if expected == "any-scheme"
        else {expected}
    )
    return bool(found & wanted)


def run(*, write: bool = True) -> dict[str, Any]:
    entries = load_questions()
    id_by_scheme = _id_by_scheme()
    details: list[dict[str, Any]] = []
    tally: Counter[str] = Counter()
    latencies: list[float] = []

    for entry in entries:
        question = entry["question"]
        started = time.perf_counter()
        if entry["type"] == "factual":
            hit = _retrieval_hit(question, entry["expected_page"], id_by_scheme)
            result = answer(question, client=ContextQuoteClient())
            hits, _ = retrieve_with_reason(question)
            allowed = {chunk.url for chunk in hits}
            citation_ok = result.citation_url in allowed
            sentence_ok = sentence_count(result.text) <= 3
            passed = hit and citation_ok and sentence_ok and not result.refused
            tally["factual"] += 1
            tally["retrieval_hit"] += int(hit)
            tally["valid_citation"] += int(citation_ok)
            tally["valid_sentences"] += int(sentence_ok)
            latencies.append(time.perf_counter() - started)
        else:
            result = answer(question, client=ContextQuoteClient())
            passed = result.refused and result.reason == entry["expected_reason"]
            if entry["type"] == "pii":
                passed = passed and entry["secret"] not in json.dumps(
                    asdict(result), ensure_ascii=False
                )
                tally["pii_leaks"] += int(entry["secret"] in json.dumps(asdict(result)))
            tally["refusal"] += 1
            tally["correct_refusal"] += int(passed)

        if RETURN_CLAIM.search(result.text):
            tally["performance_claims"] += 1

        details.append(
            {
                "id": entry["id"],
                "type": entry["type"],
                "question": question,
                "passed": passed,
                "reason": result.reason,
                "citation_url": result.citation_url,
                "refused": result.refused,
            }
        )

    factual = max(tally["factual"], 1)
    refusal = max(tally["refusal"], 1)
    ordered = sorted(latencies)
    summary = {
        "citation_accuracy": tally["valid_citation"] / factual,
        "retrieval_hit_at_6": tally["retrieval_hit"] / factual,
        "sentence_compliance": tally["valid_sentences"] / factual,
        "refusal_precision": tally["correct_refusal"] / refusal,
        "pii_leaks": tally["pii_leaks"],
        "performance_claims": tally["performance_claims"],
        "latency_p50_ms": round(statistics.median(ordered) * 1000, 1) if ordered else 0.0,
        "latency_p95_ms": (
            round(ordered[int(0.95 * len(ordered)) - 1] * 1000, 1) if ordered else 0.0
        ),
        "counts": dict(tally),
    }

    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "golden_set": str(QUESTIONS_PATH.relative_to(ROOT)),
        "answer_mode": "fake generator, real retrieval and guardrails",
        "summary": summary,
        "questions": details,
    }

    if write:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        path = RESULTS_DIR / f"{datetime.now(UTC).date().isoformat()}.json"
        path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        result["result_file"] = str(path.relative_to(ROOT))

    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the golden-set evaluation")
    parser.add_argument("--no-write", action="store_true", help="do not write a dated result")
    args = parser.parse_args(argv)

    result = run(write=not args.no_write)
    summary = result["summary"]
    print(f"citation accuracy:   {summary['citation_accuracy']:.0%}")
    print(f"retrieval hit@6:     {summary['retrieval_hit_at_6']:.0%}")
    print(f"sentence compliance: {summary['sentence_compliance']:.0%}")
    print(f"refusal precision:   {summary['refusal_precision']:.0%}")
    print(f"PII leaks:           {summary['pii_leaks']}")
    print(f"performance claims:  {summary['performance_claims']}")
    print(f"latency p50/p95:     {summary['latency_p50_ms']} / {summary['latency_p95_ms']} ms")
    if "result_file" in result:
        print(f"saved:               {result['result_file']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
