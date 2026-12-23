"""Both skills keep the common layout: SKILL.md is the map, references/ holds the detail."""

import re
from pathlib import Path

import pytest

SKILLS = sorted(p.parent for p in (Path(__file__).resolve().parents[1] / "skills").glob("*/SKILL.md"))
SECTIONS = ["Rules", "Inputs", "Setup", "Steps", "Report Format", "Gotchas", "Read More"]
# After a compaction Claude Code keeps about the first 20,000 characters of a skill.
MOST = 16_000


def headings(text: str, marks: str = "##") -> list[str]:
    return re.findall(rf"^{marks} (.+)$", re.sub(r"^```.*?^```", "", text, flags=re.M | re.S), re.M)


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_skill_md_is_short_and_keeps_the_order_of_the_sections(skill: Path):
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    assert len(text) <= MOST, "move the detail of a step into references/"
    found = headings(text)
    assert "Steps" in found and found == [s for s in SECTIONS if s in found]


@pytest.mark.parametrize("file", [f for s in SKILLS for f in sorted(s.glob("references/*.md"))], ids=lambda p: p.name)
def test_a_reference_file_can_be_read_on_its_own(file: Path):
    text = file.read_text(encoding="utf-8")
    assert len(text) <= MOST, "split it by step or by topic"
    assert not re.search(r"\$\{CLAUDE_|\$ARGUMENTS", text), "Claude Code fills these in only in SKILL.md"
    if len(text.splitlines()) > 100:
        listed = re.search(r"^Sections:\n\n((?:- .+\n)+)", text.split("\n## ")[0] + "\n", re.M)
        assert listed, "a file over 100 lines starts with a list of its sections"
        entries = re.findall(r"- (.+)\n", listed[1])
        assert set(headings(text)) <= set(entries) <= set(headings(text, "###?"))
