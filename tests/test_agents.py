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


def skill_text() -> str:
    """SKILL.md and every file it sends you to: a rule may sit in any of them."""
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(SKILL.parent.rglob("*.md")))


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert m, f"{path.name} has no frontmatter"
    return dict(line.split(": ", 1) for line in m.group(1).splitlines())


def test_every_agent_named_in_the_skill_exists():
    named = set(re.findall(r"`subtitle-it:([a-z-]+)`", skill_text()))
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


def test_only_the_agents_that_work_line_by_line_set_their_own_effort():
    # The translators (and the fix rounds, which use the same agent) run at
    # medium effort, and so do the part reviewers, the listeners and the
    # condensers; every other agent takes the session's effort.
    efforts = {p.stem: fm["effort"] for p in AGENTS.glob("*.md") if "effort" in (fm := frontmatter(p))}
    assert efforts == {"translator": "medium", "reviewer": "medium", "listener": "medium", "condenser": "medium"}


def test_only_the_judge_runs_commands():
    with_bash = {p.stem for p in AGENTS.glob("*.md") if "Bash" in frontmatter(p)["tools"]}
    assert with_bash == {"bible-judge"}


def test_the_judge_is_told_to_print_utf8():
    text = (AGENTS / "bible-judge.md").read_text(encoding="utf-8")
    assert "PYTHONIOENCODING=utf-8" in text


def test_a_fix_round_never_gets_the_chunk_output_path():
    text = skill_text()
    bullet = next(line for line in text.splitlines() if line.startswith("- Hard fails:"))
    assert "fix_r<round>_<NN>.txt" in bullet
    assert "flags_r<round>_<NN>.txt" in bullet
    assert "never its two `Write` lines" in bullet


def test_files_the_skill_sends_you_to_exist():
    text = skill_text()
    named = set(re.findall(r"\b((?:references|assets)/[\w.-]+\.md)", SKILL.read_text(encoding="utf-8")))
    held = {p.relative_to(SKILL.parent).as_posix() for d in ("references", "assets") for p in (SKILL.parent / d).iterdir()}
    assert held - named <= {"assets/preferences-template.md"}, "SKILL.md names every reference file"
    for name in named | set(re.findall(r"\b((?:references|assets)/[\w.-]+\.md)", text)):
        assert (SKILL.parent / name).exists(), name
    given = set(re.findall(r"\bSKILL_DIR/([\w./-]+\.md)", text))
    assert given == {"assets/preferences-template.md", "references/pack-tr.md"}, "the paths in commands and prompts"
    bare = set(re.findall(r"`([a-z-]+\.md)`", text)) - {"bible.md", "report.md", "review.md", "preferences.md"}
    assert all((SKILL.parent / "references" / n).exists() or (SKILL.parent / "assets" / n).exists() for n in bare), bare
    setup = (SKILL.parent / "references" / "setup.md").read_text(encoding="utf-8")
    headings = re.findall(r'see "([^"]+)" in', text)
    assert not re.search(r"see `(?:references/)?setup\.md`", text), "name the setup.md section a pointer sends you to"
    assert set(headings) == set(re.findall(r"^## (.+)$", setup, re.M))
    for heading in headings:
        assert f"## {heading}" in setup, heading


def test_learn_reads_the_shared_files_from_the_translate_skill():
    text = LEARN.read_text(encoding="utf-8")
    assert frontmatter(LEARN)["name"] == "learn"
    assert frontmatter(SKILL)["name"] == "translate"
    assert "`${CLAUDE_PLUGIN_ROOT}/skills/translate`" in text
    for name in re.findall(r"`SHARED/([\w./-]+\.md)`", text):
        assert (SKILL.parent / name).exists(), name
    assert sorted(p.name for p in LEARN.parent.iterdir()) == ["SKILL.md"], "learn keeps no copies of shared files"


def test_translate_points_to_the_learn_command_by_its_full_name():
    assert "`/subtitle-it:learn <film>`" in skill_text()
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
    # the lines show it". Two rules a viewer's fixes on one 2026 film
    # showed wrong were reworded in place: a verb may wait one cue, not
    # until the last, and the English says plainly what the source leaves
    # to the scene. That added about 200 characters. The names rule then
    # took in an animal or a thing before a name ("Fox Ollie" -> "Tilki
    # Ollie"), which a viewer chose on one 2026 film: about 50 more. The
    # units rule (Netflix Turkish guide I.13) is new ground no rule covered:
    # one 2026 film left 18 measures in feet, miles, pounds or Fahrenheit,
    # and kept a warm day's Fahrenheit as "derece". About 460 more. The
    # dash rule turned from "as many dashes as the source" to "one per
    # speaker": on one test film the source hid the second speaker of 86
    # cues, and the Turkish followed it. About 120 more. Swear words that
    # are only grumbling are new ground too: on two films 12 of 61 such
    # lines said "lanet", and two films without a word fixed in the bible
    # overused it as well. About 130 more. The list of sections at its start
    # holds no rule and is not counted.
    pack = (ROOT / "skills" / "translate" / "references" / "pack-tr.md").read_text(encoding="utf-8")
    rules = re.sub(r"\nSections:\n\n(?:- .+\n)+", "", pack)
    assert rules != pack and len(rules) <= 15_720


def test_listeners_put_a_split_sentence_in_the_turkish_order():
    # On one test film a viewer lost the thread where a sentence over two
    # cues had its verb in the first one. The listeners get the rule. The
    # translators do not: on two films a blind judge found no gain there.
    # They keep each name in its cue, and no one else may ask for that.
    listener, reviewer, translator = (
        (AGENTS / f"{name}.md").read_text(encoding="utf-8") for name in ("listener", "reviewer", "translator")
    )
    pack = (ROOT / "skills" / "translate" / "references" / "pack-tr.md").read_text(encoding="utf-8")
    assert "The verb comes last: a cue that has its verb sounds finished." in listener
    # Without a stated order between the two, a boast that ended on its
    # "if" or its "because" had that part moved before the verb.
    assert "Words saved for last stay last, and this goes before the verb rule." in listener
    assert "a name or a verb may stand one cue from where the English has it" in reviewer
    assert "each name in the cue where it is said" in translator
    for text in (pack, listener, reviewer):
        assert "name in the cue where it is said" not in text


def test_measures_are_written_in_metric():
    # Netflix Turkish style guide I.13. A Turkish viewer has no feel for
    # feet or Fahrenheit, and reads a Fahrenheit "derece" as Celsius.
    pack = (ROOT / "skills" / "translate" / "references" / "pack-tr.md").read_text(encoding="utf-8")
    assert "write measures in metric unless the unit matters to the story" in pack
    assert "feet in metres (altitude too)" in pack and "Fahrenheit in Celsius" in pack
    assert "a difference is only × 5/9" in pack
    assert "`imperial unit`" in (AGENTS / "reviewer.md").read_text(encoding="utf-8")


def test_the_rules_a_viewer_fixed_stay_as_reworded():
    # One 2026 film: a viewer fixed lines that three rules had produced.
    # A sentence held its verb for the last of several cues; a literal
    # word stayed where the English said it plainly; a Latin phrase was
    # kept because the bible had no rule for foreign phrases.
    pack = (ROOT / "skills" / "translate" / "references" / "pack-tr.md").read_text(encoding="utf-8")
    assert "a verb may wait one cue, never two" in pack
    assert "verb to the last cue; that is fine" not in pack
    for name in ("reviewer.md", "listener.md"):
        assert "one cue at most" in (AGENTS / name).read_text(encoding="utf-8")
    reviewer = (AGENTS / "reviewer.md").read_text(encoding="utf-8")
    assert "disagree on a fact, the source language wins" in pack
    assert "disagree on a fact, the source wins" in reviewer
    for text in (pack, reviewer):
        assert "leaves to the scene" in text and "plainly too" in text
    slang = (AGENTS / "bible-writer.md").read_text(encoding="utf-8").split("8. Slang and idioms:")[1].split("\n")[0]
    assert "A Latin or other foreign phrase" in slang and "gets the Turkish people say" in slang


def test_a_title_or_an_animal_or_a_thing_before_a_name_is_translated():
    # One 2026 film: a viewer chose the Turkish word for the animal before a
    # character's name over the English one. A title goes into Turkish too,
    # as the pack's own titles line says ("Bay Hartley"), so the bible
    # agents and the translators agree. Names and surnames stay as written.
    pack = (ROOT / "skills" / "translate" / "references" / "pack-tr.md").read_text(encoding="utf-8")
    names = next(ln for ln in pack.split("\n") if ln.startswith("- Keep names"))
    assert "not an animal or a thing before a name" in names and '"Fox Ollie" → "Tilki Ollie"' in names
    assert '- Titles: "Bayan Vale", "Bay Hartley"' in pack
    for name in ("bible-writer.md", "second-reader.md", "bible-judge.md"):
        text = (AGENTS / name).read_text(encoding="utf-8")
        assert "names as in the original, but a title, or an animal or a thing before a name, in Turkish" in text
        assert '"Captain Mara" is "Kaptan Mara", "Fox Ollie" is "Tilki Ollie"' in text
        assert "titles as in the original" not in text


def test_a_word_the_writer_could_not_find_is_searched_for_again():
    # On two films made from a book, four invented words differed from the
    # printed Turkish. One came from a fan page's term list, three were the
    # writer's own. A second search, with a sentence or a name that stands
    # beside the word, found all four.
    writer = (AGENTS / "bible-writer.md").read_text(encoding="utf-8")
    second = (AGENTS / "second-reader.md").read_text(encoding="utf-8")
    judge = (AGENTS / "bible-judge.md").read_text(encoding="utf-8")
    assert "mark it `guess` and list it under Guesses" in writer
    assert "only on a fan page or in a term list counts as not found" in writer
    assert '`"search": true`' in second and "At most 3 searches a word" in second
    assert "One fan page or term list is not enough" in second
    assert '"source":' in second.split("```json")[1].split("```")[0]
    assert "`source`" in judge.split("## Decide each question")[1].split("3. ")[0]


def test_a_swear_word_gets_no_fixed_turkish_word():
    # On two films the bible gave one Turkish word for each mild swear word,
    # and 12 of 61 such lines came out as "lanet". The bible says what the word
    # does in the film, and the translator finds the Turkish scene by scene.
    writer = (AGENTS / "bible-writer.md").read_text(encoding="utf-8")
    rule = writer.split("8. Slang and idioms:")[1].split("\n9. ")[0]
    assert "gets no fixed Turkish word" in rule and "no `term` decision and no `glossary.json` entry" in rule
    assert "Only a curse made up for the film's world is a term of its own" in rule
    assert "A swear word that the film makes a joke of is no term" in rule
    template = writer.split("## Slang and idioms\n")[1].split("## Titles and names")[0]
    swear = next(ln for ln in template.split("\n") if ln.startswith('- "damn"'))
    # An arrow would make the check look for one word in every cue.
    assert "→" not in swear and "no fixed word" in swear
    pack = (ROOT / "skills" / "translate" / "references" / "pack-tr.md").read_text(encoding="utf-8")
    assert '"damn" and its like are not "lanet" each time' in pack


def test_an_idiom_gets_its_meaning_and_no_turkish_built_from_its_picture():
    # On one 2026 film the bible gave a jab and its reply Turkish words made
    # from the English picture, and a slang word for a gangster as a fixed
    # term. The translator wrote them, the reviewer kept them "because of
    # the bible".
    writer = (AGENTS / "bible-writer.md").read_text(encoding="utf-8")
    rule = writer.split("8. Slang and idioms:")[1].split("\n9. ")[0].split("\n\n")[0]
    assert "when you have words that Turkish people really say in such a scene" in rule
    assert "a pun or a play on words that you can make work in Turkish" in rule
    # Translators work at the same time, so a name that comes back is agreed here.
    assert "comes back in several scenes" in rule and "gets one Turkish word with all its cues" in rule
    assert "Never build a Turkish phrase from the English picture" in rule
    assert "Nothing in this section is a `term` decision, a Glossary line or a `glossary.json` entry" in rule
    template = writer.split("## Slang and idioms\n")[1].split("## Titles and names")[0]
    joke = next(ln for ln in template.split("\n") if "the tide brought in" in ln)
    assert "→" not in joke
    world = writer.split("\n9. The film's world and register:")[1].split("\n10. ")[0]
    assert "dubbed films" in world
    # An arrow in that section is a rule for the whole film (`bible.text_rules`).
    assert "Slang itself goes under Slang and idioms (step 8), never here with a `→`" in world
    # What the speaker does with the line, and what a reply does with it.
    assert "what the speaker does with it (teases, brags, threatens)" in rule
    assert "say what the reply does" in rule


def test_a_nickname_is_a_term_and_slang_is_not():
    writer = (AGENTS / "bible-writer.md").read_text(encoding="utf-8")
    terms = writer.split("\n7. List recurring terms")[1].split("\n8. ")[0]
    slang = writer.split("\n8. Slang and idioms:")[1].split("\n9. ")[0].split("\n\n")[0]
    assert "one person's nickname" in terms
    assert "Slang that names a person, a group or a thing and comes back in several scenes" in slang
    # No example fixes slang as a term either (an informer called a rat).
    assert "muhbir" not in terms
    # Step 8 speaks of a nickname once, to send it to step 7.
    assert slang.count("nickname") == 1
    assert "One person's nickname is a name, and goes in as a term (step 7)" in slang
    second = (AGENTS / "second-reader.md").read_text(encoding="utf-8")
    extra = second.split("\n6. When you notice")[1].split("\n\n")[0]
    assert "Slang and idioms are no terms" in extra and "never add one" in extra


def test_no_reader_keeps_a_line_because_the_bible_words_the_idiom_so():
    # Each of these agents sees one part of the film: two of them must not
    # give the same person, group or thing two names.
    agreed = "slang that names a person, a group or a thing and comes back in other scenes"
    listener = (AGENTS / "listener.md").read_text(encoding="utf-8")
    leave = " ".join(listener.split("Leave a line you stopped on only")[1].split("\n\n")[0].split())
    assert "Turkish for an idiom, a joke or a slang word is no reason to leave it" in leave
    better = listener.split("## Writing a better line\n")[1].split("\n## ")[0]
    # What stays fixed is still named.
    assert "Keep the bible's names, sen/siz and terms." in better
    assert "is a suggestion" in better and "change both lines or neither" in better
    assert f"{agreed} keeps the bible's word" in better
    reviewer = (AGENTS / "reviewer.md").read_text(encoding="utf-8")
    assert "the Turkish that section gives is a suggestion" in reviewer
    assert f"{agreed} keeps the bible's word" in reviewer
    condenser = (AGENTS / "condenser.md").read_text(encoding="utf-8")
    assert f"its word for {agreed}" in condenser
    translator = (AGENTS / "translator.md").read_text(encoding="utf-8")
    assert "Where an entry gives only the meaning" in translator
    assert f"keep its word for {agreed}" in translator
    assert "write better words when this scene has them" in translator
    assert "When a reply plays on the line before, write the two together" in translator


def test_the_reviewer_puts_natural_turkish_before_reading_speed():
    text = (ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8")
    q7 = text.split("7. **Too fast?**")[1].split("\n\n")[0]
    only_tr = next(ln for ln in q7.split("\n") if 'ending "only the Turkish is fast"' in ln)
    assert only_tr.index("everything said, in wording a Turkish speaker would use") < only_tr.index("Then 17 a second")
    assert "never by a stiffer shape" in only_tr and "kept on purpose" in only_tr


def test_only_the_reviewer_and_the_condenser_may_cut_a_line():
    # A pilot on 81 real lines above the ceiling: 75 came down by wording
    # and filler alone, 6 needed a real cut. So the cutting steps are the
    # reviewer's above the ceiling and the condenser's above 20, each on a
    # line its part file marks, and no other agent reads them: the pack
    # every agent reads does not hold them.
    reviewer = (ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8")
    q7 = reviewer.split("7. **Too fast?**")[1].split("\n\n")[0]
    above = next(ln for ln in q7.split("\n") if f'starts "{assemble.ABOVE_CEILING}"' in ln)
    assert f"faster than {assemble.CEILING_CPS:.0f} characters a second" in above
    wording, voices, detail = (above.index(s) for s in ("shorter natural wording", "talk over each other", "drop detail"))
    assert wording < voices < detail
    assert "each keeping its dash line" in above and "The point of the line never goes" in above
    assert "`#short: <what was left out>`" in above and "`fits`" in above
    pack = (ROOT / "skills" / "translate" / "references" / "pack-tr.md").read_text(encoding="utf-8")
    for other in (pack, *((ROOT / "agents" / f"{a}.md").read_text(encoding="utf-8") for a in ("translator", "listener"))):
        assert "talk over each other" not in other and "drop detail" not in other.lower()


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


def test_the_listener_picks_the_weakest_lines_after_its_first_read():
    # On two films viewers stumbled on lines that every reader had passed:
    # correct, and flat. Asked to name the weakest, listeners found over
    # three times as many of them.
    text = (ROOT / "agents" / "listener.md").read_text(encoding="utf-8")
    weak = text.split("## The weakest lines\n")[1].split("\n## ")[0]
    assert text.index("## How to read") < text.index("## The weakest lines") < text.index("## Writing a better line")
    for kind in ("flat", "unclear", "copied"):
        assert f"- **{kind}**:" in weak
    assert "15 weakest lines" in weak and "Then read the source" in weak
    # Told only to keep a line when its own was no better, a listener picked
    # a viewer's worst line and kept it because it "fits the scene".
    assert "say it two\nother ways" in weak and "is no reason" in weak
    kept = json.loads(text.split("```\n")[3].split("\n")[0])
    assert set(kept) == {"n", "current", "keep"}


def test_the_listener_check_asks_whether_the_edit_reads_as_well():
    text = (ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8")
    check = text.split("## Listener check")[1]
    assert "reads at least as naturally" in check and "breaks the grammar" in check


def test_the_briefs_say_a_line_that_gives_way_stays_short():
    # A line ended where another voice starts: an agent that lengthens it,
    # or moves a left-out line's words into it, brings the overlap back.
    for name in ("translator", "reviewer", "listener"):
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


def test_the_condenser_cuts_only_a_line_marked_cut_swearing_first():
    # One 2024 film: 19 lines in 100 still read above 20 a second after
    # the review, against 5 on the median professional Turkish track,
    # whose fast lines drop filler swearing and keep each line's point.
    text = (AGENTS / "condenser.md").read_text(encoding="utf-8")
    steps = text.split("## What to do, in this order")[1].split("## Keep")[0]
    wording, joins, cut = (steps.index(s) for s in ("**A shorter wording", "**Two cues as one**", "On a `cut` line only"))
    assert wording < joins < cut
    order = [steps.index(s) for s in ("Repeated swearing", "Repeats:", "A minor turn", "Detail the viewer")]
    assert order == sorted(order) and "strongest swear once" in steps
    assert "`#short: <what was left out>`" in steps and "The point never goes" in steps
    assert "short on purpose" in text and "left-out line" in text and '"..."' in text
    assert f"`{assemble.FAST_CUT}`" in text and f"`{assemble.FAST_REWORD}`" in text
    # The join file is what `fastgate` and `check` read.
    example = text.split("`412 413 two`")[0][-200:]
    assert "`one`" in example and "`two`" in example
    assert assemble.read_join_file.__doc__ and assemble.JOIN_LINE_RE.match("412 413 two")


def test_the_second_look_picks_the_weakest_shortened_lines():
    # On two films whose 222 shortened lines were read by hand, 79 were
    # wrong. Told that most lines should pass, the second look changed 25
    # lines; told to pick one in five, 38.
    text = (AGENTS / "condenser.md").read_text(encoding="utf-8")
    look = text.split("## Second look")[1].split("## Write")[0]
    assert "`Second look`" in look and "one in five" in look
    better, longer, back = (look.index(s) for s in ("Your own better line", "a little longer", "When only `before` says it"))
    assert better < longer < back
    # Each name it reads by is one `fast_check` writes.
    written = Path(assemble.__file__).read_text(encoding="utf-8").split("def fast_check(")[1].split("def fast_gate(")[0]
    for name in ("src", "en", "before", "after", "most", "left out", "shown with", "prev", "next"):
        assert f"`{name}`" in look and name in written, name
