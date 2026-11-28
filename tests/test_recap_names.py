"""On-screen text that prints who says a line, as a recap does: the name
is written "Mara: ...", and a name copied in capitals with no colon gets a
warning for the reviewer."""

import json
from pathlib import Path

import pytest

import assemble
import prepare
import srt

RECAP = """1
00:00:01,000 --> 00:00:04,000
MARA
Meet me at the pier.

2
00:00:05,000 --> 00:00:08,000
DR. VALE
You will not find it there.

3
00:00:09,000 --> 00:00:12,000
MARA
Meet me at the pier.
"""


@pytest.mark.parametrize(
    "lines, name",
    [
        (["MARA", "Limanda buluşalım."], "MARA"),  # alone on the first line
        (["MARA Limanda buluşalım."], "MARA"),  # run into the sentence
        (["DR. VALE", "Orada bulamazsın."], "DR. VALE"),
        (["<i>MARA</i>", "<i>Limanda buluşalım.</i>"], "MARA"),
        (["Mara: Limanda buluşalım."], None),  # the right form
        (["MARA: Limanda buluşalım."], None),  # a label with its colon: the speaker label check has it
        (["HARBOUR LIGHTS"], None),  # a title card
        (["KAPALI", "YARIN AÇILIR"], None),  # a sign all in capitals
        (["DİKKAT", "Köpek var."], None),  # a word that names no one
        (["DUR. Gitme."], None),  # a shout that ends its sentence
        (["DUR! Gitme."], None),
        (["LİMAN 1998"], None),
        (["O gece limandaydım."], None),
        (["BU ÇOK UZUN BİR BAŞLIK ve devamı"], None),  # more words than a name has
    ],
)
def test_bare_name(lines: list[str], name: str | None):
    assert srt.bare_name(lines) == name


def _work(tmp_path: Path, turkish: str) -> Path:
    (tmp_path / "en.srt").write_text(RECAP, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "en.srt", None, None, hi="keep")
    rows = json.loads((w / "cues.json").read_text(encoding="utf-8"))
    # Cues 1 and 2 are a recap read from the picture; cue 3 is said.
    for r in rows[:2]:
        r["on_screen"] = {"picture": r["source"]}
    (w / "cues.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    prepare.chunks(w, target=250)
    (w / "out" / "tr_01.txt").write_text(turkish, encoding="utf-8")
    return w


def test_a_name_copied_in_capitals_warns_on_screen_only(tmp_path: Path):
    w = _work(tmp_path, "1\nMARA\nLimanda buluşalım.\n\n2\nDR. VALE\nOrada bulamazsın.\n\n3\nMARA\nLimanda buluşalım.\n")
    r = assemble.run_checks(w)
    assert sorted(x["cue"] for x in r["warnings"] if x["check"] == "bare name") == [1, 2]
    assert '"DR. VALE"' in next(x["detail"] for x in r["warnings"] if x["cue"] == 2 and x["check"] == "bare name")


def test_a_name_with_a_colon_passes_and_leads_the_line(tmp_path: Path):
    w = _work(tmp_path, "1\nMara: Limanda buluşalım.\n\n2\nDr. Vale: Orada bulamazsın.\n\n3\nLimanda buluşalım.\n")
    r = assemble.run_checks(w)
    assert r["hard_fail_count"] == 0, r["hard"]
    assert not [x for x in r["warnings"] if x["check"] in ("bare name", "caps")]
    draft, _ = srt.parse(w / "draft.tr.srt")
    assert draft[0].lines == ["Mara: Limanda buluşalım."]
    assert draft[1].lines == ["Dr. Vale: Orada bulamazsın."]
