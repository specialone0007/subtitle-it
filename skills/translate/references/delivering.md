# Deliver

## 12. Deliver

Destination: next to the video as `<video file name without extension>.srt`,
exactly the video's name, since many TVs only load a subtitle named like
the video (for an `.srt` input: the same folder, with the language part of
the name replaced by `tr`, so the input is not written over). Run
`assemble.py deliver --work 'WORK' --dest '<destination>' --backups 'CONFIG/backups'`
(add `--force` when hard fails are left after the fix rounds; no credit
flag: `deliver` reads the preferences' "Credit" beside the backups folder
itself, and the result's `credit_name` shows the name it gave), joined
after the `deliver` mark with the agents of step 11b and any of steps
10–11 not passed yet. When the destination
is this default one next to a video, add `--video '<video>'`; leave it out
when the user named another destination or the input was an `.srt`.
The file is saved as UTF-8 with a BOM. A file already at the destination
is moved to the backups folder; the result's `old_file` says what it was.
`deliver` refuses, even with `--force`, while the last `check` lists two
lines on screen at once (`overlapping`): the work folder was built
before the overlap step. Run that step of 6–7 again from `find`, then
`check` and the fix rounds of 8–9 for the lines it cut or closed
(`overlap cut`, `overlap close`), and deliver.
When it is `not Turkish` (an English `Film.srt`, say), tell the user in one
line where its backup (`backup_of_old_file`) is, and put that in the report.
With `--video`, this plugin's earlier deliveries of the film under another
name (a `Film.tr.srt` from an older version, also from the plugin's old
name turkish-subtitles) go to the backups folder too, so the TV finds only
one Turkish file: the result lists each under `moved_earlier_deliveries`
(`from`, `to`). Name them in the report and in one line to the user.

When step 2 wrote `WORK/words.json`, run
`retime.py check --work WORK --words 'WORK/words.json'` right after
`deliver`, in the same Bash call. It measures the delivered file against
the film's speech, and changes nothing. When the plan placed lines by
the soundtrack (`measured_against` is `soundtrack`), those lines are the
measure: `lines_measured`, the share that start from 250 ms before their
speech to 50 ms after it (`on_time`), how many start more than 150 ms
after their speech (`late`) and how many more than 250 ms before it
(`early`), and each line more than 150 ms late or 600 ms early (`off`)
or cut short before its last sound (`cut_short`), with its delivered
number (`n`), its time (`at`) and by how much (`ms`; a minus is early).
Otherwise (`transcript`) the measure is the transcript: `lines_measured`
(only the lines whose first word the speech reads clearly, about half of
a film's lines, not every line), the share of them that start within
300 ms of their speech (`within_ms`), and each line still more than
600 ms off (`off`) or cut short before its last word (`cut_short`).
A `cut_short` line with `overlap` true was ended on purpose where another
line starts; `cut_short_for_overlap` counts them.
With `soundtrack`, `unplaced` lists the lines that the plan could place
by nothing (`n`, `at`): no count above speaks for them.

When `deliver`'s `report_to_update` names a file, this film was delivered
before (lines fixed after a delivery, say), and that report describes the
old file: update it in place rather than leave it stale. Bring the
figures that depend on the delivered file up to date (cue count, hard
fails and warnings left, the fast lines as delivered, the on-screen text,
the goodbye, line timing from `retime.py check`), drop from `## Check
after watching` what the new delivery settled, and add one line at the
top with the date and what changed. Otherwise write it as `references/film-report.md` says.
