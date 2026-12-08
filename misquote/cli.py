"""Command line: misquote check / misquote eval."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, core, evals, sources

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
    s = report.summary
    out.append(f"\n{s['quotes']} quotes: {s['exact']} exact, {s['normalized']} same words, "
               f"{s['altered']} altered, {s['missing']} not found")
    return "\n".join(out)


def render_markdown(report: core.Report, draft: str) -> str:
    s = report.summary
    lines = [f"### Quote check: {draft}", "",
             f"{s['quotes']} quotes: {s['exact']} exact, {s['normalized']} same words, "
             f"**{s['altered']} altered**, **{s['missing']} not found**", "",
             "| Line | Result | Quote | Notes |", "|---:|---|---|---|"]
    for r in report.results:
        note = "; ".join(r.changes) if r.state == "altered" else (r.source or "")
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

    e = sub.add_parser("eval", help="misquote rate per model over a JSONL file")
    e.add_argument("data", help="JSON Lines with output, sources and optional model, id")
    e.add_argument("--min-words", type=int, default=core.MIN_WORDS)
    e.add_argument("--details", action="store_true", help="include every record in the JSON output")

    a = ap.parse_args(argv)
    if a.cmd == "check":
        text = sys.stdin.read() if a.draft == "-" else Path(a.draft).read_text(encoding="utf-8")
        report = core.check(text, sources.load_all(a.source), a.min_words)
        name = "stdin" if a.draft == "-" else a.draft
        if a.format == "json":
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        else:
            print((render_markdown if a.format == "markdown" else render_text)(report, name))
        return 1 if report.failed(a.fail_on) else 0

    result = evals.run(a.data, a.min_words)
    if not a.details:
        result.pop("records")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
