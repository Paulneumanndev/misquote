import json
from pathlib import Path

from misquote import check, extract
from misquote.cli import main
from misquote import evals

EX = Path(__file__).parent.parent / "examples"
SRC = {"t": "The minister said: We will not raise taxes this year, whatever the polls say. Then she left."}


def states(text, src=SRC):
    return [r.state for r in check(text, src).results]


def test_extract_styles():
    text = 'A “one two three four” b „eins zwei drei vier“ c «un deux trois quatre» d "five six seven eight" e »fünf sechs sieben acht«'
    assert len(extract(text)) == 5


def test_short_quotes_ignored():
    assert extract('so-called "fake news" here') == []


def test_blockquote():
    q = extract("intro\n> We will not raise\n> taxes this year\n\nafter")
    assert q[0].text == "We will not raise taxes this year" and q[0].line == 2


def test_exact_and_normalized():
    assert states('"We will not raise taxes this year"') == ["exact"]
    assert states('"we will NOT raise taxes, this year"') == ["normalized"]


def test_altered_reports_change():
    r = check('"We will not raise income taxes this year"', SRC).results[0]
    assert r.state == "altered"
    assert any("income" in c for c in r.changes)


def test_missing():
    assert states('"The government has lied to everyone for years"') == ["missing"]


def test_ellipsis_and_brackets():
    assert states('"We will not raise taxes ... whatever the polls say"') == ["exact"]
    assert states('"[The government] will not raise taxes this year"') == ["exact"]
    assert states('"We will not raise taxes this year,"') == ["exact"]
    # segments in the wrong order do not count as a match
    assert states('"whatever the polls say ... We will not raise taxes"') != ["exact"]


def test_example_draft():
    src = {"source.txt": (EX / "source.txt").read_text()}
    got = states((EX / "draft.md").read_text(), src)
    assert got == ["exact", "altered", "exact", "missing"]


def test_cli_exit_codes(capsys):
    args = ["check", str(EX / "draft.md"), "-s", str(EX / "source.txt")]
    assert main(args) == 1
    assert main(args + ["--fail-on", "none"]) == 0
    assert main(args + ["--fail-on", "missing", "-f", "json"]) == 1
    out = capsys.readouterr().out
    assert '"altered": 1' in out


def test_eval_rates():
    res = evals.run(str(EX / "runs.jsonl"))
    assert res["models"]["model-a"]["misquote_rate"] == 0.0
    assert res["models"]["model-b"]["misquote_rate"] == 1.0
