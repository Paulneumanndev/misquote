from misquote import check
from misquote.attribution import credited, speaker_turns
from misquote.cite import check_links, claim_for, links
from misquote.cli import main
from misquote.core import dehyphenate
from misquote.names import check_names, fold

TRANSCRIPT = """[00:01:10] INTERVIEWER: How about prices?
ANNA WEBER: We will not raise the water tariff this year. That is final.
TOM KRAUSE: The reserves cover the repairs on the northern
pipe-
line, at least for now.
"""


def test_dehyphenate_pdf_line_breaks():
    assert dehyphenate("northern pipe-\nline") == "northern pipeline"
    assert dehyphenate("Nord-\nSüd") == "Nord-\nSüd"  # capital after the break: a real hyphen


def test_speaker_turns():
    turns = speaker_turns(TRANSCRIPT)
    assert [t[0] for t in turns] == ["INTERVIEWER", "ANNA WEBER", "TOM KRAUSE"]
    assert speaker_turns("Note: plain text\nwithout speakers") == []


def test_credited_patterns():
    for text in ('“We will not raise the tariff,” said Weber.', '“We will not raise the tariff,” Weber said.',
                 'Weber said: “We will not raise the tariff.”', 'According to Anna Weber, “we will not raise the tariff.”',
                 '„Wir erhöhen die Gebühren nicht“, sagte Weber.', 'Laut Weber „erhöhen wir die Gebühren nicht“.'):
        q = min(text.index(c) for c in "“„" if c in text)
        end = text.index("”" if "”" in text else "“", q + 1) + 1
        assert credited(text, q, end).endswith("Weber"), text
    assert credited('She said: “We will not raise the tariff.”', 10, 43) is None


def test_attribution_ok_and_wrong():
    draft = ('Mayor Anna Weber said: “We will not raise the water tariff this year.”\n'
             '“The reserves cover the repairs on the northern pipeline,” said Weber.\n'
             '“The reserves cover the repairs on the northern pipeline,” Krause said.')
    rep = check(draft, {"t": TRANSCRIPT})
    assert [r.attribution for r in rep.results] == ["ok", "wrong", "ok"]
    assert rep.results[1].said_by == "TOM KRAUSE"
    assert rep.summary["misattributed"] == 1 and rep.failed() and not rep.failed("none")


def test_no_transcript_no_attribution():
    rep = check('“We will not raise the water tariff,” said Weber.', {"s": "We will not raise the water tariff."})
    assert rep.results[0].attribution is None and not rep.failed()


def test_fold():
    assert fold("Müller") == fold("Mueller") == "mueller" and fold("José") == "jose"


def test_names_and_titles():
    src = "Staatssekretärin Anna Weber und Bürgermeister Tom Krause trafen Herrn John Smith in Berlin. Smith sagte nichts."
    draft = ("Ministerin Anna Weber sprach mit Jon Smith.\nSpäter kam Maria Krause dazu.\n"
             "Frau Anna Weeber nickte. Die Stadt Berlin schwieg. Peter Unbekannt sagte nichts. Die Regierung Krause blieb.")
    kinds = {(i.kind, i.text_has) for i in check_names(draft, {"s": src}).issues}
    assert ("title", "Ministerin Weber") in kinds
    assert ("spelling", "Jon Smith") in kinds
    assert ("first name", "Maria Krause") in kinds
    assert ("spelling", "Anna Weeber") in kinds
    assert not any("Unbekannt" in t or "Berlin" in t or "Regierung" in t for _, t in kinds)


def test_names_clean_text():
    src = "Bürgermeisterin Anna Weber eröffnete die Anlage."
    assert check_names("Bürgermeisterin Anna Weber war da. Weber lachte.", {"s": src}).issues == []


PAGE = "Mayor Anna Weber said: We will not raise the water tariff this year. Revenue rose to €4.23 million."


def test_links_and_claims():
    text = ("Weber promised: “We will not raise the water tariff this year.” ([report](https://ex.org/r)) Another one.\n\n"
            "See <a href=\"https://ex.org/h\">here</a> for the long version of this whole story.\n\n"
            "The tariff stays the same, the mayor said at the meeting.\n\nhttps://ex.org/bare")
    found = links(text)
    assert [u for u, _, _ in found] == ["https://ex.org/r", "https://ex.org/h", "https://ex.org/bare"]
    assert claim_for(text, found[0][1], found[0][2]).startswith("Weber promised")
    assert claim_for(text, found[2][1], found[2][2]).startswith("The tariff stays")


def test_check_links_verdicts():
    def fetch(url):
        if "down" in url:
            raise OSError("connection refused")
        return PAGE
    text = ('Anna Weber said: “We will not raise the water tariff this year.” ([1](https://ex.org/a))\n\n'
            'Tom Krause called it “a promise nobody can keep for long” ([2](https://ex.org/a)).\n\n'
            'Anna Weber said: “We will not raise the water tariff this year.” ([3](https://ex.org/b)) and '
            '“prices will fall by half next spring” as well.\n\n'
            'Nothing here to check at all, really nothing. https://ex.org/a\n\n'
            'Mirror: https://down.example/x')
    rep = check_links(text, fetch=fetch)
    assert [c.verdict for c in rep.citations] == ["supported", "unsupported", "partly", "nothing to check", "unreachable"]
    assert rep.failed() and rep.failed("unsupported") and not rep.failed("none")


def test_cli_names_and_cite(tmp_path, capsys):
    d = tmp_path / "d.md"
    s = tmp_path / "s.txt"
    d.write_text("Ministerin Anna Weber sagte: „Wir erhöhen die Gebühren in diesem Jahr nicht.“", encoding="utf-8")
    s.write_text("Staatssekretärin Anna Weber: Wir erhöhen die Gebühren in diesem Jahr nicht.", encoding="utf-8")
    assert main(["check", str(d), "-s", str(s)]) == 0
    assert main(["check", str(d), "-s", str(s), "--names"]) == 0  # another title is shown, not fatal
    assert "other title" in capsys.readouterr().out
    s.write_text("Staatssekretärin Anna Wéber: Wir erhöhen die Gebühren in diesem Jahr nicht.", encoding="utf-8")
    d.write_text("Staatssekretärin Anna Weber sagte: „Wir erhöhen die Gebühren in diesem Jahr nicht.“", encoding="utf-8")
    assert main(["check", str(d), "-s", str(s), "--names"]) == 1  # spelling is an error
    c = tmp_path / "c.md"
    c.write_text("No links in this text at all.", encoding="utf-8")
    assert main(["cite", str(c)]) == 0


def test_umlaut_spelling_and_other_person():
    src = "Frau Anna Müller sagte, das Werk bleibe offen."
    assert [i.kind for i in check_names("Anna Mueller sagte das auch.", {"s": src}).issues] == ["spelling"]
    # a different Mueller with another first name is not a spelling error, only a check
    issues = check_names("Der Forscher Peter Mueller sagte etwas anderes.", {"s": src}).issues
    assert [i.kind for i in issues] == ["first name"] and not any(i.error for i in issues)


def test_possessive_is_not_a_spelling():
    src = "Chancellor Olaf Scholz said the plan stands."
    assert check_names("Olaf Scholz's plan stands, Scholz said.", {"s": src}).issues == []


def test_name_stops_at_the_end_of_the_sentence():
    from misquote.attribution import credited
    from misquote.core import extract
    for text, want in (('"How many jobs are at stake?" said Weber. Some 2,900 jobs are at risk.', "Weber"),
                       ('"How many jobs are at stake?" said Dr. J. Weber. Some are not.', "Dr. J. Weber")):
        q = extract(text)[0]
        assert credited(text, q.start, q.end) == want


def test_dropped_word_does_not_cut_off_the_passage():
    r = check('"We will close the mine before the workers have new contracts," she said.',
              {"s": "Hello. We will not close the mine before the workers have new contracts. Thank you all."}).results[0]
    assert r.state == "altered" and r.changes == ['dropped "not"']
