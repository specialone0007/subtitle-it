"""Lines too fast to read: every run shows the ceiling to the agents that
write, lets only a line above it lose content, and lists each cut."""

import json
from pathlib import Path

import assemble
import prepare
import srt


def _fix(work: Path, name: str, text: str) -> None:
    (work / "out" / name).write_text(text, encoding="utf-8")


def _warned(checks: dict, kind: str) -> dict[int, str]:
    return {x["cue"]: x["detail"] for x in checks["hard"] + checks["warnings"] if x["check"] == kind}


def _part(work: Path) -> dict[int, dict]:
    lines = Path(assemble.review_parts(work)["parts"][0]["file"]).read_text(encoding="utf-8").splitlines()
    head = lines[0].split("\t")
    return {int(r[0]): dict(zip(head, r)) for r in (ln.split("\t") for ln in lines[1:] if not ln.startswith("#"))}


# --- the ceiling, and the cuts -----------------------------------------------------


def _film(tmp_path: Path, turkish: list[str], length: int = 2500) -> Path:
    """A film of 2.5-second cues, 3 seconds apart: a cue may stay on a
    quarter second into the pause, so 68 characters fit at the ceiling."""
    step = length + 500
    blocks = [
        f"{i}\n{srt.fmt_ms(s)} --> {srt.fmt_ms(s + length)}\nLine {i} of the film.\n"
        for i, s in enumerate(range(0, step * len(turkish), step), 1)
    ]
    src = tmp_path / "film.en.srt"
    src.write_text("\n".join(blocks), encoding="utf-8")
    w = tmp_path / "film"
    prepare.build(w, src, None, None)
    (w / "out").mkdir(exist_ok=True)
    (w / "out" / "tr_01.txt").write_text("".join(f"{i}\n{t}\n\n" for i, t in enumerate(turkish, 1)), encoding="utf-8")
    return w


TOO_FAST = "Limana inen yolun sonunda eski bir fener,\nbekçisi de bu sabah haber vermeden gitmiş."  # 84
FAST = "Rıhtımdaki eski depoyu\nyarın sabah erkenden boşaltacaklar."  # 58
FINE = "Tamam."


def test_check_marks_a_line_above_the_ceiling(tmp_path: Path):
    w = _film(tmp_path, [TOO_FAST, FAST, FINE, FINE])
    checks = assemble.run_checks(w)
    speed = _warned(checks, "reading speed")
    assert speed[1].startswith("above the ceiling: 30.5 chars/s") and not speed[2].startswith("above")
    assert checks["above_25"] == [{"cue": 1, "cps": 30.5}] and checks["above_30"] == 1
    # The command's printed result carries them for the report.
    printed = assemble._summary(checks)
    assert (printed["above_25"], printed["above_30"]) == (checks["above_25"], 1)
    assert printed["short_cuts"] == []
    rows = _part(w)
    # The reviewer sees the note on the line it may cut, and how much fits.
    assert rows[1]["notes"].startswith("reading speed: above the ceiling") and rows[1]["fits"] == "68"


def test_a_line_that_rounds_to_the_ceiling_is_not_above_it(tmp_path: Path):
    # 84 characters over 3.355 seconds: 25.04 a second, shown as 25.0. The
    # note and the number the review saves must say the same thing.
    w = _film(tmp_path, [TOO_FAST, FINE], length=3105)
    checks = assemble.run_checks(w)
    assert _warned(checks, "reading speed")[1].startswith("25.0 chars/s")
    assert checks["above_25"] == []
    assemble.review_parts(w)
    assert json.loads((w / "review" / "before.json").read_text(encoding="utf-8"))["speeds"] == {"1": 25.0}


def test_a_cut_is_listed_and_allowed_only_on_a_line_shown_above_the_ceiling(tmp_path: Path):
    w = _film(tmp_path, [TOO_FAST, FAST, FINE, FINE])
    assemble.run_checks(w)
    assemble.review_parts(w)
    _fix(
        w,
        "fix_review_01.txt",
        "1\nYolun sonundaki fenerin bekçisi\nbu sabah gitti.\n#short: where the road leads\n\n"
        "2\nDepoyu yarın boşaltacaklar.\n#short: the quay\n\n"
        "3\nOlur.\n#short: nothing\n",
    )
    checks = assemble.run_checks(w)
    assert checks["hard_fail_count"] == 0
    # A reason line is no line of the cue.
    assert assemble.load_translation(w)[0][2] == ["Depoyu yarın boşaltacaklar."]
    assert checks["short_cuts"] == [
        {"cue": 1, "left_out": "where the road leads", "file": "fix_review_01.txt", "cps_before": 30.5},
        {"cue": 2, "left_out": "the quay", "file": "fix_review_01.txt", "cps_before": 21.1},
        {"cue": 3, "left_out": "nothing", "file": "fix_review_01.txt", "cps_before": None},
    ]
    below = _warned(checks, "cut below the ceiling")
    assert sorted(below) == [2, 3]
    assert "read at 21.1 chars/s" in below[2] and "read at 17 or under chars/s" in below[3]


def test_the_listener_cannot_put_back_what_a_review_cut(tmp_path: Path):
    w = _film(tmp_path, [TOO_FAST, FINE, FINE, FINE])
    _fix(w, "fix_review_01.txt", "1\nFenerin bekçisi bu sabah gitti.\n")
    assemble.run_checks(w)
    assemble.listen_parts(w, size=50)
    budgets = json.loads((w / assemble.LISTEN_DIR / "budgets.json").read_text(encoding="utf-8"))
    # Not the first draft's 94 characters: what fits at the ceiling.
    assert budgets["1"] == 68
    # A cue with room keeps the budget it had.
    assert budgets["2"] == 46


def test_reason_lines_are_no_lines_of_the_cue(tmp_path: Path):
    f = tmp_path / "fix.txt"
    f.write_text("1\nGel.\n#short: the name\n\n2\nGit.\n# Short : the second voice\n", encoding="utf-8")
    assert srt.read_blocks(f)[0] == {1: ["Gel."], 2: ["Git."]}
    assert srt.read_reasons(f) == {1: "the name", 2: "the second voice"}
