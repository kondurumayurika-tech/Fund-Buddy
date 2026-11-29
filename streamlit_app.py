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

# Load .env if present. On Streamlit Cloud, use Secrets instead.
load_env()
if not os.getenv("GROQ_API_KEY"):
    # This UI lives in a copy of the project; the key stays in the original.
    load_dotenv(ROOT.parent / ".env", override=False)
try:
    if "GROQ_API_KEY" in st.secrets:
        os.environ.setdefault("GROQ_API_KEY", str(st.secrets["GROQ_API_KEY"]))
except Exception:
    pass  # No secrets file locally is fine.

st.set_page_config(page_title="Fund Buddy", page_icon="🌱", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

SPROUT = ROOT / "assets" / "sprout.svg"
SPROUT_URI = base64.b64encode(SPROUT.read_bytes()).decode("ascii")

SCHEME_CHIPS = {
    "Large Cap": "What is the expense ratio of HDFC Large Cap Fund?",
    "Flexi Cap": "What is the expense ratio of HDFC Flexi Cap Fund?",
    "ELSS Tax Saver": "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
    "Mid Cap": "What is the expense ratio of HDFC Mid Cap Fund?",
}
EXAMPLES = [
    "What is the expense ratio of HDFC Large Cap Fund?",
    "What is the minimum SIP for HDFC ELSS Tax Saver Fund?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
]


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
    st.session_state.selected_scheme = ""


def send_clicked() -> None:
    """Send button callback: queues the typed question and clears the box."""
    question = st.session_state.ff_input.strip()
    if question:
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

    st.markdown(
        f'<div class="ff-row">{avatar(newest)}'
        f'<div class="bubble-bot"><div>{esc(message["text"])}</div>{meta}</div></div>',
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
if "selected_scheme" not in st.session_state:
    st.session_state.selected_scheme = ""

# A chip sets pending_question, then reruns; this block sends it once.
pending = st.session_state.pop("pending_question", "")
if pending:
    submit_question(pending)

corpus = load_corpus()

with st.sidebar:
    sprout_uri = f"data:image/svg+xml;base64,{SPROUT_URI}"
    st.markdown(
        f'<div class="ff-side-head"><img class="ff-side-avatar" src="{sprout_uri}" '
        'alt="Sprout">'
        '<div><div class="ff-side-name">Fund Facts</div>'
        '<div class="ff-side-tag">Assistant, no advice</div></div></div>',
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

if not st.session_state.messages:
    render_bot_bubble(
        {
            "text": "Hi, I’m Fund Buddy. Ask me a facts-only question about an "
            "HDFC scheme — with one source on every answer."
        },
        False,
        "welcome",
        show_meta=False,
        show_followups=False,
    )
    with st.container(horizontal=True, wrap=True, gap="small"):
        for index, question in enumerate(EXAMPLES):
            if st.button(question, key=f"example_{index}", type="secondary"):
                st.session_state.pending_question = question
                st.rerun()

# Scheme chips: small pills, left aligned, no stretched buttons.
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
        placeholder="Ask a fund fact question...",
    )
    st.button("Send", key="send", type="primary", on_click=send_clicked)

st.markdown(
    '<div class="ff-note">Facts-only. No investment advice.</div>',
    unsafe_allow_html=True,
)
