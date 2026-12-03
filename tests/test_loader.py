"""Phase 0 / Phase 1 tests - all offline, driven by cached HTML."""

from __future__ import annotations

import json
import re
from urllib.parse import urlparse

import pytest
import yaml
from bs4 import BeautifulSoup

from ingest.loader import (
    CONFIG_PATH,
    ROOT,
    Document,
    _table_to_text,
    assert_facts,
    fetch_html,
    load_label_map,
    parse_document,
)

RAW = ROOT / "artifacts" / "raw"
DOCS = ROOT / "artifacts" / "processed" / "documents.jsonl"


def corpus() -> list[dict]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))["corpus"]


def documents() -> list[dict]:
    if not DOCS.exists():
        pytest.skip("run `python -m ingest.pipeline` first")
    rows = DOCS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in rows if line.strip()]


def scheme_docs() -> list[dict]:
    scheme_categories = {"Large Cap", "Flexi Cap", "ELSS", "Mid Cap"}
    return [doc for doc in documents() if doc["category"] in scheme_categories]


def test_corpus_has_25_official_pages_and_four_schemes() -> None:
    entries = corpus()
    assert len(entries) == 25
    assert len({entry["id"] for entry in entries}) == 25
    for entry in entries:
        assert entry["url"].startswith("https://")
        assert entry["scheme"]
        assert urlparse(entry["url"]).hostname in {
            "www.hdfcfund.com",
            "hdfcfund.com",
            "investor.sebi.gov.in",
            "www.sebi.gov.in",
            "sebi.gov.in",
            "www.amfiindia.com",
            "amfiindia.com",
        }
    assert {entry["category"] for entry in entries} == {
        "AMC", "Reference", "Large Cap", "Flexi Cap", "ELSS", "Mid Cap"
    }
    scheme_categories = {"Large Cap", "Flexi Cap", "ELSS", "Mid Cap"}
    assert {
        entry["scheme"]
        for entry in entries
        if entry["category"] in scheme_categories
    } == {
        "HDFC Large Cap Fund",
        "HDFC Flexi Cap Fund",
        "HDFC ELSS - Tax Saver Fund",
        "HDFC Mid Cap Fund",
    }


def test_no_duplicate_urls() -> None:
    urls = [entry["url"] for entry in corpus()]
    assert len(urls) == len(set(urls))


def test_cached_html_keeps_its_original_fetch_timestamp(tmp_path) -> None:
    cached_html = tmp_path / "page.html"
    cached_html.write_text("<html>cached</html>", encoding="utf-8")

    assert fetch_html("https://example.test/page", cached_html) == "<html>cached</html>"
    timestamp_path = cached_html.with_suffix(".html.fetched_at")
    recorded_timestamp = timestamp_path.read_text(encoding="utf-8")

    cached_html.write_text("<html>still cached</html>", encoding="utf-8")
    assert fetch_html("https://example.test/page", cached_html) == "<html>still cached</html>"
    assert timestamp_path.read_text(encoding="utf-8") == recorded_timestamp


def test_corpus_uses_snapshot_when_source_fetch_fails(tmp_path, monkeypatch) -> None:
    import ingest.loader as loader

    corpus_path = tmp_path / "corpus.yaml"
    corpus_path.write_text(
        "corpus:\n"
        "  - id: sebi-exit-load\n"
        "    url: https://investor.sebi.gov.in/exit_load.html\n"
        "    page_title: SEBI exit load guide\n"
        "    scheme: HDFC Mutual Fund\n"
        "    plan: null\n"
        "    category: Reference\n",
        encoding="utf-8",
    )
    snapshots_path = tmp_path / "source_snapshots.yaml"
    snapshots_path.write_text(
        'fetched_at: "2026-12-03T00:00:00+05:30"\n'
        "snapshots:\n"
        "  sebi-exit-load: |\n"
        "    SEBI Investor Exit Load\n"
        "    SEBI defines exit load as a fee for redemption before a pre-defined period.\n"
        "    The applicable charge depends on scheme terms and redemption timing.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(loader, "CONFIG_PATH", corpus_path)
    monkeypatch.setattr(loader, "SNAPSHOTS_PATH", snapshots_path)
    monkeypatch.setattr(loader, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(
        loader,
        "fetch_html",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("fetch blocked")),
    )

    documents = loader.load_corpus()

    assert len(documents) == 1
    assert "pre-defined period" in "\n".join(
        section.text for section in documents[0].sections
    )
    assert documents[0].fetched_at == "2026-12-03T00:00:00+05:30"


def test_table_is_flattened_to_label_value() -> None:
    soup = BeautifulSoup("<table><tr><th>Expense ratio</th><td>1.03%</td></tr></table>", "lxml")
    assert _table_to_text(soup.table) == "Expense ratio: 1.03%"


def test_performance_columns_are_dropped() -> None:
    html = "<table><tr><th>Expense ratio</th><th>1Y Returns</th></tr>"
    html += "<tr><td>0.99%</td><td>+10%</td></tr></table>"
    soup = BeautifulSoup(html, "lxml")
    text = _table_to_text(soup.table)
    assert "Expense ratio" in text
    assert "0.99%" in text
    assert "10%" not in text


def test_parse_document_shape() -> None:
    entry = next(item for item in corpus() if item["id"] == "hdfc-large-cap-regular")
    if not (RAW / f"{entry['id']}.html").exists():
        pytest.skip("run `python -m ingest.pipeline` first")
    html = (RAW / f"{entry['id']}.html").read_text(encoding="utf-8")

    document = parse_document(html, entry)

    assert document.id == entry["id"]
    assert document.url == entry["url"]
    assert document.fetched_at.startswith("2026-12-03T")
    assert document.sections
    assert document.char_count > 100
    for section in document.sections:
        assert "<script" not in section.text.lower()
        assert section.kind in {"text", "table", "list", "fact"}


def test_scheme_facts_present() -> None:
    for document in scheme_docs():
        required = {"expense_ratio", "exit_load", "min_sip", "benchmark", "risk_level"}
        assert required <= set(document["facts"]), (
            f"{document['id']} is missing a required fact"
        )
        if document["category"] == "ELSS":
            assert "lock_in" in document["facts"]


def test_fact_values_are_well_formed() -> None:
    for document in scheme_docs():
        facts = document["facts"]
        assert re.fullmatch(r"\d+(\.\d+)?%", facts["expense_ratio"]), document["id"]
        assert "₹" in facts["min_sip"], document["id"]
        assert len(facts["benchmark"]) > 5, document["id"]
        assert facts["exit_load"], document["id"]
        assert "risk" in facts["risk_level"].lower(), document["id"]


def test_noise_and_performance_sections_are_absent() -> None:
    noise = re.compile(r"why invest|compare similar|returns? calculator|fund performance", re.I)
    performance = re.compile(r"annualized returns|would've become|[+-]\s*\d+\.\d+\s*%", re.I)
    for document in documents():
        for section in document["sections"]:
            assert not noise.search(section["heading"]), (document["id"], section["heading"])
            assert not performance.search(section["text"]), (document["id"], section["heading"])
            assert not re.match(r"(?:[a-z]+ )*calculator", section["text"], re.I), (
                document["id"],
                section["heading"],
            )


def test_required_fact_gate_fails_loud() -> None:
    config = load_label_map()
    incomplete = Document(
        id="broken",
        url="",
        page_title="",
        scheme="X",
        plan="Direct",
        category="Large Cap",
        fetched_at="",
        char_count=0,
    )
    with pytest.raises(RuntimeError, match="missing required facts"):
        assert_facts(incomplete, config)
