"""Streamlit UI for Fund Buddy.

UI only: every answer still comes from the existing answer() function.
Run: streamlit run streamlit_app.py
"""

from __future__ import annotations

import base64
import html
import os
from pathlib import Path

import streamlit as st
import yaml
from dotenv import load_dotenv

from api.guardrails import AMC_URL, classify
from envconfig import load_env
from generation.answerer import answer
from ui_styles import CSS

ROOT = Path(__file__).resolve().parent
AMC = "HDFC Mutual Fund"
AMFI_URL = "https://www.amfiindia.com/investor-corner"
SOURCE_URL = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"
SHIELD_SVG = (
    '<svg width="16" height="18" viewBox="0 0 16 18" aria-hidden="true">'
    '<path d="M8 1 15 4v5c0 4-3 7-7 8-4-1-7-4-7-8V4L8 1Z" fill="#00B386"/>'
    "</svg>"
)
ARROW_SVG = (
    '<svg width="90" height="62" viewBox="0 0 90 62" aria-hidden="true">'
    '<path class="arrow-line" d="M10 6 C62 0, 76 26, 46 50" fill="none" '
    'stroke="#2E6B3F" stroke-width="3" stroke-linecap="round"/>'
    '<path class="arrow-line" d="M34 42 L46 52 L58 44" fill="none" '
    'stroke="#2E6B3F" stroke-width="3" stroke-linecap="round" '
    'stroke-linejoin="round"/>'
    "</svg>"
)

# Streamlit Secrets win in the cloud; .env is only a local fallback.
try:
    secret_key = st.secrets["GROQ_API_KEY"]
except Exception:
    secret_key = ""  # No secrets file locally is fine.
if secret_key:
    os.environ["GROQ_API_KEY"] = str(secret_key)
else:
    load_env()
    if not os.getenv("GROQ_API_KEY"):
        # This UI lives in a copy of the project; the key stays in the original.
        load_dotenv(ROOT.parent / ".env", override=False)

st.set_page_config(page_title="Fund Buddy", page_icon="🌱", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

SPROUT = ROOT / "assets" / "sprout.svg"
SPROUT_URI = base64.b64encode(SPROUT.read_bytes()).decode("ascii")

# Questions follow the selected AMC, so no example names another AMC.
BRAND = AMC.split()[0]  # "HDFC" from "HDFC Mutual Fund"
SCHEME_CHIPS = {
    "Large Cap": f"What is the expense ratio of {BRAND} Large Cap Fund?",
    "Flexi Cap": f"What is the expense ratio of {BRAND} Flexi Cap Fund?",
    "ELSS Tax Saver": f"What is the lock-in period for {BRAND} ELSS Tax Saver Fund?",
    "Mid Cap": f"What is the expense ratio of {BRAND} Mid Cap Fund?",
}
EXAMPLES = [
    SCHEME_CHIPS["Large Cap"],
    f"What is the minimum SIP for {BRAND} ELSS Tax Saver Fund?",
    SCHEME_CHIPS["ELSS Tax Saver"],
]
EXAMPLE_LABELS = ["Expense ratio?", "Minimum SIP?", "ELSS lock-in?"]


@st.cache_data
def load_corpus() -> list[dict]:
    """Read the frozen allowlist only to show the source count."""
    data = yaml.safe_load((ROOT / "config" / "corpus.yaml").read_text(encoding="utf-8"))
    return data["corpus"]


def esc(text: object) -> str:
    """Escape text before it goes into HTML."""
    return html.escape(str(text or ""), quote=True)


def reset_chat() -> None:
    """Clear the chat when the AMC button is pressed."""
    st.session_state.messages = []
    st.session_state.pending_question = ""
    st.session_state.pending_pii = False
    st.session_state.selected_scheme = ""


def send_clicked() -> None:
    """Send button callback: queues the typed question and clears the box."""
    question = st.session_state.ff_input.strip()
    if question:
        if classify(question).kind == "pii":
            # Keep only a boolean marker; never put a PII-bearing prompt in
            # session history or the pending-question slot.
            st.session_state.pending_pii = True
            st.session_state.pending_question = ""
        else:
            st.session_state.pending_question = question
    st.session_state.ff_input = ""


def followups_for(question: str) -> list[str]:
    """Two safe follow-ups about the scheme the user just asked about."""
    lower = question.lower()
    for scheme in (
        "HDFC Large Cap Fund",
        "HDFC Flexi Cap Fund",
        "HDFC ELSS Tax Saver Fund",
        "HDFC Mid Cap Fund",
    ):
        if scheme.lower() in lower:
            return [
                f"What is the exit load of {scheme}?",
                f"What is the minimum SIP for {scheme}?",
            ]
    return EXAMPLES[:2]


def submit_question(question: str, scheme: str | None = None) -> None:
    """Send one question to the existing assistant and store the result."""
    question = question.strip()
    if not question:
        return

    if classify(question).kind == "pii":
        st.session_state.messages.append(
            {
                "role": "refusal",
                "text": (
                    "I can't process personal or account details. Please remove them "
                    "and ask a general fund-facts question."
                ),
                "citation_url": AMC_URL,
                "reason": "pii",
                "followups": [],
            }
        )
        return

    if scheme:
        st.session_state.selected_scheme = scheme
    st.session_state.messages.append({"role": "user", "text": question})
    try:
        result = answer(question)
    except Exception:
        st.session_state.messages.append(
            {
                "role": "not_found",
                "text": "I couldn't reach the answer service. Please try again.",
                "reason": "provider",
                "followups": [],
            }
        )
        return

    lower_text = result.text.lower()
    # Some answers say "could not find" without setting refused=True.
    # The UI still shows them in the neutral grey bubble.
    not_found_phrases = ("could not find", "couldn't find", "not found in the approved")
    if result.refused and result.reason in {"advice", "pii", "performance"}:
        role = "refusal"
    elif result.refused or any(phrase in lower_text for phrase in not_found_phrases):
        role = "not_found"
    else:
        role = "bot"

    st.session_state.messages.append(
        {
            "role": role,
            "text": result.text,
            "citation_url": result.citation_url,
            "last_updated": result.last_updated,
            "source_heading": result.source_heading,
            "reason": result.reason,
            "question": question,
            "followups": followups_for(question),
        }
    )


def avatar(newest: bool) -> str:
    """Sprout picture; it bobs only on the newest bot answer."""
    bob = " bob" if newest else ""
    return (
        f'<img class="ff-avatar{bob}" src="data:image/svg+xml;base64,{SPROUT_URI}" '
        'alt="Sprout the mascot">'
    )


def render_user_bubble(message: dict) -> None:
    """Right-aligned green bubble for the user's question."""
    st.markdown(
        f'<div class="ff-row ff-user-row"><div class="bubble-user">'
        f"{esc(message['text'])}</div></div>",
        unsafe_allow_html=True,
    )


def render_bot_bubble(
    message: dict,
    newest: bool,
    key_prefix: str,
    *,
    show_meta: bool = True,
    show_followups: bool = True,
    welcome: bool = False,
) -> None:
    """White answer bubble with source, timestamp and follow-up chips."""
    meta = ""
    if show_meta:
        heading = esc(message.get("source_heading"))
        url = esc(message.get("citation_url"))
        source = (
            f'<a class="chip-source" href="{url}" target="_blank" '
            f'rel="noopener noreferrer">Source: {heading or "approved page"}</a>'
            if url
            else ""
        )
        updated = ""
        if message.get("last_updated"):
            updated = f'<span class="chip-date">{esc(message["last_updated"])}</span>'
        meta = f'<div class="ff-meta">{source}{updated}</div>'

    bubble_class = "bubble-bot welcome-bubble" if welcome else "bubble-bot"
    st.markdown(
        f'<div class="ff-row">{avatar(newest)}'
        f'<div class="{bubble_class}"><div>{esc(message["text"])}</div>{meta}</div></div>',
        unsafe_allow_html=True,
    )

    if show_followups:
        followups = message.get("followups", [])
        if followups:
            # One horizontal row: label + small follow-up chips.
            with st.container(horizontal=True, wrap=True, gap="small"):
                st.markdown(
                    '<span class="ask-next-label">Ask next:</span>',
                    unsafe_allow_html=True,
                )
                for index, followup in enumerate(followups):
                    if st.button(
                        followup,
                        key=f"{key_prefix}_f{index}",
                        type="tertiary",
                    ):
                        st.session_state.pending_question = followup
                        st.rerun()


def render_refusal_bubble(message: dict, newest: bool) -> None:
    """Soft yellow bubble for advice, PII and performance refusals."""
    st.markdown(
        f'<div class="ff-row">{avatar(newest)}'
        f'<div class="bubble-refusal"><div>{esc(message["text"])}</div>'
        f'<div class="ff-meta"><a class="chip-source" href="{AMFI_URL}" '
        'target="_blank" rel="noopener noreferrer">Learn: AMFI investor education</a>'
        "</div></div></div>",
        unsafe_allow_html=True,
    )


def render_not_found_bubble(message: dict, newest: bool) -> None:
    """Neutral grey bubble when the answer is not in the approved sources."""
    st.markdown(
        f'<div class="ff-row">{avatar(newest)}'
        f'<div class="bubble-notfound">{esc(message["text"])}</div></div>',
        unsafe_allow_html=True,
    )


# Session defaults.
if "messages" not in st.session_state:
    st.session_state.messages = []
if "pending_question" not in st.session_state:
    st.session_state.pending_question = ""
if "pending_pii" not in st.session_state:
    st.session_state.pending_pii = False
if "selected_scheme" not in st.session_state:
    st.session_state.selected_scheme = ""

# A chip sets pending_question, then reruns; this block sends it once.
pending = st.session_state.pop("pending_question", "")
if st.session_state.pop("pending_pii", False):
    st.session_state.messages.append(
        {
            "role": "refusal",
            "text": (
                "I can't process personal or account details. Please remove them "
                "and ask a general fund-facts question."
            ),
            "citation_url": AMC_URL,
            "reason": "pii",
            "followups": [],
        }
    )
if pending:
    submit_question(pending)

corpus = load_corpus()

with st.sidebar:
    sprout_uri = f"data:image/svg+xml;base64,{SPROUT_URI}"
    st.markdown(
        f'<div class="ff-side-head"><img class="ff-side-avatar" src="{sprout_uri}" '
        'alt="Sprout">'
        '<div><div class="ff-side-name">Fund Facts</div>'
        '<div class="ff-side-tag">I do facts, not financial advice</div></div></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="ff-side-label">CHOOSE AN AMC</div>', unsafe_allow_html=True
    )
    st.button(AMC, key="amc_hdfc", on_click=reset_chat)
    st.markdown(
        '<div class="ff-amc-disabled">More AMCs soon</div>', unsafe_allow_html=True
    )
    st.markdown(
        '<div class="ff-side-card">'
        f"{SHIELD_SVG}"
        "<div>Answers come only from the "
        f"{len(corpus)} approved pages. "
        f'<a href="{SOURCE_URL}" target="_blank" rel="noopener noreferrer">'
        "View one source ↗</a></div></div>",
        unsafe_allow_html=True,
    )

st.markdown(
    f'<div class="ff-header"><div><h1>Ask about {AMC}</h1>'
    '<div class="ff-subtitle">Pick a scheme or just type a question</div></div>'
    f'<span class="ff-pill">{len(corpus)} approved sources</span></div>',
    unsafe_allow_html=True,
)

# Scheme chips sit directly under the header, above the chat area.
with st.container(horizontal=True, wrap=True, gap="small"):
    for label, question in SCHEME_CHIPS.items():
        selected = st.session_state.selected_scheme == label
        if st.button(
            label,
            key=f"scheme_{label}",
            type="primary" if selected else "secondary",
        ):
            st.session_state.selected_scheme = label
            st.session_state.pending_question = question
            st.rerun()

if not st.session_state.messages:
    render_bot_bubble(
        {
            "text": (
                f"Hi, I'm your Fund Buddy. I can help with facts about {AMC} schemes, "
                "like expense ratios, minimum SIPs, and exit loads. I don't give "
                "investment advice."
            )
        },
        False,
        "welcome",
        show_meta=False,
        show_followups=False,
        welcome=True,
    )

    # Example questions are real buttons in the keyed examples container.
    with st.container(key="examples"):
        with st.container(key="example1"):
            if st.button(EXAMPLE_LABELS[0], key="example_0", type="secondary"):
                st.session_state.pending_question = EXAMPLES[0]
                st.rerun()
        with st.container(horizontal=True, wrap=True, key="example_row2", gap="small"):
            with st.container(key="example2"):
                if st.button(EXAMPLE_LABELS[1], key="example_1", type="secondary"):
                    st.session_state.pending_question = EXAMPLES[1]
                    st.rerun()
            with st.container(key="example3"):
                if st.button(EXAMPLE_LABELS[2], key="example_2", type="secondary"):
                    st.session_state.pending_question = EXAMPLES[2]
                    st.rerun()

    # Cute arrow above the Send button, empty state only.
    st.markdown(
        '<div class="ff-arrow-row">'
        '<span class="ff-arrow-label">tap a bubble, or type and send!</span>'
        f"{ARROW_SVG}"
        "</div>",
        unsafe_allow_html=True,
    )

# Chat history.
for index, message in enumerate(st.session_state.messages):
    # Sprout bobs only on the newest normal answer bubble.
    newest = index == len(st.session_state.messages) - 1 and message["role"] == "bot"
    role = message["role"]
    if role == "user":
        render_user_bubble(message)
    elif role == "bot":
        render_bot_bubble(message, newest, f"msg{index}")
    elif role == "refusal":
        render_refusal_bubble(message, newest)
    else:
        render_not_found_bubble(message, newest)

# Plain input row: no st.form, so no bordered box.
with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    st.text_input(
        "Ask a fund fact question",
        key="ff_input",
        label_visibility="collapsed",
        placeholder="Try: What is the expense ratio?",
    )
    st.button("Send", key="send", type="primary", on_click=send_clicked)

st.markdown(
    '<div class="ff-note">Facts-only. No investment advice.</div>',
    unsafe_allow_html=True,
)
