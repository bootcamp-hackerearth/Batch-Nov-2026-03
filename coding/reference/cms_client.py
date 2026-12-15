"""HTTP client for downloading public CMS/CDC code set releases with timeouts."""

from __future__ import annotations

from pathlib import Path

import requests


class CodeSetFetchError(RuntimeError):
    """Raised when downloading a public code set release fails."""


def fetch_cms_release(url: str, timeout: float = 15.0) -> bytes:
    """Fetch raw release bytes from a public URL using an explicit timeout."""
    if not url or not url.strip():
        raise CodeSetFetchError("Release URL must not be empty.")
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        return response.content
    except requests.RequestException as exc:
        raise CodeSetFetchError(f"Failed to download {url}: {exc}") from exc


def download_release_file(
    url: str,
    dest_path: Path,
    timeout: float = 15.0,
) -> Path:
    """Download a public release file and write it safely to dest_path."""
    payload = fetch_cms_release(url, timeout=timeout)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with dest_path.open("wb") as handle:
        handle.write(payload)
    return dest_path
