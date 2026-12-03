from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from ui_styles import CSS

ROOT = Path(__file__).resolve().parent.parent


def test_welcome_identifies_as_fund_buddy_and_shows_examples() -> None:
    app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run()
    rendered_markdown = "\n".join(element.value for element in app.markdown)

    assert "Hi, I&#x27;m your Fund Buddy." in rendered_markdown
    assert "Facts-only. No investment advice." in rendered_markdown
    assert app.button(key="example_0").label == "Expense ratio?"
    assert app.button(key="example_1").label == "Minimum SIP?"
    assert app.button(key="example_2").label == "ELSS lock-in?"


def test_chat_bubbles_fit_mobile_width() -> None:
    assert "@media (max-width: 640px), (pointer: coarse)" in CSS
    assert ':has(.ff-row)' in CSS
    assert 'padding-left: 12px !important; padding-right: 12px !important;' in CSS
    assert "max-width: calc(100% - 36px)" in CSS
    assert "flex: 1 1 0;" in CSS
    assert '.st-key-examples [data-testid="stHorizontalBlock"]' in CSS
    assert ".st-key-examples .st-key-example_0" in CSS
    assert 'flex: 0 0 auto !important;' in CSS
    assert ".ff-row { width: 100%; max-width: 100%; min-width: 0; gap: 8px; }" in CSS
    assert "box-sizing: border-box; min-width: 0; overflow-wrap: anywhere;" in CSS


def test_example_bubbles_stay_ten_seconds_then_fade_over_five_seconds() -> None:
    assert CSS.count("animation: example-slot 15.5s ease-in-out both;") == 1
    assert "justify-content: flex-end !important; gap: 8px;" in CSS
    assert "example-slot 30s" not in CSS
    assert "animation-delay: 10.2s" not in CSS
    assert "animation-delay: 20.2s" not in CSS
    assert "67.7% { opacity: 1; visibility: visible; }" in CSS
    assert "100% { opacity: 0; visibility: hidden; }" in CSS


def test_pii_question_is_not_saved_in_streamlit_session() -> None:
    secret = "ABCDE1234F"
    app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run()
    app.text_input(key="ff_input").set_value(f"My PAN is {secret}, what is the expense ratio?")
    app.button(key="send").click().run()

    messages = app.session_state["messages"]
    assert secret not in repr(messages)
    assert all(message.get("role") != "user" for message in messages)
    assert any(message.get("reason") == "pii" for message in messages)
    assert app.session_state.get("pending_question", "") == ""
    assert app.session_state["ff_input"] == ""
