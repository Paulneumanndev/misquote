"""Does the linked page say what the text claims it says?

For every link in a text, the sentence around it is the claim. misquote fetches
the page and checks the claim's quotations, names and (if numcheck is installed)
figures against that page alone.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Callable

from . import core, sources
from .names import extract_names, fold

_MD_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
_HTML_LINK = re.compile(r"<a\s[^>]*href=[\"'](https?://[^\"']+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
_BARE = re.compile(r"(?<![(\[\"'=])https?://[^\s)\]>\"']+")
_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"”“»«]?\s+(?=[\"„“»«]?[A-ZÄÖÜ0-9])")
VERDICTS = ("supported", "partly", "unsupported", "nothing to check", "unreachable")


@dataclass
class Check:
    kind: str      # "quote", "figure" or "name"
    item: str
    ok: bool
    note: str = ""


@dataclass
class Citation:
    url: str
    line: int
    claim: str
    verdict: str
    checks: list[Check] = field(default_factory=list)
    error: str = ""


@dataclass
class CiteReport:
    citations: list[Citation]

    @property
    def summary(self) -> dict[str, int]:
        return {"links": len(self.citations), **{v: sum(c.verdict == v for c in self.citations) for v in VERDICTS}}

    def failed(self, fail_on: str = "partly") -> bool:
        bad = {"partly": ("partly", "unsupported"), "unsupported": ("unsupported",), "none": ()}[fail_on]
        return any(c.verdict in bad for c in self.citations)

    def to_dict(self) -> dict:
        return {"summary": self.summary, "citations": [asdict(c) for c in self.citations]}


def links(text: str) -> list[tuple[str, int, int]]:
    """(url, start, end) of every link: Markdown, HTML and bare URLs."""
    out, taken = [], []
    for rx, group in ((_MD_LINK, 2), (_HTML_LINK, 1)):
        for m in rx.finditer(text):
            out.append((m.group(group).rstrip(".,;"), m.start(), m.end()))
            taken.append((m.start(), m.end()))
    for m in _BARE.finditer(text):
        if not any(a <= m.start() < b for a, b in taken):
            out.append((m.group(0).rstrip(".,;:"), m.start(), m.end()))
    return sorted(out, key=lambda x: x[1])


def _readable(text: str) -> str:
    text = _MD_LINK.sub(r"\1", text)
    text = _HTML_LINK.sub(r"\2", text)
    text = _BARE.sub("", text)
    return re.sub(r"<[^>]+>", "", text).strip()


def claim_for(text: str, start: int, end: int) -> str:
    """The sentence a link belongs to; the paragraph if the sentence is too short; the paragraph
    before if the link stands on its own."""
    para_start = text.rfind("\n\n", 0, start) + 1
    para_end = text.find("\n\n", end)
    para_end = len(text) if para_end < 0 else para_end
    para = text[para_start:para_end]
    if len(core.words(_readable(para))) < 3:  # a bare link under the paragraph it supports
        prev_end = max(0, para_start - 1)
        prev_start = text.rfind("\n\n", 0, prev_end) + 1
        return _readable(text[prev_start:prev_end])
    offset = start - para_start
    pos = 0
    for part in _SENTENCE_END.split(para):
        idx = para.find(part, pos)
        if idx <= offset < idx + len(part) + 1:
            sentence = _readable(part)
            return sentence if len(core.words(sentence)) >= 6 else _readable(para)
        pos = idx + len(part)
    return _readable(para)


def _figures(claim: str, url: str, page: str) -> list[Check]:
    try:
        import numcheck
    except ImportError:
        return []
    return [Check("figure", r.figure, r.state != "missing", r.state if r.state != "missing" else "not on page")
            for r in numcheck.check(claim, {url: page}).results]


def check_citation(url: str, line: int, claim: str, page: str, min_words: int = core.MIN_WORDS) -> Citation:
    checks: list[Check] = []
    for r in core.check(claim, {url: page}, min_words).results:
        ok = r.state in ("exact", "normalized")
        note = {"exact": "exact", "normalized": "same words", "altered": "altered: " + "; ".join(r.changes),
                "missing": "not on page"}[r.state]
        checks.append(Check("quote", r.quote, ok, note))
    checks += _figures(claim, url, page)
    folded_page = fold(page)
    for name in {n.full: n for n in extract_names(claim) if n.first}.values():
        ok = fold(name.full) in folded_page or fold(name.last) in folded_page
        checks.append(Check("name", name.full, ok, "" if ok else "not on page"))
    checks = list({(c.kind, c.item): c for c in checks}.values())
    good = sum(c.ok for c in checks)
    if not checks:
        verdict = "nothing to check"
    elif good == len(checks):
        verdict = "supported"
    else:
        verdict = "unsupported" if good == 0 else "partly"
    return Citation(url, line, claim, verdict, checks)


def check_links(text: str, min_words: int = core.MIN_WORDS,
                fetch: Callable[[str], str] = sources.load) -> CiteReport:
    """Check every linked page against the sentence that links to it."""
    pages: dict[str, str | Exception] = {}
    out = []
    for url, start, end in links(text):
        line = text.count("\n", 0, start) + 1
        claim = claim_for(text, start, end)
        if url not in pages:
            try:
                pages[url] = fetch(url)
            except Exception as e:  # network errors, HTTP errors, oversized pages
                pages[url] = e
        page = pages[url]
        if isinstance(page, Exception):
            out.append(Citation(url, line, claim, "unreachable", error=str(page)[:200]))
        else:
            out.append(check_citation(url, line, claim, page, min_words))
    return CiteReport(out)
