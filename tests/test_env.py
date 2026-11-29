"""Regression test: local .env values must reach os.environ."""

from __future__ import annotations

import os

import pytest

import envconfig


def test_load_env_reads_the_local_file(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / ".env"
    path.write_text("GROQ_API_KEY=test-key-from-file\nGROQ_MODEL=test-model\n", encoding="utf-8")
    monkeypatch.setattr(envconfig, "ENV_PATH", path)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)

    envconfig.load_env()

    assert os.getenv("GROQ_API_KEY") == "test-key-from-file"
    assert os.getenv("GROQ_MODEL") == "test-model"
    assert envconfig.configured() is True


def test_configured_rejects_a_placeholder(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / ".env"
    path.write_text("GROQ_API_KEY=PASTE_YOUR_GROQ_KEY_HERE\n", encoding="utf-8")
    monkeypatch.setattr(envconfig, "ENV_PATH", path)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    assert envconfig.configured() is False
