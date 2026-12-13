"""The subagent types in agents/: each one the skill names exists, and each
keeps to a short tool list without the general Claude Code instructions."""

import json
import re
from pathlib import Path

import assemble

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / "agents"
SKILL = ROOT / "skills" / "translate" / "SKILL.md"
LEARN = ROOT / "skills" / "learn" / "SKILL.md"
ALLOWED_TOOLS = {"Read", "Write", "Edit", "Glob", "Grep", "Bash", "WebSearch", "WebFetch"}


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert m, f"{path.name} has no frontmatter"
    return dict(line.split(": ", 1) for line in m.group(1).splitlines())


def test_every_agent_named_in_the_skill_exists():
    named = set(re.findall(r"`subtitle-it:([a-z-]+)`", SKILL.read_text(encoding="utf-8")))
    files = {p.stem for p in AGENTS.glob("*.md")}
    assert named == files


def test_agents_keep_a_short_tool_list_and_skip_claude_md():
    for path in AGENTS.glob("*.md"):
        fm = frontmatter(path)
        assert fm["name"] == path.stem
        assert fm["omitClaudeMd"] == "true"
        assert fm["model"] == "inherit"
        tools = {t.strip() for t in fm["tools"].split(",")}
        assert tools <= ALLOWED_TOOLS, f"{path.name}: {tools - ALLOWED_TOOLS}"


def test_only_the_translator_reviewer_and_listener_set_their_own_effort():
    # The translators (and the fix rounds, which use the same agent) run at
    # medium effort, and so do the part reviewers and the listeners; every
    # other agent takes the session's effort.
    efforts = {p.stem: fm["effort"] for p in AGENTS.glob("*.md") if "effort" in (fm := frontmatter(p))}
    assert efforts == {"translator": "medium", "reviewer": "medium", "listener": "medium"}


def test_only_the_judge_runs_commands():
    with_bash = {p.stem for p in AGENTS.glob("*.md") if "Bash" in frontmatter(p)["tools"]}
    assert with_bash == {"bible-judge"}


def test_the_judge_is_told_to_print_utf8():
    text = (AGENTS / "bible-judge.md").read_text(encoding="utf-8")
    assert "PYTHONIOENCODING=utf-8" in text


def test_a_fix_round_never_gets_the_chunk_output_path():
    text = SKILL.read_text(encoding="utf-8")
    bullet = next(line for line in text.splitlines() if line.startswith("- Hard fails:"))
    assert "fix_r<round>_<NN>.txt" in bullet
    assert "flags_r<round>_<NN>.txt" in bullet
    assert "never its two `Write` lines" in bullet


def test_files_the_skill_sends_you_to_exist():
    text = SKILL.read_text(encoding="utf-8")
    named = set(re.findall(r"\$\{CLAUDE_SKILL_DIR\}/([\w.-]+\.md)", text))
    named |= set(re.findall(r"`([a-z]+\.md)`", text)) - {"SKILL.md", "bible.md", "report.md", "review.md", "preferences.md"}
    assert {"setup.md", "pack-tr.md", "preferences-template.md"} <= named
    for name in named:
        assert (SKILL.parent / name).exists(), name
    setup = (SKILL.parent / "setup.md").read_text(encoding="utf-8")
    headings = re.findall(r'see "([^"]+)" in', text)
    assert "see `setup.md`" not in text, "name the setup.md section a pointer sends you to"
    assert set(headings) == set(re.findall(r"^## (.+)$", setup, re.M))
    for heading in headings:
        assert f"## {heading}" in setup, heading


def test_learn_reads_the_shared_files_from_the_translate_skill():
    text = LEARN.read_text(encoding="utf-8")
    assert frontmatter(LEARN)["name"] == "learn"
    assert frontmatter(SKILL)["name"] == "translate"
    assert "`${CLAUDE_PLUGIN_ROOT}/skills/translate`" in text
    for name in re.findall(r"`SHARED/([\w.-]+\.md)`", text):
        assert (SKILL.parent / name).exists(), name
    assert sorted(p.name for p in LEARN.parent.iterdir()) == ["SKILL.md"], "learn keeps no copies of shared files"


def test_translate_points_to_the_learn_command_by_its_full_name():
    assert "`/subtitle-it:learn <film>`" in SKILL.read_text(encoding="utf-8")
    assert "learn" not in frontmatter(SKILL)["argument-hint"]


def test_the_pack_stays_within_its_size_before_the_natural_lines_rules():
    # The natural-lines rules fold into three principles instead of adding
    # one line per case: the pack is no longer than it was before them,
    # save one sentence that points to the reviewer's exception for a line
    # above the ceiling. The exception itself is in the reviewer's brief.
    # Later cases fold into rules already there: a bare "Shall we?" (two
    # delivered human lines wrong in 46 films) into "questions stay
    # questions, with the verb the scene gives", and a bare "Go!" said
    # once the driving was over into the first principle, "only as far as
    # the lines show it".
    assert len((ROOT / "skills" / "translate" / "pack-tr.md").read_text(encoding="utf-8")) <= 14_750


def test_the_reviewer_puts_natural_turkish_before_reading_speed():
    text = (ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8")
    q7 = text.split("7. **Too fast?**")[1].split("\n\n")[0]
    only_tr = next(ln for ln in q7.split("\n") if 'ending "only the Turkish is fast"' in ln)
    assert only_tr.index("everything said, in wording a Turkish speaker would use") < only_tr.index("Then 17 a second")
    assert "never by a stiffer shape" in only_tr and "kept on purpose" in only_tr


def test_only_the_reviewer_may_cut_a_line_and_only_above_the_ceiling():
    # A pilot on 81 real lines above the ceiling: 75 came down by wording
    # and filler alone, 6 needed a real cut. So the cutting steps are the
    # reviewer's, on a line its part file marks, and no other agent reads
    # them: the pack every agent reads does not hold them.
    reviewer = (ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8")
    q7 = reviewer.split("7. **Too fast?**")[1].split("\n\n")[0]
    above = next(ln for ln in q7.split("\n") if f'starts "{assemble.ABOVE_CEILING}"' in ln)
    assert f"faster than {assemble.CEILING_CPS:.0f} characters a second" in above
    wording, voices, detail = (above.index(s) for s in ("shorter natural wording", "talk over each other", "drop detail"))
    assert wording < voices < detail
    assert "each keeping its dash line" in above and "The point of the line never goes" in above
    assert "`#short: <what was left out>`" in above and "`fits`" in above
    fixer = (ROOT / "agents" / "polish-fixer.md").read_text(encoding="utf-8")
    assert "never write a `#short:` line" in fixer and "`fits:`" in fixer
    pack = (ROOT / "skills" / "translate" / "pack-tr.md").read_text(encoding="utf-8")
    for other in (pack, fixer, *((ROOT / "agents" / f"{a}.md").read_text(encoding="utf-8") for a in ("translator", "listener"))):
        assert "talk over each other" not in other and "drop detail" not in other.lower()


def test_the_briefs_say_how_a_group_of_cues_is_written():
    # Text for a carried cue is rejected, so both agents that write in a
    # polish run are told to write the holder, with the human file's dashes.
    for name in ("reviewer", "polish-fixer"):
        text = (ROOT / "agents" / f"{name}.md").read_text(encoding="utf-8")
        assert "also holds cue N" in text and "is rejected" in text
        assert "human file's, not the source's" in text


def test_the_listener_reads_the_turkish_first_and_writes_a_kind_per_change():
    # One 2026 film: listeners that read the Turkish alone and opened the
    # source only for lines they marked made half as many good changes as
    # a native read with the source beside every line.
    text = (ROOT / "agents" / "listener.md").read_text(encoding="utf-8")
    assert "over-editing" not in text and "no quota" in text
    assert "idiom, curse, insult, blessing" in text and "bookish or dated" in text
    assert "`source`" in text and "English file" not in text
    kinds = text.split("`kind` is one of ")[1].split(".")[0].split(", ")
    assert kinds == list(assemble.LISTEN_KINDS)
    for kind in kinds:
        assert f"- **{kind}**:" in text
    example = json.loads(text.split("```\n")[1].split("\n")[0])
    assert set(example) == {"n", "current", "better", "kind", "sure", "why"} and example["kind"] in kinds


def test_the_listener_check_asks_whether_the_edit_reads_as_well():
    text = (ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8")
    check = text.split("## Listener check")[1]
    assert "reads at least as naturally" in check and "breaks the grammar" in check


def test_a_sync_rebuild_shifts_the_human_file_with_the_others():
    # A polish run whose files step 3–5 moves to the audio must seed from
    # the moved Turkish file too, or every human line lands off its cue.
    text = SKILL.read_text(encoding="utf-8")
    step = text.split("## 3–5.")[1].split("## 6–7.")[0]
    assert re.search(r"Shift every file you passed to `build`, and in\s+a polish run the fitted Turkish file", step)
    seeds = re.findall(r"`polish\.py seed --work WORK --tr <([^>]+)>`", text)
    assert len(seeds) == 2 and all("_shifted.srt copy when step 3–5 shifted the files" in s for s in seeds)


def test_the_briefs_say_a_line_that_gives_way_stays_short():
    # A line ended where another voice starts: an agent that lengthens it,
    # or moves a left-out line's words into it, brings the overlap back.
    for name in ("translator", "reviewer", "listener", "polish-fixer"):
        text = (AGENTS / f"{name}.md").read_text(encoding="utf-8")
        assert "short on purpose" in text or "gives way" in text, name
        assert "left out" in text and '"..."' in text, name


def test_the_overlap_judge_writes_what_apply_reads():
    import overlaps
    import prepare

    text = (AGENTS / "overlap-judge.md").read_text(encoding="utf-8")
    example = json.loads(text.split("```\n")[1].split("\n")[0])
    for a in example["cues"]:
        if "mends" in a:
            # A repair outside a group names a cue of the group it mends.
            assert a["do"] in overlaps.REPAIR_ACTIONS and any(b["n"] == a["mends"] for b in example["cues"])
        else:
            assert a["rank"] in overlaps.RANKS and a["do"] in overlaps.GROUP_ACTIONS
        assert a["do"] != "drop" or a["reason"] in prepare.OVERLAP_LEFT_OUT
    assert any("mends" in a for a in example["cues"])
    for reason in prepare.OVERLAP_LEFT_OUT:
        assert f"`{reason}`" in text
    assert f"{overlaps.MIN_MS} ms" in text
