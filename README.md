# misquote

[![PyPI](https://img.shields.io/pypi/v/misquote)](https://pypi.org/project/misquote/) [![tests](https://github.com/Paulneumanndev/misquote/actions/workflows/tests.yml/badge.svg)](https://github.com/Paulneumanndev/misquote/actions/workflows/tests.yml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![No dependencies](https://img.shields.io/badge/dependencies-none-lightgrey)

Catch invented and altered quotes. `misquote` finds every quotation in a text and checks it, word for word, against the source documents: an interview transcript, a report, the pages a RAG system retrieved.

Language models paraphrase inside quotation marks, merge two sentences into one, or produce a quote nobody said. Human writers do it too, under deadline. Spot-checking does not scale; this does.

```
$ misquote check draft.md -s transcript.txt
draft.md:3  exact       “We will not raise the water tariff this year,”
    in transcript.txt
draft.md:5  ALTERED     “the reserves cover all repairs on the northern pipeline”
    closest in transcript.txt (89%): “the reserves cover the repairs on the northern pipeline”
    - "the" became "all"
draft.md:7  exact       “leaves us exposed if the treatment plant fails again.”
    in transcript.txt
draft.md:9  NOT FOUND   “the city has been lying to residents for years”

4 quotes: 2 exact, 0 same words, 1 altered, 1 not found
```

## What it checks

Each quote gets one of four results:

| Result | Meaning |
|---|---|
| exact | appears character for character in a source |
| same words | same words in the same order; only case, punctuation or quote marks differ |
| ALTERED | a close match exists, with the changed, added or dropped words listed |
| NOT FOUND | nothing in the sources comes close |

- Quote styles: “English”, „German“, »German«, «French» and "straight" quotes, plus Markdown blockquotes.
- Ellipses (`...`, `…`, `[...]`) and editorial brackets (`[the minister]`) split a quote into parts. Every part has to appear, in the original order.
- Punctuation at the edges of a quote and a lowered first letter do not count as changes.
- Quotes shorter than four words are skipped (scare quotes, titles). Change it with `--min-words`.
- No dependencies, standard library only. A 200,000-word source with 40 quotes takes about a tenth of a second.

## Install

```bash
pip install misquote
```

or from source: `pip install git+https://github.com/Paulneumanndev/misquote`

## Use

```bash
misquote check article.md -s interview.txt -s https://example.org/report.html
misquote check article.md -s interview.txt -f markdown     # table for a pull request comment
misquote check article.md -s interview.txt -f json         # for scripts
cat answer.txt | misquote check - -s retrieved.txt
```

Exit code 1 when a quote is altered or not found, so it works as a pre-publish check. `--fail-on missing` only fails on invented quotes, `--fail-on none` never fails.

### In Python

```python
from misquote import check

report = check(model_answer, {"doc-1": retrieved_text})
for r in report.results:
    if r.state in ("altered", "missing"):
        print(r.line, r.quote, r.changes)
```

Use it as a guardrail after a RAG answer: reject or regenerate any answer whose quotes do not hold up.

### Measure models: `misquote eval`

How often does a model misquote its sources? Put the outputs in a JSON Lines file:

```json
{"id": "q1", "model": "model-a", "output": "The mayor said: \"We will not raise the water tariff this year.\"", "sources": ["transcript.txt"]}
```

`sources` entries can be file paths (relative to the JSONL file), URLs or the text itself.

```bash
misquote eval runs.jsonl
```

```json
{
  "models": {
    "model-a": {"outputs": 1, "quotes": 1, "exact": 1, "normalized": 0, "altered": 0, "missing": 0, "misquote_rate": 0.0},
    "model-b": {"outputs": 1, "quotes": 1, "exact": 0, "normalized": 0, "altered": 1, "missing": 0, "misquote_rate": 1.0}
  }
}
```

`misquote_rate` is (altered + not found) / quotes. Add `--details` for per-record results.

### GitHub Action

Fail a pull request when a document misquotes its sources. The results land in the job summary.

```yaml
- uses: Paulneumanndev/misquote@v0.1.0
  with:
    draft: content/article.md
    sources: |
      sources/interview.txt
      https://example.org/report.html
```

## Limits

- It checks wording, not attribution. A correct quote credited to the wrong person passes.
- It checks against the sources you give it. A quote from a document you did not pass in shows up as not found.
- Translated quotes cannot match the original-language source.
- Very short quotes are skipped by design.
- Figures are not checked here; [numcheck](https://github.com/Paulneumanndev/numcheck) does the same for numbers, amounts and percentages.

## Tests

```bash
pip install -e ".[dev]" && pytest
```

## License

MIT
