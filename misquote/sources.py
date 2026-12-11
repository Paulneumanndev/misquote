"""Load source documents from files or URLs as plain text."""
from __future__ import annotations

import html
import re
import ssl
import urllib.request
from pathlib import Path

USER_AGENT = "misquote/0.2 (+https://github.com/Paulneumanndev/misquote)"
MAX_BYTES = 5_000_000


def html_to_text(page: str) -> str:
    page = re.sub(r"(?is)<(script|style|noscript|template)\b.*?</\1>", " ", page)
    page = re.sub(r"(?i)<(br|/p|/div|/li|/h\d|/blockquote)\b[^>]*>", "\n", page)
    return html.unescape(re.sub(r"<[^>]+>", " ", page))


def _context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def fetch(url: str, timeout: float = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout, context=_context()) as resp:
        data = resp.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError(f"{url}: larger than {MAX_BYTES} bytes")
        text = data.decode(resp.headers.get_content_charset() or "utf-8", errors="replace")
        return html_to_text(text) if "html" in (resp.headers.get_content_type() or "") else text


def load(ref: str) -> str:
    if ref.startswith(("http://", "https://")):
        return fetch(ref)
    text = Path(ref).read_text(encoding="utf-8", errors="replace")
    return html_to_text(text) if ref.lower().endswith((".html", ".htm")) else text


def load_all(refs: list[str]) -> dict[str, str]:
    return {ref: load(ref) for ref in refs}
