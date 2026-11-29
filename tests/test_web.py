"""Phase 7 tests - static UI assets and accessibility markers."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api.main import ROOT, app

client = TestClient(app)
WEB = ROOT / "web"


def test_static_assets_are_served() -> None:
    for path in ("/", "/styles.css", "/app.js"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.text.strip(), path


def test_accessibility_and_footer_markers() -> None:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'aria-live="polite"' in html
    assert 'data-question=' in html
    assert "Facts-only. No investment advice." in html
    assert 'aria-label="Send question"' in html


def test_ui_handles_all_api_states() -> None:
    script = (WEB / "app.js").read_text(encoding="utf-8")
    assert "data.refused" in script
    assert "renderError" in script
    assert "setPending(true)" in script
    assert "sourceLabel" in script
    assert "/api/chat" in script


def test_responsive_and_focus_styles_exist() -> None:
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "@media (max-width: 420px)" in css
    assert ":focus-visible" in css
    assert "prefers-reduced-motion" in css
