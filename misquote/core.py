"""Find quotations in a text and check each one against source documents.

A quote ends up in one of four states:

- exact:       the quoted words appear character for character in a source
- normalized:  same words in the same order, but case, punctuation or quote
               marks differ (usually harmless)
- altered:     a close match exists, but words were changed, added or dropped
- missing:     nothing in the sources comes close

Ellipses ("...", "[...]") and editorial brackets ("[the minister]") split a
quote into segments; every segment has to be found, in order, in one source.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import asdict, dataclass, field

MIN_WORDS = 4
ALTERED_AT = 0.75  # similarity from which a near match counts as "altered" rather than "missing"
STATES = ("exact", "normalized", "altered", "missing")

# English “…”, German „…“ and »…«, French «…», straight "…".
_QUOTE_RE = re.compile(
    "“([^“”]+?)”"
    "|„([^“”„]+?)[“”]"
    "|«([^«»]+?)»"
    "|»([^«»]+?)«"
    '|"([^"]+?)"'
)
_GAP_RE = re.compile(r"\s*(?:\[(?:\.\.\.|…)\]|\.\.\.|…|\[[^\]]*\])\s*")
_SINGLE = str.maketrans({"‘": "'", "’": "'", "´": "'", "`": "'", "‚": "'",
                         "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
                         "–": "-", "—": "-", " ": " "})


@dataclass
class Quote:
    text: str
    line: int
    start: int = -1  # character offsets of the quote in the text, marks included
    end: int = -1


@dataclass
class Result:
    quote: str
    line: int
    state: str
    source: str | None = None
    similarity: float = 0.0
    closest: str = ""
    changes: list[str] = field(default_factory=list)
    credited_to: str | None = None  # who the text says spoke the quote
    said_by: str | None = None      # speaker of the matching passage in a transcript
    attribution: str | None = None  # "ok", "wrong", or None when it cannot be checked


@dataclass
class Report:
    results: list[Result]

    def count(self, state: str) -> int:
        return sum(r.state == state for r in self.results)

    @property
    def summary(self) -> dict[str, int]:
        return {"quotes": len(self.results), **{s: self.count(s) for s in STATES},
                "misattributed": sum(r.attribution == "wrong" for r in self.results)}

    def failed(self, fail_on: str = "altered") -> bool:
        """fail_on: 'altered' fails on altered or missing, 'missing' only on missing, 'none' never."""
        bad = {"altered": ("altered", "missing"), "missing": ("missing",), "none": ()}[fail_on]
        return any(r.state in bad or (fail_on != "none" and r.attribution == "wrong") for r in self.results)

    def to_dict(self) -> dict:
        return {"summary": self.summary, "results": [asdict(r) for r in self.results]}


_HYPHEN_BREAK = re.compile(r"(\w)-[ \t]*\r?\n\s*(?=[a-zäöüßà-ÿ])")


def dehyphenate(text: str) -> str:
    """Join words split at a line end, as in text extracted from PDFs: "pipe-\\nline" -> "pipeline"."""
    return _HYPHEN_BREAK.sub(r"\1", text)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text).translate(_SINGLE)).strip()


def words(text: str) -> list[str]:
    return re.findall(r"\w+", _plain(text).lower())


def extract(text: str, min_words: int = MIN_WORDS) -> list[Quote]:
    """Quotations in a text: inline quote marks (English, German, French styles) and Markdown blockquotes."""
    found: list[Quote] = []
    for m in _QUOTE_RE.finditer(text):
        inner = next(g for g in m.groups() if g is not None)
        if len(words(inner)) >= min_words:
            found.append(Quote(inner.strip(), text.count("\n", 0, m.start()) + 1, m.start(), m.end()))
    block, start = [], 0
    for i, line in enumerate(text.splitlines() + [""], 1):
        if line.lstrip().startswith(">"):
            if not block:
                start = i
            block.append(line.lstrip()[1:].strip())
        elif block:
            joined = " ".join(b for b in block if b)
            if len(words(joined)) >= min_words and not any(q.text in joined for q in found if start <= q.line < i):
                found.append(Quote(joined, start))
            block = []
    return sorted(found, key=lambda q: q.line)


def segments(quote: str) -> list[list[str]]:
    return [w for part in _GAP_RE.split(quote) if (w := words(part))]


@dataclass
class Source:
    words: list[str]
    plain: str
    index: dict[str, list[int]]  # word -> positions
    speakers: list[str | None] | None = None  # speaker of each word, for transcripts with speaker labels

    @classmethod
    def of(cls, text: str) -> "Source":
        from .attribution import speaker_turns
        text = dehyphenate(text)
        ws: list[str] = []
        speakers: list[str | None] = []
        turns = speaker_turns(text)
        for speaker, chunk in turns or [(None, text)]:
            w = words(chunk)
            ws.extend(w)
            speakers.extend([speaker] * len(w))
        index: dict[str, list[int]] = {}
        for i, w in enumerate(ws):
            index.setdefault(w, []).append(i)
        return cls(ws, _plain(text), index, speakers if turns else None)


def _find(needle: list[str], src: Source, start: int = 0) -> int:
    n = len(needle)
    for i in src.index.get(needle[0], ()):
        if i >= start and src.words[i:i + n] == needle:
            return i
    return -1


def _closest(needle: list[str], src: Source) -> tuple[float, int, int]:
    """Best fuzzy window for needle in a source: (similarity, start, end). Anchored on rare shared words."""
    hay = src.words
    n = len(needle)
    anchors = sorted({w for w in needle if w in src.index}, key=lambda w: len(src.index[w]))[:3]
    starts: set[int] = set()
    for a in anchors:
        offs = [k for k, w in enumerate(needle) if w == a]
        for i in src.index[a]:
            starts.update(max(0, i - o) for o in offs)
    best = (0.0, 0, 0)
    sm = difflib.SequenceMatcher(autojunk=False)
    sm.set_seq2(needle)
    for s in sorted(starts):
        for size in {n, max(1, n - n // 5), n + n // 5 + 1}:
            window = hay[s:s + size]
            sm.set_seq1(window)
            if sm.real_quick_ratio() <= best[0] or sm.quick_ratio() <= best[0]:
                continue
            r = sm.ratio()
            if r > best[0]:
                best = (r, s, s + len(window))
    # Fit the edges: a dropped word makes the source passage a little longer than the quote.
    _, s0, e0 = best
    for s in range(max(0, s0 - 3), s0 + 4):
        for e in range(max(s + 1, e0 - 3), min(len(hay), e0 + 3) + 1):
            sm.set_seq1(hay[s:e])
            if sm.quick_ratio() > best[0] and (r := sm.ratio()) > best[0]:
                best = (r, s, e)
    return best


def _changes(source: list[str], quote: list[str]) -> list[str]:
    out = []
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(a=source, b=quote, autojunk=False).get_opcodes():
        if op == "replace":
            out.append(f'"{" ".join(source[a1:a2])}" became "{" ".join(quote[b1:b2])}"')
        elif op == "delete":
            out.append(f'dropped "{" ".join(source[a1:a2])}"')
        elif op == "insert":
            out.append(f'added "{" ".join(quote[b1:b2])}"')
    return out


def check_quote(quote: Quote, sources: dict[str, "Source | str"]) -> Result:
    segs = segments(quote.text)
    if not segs:
        return Result(quote.text, quote.line, "missing")
    # Punctuation at the edges of a quote is house style ("this year," said ...), not part of the wording.
    plain_q = [_plain(p).strip(" .,;:!?'\"-") for p in _GAP_RE.split(quote.text) if words(p)]
    best = Result(quote.text, quote.line, "missing")
    for name, src in sources.items():
        if isinstance(src, str):
            src = Source.of(src)
        hay, plain_src = src.words, src.plain
        pos, ok, first = 0, True, -1
        for seg in segs:
            i = _find(seg, src, pos)
            if i < 0:
                ok = False
                break
            first = i if first < 0 else first
            pos = i + len(seg)
        if ok:
            # A capital at the start of a quote may be lowered to fit the sentence, and vice versa.
            state = "exact" if all(p in plain_src or p[:1].swapcase() + p[1:] in plain_src for p in plain_q) else "normalized"
            return Result(quote.text, quote.line, state, name, 1.0,
                          said_by=src.speakers[first] if src.speakers else None)
        # Near match: compare the quote as a whole (gaps removed) with the best window.
        flat = [w for s in segs for w in s]
        r, a, b = _closest(flat, src)
        if r > best.similarity:
            best = Result(quote.text, quote.line, "missing", name, round(r, 3),
                          " ".join(hay[a:b]), _changes(hay[a:b], flat),
                          said_by=src.speakers[a] if src.speakers and a < len(src.speakers) else None)
    if best.similarity >= ALTERED_AT:
        best.state = "altered"
    else:
        best.changes = []
        if best.similarity < 0.5:  # too far off to be worth showing
            best.closest = ""
    return best


def check(text: str, sources: dict[str, str], min_words: int = MIN_WORDS) -> Report:
    """Check every quotation in text against sources ({name: text})."""
    from .attribution import attribute
    prepared = {name: Source.of(t) for name, t in sources.items()}
    results = []
    for q in extract(text, min_words):
        r = check_quote(q, prepared)
        attribute(r, q, text)
        results.append(r)
    return Report(results)
