from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent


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
