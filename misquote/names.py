"""Names and titles: is a person spelled and titled the way the sources have it?

Capitalised words are not enough to find people (German capitalises every noun),
so a person is only recognised in a context that marks one: a title ("Ministerin
Weber", "Mayor Anna Weber"), an honorific ("Frau Weber", "Mr Smith"), a speech
verb ("Weber said", "sagte Weber") or a transcript speaker label. Once a surname
is known as a person, "First Last" pairs with that surname count too.

Only people the sources mention are judged. A person the sources never mention
is not an error here; it is outside what can be checked.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import asdict, dataclass

_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
_PRONOUNS = {"he", "she", "they", "it", "we", "i", "you", "er", "sie", "es", "wir", "ich", "man", "the", "a", "an",
             "die", "der", "das", "den", "dem", "ein", "eine", "this", "that", "dies", "diese"}
_STOP = _PRONOUNS | {
    "and", "but", "or", "in", "on", "at", "for", "with", "from", "by", "of", "to", "as", "if", "when", "after",
    "before", "since", "while", "according", "und", "aber", "oder", "im", "am", "mit", "von", "für", "nach", "vor",
    "seit", "laut", "bei", "auch", "als", "wenn", "doch", "so", "mr", "mrs", "ms", "dr", "prof", "herr", "frau",
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
    "december", "januar", "februar", "märz", "mai", "juni", "juli", "oktober", "dezember", "monday", "tuesday",
    "wednesday", "thursday", "friday", "saturday", "sunday", "montag", "dienstag", "mittwoch", "donnerstag",
    "freitag", "samstag", "sonntag", "new", "north", "south", "east", "west", "united", "european", "später",
    "dann", "heute", "gestern", "nun", "jetzt", "hier", "dort", "also", "then", "now", "today", "yesterday",
    "regierung", "kabinett", "partei", "familie", "government", "cabinet", "party", "family", "team", "stadt", "city",
    "senat", "senate", "amtsinhaber", "main", "see", "read", "more", "article", "articles", "artikel", "siehe"}
_NOUN_END = re.compile(r"(?:ung|heit|keit|schaft|tion|sion|tät|ismus|ment|nis|tum|ship|ness)$")
_TOKEN = r"[A-ZÄÖÜÀ-Þ][a-zäöüßà-ÿ'’\-]+"
_SP = r"[  ]"
_NAME = rf"{_TOKEN}(?:{_SP}(?:{_TOKEN}|von|van|de|der|den|da|di|du|le|la|al)){{0,3}}"
_PAIR = re.compile(rf"(?<![\w-])({_TOKEN}){_SP}((?:(?:von|van|de|der|den|da|di|du|le|la|al){_SP})?{_TOKEN})(?![\w-])")
TITLE_STEMS = (r"minister|sekretär|secretary|mayor|bürgermeister|präsident|president|kanzler|chancellor|senator|"
               r"governor|direktor|director|professor|sprecher|spokes|vorsitzende|chair|ceo|chef|chief|leiter|head|"
               r"abgeordnete|commissioner|kommissar|richter|judge|general|bischof|bishop|landrat|dezernent")
SPEECH_VERB = (r"(?:said|says|told|added|explained|stated|warned|argued|insisted|wrote|replied|recalled|noted|"
               r"sagte|sagt|erklärte|erklärt|betonte|betont|meinte|meint|schrieb|warnte|ergänzte|fügte)")
_TITLE_WORD = re.compile(rf"(?i)^[\wäöüß\-]*(?:{TITLE_STEMS})[\wäöüß]*$")
_CONTEXTS = [
    re.compile(rf"(?i:(?P<title>\b[\wäöüß\-]*(?:{TITLE_STEMS})[\wäöüß]*)){_SP}+(?:(?:Dr|Prof)\.{_SP}+)?(?P<name>{_NAME})"),
    re.compile(rf"\b(?:Herrn?|Frau|Mr|Mrs|Ms|Dr|Prof)\.?{_SP}+(?P<name>{_NAME})"),
    re.compile(rf"(?P<name>{_NAME}){_SP}+{SPEECH_VERB}\b"),
    re.compile(rf"\b(?:{SPEECH_VERB}|so|(?i:according to|laut)){_SP}+(?P<name>{_NAME})"),
]


def fold(word: str) -> str:
    """Lowercase, German umlauts as ae/oe/ue, accents removed: Müller and Mueller fold the same."""
    w = word.lower().translate(_FOLD)
    return "".join(c for c in unicodedata.normalize("NFKD", w) if not unicodedata.combining(c))


def is_pronoun(word: str) -> bool:
    return word.lower() in _PRONOUNS


_SAME_TITLE = {"chancellor": "kanzler", "president": "präsident", "mayor": "bürgermeister",
               "spokesperson": "sprecher", "spokesman": "sprecher", "spokeswoman": "sprecher", "chair": "vorsitzende",
               "chairman": "vorsitzende", "chairwoman": "vorsitzende", "director": "direktor", "judge": "richter",
               "bishop": "bischof", "commissioner": "kommissar"}


def _norm_title(title: str) -> str:
    t = title.lower()
    if re.search(r"(?<=[a-zäöüß]{4})(?:er|nt|or|ar)(?:in|innen)$", t):  # Ministerin -> minister
        t = re.sub(r"(?:in|innen)$", "", t)
    t = re.sub(r"(?<=[a-zäöüß]{4}(?:er|nt|or|ar))s$", "", t)  # genitive: Finanzministers -> finanzminister
    for en, de in _SAME_TITLE.items():
        if t.endswith(en):
            t = t[: -len(en)] + de
    return t


_ARTICLE = r"(?:der|die|das|den|dem|des|ein|eine|einen|einem|einer|eines|zum|zur|im|vom|beim|the|a|an|this|that|its|their|our)"
_PARTICLES = {"von", "van", "de", "der", "den", "da", "di", "du", "le", "la", "al"}


def _plausible(token: str, nouns: set[str] = frozenset()) -> bool:
    low = token.lower()
    return (len(token) > 1 and low not in _STOP and not _TITLE_WORD.match(token) and token not in nouns
            and not low.endswith(("'s", "’s")) and not (len(token) > 6 and _NOUN_END.search(low)))


def _nouns(text: str) -> set[str]:
    """Capitalised words the text also uses after an article ("die Rolle", "the Alliance"): not first names."""
    return set(re.findall(rf"(?i:\b{_ARTICLE}){_SP}+({_TOKEN})", text))


@dataclass
class Person:
    full: str
    first: str | None
    last: str
    line: int
    title: str | None = None


def _person(tokens: list[str], line: int, title: str | None = None, nouns: set[str] = frozenset()) -> Person | None:
    keep = 3 if len(tokens) >= 3 and tokens[-2] in _PARTICLES else 2  # "First Last" or "First von Last"
    tokens = tokens[-keep:]
    while tokens and (not _plausible(tokens[0], nouns) or tokens[0] in _PARTICLES):
        tokens = tokens[1:]
    if not tokens or not _plausible(tokens[-1]):
        return None
    first = tokens[0] if len(tokens) > 1 else None
    return Person(" ".join(tokens), first, tokens[-1], line, title)


def people(text: str, known_lasts: set[str] = frozenset()) -> list[Person]:
    """People a text marks as people, plus 'First Last' pairs with a surname already known as a person."""
    from .attribution import speaker_turns
    nouns = _nouns(text)
    strong: list[Person] = []   # marked by a title, an honorific, a speaker label, or a full name with a speech verb
    weak: list[Person] = []     # a single word next to a speech verb: "Germany said" is not a person
    for n, rx in enumerate(_CONTEXTS):
        for m in rx.finditer(text):
            title = m.groupdict().get("title")
            if p := _person(m["name"].split(), text.count("\n", 0, m.start()) + 1, title, nouns):
                (strong if n < 2 or p.first else weak).append(p)
    for speaker, _ in speaker_turns(text):
        if speaker and (p := _person(speaker.title().split(), 0)):
            strong.append(p)
    known = {fold(p.last) for p in strong} | set(known_lasts)
    found = strong + [p for p in weak if fold(p.last) in known]
    for m in _PAIR.finditer(text):
        rest = re.sub(r"['’]s$", "", m.group(2))
        first, last = m.group(1), rest.split()[-1]
        key = fold(last)
        near = key in known or (len(key) >= 4 and any(_close(key, k, 0.8) for k in known_lasts))
        if near and _plausible(first, nouns) and m.group(2).split()[0] not in _PARTICLES:
            found.append(Person(f"{first} {rest}", first, last, text.count("\n", 0, m.start()) + 1))
    return found


@dataclass
class NameIssue:
    line: int
    kind: str        # "spelling", "first name" or "title"
    text_has: str
    source_has: str
    source: str

    @property
    def error(self) -> bool:
        """Spelling differences are errors. A different first name or title may be another person
        or an older job, so those are shown for a person to check."""
        return self.kind == "spelling"

    def describe(self) -> str:
        what = {"spelling": "spelled differently", "first name": "other first name (same person?)",
                "title": "other title (outdated?)"}[self.kind]
        return f"{what}: text has “{self.text_has}”, {self.source} has “{self.source_has}”"


@dataclass
class NameReport:
    issues: list[NameIssue]

    @property
    def failed(self) -> bool:
        return any(i.error for i in self.issues)

    def to_dict(self) -> dict:
        return {"issues": [asdict(i) for i in self.issues]}


def _close(a: str, b: str, at: float) -> bool:
    return difflib.SequenceMatcher(a=a, b=b).ratio() >= at


@dataclass
class _Known:
    source: str
    lasts: set[str]
    firsts: dict[str, str]   # folded -> as written
    titles: set[str]


def check_names(text: str, sources: dict[str, str]) -> NameReport:
    """Flag people spelled differently from the sources, wrong first names and titles that differ."""
    known: dict[str, _Known] = {}
    for src, body in sources.items():
        for p in people(body):
            k = known.setdefault(fold(p.last), _Known(src, set(), {}, set()))
            k.lasts.add(p.last)
            if p.first:
                k.firsts.setdefault(fold(p.first), p.first)
            if p.title:
                k.titles.add(p.title)

    issues: dict[tuple[str, str], NameIssue] = {}

    def add(line, kind, has, src_has, src):
        issues.setdefault((kind, has), NameIssue(line, kind, has, src_has, src))

    draft = people(text, set(known))
    draft_firsts: dict[str, set[str]] = {}
    for p in draft:
        if p.first:
            draft_firsts.setdefault(fold(p.last), set()).add(fold(p.first))

    for p in draft:
        key = fold(p.last)
        k = known.get(key)
        if k is None:
            close = [c for c in known if len(key) >= 4 and _close(key, c, 0.8)]
            if not close:
                continue
            k = known[close[0]]
            first_ok = bool(p.first) and any(_close(fold(p.first), f, 0.75) for f in k.firsts)
            if first_ok:
                src_name = (f"{k.firsts[fold(p.first)]} " if p.first and fold(p.first) in k.firsts else "") + sorted(k.lasts)[0]
                add(p.line, "spelling", p.full if p.first else p.last, src_name, k.source)
            continue
        other_person = bool(draft_firsts.get(key)) and not (draft_firsts[key] & set(k.firsts))
        same_first = p.first is not None and any(_close(fold(p.first), f, 0.75) for f in k.firsts)
        if p.last not in k.lasts and (same_first or not k.firsts or (not p.first and not other_person)):  # Mueller / Müller
            add(p.line, "spelling", p.last, sorted(k.lasts)[0], k.source)
        if p.first and k.firsts:
            f = fold(p.first)
            if f in k.firsts:
                if k.firsts[f] != p.first:
                    add(p.line, "spelling", p.full, f"{k.firsts[f]} {sorted(k.lasts)[0]}", k.source)
            elif any(_close(f, g, 0.75) for g in k.firsts):
                g = next(g for g in k.firsts if _close(f, g, 0.75))
                add(p.line, "spelling", p.full, f"{k.firsts[g]} {sorted(k.lasts)[0]}", k.source)
            else:
                add(p.line, "first name", p.full, " / ".join(f"{v} {sorted(k.lasts)[0]}" for v in k.firsts.values()), k.source)
        if p.title and k.titles:
            t = _norm_title(p.title)
            if not any(t.endswith(_norm_title(s)) or _norm_title(s).endswith(t) for s in k.titles):
                add(p.line, "title", f"{p.title} {p.last}", " / ".join(f"{s} {p.last}" for s in sorted(k.titles)), k.source)
    return NameReport(sorted(issues.values(), key=lambda i: i.line))


def extract_names(text: str) -> list[Person]:
    """People in a text (see people()); used by the citation check."""
    return people(text)
