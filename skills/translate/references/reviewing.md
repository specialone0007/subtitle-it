# Review, Listen And Fast Lines

Sections:

- 10. Review In Parts
- 11. Listen
- 11b. Fast Lines

## 10. Review In Parts

Mark `review` with this step's first command, passing the fix rounds'
agents. Run `assemble.py reviewparts --work WORK`. It cuts the film into
parts of about 250 cues, so each line gets a careful look: each part's
reviewer compares every Turkish line with its source, and fixes missing
meaning, text on the wrong cue, wrong endings, sen/siz, and lines that
only the Turkish makes too fast. Each row shows how many characters its
cue `fits`. A line above the ceiling is the only one that may lose
content: its reviewer brings it down to `fits` and says what it left out
on a `#short:` line. Keep the result's `above_25` and `above_30` for the
report. In ONE message, start one
`subtitle-it:reviewer` subagent per part in its result's `parts`, each
with this prompt:

```
Language pack: SKILL_DIR/references/pack-tr.md
Bible: WORK/bible.md
Your part: <file>   (cues <first>-<last>)
Write fixes to: <write_to>
Write flags to: <flags_to>
Write notes to: <notes_to>
```

In the same message, run `usage.py wait` with every part's `write_to`
and `notes_to`, and go on when it ends ready or every reviewer's notice
has come. Then run `assemble.py reviews --work WORK`:
it joins the parts' notes into `WORK/review.md`. When its `notes_missing`
names a part, start that part's reviewer once more with the same prompt.

Run `check` again; a new
hard fail gets one fix round as in step 9, with `--round post`, written to
`WORK/out/fix_post_<NN>.txt`. Fix files apply in the order they were
written, so that round's files win over the review's, and so do its
speaker flags.

## 11. Listen

Mark `listen` with this step's first command, passing step 10's agents
(the reviewers). Run `assemble.py listenparts --work WORK`. It saves the Turkish
as it is now and cuts the spoken cues into parts of about 250, with the
source beside every line. Each part's listener reads the finished
Turkish first, as a native viewer would, then the source for the lines
it stops on, and rewrites the lines that read like a translation. Then it
names the weakest lines that are left and writes each one better, or says
why it stays. It writes each change with its kind and a short reason, one
JSON line a change. When `parts` is empty, go on to step 11b. In ONE message, start one
`subtitle-it:listener` subagent per part in its result's `parts`, each
with this prompt:

```
Language pack: SKILL_DIR/references/pack-tr.md
Bible: WORK/bible.md
Preferences: CONFIG/preferences.md
Your part: <file>   (cues <first>-<last>)
Write to: <write_to>
```

In the same message, run `usage.py wait` with every part's `write_to`.
Then run `assemble.py listengate --work WORK`: it
turns the listeners' change files into fix files, drops each change
whose `current` is not its cue's line, each edit that breaks a check,
goes over its cue's budget, or breaks its sentence or its repeated line,
and rewrites the fix files with the edits it kept. A dropped edit takes
the other edits of its sentence with it. A change to a line
the film says again on purpose goes to its other cues too (`copied` in
the result), and is dropped when one of them cannot take it. When its `kept` is above 0, run
`assemble.py listencheck --work WORK` and start one
`subtitle-it:reviewer` subagent with this prompt:

```
Language pack: SKILL_DIR/references/pack-tr.md
Bible: WORK/bible.md
Listener check
Your file: WORK/review/listencheck.txt
Write fixes to: WORK/out/fix_listencheck.txt
Write flags to: WORK/out/flags_listencheck.txt
Preferences: CONFIG/preferences.md
```

It reads each edit with the listener's reason, and keeps it when it says
everything the source says, or writes the line before it back. When it is done, run `assemble.py reviews --work WORK`
(it adds the listener's counts to `review.md`) and `check`. When `check`
has a hard fail on a cue in `listengate`'s `kept_cues`, run
`assemble.py listendrop --work WORK --cues <those cues>` and `check`
again. A hard fail on any other cue is handled as in step 10.

## 11b. Fast Lines

A fast scene (people shouting over each other, a quarrel, a rush of
short lines) can still show lines faster than anyone reads after the
review. Mark `fast` with this step's first command, passing step 11's
agents (the listeners, and the meaning check as `listen-check`). Run
`assemble.py fastparts --work WORK`. It saves the Turkish as it is now
and takes every line shown above 20 characters a second, with three cues
of context on each side, in parts of about 150 cues. Each part's
condenser words those lines shorter, at 17 a second where it can; on a
line above 20 it may leave content out, repeated swearing first, and
says what on a `#short:` line; and it may name two cues back to back to
show as one, with who says them. When `parts` is empty, go on to step
12. In ONE message, start one `subtitle-it:condenser` subagent per part
in its result's `parts`, each with this prompt:

```
Language pack: SKILL_DIR/references/pack-tr.md
Bible: WORK/bible.md
Preferences: CONFIG/preferences.md
Your part: <file>   (cues <first>-<last>)
Write fixes to: <write_to>
Write joins to: <joins_to>
```

In the same message, run `usage.py wait` with every part's `write_to`
and `joins_to`. Then run `assemble.py fastcheck --work WORK`: it lists
each shortened line beside the line before it, for a second look. When
its `parts` is empty, go on to `fastgate`. In ONE message, start one
`subtitle-it:condenser` subagent per part in its result's `parts`, each
with this prompt:

```
Second look
Language pack: SKILL_DIR/references/pack-tr.md
Bible: WORK/bible.md
Preferences: CONFIG/preferences.md
Your file: <file>
Write fixes to: <write_to>
```

It words the lines that fail better, or puts the old line back.
In the same message, run `usage.py wait` with every part's `write_to`.

Then run `assemble.py fastgate --work WORK` and `check`,
in one Bash call. `fastgate` holds what both looks wrote to the checks.
It drops each edit on a line the part did not offer, each edit longer
than the line it replaces, each cut on a line at 20 a second or less,
each pair the part did not offer, each pair `check` refuses, and each
edit or pair that breaks a check, its sentence or its repeated line, and
rewrites the files with what it kept. Where it refuses the second look's
line, it tries the first condenser's for the whole sentence
(`first_kept`), and a dropped edit takes the other edits of its sentence
with it. Keep its `before`, `after`, `cut`,
`reworded`, `put_back` and `joins_kept` for the report, and the count of its `dropped`. A hard
fail `check` still finds is handled as in step 10.
