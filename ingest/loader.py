"""Stage 1 - LOADING.

Fetch the approved HDFC/SEBI/AMFI pages, strip page chrome, and emit one
normalized document per page to ``artifacts/processed/documents.jsonl``.

Design rules:
- Only URLs in ``config/corpus.yaml`` are ever fetched.
- Raw HTML is cached under ``artifacts/raw/`` so runs are reproducible/offline.
- If any page fails, or a page is missing a required fact, the run fails.
  Partial corpora are never written.

Extraction is structure-agnostic: pages may use dynamic markup and keep
key facts in leaf ``<div>``s, so the walker emits text for *any* block that has
no block-level descendants. Facts are additionally pulled out by label
(``config/labels.yaml``) into a ``facts`` map and a set of ``fact`` sections.
"""

from __future__ import annotations

import argparse
import html as html_module
import json
import logging
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import httpx
import yaml
from bs4 import BeautifulSoup, Tag

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "corpus.yaml"
LABELS_PATH = ROOT / "config" / "labels.yaml"
EXTRACT_PATH = ROOT / "config" / "extract.yaml"
SNAPSHOTS_PATH = ROOT / "config" / "source_snapshots.yaml"
RAW_DIR = ROOT / "artifacts" / "raw"
PROCESSED_DIR = ROOT / "artifacts" / "processed"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)

# Page chrome and interactive widgets that never hold scheme facts.
SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "svg",
        "iframe",
        "form",
        "nav",
        "footer",
        "aside",
        "button",
        "select",
        "input",
        "textarea",
    }
)
HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
BLOCK_TAGS = frozenset(
    {
        "div",
        "p",
        "li",
        "ul",
        "ol",
        "table",
        "dl",
        "dt",
        "dd",
        "section",
        "article",
        "header",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
    }
)

# Sections that are noise or contain performance data we must never answer from.
NOISE_HEADING = re.compile(
    r"why invest|compare similar|returns? calculator|holdings|returns and rankings"
    r"|fund performance|understand terms|view mutual funds from other"
    r"|mutual fund houses|best .*funds|explore all mutual funds"
    r"|start sip|filter funds|invest in direct",
    re.I,
)
NOISE_LINE = re.compile(
    r"^(mutual fund houses|best .*funds|(?:[a-z]+ )*calculator"
    r"|home loan emi|stocks invest|fund performance)",
    re.I,
)
PERFORMANCE = re.compile(
    r"annuali[sz]ed|would've become"
    r"|[+-]\s*[\d.]+\s*%"
    r"|^returns?\b.*₹"
    r"|^\d+\s*years?\s+₹",
    re.I,
)
RETURN_COLUMN = re.compile(
    r"\breturns?\b|cagr|\b(1|3|5|10)\s*y\b|since inception|annualis", re.I
)
DEFINITION_MARKER = re.compile(r"a fee payable|a percentage of your capital", re.I)
RISK_LEVEL = re.compile(r"^(very high|high|moderate|low|very low)(?:\s+risk)?$", re.I)
LOCK_IN = re.compile(r"(\d+)\s*(?:y|yr|yrs|year|years)?\s*lock-?in|lock-?in[^\d]{0,25}(\d+)", re.I)

MAX_FACT_VALUE = 90
MIN_DOC_CHARS = 500
MAX_TABLE_ROWS = 40

log = logging.getLogger("ingest.loader")


@dataclass
class Section:
    """One heading-scoped block of page content."""

    heading: str
    text: str
    kind: str = "text"  # text | table | list | fact


@dataclass
class Document:
    id: str
    url: str
    page_title: str
    scheme: str
    plan: str | None
    category: str
    fetched_at: str
    char_count: int
    facts: dict[str, str] = field(default_factory=dict)
    sections: list[Section] = field(default_factory=list)


# --------------------------------------------------------------------------
# Fetch
# --------------------------------------------------------------------------


def fetch_html(url: str, dest: Path, *, force: bool = False, timeout: float = 20.0) -> str:
    """Return page HTML, using the on-disk cache unless ``force`` is set."""
    fetched_at_path = dest.with_suffix(dest.suffix + ".fetched_at")
    if dest.exists() and not force:
        if not fetched_at_path.exists():
            # Older caches did not persist their fetch time. Preserve their
            # cache-file time instead of claiming they were freshly fetched.
            cached_at = datetime.fromtimestamp(dest.stat().st_mtime, UTC)
            fetched_at_path.write_text(
                cached_at.isoformat(timespec="seconds"), encoding="utf-8"
            )
        log.info("cache hit   %s", dest.name)
        return dest.read_text(encoding="utf-8")

    dest.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"}
    last_error: Exception | None = None

    with httpx.Client(headers=headers, timeout=timeout, follow_redirects=True) as client:
        for attempt in range(1, 4):
            try:
                response = client.get(url)
                snapshot = _snapshot_for(dest.stem)
                page_text_size = len(
                    BeautifulSoup(response.text, "lxml").get_text(" ", strip=True)
                )
                if snapshot and (response.status_code == 403 or page_text_size < 100):
                    page_html = _render_snapshot_html(dest.stem, snapshot)
                    dest.write_text(page_html, encoding="utf-8")
                    fetched_at_path.write_text(snapshot["fetched_at"], encoding="utf-8")
                    reason = (
                        "publisher returned HTTP 403"
                        if response.status_code == 403
                        else "page returned an empty text shell"
                    )
                    log.info("snapshot    %s (%s)", dest.name, reason)
                    return page_html
                response.raise_for_status()
                dest.write_text(response.text, encoding="utf-8")
                fetched_at_path.write_text(
                    datetime.now(UTC).isoformat(timespec="seconds"), encoding="utf-8"
                )
                log.info("fetched     %s (%d bytes)", dest.name, len(response.text))
                return response.text
            except Exception as exc:  # noqa: BLE001 - retry any transport/HTTP error
                last_error = exc
                log.warning("attempt %d/%d failed for %s: %s", attempt, 3, url, exc)
                if attempt < 3:
                    time.sleep(2 * attempt)

    raise RuntimeError(f"could not fetch {url}: {last_error}")


def _snapshot_for(document_id: str) -> dict[str, str] | None:
    """Return a dated, official-page extract for sources that block HTTP clients."""
    if not SNAPSHOTS_PATH.exists():
        return None
    data = yaml.safe_load(SNAPSHOTS_PATH.read_text(encoding="utf-8")) or {}
    content = (data.get("snapshots") or {}).get(document_id)
    if not content:
        return None
    return {"text": str(content), "fetched_at": str(data.get("fetched_at") or "")}


def _render_snapshot_html(document_id: str, snapshot: dict[str, str]) -> str:
    lines = [line.strip() for line in snapshot["text"].splitlines() if line.strip()]
    paragraphs = "".join(f"<p>{html_module.escape(line)}</p>" for line in lines)
    title = html_module.escape(document_id)
    return f"<html><body><main><h1>{title}</h1>{paragraphs}</main></body></html>"


# --------------------------------------------------------------------------
# Cleaning helpers
# --------------------------------------------------------------------------


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _is_performance(text: str) -> bool:
    return bool(PERFORMANCE.search(text))


def _has_block_children(tag: Tag) -> bool:
    return tag.find(list(BLOCK_TAGS)) is not None


def _table_to_text(table: Tag) -> str:
    """Flatten a table to ``Label: Value`` lines, dropping performance columns."""
    rows = table.find_all("tr")
    if not rows or len(rows) > MAX_TABLE_ROWS:
        return ""

    header = [_clean(cell.get_text(" ")) for cell in rows[0].find_all(["th", "td"])]
    drop = {i for i, name in enumerate(header) if RETURN_COLUMN.search(name)}
    if header and len(drop) == len(header):
        return ""

    lines: list[str] = []
    caption = table.find("caption")
    if caption:
        cap = _clean(caption.get_text(" "))
        if cap:
            lines.append(cap)

    for row in rows:
        cells = [_clean(cell.get_text(" ")) for cell in row.find_all(["th", "td"])]
        kept = [cell for index, cell in enumerate(cells) if index not in drop and cell]
        if not kept:
            continue
        if len(kept) == 2:
            lines.append(f"{kept[0]}: {kept[1]}")
        else:
            lines.append(" | ".join(kept))
    return "\n".join(lines)


def _dl_to_text(dl: Tag) -> str:
    pairs = []
    for term in dl.find_all("dt"):
        definition = term.find_next_sibling("dd")
        label = _clean(term.get_text(" "))
        value = _clean(definition.get_text(" ")) if definition else ""
        if label:
            pairs.append(f"{label}: {value}".rstrip(": "))
    return "\n".join(pairs)


# --------------------------------------------------------------------------
# Structural walk
# --------------------------------------------------------------------------


class _Builder:
    """Accumulates text units into heading-scoped sections."""

    def __init__(self) -> None:
        self.sections: list[Section] = []
        self.heading = "Overview"
        self.buffer: list[str] = []
        self.kind = "text"
        self.suppressed = False

    def start_heading(self, text: str) -> None:
        self.flush()
        self.heading = text
        self.suppressed = bool(NOISE_HEADING.search(text))

    def emit(self, text: str, kind: str = "text") -> None:
        if self.suppressed or not text or _is_performance(text) or NOISE_LINE.search(text):
            return
        self.buffer.append(text)
        if kind in ("table", "list"):
            self.kind = kind

    def flush(self) -> None:
        text = "\n".join(self.buffer).strip()
        if text:
            self.sections.append(Section(self.heading, text, self.kind))
        self.buffer = []
        self.kind = "text"


def _walk(node: Tag, builder: _Builder) -> None:
    for child in node.find_all(recursive=False):
        if not isinstance(child, Tag):
            continue
        name = child.name
        if name in SKIP_TAGS:
            continue
        if _is_modal(child):
            continue

        if name in HEADING_TAGS:
            text = _clean(child.get_text(" "))
            if text:
                builder.start_heading(text)
            continue

        if name == "table":
            text = _table_to_text(child)
            if text:
                builder.emit(text, "table")
            continue

        if name == "dl":
            text = _dl_to_text(child)
            if text:
                builder.emit(text, "table")
            continue

        if _has_block_children(child):
            _walk(child, builder)
            continue

        text = _clean(child.get_text(" "))
        if text:
            builder.emit(text, "list" if name == "li" else "text")


def _is_modal(tag: Tag) -> bool:
    classes = " ".join(tag.get("class", []))
    if re.search(r"rodal|modal|popup|dialog|overlay|drawer", classes, re.I):
        return True
    return tag.get("role") in ("dialog", "alertdialog")


def _select_root(soup: BeautifulSoup, page_id: str, overrides: dict) -> Tag:
    page_cfg = (overrides.get("pages") or {}).get(page_id) or {}
    defaults = overrides.get("defaults") or {}
    selector = page_cfg.get("root") or defaults.get("root")

    if selector:
        found = soup.select_one(selector)
        if found is not None:
            return found
        log.warning("%s: root selector %r matched nothing, falling back", page_id, selector)

    for candidate in ("main", "[role=main]", "article"):
        found = soup.select_one(candidate)
        if found is not None:
            return found
    return soup.body or soup


def extract_sections(soup: BeautifulSoup, page_id: str, overrides: dict) -> list[Section]:
    root = _select_root(soup, page_id, overrides)
    builder = _Builder()
    _walk(root, builder)
    builder.flush()

    cleaned: list[Section] = []
    for section in builder.sections:
        seen: list[str] = []
        for line in section.text.splitlines():
            line = line.strip()
            if line and (not seen or seen[-1] != line):
                seen.append(line)
        text = "\n".join(seen).strip()
        if len(text) >= 3:
            cleaned.append(Section(section.heading, text, section.kind))
    return cleaned


# --------------------------------------------------------------------------
# Fact extraction
# --------------------------------------------------------------------------


def load_label_map(path: Path = LABELS_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _build_variant_index(label_config: dict) -> dict[str, tuple[str, str]]:
    """Map lowercase variant -> (canonical field, display label)."""
    index: dict[str, tuple[str, str]] = {}
    for canonical, spec in label_config["fields"].items():
        display = spec["display"]
        for variant in spec["variants"]:
            index[variant.lower()] = (canonical, display)
    return index


def _match_variant(
    text: str, index: dict[str, tuple[str, str]]
) -> tuple[str, str, str] | None:
    """Return (canonical, display, matched_variant) for a label text node."""
    lowered = text.lower().rstrip(":").strip()
    if lowered in index:
        canonical, display = index[lowered]
        return canonical, display, lowered

    for variant, (canonical, display) in index.items():
        if lowered.startswith(variant):
            rest = lowered[len(variant) :]
            if rest[:1] in ("", ":", "-", " ", "(", "i", "o") or rest[:1].isdigit():
                return canonical, display, variant
    return None


def _contains_other_label(value: str, own_variant: str, index: dict) -> bool:
    lowered = value.lower()
    return any(
        re.search(rf"\b{re.escape(variant)}\b", lowered)
        for variant in index
        if variant != own_variant
    )


def _value_candidates(node, variant: str, index: dict) -> list[str]:
    """Plausible values near a label, best-first: node text, containers, sibling."""
    candidates: list[str] = []

    text = _clean(str(node))
    remainder = _strip_label(text, variant)
    if remainder:
        candidates.append(remainder)

    parent = node.parent
    for _ in range(3):
        if parent is None or parent.name in ("body", "html"):
            break
        container_text = _clean(parent.get_text(" "))
        if len(container_text) <= 140:
            remainder = _strip_label(container_text, variant)
            if remainder:
                candidates.append(remainder)
        parent = parent.parent

    sibling = node.parent.find_next_sibling() if node.parent is not None else None
    if sibling is not None:
        sibling_text = _clean(sibling.get_text(" "))
        if sibling_text and len(sibling_text) <= 120:
            candidates.append(sibling_text)

    return [
        value
        for value in candidates
        if _plausible(value, variant) and not _contains_other_label(value, variant, index)
    ]


def _strip_label(text: str, label: str) -> str:
    pattern = re.compile(rf"^{re.escape(label)}\s*[:\-–—]?\s*", re.I)
    remainder = pattern.sub("", text, count=1).strip()
    if remainder.lower() == label.lower():
        return ""
    return remainder


def _plausible(value: str, label: str) -> bool:
    if not value or len(value) > MAX_FACT_VALUE:
        return False
    if value.lower() == label.lower():
        return False
    if DEFINITION_MARKER.search(value):
        return False
    return True


def _clean_exit_load(value: str) -> str:
    cleaned = re.sub(
        r"^\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\s*[-–—]*\s*", "", value
    ).strip()
    cleaned = re.sub(r"^exit load\s*[:\-–—]?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"^of\s+", "", cleaned, flags=re.I)
    return cleaned.strip(" -–—")


def _choose_value(field: str, candidates: list[str]) -> str:
    if field == "exit_load":
        for value in candidates:
            if value.strip().lower().startswith("nil"):
                return "Nil"
        for value in candidates:
            cleaned = _clean_exit_load(value)
            if cleaned:
                return cleaned
        return candidates[0] if candidates else ""
    if field == "nav":
        return max(candidates, key=len)
    if field == "fund_size":
        for value in candidates:
            if "₹" in value or " cr" in value.lower():
                return value
        return candidates[0]
    return candidates[0]


def extract_facts(soup: BeautifulSoup, label_config: dict) -> dict[str, str]:
    index = _build_variant_index(label_config)
    collected: dict[str, list[str]] = {}

    for node in soup.find_all(string=True):
        text = _clean(str(node))
        if not text or len(text) > 200:
            continue

        match = _match_variant(text, index)
        if match is None:
            continue
        canonical, _display, variant = match
        if len(collected.get(canonical, [])) >= 6:
            continue

        values = _value_candidates(node, variant, index)
        if values:
            collected.setdefault(canonical, []).extend(values[:3])

    facts: dict[str, str] = {}
    for fact_name, candidates in collected.items():
        if fact_name == "expense_ratio":
            candidates = [
                value
                for value in candidates
                if re.fullmatch(r"\d+(?:\.\d+)?%?", value.strip())
            ]
        if candidates:
            facts[fact_name] = _choose_value(fact_name, candidates)
    facts = {field: value for field, value in facts.items() if value}

    # Pattern facts that have no stable label on the page.
    for node in soup.find_all(string=True):
        text = _clean(str(node))
        if not text:
            continue
        if "risk_level" not in facts:
            risk = RISK_LEVEL.match(text)
            if risk:
                facts["risk_level"] = risk.group(1).title() + " Risk"
        if "lock_in" not in facts:
            lock = LOCK_IN.search(text)
            if lock and len(text) < 120:
                years = lock.group(1) or lock.group(2)
                if years:
                    facts["lock_in"] = f"{years} years"

    return facts


def fact_sections(facts: dict[str, str], labels: dict[str, str]) -> list[Section]:
    sections = []
    for canonical, value in facts.items():
        display = labels.get(canonical, canonical.replace("_", " ").title())
        sections.append(Section(display, f"{display}: {value}", "fact"))
    return sections


def _labels_for(facts: dict[str, str], label_config: dict) -> dict[str, str]:
    labels = {
        canonical: spec["display"]
        for canonical, spec in label_config["fields"].items()
    }
    labels["risk_level"] = "Risk level"
    labels["lock_in"] = "Lock-in"
    return labels


# --------------------------------------------------------------------------
# Parse
# --------------------------------------------------------------------------


def parse_document(html: str, entry: dict, *, label_config: dict | None = None,
                   overrides: dict | None = None, fetched_at: str | None = None) -> Document:
    label_config = label_config or load_label_map()
    overrides = overrides or {}

    soup = BeautifulSoup(html, "lxml")

    for tag in soup.find_all(SKIP_TAGS):
        tag.decompose()
    for tag in soup.find_all(attrs={"class": re.compile(r"cookie|banner|advert|promo", re.I)}):
        tag.decompose()
    page_overrides = (overrides.get("pages", {}).get(entry["id"], {}) or {})
    for selector in page_overrides.get("drop_selectors", []):
        for tag in soup.select(selector):
            tag.decompose()

    sections = extract_sections(soup, entry["id"], overrides)
    facts = extract_facts(soup, label_config) if entry["category"] != "AMC" else {}
    sections = fact_sections(facts, _labels_for(facts, label_config)) + sections

    char_count = sum(len(section.text) for section in sections)
    if char_count < MIN_DOC_CHARS:
        log.warning(
            "%s: only %d chars extracted; falling back to full body text",
            entry["id"],
            char_count,
        )
        body = soup.body or soup
        preserved_facts = [section for section in sections if section.kind == "fact"]
        if preserved_facts:
            sections = preserved_facts
        else:
            sections = [Section("Overview", _clean(body.get_text("\n")), "text")]
        char_count = sum(len(section.text) for section in sections)

    return Document(
        id=entry["id"],
        url=entry["url"],
        page_title=entry["page_title"],
        scheme=entry["scheme"],
        plan=entry.get("plan"),
        category=entry["category"],
        fetched_at=fetched_at or datetime.now(UTC).isoformat(timespec="seconds"),
        char_count=char_count,
        facts=facts,
        sections=sections,
    )


def required_facts_for(document: Document, label_config: dict) -> list[str]:
    required: list[str] = []
    if document.category in {"Large Cap", "Flexi Cap", "ELSS", "Mid Cap"}:
        required += list(label_config["required"].get("scheme", []))
    required += list(label_config["required"].get(document.category, []))
    return required


def assert_facts(document: Document, label_config: dict) -> None:
    missing = [name for name in required_facts_for(document, label_config)
               if name not in document.facts]
    if missing:
        raise RuntimeError(
            f"{document.id}: extraction is missing required facts: {', '.join(missing)}. "
            "Fix the extractor (or config/extract.yaml) instead of shipping a partial corpus."
        )


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------


def load_corpus(*, force: bool = False) -> list[Document]:
    entries = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))["corpus"]
    label_config = load_label_map()
    overrides = (
        yaml.safe_load(EXTRACT_PATH.read_text(encoding="utf-8"))
        if EXTRACT_PATH.exists()
        else {}
    ) or {}

    documents: list[Document] = []
    for entry in entries:
        destination = RAW_DIR / f"{entry['id']}.html"
        fetched_at_path = destination.with_suffix(destination.suffix + ".fetched_at")
        try:
            html = fetch_html(entry["url"], destination, force=force)
        except RuntimeError:
            snapshot = _snapshot_for(entry["id"])
            if not snapshot:
                raise
            html = _render_snapshot_html(entry["id"], snapshot)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(html, encoding="utf-8")
            fetched_at_path.write_text(snapshot["fetched_at"], encoding="utf-8")
        fetched_at = fetched_at_path.read_text(encoding="utf-8").strip()
        document = parse_document(
            html,
            entry,
            label_config=label_config,
            overrides=overrides,
            fetched_at=fetched_at,
        )
        if document.char_count < 100:
            snapshot = _snapshot_for(entry["id"])
            if snapshot:
                html = _render_snapshot_html(entry["id"], snapshot)
                destination.write_text(html, encoding="utf-8")
                fetched_at = snapshot["fetched_at"]
                fetched_at_path.write_text(fetched_at, encoding="utf-8")
                document = parse_document(
                    html,
                    entry,
                    label_config=label_config,
                    overrides=overrides,
                    fetched_at=fetched_at,
                )
        assert_facts(document, label_config)
        documents.append(document)

    return documents


def write_documents(documents: list[Document], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        for document in documents:
            handle.write(json.dumps(asdict(document), ensure_ascii=False) + "\n")
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 1 - load the Groww corpus")
    parser.add_argument("--force", action="store_true", help="ignore cached HTML")
    parser.add_argument(
        "--out",
        type=Path,
        default=PROCESSED_DIR / "documents.jsonl",
        help="output JSONL path",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")

    try:
        documents = load_corpus(force=args.force)
    except Exception as exc:  # noqa: BLE001
        log.error("loading failed: %s", exc)
        return 1

    out_path = write_documents(documents, args.out)

    print()
    print(f"{'id':<20} {'sections':>8} {'facts':>6} {'chars':>8}  title")
    print("-" * 84)
    for document in documents:
        print(
            f"{document.id:<20} {len(document.sections):>8} {len(document.facts):>6} "
            f"{document.char_count:>8}  {document.page_title}"
        )
    print("-" * 84)
    print(f"{len(documents)} documents -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
