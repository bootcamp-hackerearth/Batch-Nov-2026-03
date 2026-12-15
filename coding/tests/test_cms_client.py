"""Unit tests for coding.reference.cms_client with mocked HTTP responses."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from coding.reference.cms_client import (
    CodeSetFetchError,
    download_release_file,
    fetch_cms_release,
)


def test_fetch_cms_release_passes_timeout_and_returns_bytes(monkeypatch) -> None:
    """Verify requests.get is called with explicit timeout and returns content."""
    mock_resp = MagicMock()
    mock_resp.content = b"ICD10-DATA"
    mock_resp.raise_for_status.return_value = None
    calls: list[tuple[str, float]] = []

    def fake_get(url: str, timeout: float) -> MagicMock:
        calls.append((url, timeout))
        return mock_resp

    monkeypatch.setattr(requests, "get", fake_get)
    result = fetch_cms_release("https://example.org/icd10.zip", timeout=12.5)
    assert result == b"ICD10-DATA"
    assert calls == [("https://example.org/icd10.zip", 12.5)]


def test_fetch_cms_release_raises_on_http_error(monkeypatch) -> None:
    """Verify RequestException converts into CodeSetFetchError."""

    def fake_get(url: str, timeout: float) -> MagicMock:
        raise requests.Timeout("timed out")

    monkeypatch.setattr(requests, "get", fake_get)
    with pytest.raises(CodeSetFetchError, match="Failed to download"):
        fetch_cms_release("https://example.org/timeout.zip", timeout=3.0)


def test_download_release_file_writes_with_context_manager(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """Verify download_release_file writes payload to disk cleanly."""
    mock_resp = MagicMock()
    mock_resp.content = b"TABLE5-DATA"
    mock_resp.raise_for_status.return_value = None
    monkeypatch.setattr(requests, "get", lambda url, timeout: mock_resp)

    dest = tmp_path / "nested" / "release.txt"
    written = download_release_file("https://example.org/drg.txt", dest, timeout=5.0)
    assert written == dest
    assert dest.read_bytes() == b"TABLE5-DATA"
