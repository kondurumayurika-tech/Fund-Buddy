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
    assert "HDFC Large Cap Fund" in app.button(key="example_0").label
    assert "HDFC ELSS Tax Saver Fund" in app.button(key="example_1").label


def test_chat_bubbles_fit_mobile_width() -> None:
    assert "@media (max-width: 640px), (pointer: coarse)" in CSS
    assert ':has(.ff-row)' in CSS
    assert 'padding-left: 12px !important; padding-right: 12px !important;' in CSS
    assert "max-width: calc(100% - 36px)" in CSS
    assert "flex: 1 1 0;" in CSS
    assert ".ff-row.ff-user-row { justify-content: flex-start; }" in CSS
    assert "max-width: 100%;" in CSS
    assert ".ff-row { width: 100%; max-width: 100%; min-width: 0; gap: 8px; }" in CSS
    assert "box-sizing: border-box; min-width: 0; overflow-wrap: anywhere;" in CSS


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
