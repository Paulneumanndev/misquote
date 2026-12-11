"""Measure how often model outputs misquote their sources.

Input is JSON Lines, one record per model output:

    {"id": "q1", "model": "model-a", "output": "...", "sources": ["text or path or URL", ...]}

"sources" entries that are existing file paths or URLs are loaded; anything else is used as text.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path

from . import core, sources as src


def _source(entry: str, base: Path) -> tuple[str, str]:
    if entry.startswith(("http://", "https://")):
        return entry, src.load(entry)
    p = base / entry
    if len(entry) < 300 and "\n" not in entry and p.is_file():
        return entry, src.load(str(p))
    return "inline:" + hashlib.sha1(entry.encode()).hexdigest()[:8], entry


def run(path: str, min_words: int = core.MIN_WORDS) -> dict:
    base = Path(path).parent
    per_model: dict[str, dict[str, int]] = defaultdict(lambda: {"outputs": 0, "quotes": 0, **{s: 0 for s in core.STATES}, "misattributed": 0})
    rows = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        rec = json.loads(line)
        docs = dict(_source(s, base) for s in rec.get("sources", []))
        report = core.check(rec["output"], docs, min_words)
        model = rec.get("model", "unknown")
        stats = per_model[model]
        stats["outputs"] += 1
        for key, value in report.summary.items():
            stats[key] += value
        rows.append({"id": rec.get("id", n), "model": model, **report.to_dict()})
    models = {}
    for model, s in sorted(per_model.items()):
        bad = s["altered"] + s["missing"]
        models[model] = {**s, "misquote_rate": round(bad / s["quotes"], 4) if s["quotes"] else None}
    return {"models": models, "records": rows}
