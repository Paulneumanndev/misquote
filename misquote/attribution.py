"""Who said it: speaker turns in transcripts, and the person a text credits with a quote."""
from __future__ import annotations

import re

from .names import fold, is_pronoun

# "ANNA WEBER: ...", "Weber: ...", "[00:12:03] Weber: ...", "Q: ..."
_LABEL = re.compile(
    r"^\s*(?:[\[(]?\d{1,2}:\d{2}(?::\d{2})?[\])]?\s*)?"
    r"(?P<name>[A-ZÄÖÜ][\w.'’\- ]{0,40}?)\s*:\s+(?P<rest>\S.*)$"
)
_NOT_SPEAKERS = {"note", "source", "sources", "update", "correction", "editor's note", "tags", "date",
                 "anmerkung", "quelle", "hinweis", "korrektur", "stand", "http", "https"}

# A full stop inside a name only after an initial or a title, so "said Weber. Some" ends at Weber.
_NAME = (r"(?:(?:[A-ZÄÖÜ]\.|(?:Dr|Prof|Mr|Mrs|Ms|Sen|Rep|Gov|Gen|St)\.|[A-ZÄÖÜ][\w'’\-]*)\s+){0,3}"
         r"[A-ZÄÖÜ][\w'’\-]+")
_VERB = (r"(?:said|says|told|added|explained|stated|warned|argued|insisted|wrote|replied|recalled|noted|"
         r"sagte|sagt|erklärte|erklärt|betonte|betont|meinte|meint|schrieb|warnte|ergänzte|fügte|so)")
_AFTER = [re.compile(rf"^{_VERB}\s+(?P<name>{_NAME})"), re.compile(rf"^(?P<name>{_NAME})\s+{_VERB}\b")]
_BEFORE = [re.compile(rf"(?P<name>{_NAME})\s+{_VERB}\s*[:,]?\s*$"),
           re.compile(rf"(?i:according to|laut)\s+(?P<name>{_NAME})\s*[:,]?\s*$")]
_LEADING = re.compile(r"^[\s,.;:!?–—\-]*")


def speaker_turns(text: str) -> list[tuple[str | None, str]]:
    """Split a transcript into (speaker, text) turns. Empty if the text has no speaker labels."""
    turns: list[tuple[str | None, str]] = []
    speaker, chunk, labelled = None, [], 0
    for line in text.splitlines():
        m = _LABEL.match(line)
        if m and len(m["name"].split()) <= 5 and m["name"].strip().lower() not in _NOT_SPEAKERS:
            if chunk:
                turns.append((speaker, "\n".join(chunk)))
            speaker, chunk = m["name"].strip(), [m["rest"]]
            labelled += 1
        else:
            chunk.append(line)
    if chunk:
        turns.append((speaker, "\n".join(chunk)))
    return turns if labelled >= 2 else []


def _clean(name: str) -> str | None:
    tokens = name.split()
    while tokens and is_pronoun(tokens[0]):
        tokens.pop(0)
    return " ".join(tokens) or None


def credited(text: str, start: int, end: int) -> str | None:
    """The person a text names as the speaker of the quote at text[start:end], if any."""
    after = text[end:end + 120].split("\n", 1)[0]
    after = _LEADING.sub("", after)
    for rx in _AFTER:
        if (m := rx.match(after)) and (name := _clean(m["name"])):
            return name
    before = text[max(0, start - 160):start].rsplit("\n", 1)[-1]
    before = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", before)[-1]
    for rx in _BEFORE:
        if (m := rx.search(before)) and (name := _clean(m["name"])):
            return name
    return None


def same_person(credited_name: str, speaker: str) -> bool:
    """True if any substantial word of the credited name appears in the speaker label, or vice versa."""
    a = {fold(t) for t in re.findall(r"[\w'’\-]+", credited_name) if len(t) > 2}
    b = {fold(t) for t in re.findall(r"[\w'’\-]+", speaker) if len(t) > 2}
    return bool(a & b)


def attribute(result, quote, text: str) -> None:
    """Fill in credited_to, said_by and attribution on a Result."""
    if quote.start < 0:
        return
    result.credited_to = credited(text, quote.start, quote.end)
    if result.credited_to and result.said_by and result.state != "missing":
        result.attribution = "ok" if same_person(result.credited_to, result.said_by) else "wrong"
