"""Command line: misquote check / misquote eval."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, cite, core, evals, names, sources

LABEL = {"exact": "exact", "normalized": "same words", "altered": "ALTERED", "missing": "NOT FOUND"}


def _short(text: str, n: int = 90) -> str:
    return text if len(text) <= n else text[: n - 1] + "\u2026"


def render_text(report: core.Report, draft: str) -> str:
    out = []
    for r in report.results:
        out.append(f"{draft}:{r.line}  {LABEL[r.state]:<10}  \u201c{_short(r.quote)}\u201d")
        if r.state in ("exact", "normalized"):
            out.append(f"    in {r.source}")
        elif r.closest:
            out.append(f"    closest in {r.source} ({r.similarity:.0%}): \u201c{_short(r.closest)}\u201d")
            out.extend(f"    - {c}" for c in r.changes)
        if r.attribution == "wrong":
            out.append(f"    WRONG SPEAKER: text credits {r.credited_to}, transcript has {r.said_by}")
    s = report.summary
    out.append(f"\n{s['quotes']} quotes: {s['exact']} exact, {s['normalized']} same words, "
               f"{s['altered']} altered, {s['missing']} not found"
               + (f", {s['misattributed']} credited to the wrong speaker" if s["misattributed"] else ""))
    return "\n".join(out)


def render_names(report: names.NameReport, draft: str) -> str:
    if not report.issues:
        return "names: no differences from the sources"
    return "\n".join(f"{draft}:{i.line}  {'NAME' if i.error else 'check':<10}  {i.describe()}" for i in report.issues)


def render_cite(report: cite.CiteReport, draft: str, markdown: bool = False) -> str:
    s = report.summary
    total = (f"{s['links']} links: {s['supported']} supported, {s['partly']} partly, "
             f"{s['unsupported']} unsupported, {s['nothing to check']} nothing to check, {s['unreachable']} unreachable")
    if markdown:
        lines = [f"### Citation check: {draft}", "", total, "", "| Line | Verdict | Link | Problems |", "|---:|---|---|---|"]
        for c in report.citations:
            bad = "; ".join(f"{k.kind} {k.item}: {k.note}" for k in c.checks if not k.ok) or c.error
            lines.append(f"| {c.line} | {c.verdict} | {c.url} | {bad.replace('|', '/')} |")
        return "\n".join(lines)
    out = []
    for c in report.citations:
        out.append(f"{draft}:{c.line}  {c.verdict.upper() if c.verdict in ('partly', 'unsupported', 'unreachable') else c.verdict:<16}  {c.url}")
        out.append(f"    claim: {_short(c.claim, 120)}")
        if c.error:
            out.append(f"    {c.error}")
        for k in c.checks:
            out.append(f"    {'ok ' if k.ok else 'NO '} {k.kind:<6} {_short(k.item, 70)}" + (f"  ({k.note})" if k.note and not k.ok else ""))
    out.append(f"\n{total}")
    return "\n".join(out)


def render_markdown(report: core.Report, draft: str) -> str:
    s = report.summary
    lines = [f"### Quote check: {draft}", "",
             f"{s['quotes']} quotes: {s['exact']} exact, {s['normalized']} same words, "
             f"**{s['altered']} altered**, **{s['missing']} not found**", "",
             "| Line | Result | Quote | Notes |", "|---:|---|---|---|"]
    for r in report.results:
        note = "; ".join(r.changes) if r.state == "altered" else (r.source or "")
        if r.attribution == "wrong":
            note += f"; credited to {r.credited_to}, transcript has {r.said_by}"
        cell = lambda t: t.replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {r.line} | {LABEL[r.state]} | {cell(_short(r.quote, 120))} | {cell(note)} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="misquote", description="Catch invented and altered quotes.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="check the quotes in a text against sources")
    c.add_argument("draft", help="text file to check, or - for stdin")
    c.add_argument("-s", "--source", action="append", required=True, help="source file or URL (repeatable)")
    c.add_argument("-f", "--format", choices=("text", "markdown", "json"), default="text")
    c.add_argument("--fail-on", choices=("altered", "missing", "none"), default="altered",
                   help="exit 1 on altered or missing quotes (default), only missing, or never")
    c.add_argument("--min-words", type=int, default=core.MIN_WORDS)
    c.add_argument("--names", action="store_true",
                   help="also check that names and titles match the sources (Mueller/Müller, Minister/Secretary)")

    k = sub.add_parser("cite", help="check that each linked page supports the sentence that links to it")
    k.add_argument("draft", help="text, Markdown or HTML file, or - for stdin")
    k.add_argument("-f", "--format", choices=("text", "markdown", "json"), default="text")
    k.add_argument("--fail-on", choices=("partly", "unsupported", "none"), default="partly",
                   help="exit 1 when a link is only partly supported or unsupported (default), only unsupported, or never")
    k.add_argument("--min-words", type=int, default=core.MIN_WORDS)

    e = sub.add_parser("eval", help="misquote rate per model over a JSONL file")
    e.add_argument("data", help="JSON Lines with output, sources and optional model, id")
    e.add_argument("--min-words", type=int, default=core.MIN_WORDS)
    e.add_argument("--details", action="store_true", help="include every record in the JSON output")

    a = ap.parse_args(argv)
    if a.cmd == "check":
        text = sys.stdin.read() if a.draft == "-" else Path(a.draft).read_text(encoding="utf-8")
        docs = sources.load_all(a.source)
        report = core.check(text, docs, a.min_words)
        name_report = names.check_names(text, docs) if a.names else None
        name = "stdin" if a.draft == "-" else a.draft
        if a.format == "json":
            data = report.to_dict()
            if name_report:
                data["names"] = name_report.to_dict()["issues"]
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print((render_markdown if a.format == "markdown" else render_text)(report, name))
            if name_report:
                print()
                print(render_names(name_report, name))
        name_fail = bool(name_report and name_report.failed) and a.fail_on != "none"
        return 1 if report.failed(a.fail_on) or name_fail else 0

    if a.cmd == "cite":
        text = sys.stdin.read() if a.draft == "-" else Path(a.draft).read_text(encoding="utf-8")
        report = cite.check_links(text, a.min_words)
        name = "stdin" if a.draft == "-" else a.draft
        if a.format == "json":
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(render_cite(report, name, a.format == "markdown"))
        return 1 if report.failed(a.fail_on) else 0

    result = evals.run(a.data, a.min_words)
    if not a.details:
        result.pop("records")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
