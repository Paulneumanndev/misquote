# misquote

[![PyPI](https://img.shields.io/pypi/v/misquote)](https://pypi.org/project/misquote/) [![tests](https://github.com/Paulneumanndev/misquote/actions/workflows/tests.yml/badge.svg)](https://github.com/Paulneumanndev/misquote/actions/workflows/tests.yml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![No dependencies](https://img.shields.io/badge/dependencies-none-lightgrey)

Catch invented, altered and misattributed quotes. `misquote` finds every quotation in a text and checks it, word for word, against the source documents: an interview transcript, a report, the pages a RAG system retrieved. It also checks who said it, how names and titles are written, and whether a linked page actually says what the sentence linking to it claims.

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

## Who said it, names and links

**Speakers.** If a source is a transcript with speaker labels (`ANNA WEBER: ...`, `[00:12:03] Weber: ...`), misquote also checks that the person the text credits ("said Weber", "Weber sagte", "according to Weber") is the person who said it.

```
$ misquote check story.md -s interview.txt --names
story.md:1  exact       “We will not raise the water tariff this year.”
    in interview.txt
story.md:3  exact       “The reserves cover the repairs on the northern pipeline,”
    in interview.txt
    WRONG SPEAKER: text credits Weber, transcript has TOM KRAUSE

2 quotes: 2 exact, 0 same words, 0 altered, 0 not found, 1 credited to the wrong speaker

story.md:5  NAME        spelled differently: text has “Tom Kraus”, interview.txt has “Tom Krause”
```

**Names and titles** (`--names`). People the sources mention are compared with how the text writes them: Mueller for Müller, Jon for John, Kraus for Krause. A different first name with the same surname, or a different title ("Ministerin Weber" where the source has "Staatssekretärin Weber"), is shown as `check`, because it may be another person or an older job; only spelling differences fail the run. People are recognised by context (a title, Mr/Ms/Herr/Frau, a speech verb, a speaker label), so German nouns are not mistaken for names.

**Links** (`misquote cite`). For every link in a text (Markdown, HTML or a bare URL), the sentence around it is taken as the claim. misquote fetches the page and checks that claim's quotes and people against that page alone; with [numcheck](https://github.com/Paulneumanndev/numcheck) installed (`pip install "misquote[cite]"`) it checks the figures too.

```
$ misquote cite article.md
article.md:1  supported         https://en.wikipedia.org/wiki/Olaf_Scholz
    claim: Scholz became chancellor in December 2021 after the SPD won the 2021 federal election (Wikipedia).
    ok  figure 2021
article.md:3  PARTLY            https://en.wikipedia.org/wiki/Olaf_Scholz
    claim: Olaf Scholz served as First Mayor of Hamburg from 2011 to 2018 and later called himself “the best mayor Hamburg ever ha…
    NO  quote  the best mayor Hamburg ever had  (not on page)
    ok  figure 2011
    ok  figure 2018

2 links: 1 supported, 1 partly, 0 unsupported, 0 nothing to check, 0 unreachable
```

Useful for RAG answers and AI search results that cite pages, and for checking an article's links before publishing.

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
- Words split at a line end in PDF text ("pipe-\nline") are joined again before matching.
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

Exit code 1 when a quote is altered, not found or credited to the wrong speaker (and, with `--names`, when a name is spelled differently), so it works as a pre-publish check. `--fail-on missing` only fails on invented quotes and wrong speakers, `--fail-on none` never fails.

```bash
misquote cite article.md                     # every linked page against its sentence
misquote cite article.md --fail-on unsupported
```

`cite` exits 1 when a link is only partly supported or unsupported; unreachable pages are reported but do not fail the run.

### In Python

```python
from misquote import check

report = check(model_answer, {"doc-1": retrieved_text})
for r in report.results:
    if r.state in ("altered", "missing"):
        print(r.line, r.quote, r.changes)
```

Use it as a guardrail after a RAG answer: reject or regenerate any answer whose quotes do not hold up.

```python
from misquote import check_links, check_names

names = check_names(draft, {"interview": transcript})
links = check_links(answer_with_citations)
bad = [c for c in links.citations if c.verdict in ("partly", "unsupported")]
```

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
- uses: Paulneumanndev/misquote@v0.2.1
  with:
    draft: content/article.md
    sources: |
      sources/interview.txt
      https://example.org/report.html
    names: true

- uses: Paulneumanndev/misquote@v0.2.1   # check every link in the article
  with:
    draft: content/article.md
    command: cite
```

## Limits

- Attribution is checked only against transcripts with speaker labels, and only when the text names the speaker next to the quote. "She said" is not resolved.
- Name checks only judge people the sources mention; a person the sources never name cannot be checked. A different first name or title is a hint, not a verdict.
- `cite` checks quotes, people and figures. A claim made only in plain words ("the council approved the plan") is reported as nothing to check.
- It checks against the sources you give it. A quote from a document you did not pass in shows up as not found.
- Translated quotes cannot match the original-language source.
- Very short quotes are skipped by design.
- Figures are not checked here; [numcheck](https://github.com/Paulneumanndev/numcheck) does the same for numbers, amounts and percentages.
- To see which facts changed between two versions of your own text (an AI edit, a correction), use [factdiff](https://github.com/Paulneumanndev/factdiff). For weekdays, ages and dates, [datecheck](https://github.com/Paulneumanndev/datecheck).
- To let an AI assistant run these checks on its own draft, use the MCP server [factcheck-mcp](https://github.com/Paulneumanndev/factcheck-mcp).

## Tests

```bash
pip install -e ".[dev]" && pytest
```

## License

MIT
