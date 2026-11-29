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
    # one line per case: the pack is no longer than it was before them.
    assert len((ROOT / "skills" / "translate" / "pack-tr.md").read_text(encoding="utf-8")) <= 14_486


def test_the_reviewer_puts_natural_turkish_before_reading_speed():
    text = (ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8")
    q7 = text.split("7. **Too fast because of the Turkish?**")[1].split("\n")[0]
    assert q7.index("everything said, in wording a Turkish speaker would use") < q7.index("Then 17 a second")
    assert "never by a stiffer shape" in q7 and "kept on purpose" in q7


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
