<p>
  <picture><source media="(max-width: 767px)" srcset="docs/assets/arch-title-narrow.svg"><img src="docs/assets/arch-title-wide.svg" width="100%" alt="Architecture. How one film becomes Turkish subtitles."></picture>
</p>

This page shows how the plugin works inside, for someone who is curious or wants to change it. The second page has every rule beside its reason.

<p>
  <a href="docs/steps.md"><img src="docs/assets/button-how-each-step-works.svg" height="46" alt="How Each Step Works"></a>
</p>

The pictures use lines from Harbour Lights, an invented film. *Sen* and *siz* are the two Turkish words for "you": *sen* is casual, and *siz* is polite.

## Who Does the Work

<p>
  <picture><source media="(max-width: 767px)" srcset="docs/assets/arch-team-narrow.svg"><img src="docs/assets/arch-team-wide.svg" width="100%" alt="Who does the work, shown on one line. A local model hears “Cast off.” Claude writes “Halatları çöz.” A script ticks: on time, short enough. Local Models: Hear when lines are said, and by whom, on your computer. Claude: Does what needs a feel for language: ten kinds of agent. Scripts: Do what has one right answer, like the checks."></picture>
</p>

Your own Claude Code conversation runs the show. It follows the steps in `skills/translate/SKILL.md`, runs the scripts and starts the agents.

An agent is a separate Claude, started for one job. It reads its own files, writes its own files and replies with a short summary. Your conversation never reads the film itself, so even a long film fits in it.

## The Run in Four Acts

<p>
  <picture><source media="(max-width: 767px)" srcset="docs/assets/arch-run-narrow.svg"><img src="docs/assets/arch-run-wide.svg" width="100%" alt="A run in four acts. Act One, Find: Find the film (Script), Get the subtitles (Script), Read signs on the screen (Claude), Check the timing (Local model). Act Two, Understand: Hear who is speaking (Local model), Write the film bible (Claude), A second reader answers too (Claude), Settle the differences (Claude). Act Three, Translate: Translate every part (Claude), Join and check every line (Script), Fix the lines that failed (Claude). Act Four, Check: Compare with the source (Claude), Read it as a Turkish viewer (Claude), Shorten the fastest lines (Claude), Save the subtitle (Script)."></picture>
</p>

A plus sign joins two steps that run at the same time. Inside a step, agents work side by side too: all the translators start together, and so do the reviewers.

### Act One: Find

<p>
  <picture><source media="(max-width: 767px)" srcset="docs/assets/arch-timing-narrow.svg"><img src="docs/assets/arch-timing-wide.svg" width="100%" alt="The film&#x27;s speech as sound, with three lines: You came back. I said I would. Cast off. The file shows each line too late. After the fix, each line is on its words."></picture>
</p>

A film can have several subtitle files, and one of them gives every line its time. The run picks the file whose times are most certain to fit your exact video. A local model hears when the words are said, and a script moves the lines that are off.

Signs, and words that the file leaves out, can become new lines. That is settled here, because every later step refers to a line by its number.

Moving single lines and hearing the voices run on their own only on a computer with an NVIDIA graphics card. The Guide says how to turn them on without one.

<p>
  <a href="docs/guide.md#settings"><img src="docs/assets/button-guide.svg" height="46" alt="Guide"></a>
</p>

### Act Two: Understand

The film bible is the list of decisions that every translator starts from: who each person is, who says *sen* or *siz* to whom, and one Turkish word for each term. Without it, two translators could choose differently for the same two people.

<p>
  <picture><source media="(max-width: 767px)" srcset="docs/assets/arch-blind-narrow.svg"><img src="docs/assets/arch-blind-wide.svg" width="100%" alt="Sen or siz? Three pairs of people, each answered twice. Mara to Joe: the bible writer says sen, the second reader says sen, locked. Joe to the Captain: the bible writer says siz, the second reader says siz, locked. Mara to Her Mother: the bible writer says sen, the second reader says siz, so a judge decides."></picture>
</p>

The second reader answers the same questions without seeing the film bible. Where the two differ, a judge reads the lines that the question is about. If the lines do not settle it, the judge picks the safer answer and the report tells you.

### Act Three: Translate

<p>
  <picture><source media="(max-width: 767px)" srcset="docs/assets/arch-parts-narrow.svg"><img src="docs/assets/arch-parts-wide.svg" width="100%" alt="The film is cut into parts, and every part has its own translator. A script joins the parts and checks every line. A line that fails goes back to a translator. A line that passes goes on to Act Four."></picture>
</p>

A part is about 250 lines, cut at the longest pause. Each translator gets the Turkish language rules, the film bible, your settings, and a few lines before and after its own part for context.

In this check a line can go back three times, the third time always to Claude Opus. If it still fails, it is delivered as it is and the report lists it. The exception is a line that is still missing, or a translator's file that still cannot be read: then the run stops with no subtitle.

### Act Four: Check

<p>
  <picture><source media="(max-width: 767px)" srcset="docs/assets/arch-reads-narrow.svg"><img src="docs/assets/arch-reads-wide.svg" width="100%" alt="One line, read twice. The film says “Good to see you, Joe.” Draft: “Seni görmek güzel.” The name is gone, and the wording is stiff. Review: “Seni görmek güzel, Joe.” Compares with the source and finds the missing name. Listen: “Seni gördüğüme sevindim, Joe.” Reads as a Turkish viewer and finds the stiff wording."></picture>
</p>

A listener is an agent too: it hears no sound and only reads. A script tests the changes and drops each one that adds a problem. A reviewer then reads what is left, and can put the old line back.

Last, other agents shorten the lines that are still too fast to read. Filler goes first, and content goes only from a line that is still too fast after that.

The subtitle is saved next to the video. Open questions go into the report and not into the chat, so nothing is spoiled.

## What Was Tried and Dropped

| Tried | Why It Was Dropped |
| --- | --- |
| Translators that think for a shorter time | They did as well on meaning in a blind test of 100 lines. But a second review of one film found that one line in five was not what a Turkish speaker would say |
| Listeners who open the source only for lines they doubt | On one film they made half as many good changes as listeners who have the source beside every line |
| New line numbers after a timing fix | It would break every line number that the film bible refers to |
| Reading the signs in the picture later, after the voices | A sign can become a new line, and by then the film bible already refers to lines by their number |

## Measurements

<p>
  <picture><source media="(max-width: 767px)" srcset="docs/assets/arch-minutes-narrow.svg"><img src="docs/assets/arch-minutes-wide.svg" width="100%" alt="39 minutes per run. Act One, Find: 12 minutes. Act Two, Understand: 12 minutes. Act Three, Translate: 6 minutes. Act Four, Check: 7 minutes."></picture>
</p>

The minutes are middle values from 20 runs on one Windows PC with an NVIDIA graphics card, so the four acts do not add up to the whole run. The second page has the tokens, the shortest and longest runs, and how each figure was counted.

## Where the Code Lives

| Folder | What Is There |
| --- | --- |
| `skills/` | The two commands, `translate` and `learn`, and the Turkish language rules |
| `agents/` | The instructions of each agent and the tools it may use |
| `scripts/` | The Python scripts, one job each |
| `tests/` | The tests of the scripts and of the agents' instructions |
| `docs/` | The Guide, How Each Step Works, and the pictures in `docs/assets/` |

`translate` makes the subtitle. `learn` turns the lines you fixed yourself into rules for the next film.

<p>
  <a href="docs/steps.md#scripts-and-agents"><img src="docs/assets/button-scripts-and-agents.svg" height="46" alt="Scripts and Agents"></a>
  <a href="CONTRIBUTING.md"><img src="docs/assets/button-contributing.svg" height="46" alt="Contributing"></a>
</p>
