# Changelog

## 0.30.2 (2026-12-31)

Jokes, idioms and slang now sound more like spoken Turkish. The notes
that the translators follow used to give Turkish words for each of them,
sometimes built from the English picture, and those words went into the
subtitle. The notes now say what the line means and does. They give
Turkish words only when people really say them.

- The bible writer adds Turkish to an idiom, a pun or a slang word only
  when Turkish people say it in such a scene. None of them is a `term`
  decision, so the `term rendering` check no longer forces one.
- Slang that names a person, a group or a thing gets one Turkish word for
  all its scenes, and the translator, the reviewer, the listener and the
  condenser keep it. One person's nickname stays a `term` decision.
- An old-style film gets no words that people hear only in dubbed films.
- The translator, the reviewer and the listener treat the bible's Turkish
  for an idiom, a joke or a slang word as a suggestion. Names, terms and
  sen/siz stay fixed.
- On the idiom lines of three films, two blind judges both liked the new
  wording better on 81 lines and the old wording on 48. They split or saw
  no difference on the other 164.

## 0.30.1 (2026-12-30)

A line no longer shows a second or two early because the line before it
has the same words, or because of a noise just before it. This was
rare: on 41 films four lines now start nearer to their words, and no line
moved away from them. Three of the four had the same words as the line
before, which could be checked on 11 of the films only.

- Two lines in a row can hold the same words, and a speech model could put
  the second line on the words of the first. When both models find it
  elsewhere in the second listen, what the first listen found on those
  words no longer counts, nor does a transcript that points to them
  (`retime.own_readings`).
- One model's reading from the first listen and the other's from the
  second no longer count as the two agreeing, when they would show a line
  sooner than the subtitle files in other languages start it
  (`retime.vote`).

## 0.30.0 (2026-12-28)

More lines now show at the moment they are said, and an answer no longer
stands on screen long before it is given. The Turkish gets a second look where
viewers stumbled most: on lines that are correct but flat, and on lines
that were made shorter to be readable. A word like "damn" no longer gets
the same Turkish word every time.

- Where the two speech models disagree on a line, a start that the
  subtitle files in other languages share now counts (`retime.vote`,
  `retime.by_tracks`). On two films 41 of 66 lines that were shown 0.5 s
  to 2.8 s too early now start with their words.
- A line whose Turkish leaves out the "Uh" or "Well" that the source opens
  with waits for the next word (`opener_cues`). A "Uh-huh" or a "Huh?" says
  something, so the line shows with it. In a cue with two speakers
  the second line shows when that speaker starts (`in_turn_cues`).
- A line that stays up a second or more too long ends sooner, whatever
  follows it. `retime.py check` lists the lines that nothing could confirm
  (`unplaced`).
- An `aligned.json` from an older version is made again.
- Each listener names the 15 weakest lines it left, and words each one
  better or says why it stays. A better line goes to each place where the
  film says the line again on purpose (`copied`). On four parts of two
  films, listeners changed 46 of the lines viewers stumbled on, up from 13.
- `assemble.py fastcheck` is new: a second condenser reads each shortened
  line beside the line before it. On two films it changed 37 of 79 wrong
  lines.
- The changes to one sentence are kept or dropped together. A change that
  a listener gave its row number in place of its cue number goes to its
  own cue.
- The second reader searches the web once more for each invented word the
  bible writer only guessed, and a word it found wins over a guess.
- The bible writer copies no song lyrics or book passages into its notes,
  and a writer that was stopped is continued once for the missing files.

## 0.29.2 (2026-12-26)

A subtitle no longer stays on screen for seconds after its line was said.
A Turkish track inside the video that carries another language's label is
now left out too. Its wording could reach the translators and end up in
your subtitle.

- Where two readings of the sound gave a line different ends, `retime.py`
  kept the later one. An end now needs a second witness
  (`retime.backed_ends`): the line's own last word in the transcript, or
  another reading. On 32 films the lines held over a second longer than
  the file holds them go from 466 to 84.
- Of the 1,003 lines that end sooner on those films, 21 leave before the
  last time the transcript has their last word, by 1.4 s at most.
- A line the file itself keeps up 1.5 s or more too long, before an empty
  screen, ends sooner (`retime.lingering`). `ends_trimmed` counts these.
- A line held too long could cover a spoken line that only the other
  tracks have. That line now goes in: two on one test film.
- `sources.py local` reads the text of every file it finds. Turkish text
  gets the language `tr` and is no source, and `tagged` keeps the old
  label. Azerbaijani has the same special letters and is told apart by its
  `ə` (`srt.looks_turkish`).

## 0.29.1 (2026-12-25)

Subtitles now come on time in a video whose sound starts after its
picture. Until now every spoken line in such a video came too early, by
the length of that gap, and the check at the end did not see it. If an
earlier film's lines all come early by the same amount, translate it again.

- A wav has no clock, so a gap at the start of the audio track, or in the
  middle of it, was lost when the sound was saved. The transcript, the line
  timing, the voices and `retime.py check` all counted from the first
  sound. `speakers.save_audio` now saves the sound for every script and
  writes silence where the track holds none, in a `.ts` file too.
- On one test film the sound starts 1,072 ms after the picture. The saved
  sound was 1,072 ms off and is now 0 ms off, at 5 minutes and at 1 hour
  56 minutes.
- A `words.json` or `aligned.json` from an older version is made again.

## 0.29.0 (2026-12-25)

Fewer spoken lines go missing, and a sentence shown over two subtitles
reads in Turkish order. The skill now listens to the film's dialogue
channel, so music and noise hide fewer words. It also tells you when your
copy of the film is another cut, such as an extended one.

- Whisper hears the centre channel of a surround track, as line timing
  already did. It hears the whole track when there is no centre channel, or
  when the centre has hardly any speech and the whole track gives more
  words. On six films it hears 2 to 8 more of every 100 words in the
  subtitle file. A `words.json` from an older version is made again.
- Line timing reads the film again when the transcript was heard in another
  sound than the saved readings.
- `spoken.py add` also puts in a phrase said while no line is on screen,
  when every line near it was heard, or only misheard. A quick exchange of
  up to six seconds goes in sentence by sentence. On eight films 30 phrases
  go in, 9 at most on one film.
- `srt.py fit` gives `other_cut` for a file that lines up with the film in
  stretches, each at a new offset: the least number of minutes the film has
  more or less, and where. The run tells the user before the work starts,
  and again at the end. Of 98 saved files that did not fit, it names three, all
  made for another cut; it needs a file from another release to compare.
- The listeners look for a verb that comes too early in a sentence over
  several cues. They get the rule they were missing: a cue with its verb
  sounds finished. Words saved for last, such as a boast, stay last.
- The translators keep their old rule. On two parts of two films, a blind
  judge found no gain when they had the new one.
- The `split sentence` check lets a name move to the next cue. It held each
  name in the cue that says it, which is the English order, and so it
  dropped better lines from the listeners.
- A line that ends in ".." counts as unfinished, like one that ends in
  "...". On one test film the listeners now see 189 sentences that run
  over several cues, not 114. The question check reads it the same way.
- The reviewer no longer moves a name or a verb back to the cue where the
  English has it, when both cues hold one sentence.
- On two parts of that film, listeners read the same draft with the old
  rules and with the new ones. Of 8 sentences with the verb too early, 4
  were put right and kept with the old rules, and 6 with the new.
- The message at the end says up to how many phrases are said with no
  subtitle.

## 0.28.0 (2026-12-23)

Claude now reads the instructions for a step when it reaches that step,
instead of the whole manual at the start. This leaves more of the
conversation free for your film, and the steps and rules are the same as
before.

- `skills/translate/SKILL.md` is now the map and the rules, about 13,000
  characters instead of 72,000. Each group of steps has its own file in
  `skills/translate/references/`.
- `setup.md` and `pack-tr.md` moved to `references/`, and
  `preferences-template.md` to `assets/`.
- `learn` has the same layout, and its description now says that it runs
  with or without a film's name.
- After a long conversation is shortened, `translate` reads the files of
  the current step again.
- `tests/test_skill_layout.py` checks the layout of both skills.

## 0.27.2 (2026-12-23)

A line the actor says twice no longer shows late. When someone says
"No, no, we can't" and the subtitle writes one "No", the line could wait
for the second one. It now starts the first time the words are said.

- Both speech models look for a line's words once, and often settle on the
  second time. The new `retime.said_twice` looks in the transcript for the
  line's opening just before the place they found, running straight on into
  the line said again. The line then starts there, and never before the
  subtitle file's own time.
- Words that the line before also says are left alone, since they may be
  the last speaker's.
- On 31 films with 38,398 lines placed on the soundtrack, this moves 31
  lines on 13 films, by 0.6 seconds at the median and 1.7 at most.
- `sound.said_twice` in the plan counts these lines.

## 0.27.1 (2026-12-23)

A line that the subtitle file shows a second or two after it is said now
moves back to its words. Until now the skill could hear where such a line
belonged and still leave it late. It also listens to the film's own audio
track now, not to whichever one, such as a dub, comes first in the video.

- The second listen looks at most a second and a half from a line, so it
  cannot reach words further off, and scores what it finds there low.
  `retime.vote` now takes the first listen on its own when both models
  agree, each scores 0.5 or more, the words come 0.6 to 2.5 seconds
  before the line, and the line has four words or more. A clear
  transcript or an equally sure second reading elsewhere still rules it
  out.
- On six films listened to twice, 10,050 lines in all, this moves one
  line, which was 2.2 seconds late, and the line after it then starts on
  time too. No other line changes.
- Some videos list a dub first. The scripts read that track, so the
  lines were timed to the dub's words, and the check at the end measured
  them against the dub as well. `sources.audio_track` now picks
  the first track in the film's language that is no commentary or audio
  description. With no language given, or no track marked with it, it is
  the video's default track, or the first when none is marked default.
- On one film with a dub first, this version left 115 of the 1,112 lines that
  could be measured late on the dub's track, and 1 on the film's own.
  Lines with no sure place went from 646 to 76.
- `speakers.py run` takes `--language` for the same reason. A transcript
  or a reading saved from the wrong track is made again.

## 0.27.0 (2026-12-22)

Fast scenes read better. On one 2024 film, 19 lines in 100 still read
above 20 characters a second after the review, against 5 on the median
professional Turkish track. Three changes bring such lines down, and one
fix makes more short sentences show as one cue.

- A line said over subtitles burned into the picture is shown for as
  long as they are, 7 seconds at most, so the Turkish, or a TV's
  subtitle box, covers them. A new `burned.py` finds them in the bottom
  of the picture, and the run confirms a sheet of its frames first.
  On one 2024 film the Turkish now covers 96% of the time that English
  is on screen, up from 92%, with no line made faster to read.
- A fast line starts up to half a second sooner: into the silence before
  it, and into the spare time of a slower line before it, which ends
  sooner but still reads at 17 characters a second and stays a second
  on screen. A line whose words line timing heard starts at most a
  quarter second before them: on the test film, the full half second
  showed 153 lines more than that before their words while the line
  before was still being said, and this leaves 59. The check measures
  every line over the time it is shown, and counts these in `led_cues`.
- Two cues back to back, a quarter of a second apart at most, are shown
  as one cue when the faster reads above 17 characters a second, one cue
  reads slower than it, and who speaks is known: one speaker's sentence
  runs on, both cues carry a speaker's name, or the fast-lines pass
  names the pair. The check counts them in `joined_cues`; the cue map
  lists the second cue under `with`, and `where` and the learn skill
  follow it.
- A new step, 11b, between listening and delivery: `assemble.py
  fastparts` gives every scene with a line above 20 characters a second
  to a new condenser agent. It words those lines shorter; on a line
  above 20 it may leave content out, repeated swearing first (the
  strongest swear of a turn stays), with a `#short:` line the report
  lists; and it names pairs to show as one. `assemble.py fastgate` drops
  each edit or pair that breaks a check, and counts the lines above 17,
  20 and 25 before and after.
- Line timing listens to an English film twice. The second listen looks
  close to each line, after a late scene has moved back, and the lines
  the first one left unsure go to a vote of every reading. On one crowded
  2024 film, of 1,612 lines measured, late lines go from 74 to 51 and
  early ones from 42 to 29. On three calmer films late lines go from 28
  to 24 and one line gets worse. It adds a minute or two.
- A line heard while the one before is still being said no longer waits
  for it: the line before ends once it can be read. A line shown too
  early can also move past its own old end when there is room.
- A late scene is eased in from the last line both models agree on, so a
  line already on its speech is no longer pulled early with the scene.
- `prepare.py build` removes `<font>`, `<b>`, `<u>` and `<s>` tags from
  every file it reads. A file that wrapped every line in a font tag
  joined no short sentence, and kept its subtitler credit.
- A short sentence cut over two cues is shown as one cue also when each
  part has two lines, the gap is up to a quarter of a second, and the
  whole fits two lines of 42 characters (84 in all, up from 60).
- A note such as "(in Russian):" goes with its colon, so no line starts
  with ": ".
- Line timing lets a heard line take up to 0.6 s from a line before it
  that was not heard, and a third of its time at most, up from 0.3 s and
  a fifth. On 27 films, heard lines that start more than 150 ms after
  their words went from 173 to 127.
- Line timing finds a scene that runs late also when its lines say
  "gonna" or "'cause" where the transcript writes "going to" or
  "because". On one 2024 film, a line left unmatched for it held a scene
  4 s late in place; its lines now start on their speech. On 26 other
  films no line changed.
- Line timing no longer takes a phrase said earlier in a scene as a sign
  that the scene runs late. On one 2024 film, a repeated phrase matched
  14.5 s early and squeezed the 10 lines before it into 2 s. A match far
  later than the matched lines on both sides of it is now dropped. On 27
  other films no line changed.

## 0.26.0 (2026-12-22)

Some subtitle files shorten quick speech: they drop a name or a short
phrase before a sentence ("Mara, wait" becomes "Wait"). The Turkish
followed the file, so you heard words that no line showed. Now the run
compares the film's speech with the file, puts back the names and phrases
that two speech models both hear, and translates them with the rest. The
report lists each one, and any name or phrase that is still said with no
line on screen.

- New `spoken.py add`, in step 2 before `align.py read`: it lays
  `words.json` beside the timing file's words, takes each whole phrase
  only the film has, has the models of `align.py` write down the same
  seconds on their own, and joins a confirmed phrase to its line or gives
  it a line of its own. It writes `sources/<name>_spoken.srt`, the timing
  file from there on, and `spoken.json`. A phrase counts only where the
  file has nothing, beside sentences heard as the file writes them; where
  the file words the speech its own way, nothing is added. Bare sounds,
  fillers, repeats, songs, and phrases that make a line too long or too
  fast stay out, and so does a sentence between two speakers' turns, which
  may be either's.
  The second model writes a to z only: a phrase with a number in it, or
  a word in another script, is never added. Nor is one with two or more
  names no spoken line of the file has, since noise and other languages
  come out that way; the report lists it. Speech over a song line stays
  out and is listed too. The words go in as Whisper wrote them, a
  misspelled name too.
- Line timing used to widen these gaps: a line shown early, over a
  dropped name, moved to its own first word and left the name bare.
  `transcribe.py cover` could not see it, since it runs before the lines
  move and only weighs one file against another.
- On one test film with a shortened track, 28 phrases went back in. On
  six other films, 12 in all. The second model knew 96% of 250 phrases
  said in that film and took 1 of 250 said elsewhere for one of them.
- `retime.py check` lists the phrases heard while no line is on screen
  (`said_with_no_line`), and the report puts them under "Check after
  watching". A name counts on its own; another single word, and a filler
  such as "Thank you", are passed over.

## 0.25.0 (2026-12-21)

Many subtitle files hide a change of speaker: they name the two speakers
instead of dashing them, glue the second speaker's line onto the first,
dash only the second speaker, or use another kind of dash. The Turkish
followed the file and showed two people's lines with no dash between
them; on one test film 86 lines went out that way. Now the build puts the
dash back on each hidden turn, the translators and reviewers write one
dash per speaker, and an agent who hears another number of speakers says
why in a flag.

- `build` repairs each cue's lines before the hearing-impaired cleanup
  (`srt.hidden_turns`): two speaker labels, a label inside a line after a
  sentence's end, a dash on a later turn only, en and em dashes, and a
  direction mark before a dash. A dash line that carries one sentence on
  in lower case, a sound before a dashed line, a time such as "5:00", a
  title such as "Mrs. HALE:" and a card all in capitals stay as they are. Where the English cross-check is
  the same text with dashes, its dashes are written in
  (`srt.english_turns`). `build.json` counts the repairs by reason
  (`speaker_turns_repaired`).
- Over the 1,010 source files on disk, about 1.5 million cues, the repair
  dashes 9,984 cues with a dash on the second speaker only, 662 with two
  labels, 263 with en or em dashes and 31 with a name inside a line.
- The chunks, fix-round files, review parts and listener-check file show
  `speakers: two` where the check counts two speakers and `src:` shows
  none, and `speakers: maybe two` where two sentences are glued with no
  space. The second is a hint only: it does not relax the check.
- The pack, the translator and the reviewer now say "one `- ` per
  speaker; the source's dashes are a guide". A speaker flag
  (`501: two speakers: <why>` or `501: one speaker: <why>`) lets the check
  take another count, in the flag's direction only, as the warning
  `dialogue dashes overruled`; `check` counts them in
  `speaker_flags_overruled`. A range flag is refused with a
  `speaker flag` warning, two opposite flags in one round fail as
  `conflicting speaker flags`, and the flag of the round whose fix file
  applies last wins.
- The reviewers and the listener check get a flags file
  (`Write flags to:`), and `listendrop` drops the listener check's flags
  with its edits. A dash fail in a fix round says what it needs on a `do:`
  line.
- A dash fail names why the source has its dashes, as in
  "source 2, Turkish 0 (the source names two speakers)", and gives the
  English count only when it differs from the source's.
- The address-form check leaves a cue alone as two speakers when its
  source or its English shows two, not only its timing text.

## 0.24.0 (2026-12-20)

Measures in feet, miles, pounds or Fahrenheit stayed as they were, so a
Turkish viewer read "95 derece" as boiling water when the film meant a
hot day. Now every measure is written in metric, as the Netflix Turkish style
guide asks, unless the unit itself matters to the story.

- The language pack gives the rule: feet and inches become metres and
  centimetres, miles kilometres, pounds kilos, gallons litres and
  Fahrenheit Celsius, rounded as the speaker rounds. Nautical miles,
  knots, psi, amps, volts and angles stay.
- A new check warning, `imperial unit`, names a number left before "fit",
  "inç", "mil", "libre", "galon" or "yarda", and any "Fahrenheit", so the
  reviewers convert it.

## 0.23.3 (2026-12-19)

A title before a name, such as "Captain Mara", stayed in English when
nothing in the film settled it, while the language pack tells the
translators to put titles into Turkish. Now the bible agents agree with
the pack: "Captain Mara" becomes "Kaptan Mara". Names and surnames stay
as in the original.

- The bible writer, the second reader and the bible judge take this as
  their safe default for titles, next to the rule for an animal or a
  thing before a name.

## 0.23.2 (2026-12-19)

A character called by an animal or a thing before their name stayed in
English when nothing in the film settled it. Now that word is translated
and the name kept: "Fox Ollie" becomes "Tilki Ollie". A short English
sentence cut into two cues, with the second half starting "I" ("I mean,"
then "I'd rather walk."), is now one cue, so the second half no longer
shows after its first word is said.

- The bible writer, the second reader and the bible judge take this as
  their safe default for names, and the language pack says it for the
  translators. Names and titles otherwise stay as in the original, as
  before.
- `prepare.py build` joins such a pair: the English "I" no longer reads
  as the start of a new sentence. On one 2026 film this joined 1 more
  pair, 14 in all.

## 0.23.1 (2026-12-19)

A subtitle delivered a second time by hand, after fixing lines, lost the
translator's name from its credit: "Görüşmek üzere." showed alone. Two
films shipped that way, and the upload step refused both.

- `assemble.py deliver` now reads the preferences' "Credit" itself when
  no credit flag is given, from `preferences.md` beside the backups
  folder or the file `--prefs` names. `--no-credit` and `--credit-name`
  still win, and the skill no longer passes them.

## 0.23.0 (2026-12-18)

The film bible now starts from what Turkish viewers already know. On a
two-part film from a book, the title cards were translated word for word,
the second part gave a key term another word than the first, and the
book's terms were chosen from memory.

- The bible writer looks up the title the film was released under in
  Turkey and records it as the `term:title` decision, with the title
  cards it covers. A new `title card` warning holds each of those cards
  to every word of it, and to a part number written "BÖLÜM İKİ", never
  "İKİNCİ BÖLÜM". The bible refuses a title answer that writes the part
  that way.
- For a sequel, the bible writer reads the earlier film's work folder
  (its bible, decisions, glossary and the delivered subtitle with the
  user's fixes) and keeps its names, terms and sen/siz unless the film
  gives a reason. For a film from a book that came out in Turkish, it
  uses the Turkish edition's terms and says where it found them. Each
  such question says the earlier word, and the second reader and the
  judge keep it unless the cues argue against it.
- `assemble.py deliver` returns `report_to_update` when the film was
  delivered before in this build, and the skill then updates that
  report rather than leaving it stale.
- A term answer that ends in a note after a comma, such as "Harbour
  Watch, unchanged", is checked for the word alone. On one test film,
  21 term warnings asked the subtitle to say "unchanged".

## 0.22.3 (2026-12-18)

Three check rules that undid good lines are corrected. On one 2026 film,
15 lines where two people speak lost their dashes, the Turkish kept notes
such as "(DUYULMUYOR)" from a plain source file, and a title card's colon
was rewritten as if it named a speaker.

- The dialogue-dash check also accepts the English cross-check cue's dash
  count when that cue shows two speakers, so the Turkish may follow a
  hearing-impaired English file where the timing file has no dashes. An
  English cue that runs into a neighbouring cue does not count: its
  second turn may be said there. The fail names the English count.
- Hearing-impaired cleaning keeps both dashes when a speaker label stands
  alone on its dash line and the speech is on the next line.
- A note in parentheses all in capitals, with at least 5 capital letters,
  goes from every source file, and the check fails a Turkish line that
  still holds one. Short ones that can be said aloud ("TNT") stay.
- The speaker-label check skips text on screen, so a title card with a
  colon passes.

## 0.22.2 (2026-12-18)

Three rules that made lines a viewer had to fix are corrected. On one
2026 film in Spanish, a viewer fixed 18 lines after watching it, and
three kinds of them came straight from the plugin's own instructions.
The rest were weaker word choices the rules already cover, and stay as
they are.

- The language pack said a sentence over several cues may keep its verb
  for the last cue. The viewer reads one cue at a time, so a verb now
  waits one cue at most: over 3 or more cues the Turkish becomes short
  sentences, each with its own verb. The reviewer and the listener keep
  the same limit when they rewrite a sentence spread over several cues.
- The pack and the reviewer said the source wins whenever it and the
  English disagree, so a literal word stayed where the English had the
  plain meaning (a soft word for dying, who "he" or "it" is, a habit or
  right now). The source still wins on a fact; where the English says
  it plainly, so does the Turkish.
- The bible writer had no rule for a Latin or other foreign phrase and
  kept one as it was, which every later step then followed. It now
  gives such a phrase the Turkish people say, unless Turkish speech uses
  it too.
- The pack's size limit rises from 14,750 to 14,960 characters for the
  two reworded rules.

## 0.22.1 (2026-12-17)

A run now spends less on waiting, and the subtitle it delivers is the
same. Until now the session that runs the steps woke up each time one
agent finished, only to write that it was still waiting. Those wake-ups
were a median 29 calls a run and about 10% of a run's tokens, because
each one re-reads the whole conversation. Now the session waits inside
one call until all the step's agents or scripts are done.

On two test films the whole run had 14 and then 1 such call, and the
session made 56 to 62 calls in all, against 74 to 104 before. Run time
stayed the same, and neither run sat idle. No agent reads or writes
anything different.

- The overlap judge, translators, fix rounds, reviewers and listeners
  are waited for with `usage.py wait` in the same message that starts
  them. So are the words and line timing scripts, the frame readers,
  the bible writer, the second reader and the voice mapper. The bible
  judge and second tries on files that already exist still wait on
  their notices.
- `usage.py wait` takes `--done-file` for a background script's result
  file and `--work` to accept only files written in this run. Its
  default limit is 9 minutes instead of 60, so it always ends inside the
  10 minutes a call may run. When it gives up it says how long the work
  folder has been quiet.
- `screen.py` results name the files the frame readers write
  (`write_to`, `redo_write_to`), so the wait knows what to look for.
- Steps with no decision between them are joined into one call.
- Known cost: an agent or script that dies without writing its file is
  noticed when the wait gives up, up to 9 minutes later, not at once.
  None of 129 long script starts in 40 saved runs failed.

## 0.22.0 (2026-12-14)

Every subtitle is now translated from scratch. Until now, a run that
found a human-made Turkish subtitle fitting the video kept that file's
lines and changed only what a check or a reviewer found wrong. Across
the polish runs measured, 57% of the delivered lines were the human
file's words, unchanged. In one test film three poor lines came through
that way: the reviewer was told to keep human wording, and the listener
was not allowed to change it.

Those runs were not faster or cheaper either: the two kinds of run took
about the same time and the same tokens for each cue. A run no longer
looks for a Turkish subtitle at all, so every line of a delivery is the
plugin's own, and every line is open to the reviewers and the listeners.

- Removed `polish.py`, the polish fixer and the speech checker. There
  are nine agent types now.
- Removed `build --human` and `--heard`, `transcribe.py relisten`, and
  the human file's sen and siz as evidence for the bible judge.
- `check` no longer knows carried cues, and the `carried cue` and
  `address changed` warnings are gone. So is the report's list of lines
  softer than the source, which only a polish run had.
- A fix file's reason lines are `#short:` only. The `#address:` reason
  explained a change to a human file's sen or siz.
- What a run no longer finds: on-screen text that only a Turkish
  subtitle showed (9 cues in 3 of the 6 runs that had such lines), and
  the 17 sen or siz answers in 13 runs that the human file had changed.

## 0.21.1 (2026-12-14)

A run no longer turns down a good English subtitle because of its
credit line. Many files end with a "Subtitles by" line or a site's advert
that stays on screen after the video ends, and the check read that as a
file made for a longer cut. On one test film this threw out the fullest
English file. A subtitler's credit in the film's own timing file is no
longer translated as dialogue and delivered in the Turkish file.

Every song the film keeps now looks the same. Some subtitle files show a
song as plain text with no music mark, so the translator could not tell
it was sung, and one test film got the mark on 1 of its 5 songs. Each
song is now marked for the translator and the reviewer, and a song
without its mark fails the check until it is fixed.

- New `prepare.timing_credit`: a timing-file cue whose first line opens
  with a credit word and names someone after a colon or "by"
  ("Subtitles: ...", "Captioned by ..."), or any of whose lines gives a
  web address, is left out (`left_out: "credit"`) unless the source or
  the English has words of the film there. `build` counts them in
  `subtitle_credit_cues_dropped`, and `check` reports
  `credits_left_out`. Person nouns ("Translator:") stay, since they are
  a speaker's label in a hearing-impaired file. On 1.16 million lines of
  earlier runs' tracks it matched 175 lines, all credits or adverts.
- `sources.py validate` sets aside the credits and adverts at the end of
  a file before it checks where the file ends and how much of the video
  it covers. A cue counts when `prepare.timing_credit` reads it as a
  credit, or a word in it names subtitles or a subtitle site; a word
  that also turns up in dialogue, such as "sync", does not count alone.
  Its result lists how many it set aside under `end_credits`. A line of
  the film past the end of the video still fails the file. Over 1,181
  subtitle files from earlier runs it set aside 225 cues, all credits or
  adverts.
- A cue the bible writer found sung and kept gets a `song:` line in its
  chunk and a `song:` note in the review part, even where its source
  shows plain text.
- The pack's Songs rule counts a cue with a `song:` line as a song, even
  where its source is plain text. The translator, the reviewer and the
  polish fixer follow that rule, and the reviewer never takes a song's
  `♪` off.
- New hard fail `song mark`: a kept song with no `♪`, or with no
  italics in a musical. New warning `song mark on speech`: a `♪` on a cue
  that is no kept song and that no track marks as a lyric, with `♪` or
  `#` in any track or italics in its source. Replayed on 14 earlier runs
  with kept songs, the hard fail found only the 28 unmarked song cues of
  the one test film, and the warning only a lyric of a song the film did
  not keep.

## 0.21.0 (2026-12-14)

A run's report now tells working time apart from waiting. Any stretch of
over 20 minutes in which nothing happened, such as a run waiting for an
answer or for a download, counts as idle, and the report gives the
working time without it. One test run had sat idle for over 13 hours on
a command that hung, which made it look like the slowest run of all.

Across 68 finished runs, a run at work was never quiet for more than 15
minutes, so the line leaves room. A command that should take seconds but
the Bash tool moves to the background is now treated as stuck: the run
stops it and goes on another way.

- `usage.py` finds the idle stretches between the first mark and the
  last `done`: gaps of over `IDLE_GAP_MIN` minutes between signs of work.
  A sign is a usage line, a change to any file under the work folder, or
  a moment of progress in `work/busy/*.json`. `summarize` adds
  `idle_minutes`, `work_minutes`, `idle_gap_minutes`, `idle` (each
  stretch) and each step's `idle_minutes`. For a run not marked done,
  `idle_minutes`, `work_minutes` and each step's `idle_minutes` are null
  and `idle` is empty. The report's table gains an "Of which idle" column
  when a run has any.
- New `result.busy(work, name)` and `result.progress()`: while a long
  script runs, a thread rewrites `work/busy/<name>-<pid>.json` every 60
  seconds with each time the script made progress, called once per
  transcribed segment, chunk of audio read and diarization step. A long
  transcription never looks idle, while one stuck alive on a stalled
  download adds no progress and its wait counts as idle.
  `transcribe.py` (words, run, relisten), `align.py read` and
  `speakers.py run` use it, and a new run clears the old files.
- The translate skill stops a command that should take seconds once the
  Bash tool moves it to the background, and never ends a turn waiting on
  one.

## 0.20.0 (2026-12-13)

Only one subtitle is on screen at a time now. Some subtitle files give
two voices that talk at once a line each, with times that overlap, and a
player then stacks them: three or four lines from different people, with
nothing to tell who says what. A run now keeps the line the story needs,
and ends the other where it starts or leaves it out.

No line ever starts at another time, so none comes before its words. Of
one test film's 29 such pairs, 13 were two lines said back to back, which
a script settles; a new agent judges the rest. The report lists every
line that was shortened or left out, with its time.

- New `overlaps.py`, run after `prepare.py songs` and before
  `prepare.py chunks` and `polish.py seed`. `find` sorts the overlapping
  pairs of the delivered cues. In a trim pair the later line starts at
  most 500 ms early, or at most a quarter of the earlier line and no more
  than 1.5 seconds, and the earlier line keeps 833 ms or three quarters of its
  time: the script ends it where the later starts. A group with any other
  pair goes to the judge in `overlap_groups.txt`, with context, speaker
  hints and the other tracks.
- `apply` checks the judge's `overlaps.json` against the rule, settles a
  group it cannot use by script (`unsettled`, with `errors` for one more
  try) and leaves the repairs around it out, and writes the new ends to
  `cues.json` and `timing.srt`. The old end stays under `overlap`, so
  `apply` runs again from the times `build` gave, and a later step can
  tell a line was shortened on purpose.
- New agent `overlap-judge`: ranks each line of a group (the story, other
  dialogue, background), and keeps it, cuts it where a line at least as
  high starts, or drops it. It may close a sentence cut off with "..." or
  drop a piece left alone, also just outside the group, naming the group
  it mends.
- A line left out gets `left_out: "background speech"` or `"under another
  line"`. `chunks` shows it as a comment for the scene, `songs` leaves it
  alone, `where` says why, and `polish.py seed` drops the human file's
  line for it (`turkish_cues_of_lines_left_out`).
- `assemble.py check` has two new hard fails: `overlap cut`, a shortened
  line over its room, and `overlap close`, a closed line without "...".
  Its `overlapping` lists draft cues still on screen together, and
  `deliver` refuses those even with `--force`; it also checks the file
  with its credit lines, before any file moves.
- Review parts note a shortened or closed line, listen parts have an
  `overlap` column, and such a line ends its sentence group.
- `retime.py check` marks a `cut_short` line the overlap step ended with
  `overlap: true`, and counts them in `cut_short_for_overlap`.
- `sources.py validate` fails a file with more than 30% of its cues
  overlapping another: it holds two streams of lines. One file with a
  second language under every line had 98.5%; of 953 other source files
  the highest had 10.8%. The result adds `overlapping_pairs`,
  `same_time_copies` and `overlap_share`.

## 0.19.0 (2026-12-13)

Subtitles now download from three sites, not one. OpenSubtitles allows
20 downloads a day with a free login, and a run can use 5 or 6, so a few
films in a day used it up and a film with no text subtitle on disk could
not start. SubSource and SubDL allow far more, so a run now downloads
from them first.

OpenSubtitles stays first for one thing only it can do: tell that a
subtitle was made for your exact video file. Each site needs its own
free key; the setup command now asks for all three, and one is enough.

- New `subsites.py`: `search` asks OpenSubtitles, SubSource and SubDL and
  returns one list, OpenSubtitles hash matches first, then SubSource and
  SubDL by how many words of the video's file name the release name
  shares, then the other OpenSubtitles results, 10 per language. A site
  with no key or one that fails is listed under `skipped`, and the
  others still count. `download` takes `--site` and `--id`, unpacks the
  one subtitle in a site's zip (a zip with several is refused), converts
  an `.ass` or `.vtt` with ffmpeg, and caches it by site and id.
- SubSource and SubDL have no machine-translation flag, so a result
  whose uploader note or release name says machine, AI or Google
  Translate (in English or Turkish) is left out. So are SubSource files
  of only the foreign-language parts and subtitles in several files.
- `opensubtitles.py setup` asks for the SubSource and SubDL keys too,
  each optional, and needs at least one key of the three. The keys go
  only to their own site over https; a redirect elsewhere is refused,
  and no result or error holds a key.
- The translate skill searches and downloads through `subsites.py` in
  step 2, for the source files, the Turkish file to polish and the one
  extra language. Downloads are saved as `dl_<language>.srt`.

## 0.18.3 (2026-12-12)

A leftover line no longer sticks to the bottom of the screen. Some
subtitle files made by a machine hold a stray copy of a line with a
broken end time, so a player kept it on screen for minutes, stacked under
every line after it. Such a line is now put right before the film is
translated, and the report says how many there were.

The same broken times made a run leave out the closing credit, because
the film seemed to have no room left after its last line. Both were found
on one 2026 film, whose file held 9 such lines, the longest shown 94
minutes too long.

- `srt.py` cuts an end time back to the start of the next cue when the
  cue lasts over 30 seconds and at least 3 later cues start under it.
  Near the end of a file 1 later cue is enough, when the end is also
  more than 30 seconds past the start of the last cue. Every script that
  reads a subtitle file gets the cut times, and each cut counts as a
  repair in `repairs`.
- `srt.py shift` writes a cut cue with the end the file gave, moved like
  the rest, so a shifted file is cut the same way and a `--shift-ms`
  rebuild keeps every cue number.
- `prepare.py build` drops a cut cue that the next cue follows within
  100 ms: it has no time of its own. A copy of the line beside it goes;
  one with words of its own gives them to the cue right before it when
  that stops in the middle of a sentence, and goes otherwise. The result
  has `ghost_cues` and a warning for the report. On the test film it
  dropped 4 copies, joined 1 and dropped 3.

## 0.18.2 (2026-12-09)

Fewer lines go missing, and fewer show up late. A run now takes the
subtitle file that holds the most of what is said, not only the one made
for this exact copy, so the short lines of a busy scene are no longer
left out. A file that slowly drifts out of step over the film is
stretched to fit, so each line still starts with its own words.

Two checks got sharper. A glossary answer that gives two terms their own
Turkish is read term by term, so correct lines are no longer warned, and
a line that keeps a human subtitle's italics is shown that line when it
is fixed. All four were found on one 2003 test film.

- `transcribe.py sync` fits a straight line through each part's offset.
  When a stretch of at most a frame-rate change brings the file in sync,
  the verdict says `subtitles drift` and gives `shift_ms` and `scale` for
  `srt.py shift`. When no stretch fits but every part stays near its
  speech, `line_timing` is still true. On the test film, 99.5% of 753
  lines then started on time, where 20 had been late.
- `transcribe.py cover` is new: it weighs the candidate files in the
  film's language against the whole-film transcript and counts the words
  no speaking cue holds. Another file replaces the most certain one when
  line timing can follow it and it leaves out at least 2 points less of
  the speech. On the test film it took a file that left out 0.4% of the
  speech over one that left out 10.6%; on 10 other films it kept the file
  their runs had used.
- `bible.py` term rules give a term written as a label of its own Turkish
  ("lamplighter: fenerci; lamplighting: fenercilik") that Turkish, so a
  map no longer gives every term its first label. On the test film this
  removed 10 of its 11 term warnings; over the bibles of 59 work folders,
  25 of 1428 term decisions change, all to the Turkish they name.
- `assemble.py fixround` shows a cue that keeps a human line that line as
  `human:`, and the italics failure says which side has them. The
  translator keeps a `human:` line's dash count and italics.

## 0.18.1 (2026-12-09)

A song line that two voices sing together now shows once, not twice in a
row with a dash each. A short shout such as "Go!" is no longer made more
specific than the scene shows: "Bas!" was kept from a human file after
the driving had stopped. Both were found on one 2026 film.

- `prepare.py build` keeps one turn of a cue whose turns are all lyrics
  holding the same words, or an echo of them, in the source, English and
  timing text. The dash check then asks the Turkish for one line, and a
  polish run's seed keeps one turn of a human file that writes the lyric
  once a voice. Speech said twice ("- No. / - No.") stays two turns.
- The pack's first principle says the Turkish shows the scene only as far
  as its lines do. The "Shall we?" and "Do you?" line folds into the
  commands rule, now "questions stay questions, with the verb the scene
  gives", with "Öyle mi?" still offered for a bare "Can you?", so the pack
  stays within its size limit.

## 0.18.0 (2026-12-08)

Polishing a human Turkish subtitle now loses fewer of its lines. A line
only the human file has, such as a sign, a caption or a short line the
timing file leaves out, is looked for in the picture and heard again in
the audio, and added where it is really shown or said. When a run moves
the subtitles to fit the speech, the human Turkish file now moves with
them, so its lines are no longer placed at the old times.

Two fixes to the Turkish itself: a line said again later keeps the tense
its own scene needs, and a question that loses its question mark is
pointed out to the reviewer. All four were found on one 2004 film's
polish run.

- `prepare.py build --human` makes each human line that lands on no
  timing cue and under no track's line an entry of its own, left out as
  "only in the human Turkish file", and writes every human line to
  `human_lines.json`. `screen.py frames` gives those entries frames after
  the unsure ones and lists the human lines near each frame.
- The build with `--screen` adds such a line only when a story reading
  names it. The fixer keeps only the Turkish of what the frame shows, and
  neither the fixer nor the reviewer adds a human line as a new cue or
  joins it onto a neighbour.
- `transcribe.py relisten` hears the lines still left out again from the
  dialogue channel, the centre channel of a surround mix as line timing
  takes it, and writes `heard.json`. A new speech checker agent judges
  whether the words no timing line covers say the Turkish line, and
  `build --heard` adds each confirmed line as a cue whose source is the
  heard words. The fixer keeps its human Turkish, and `deliver` lists
  those lines under `heard`.
- A `--shift-ms` rebuild in a polish run shifts the fitted Turkish file
  too, and both seed calls read the shifted copy.
- A repeated line's bible entry gives a verb that changes in its
  dictionary form, and each place takes its own tense, person and mood.
  The stem match learns the sound changes of -iyor and a softened t, so
  the echo check passes those forms.
- A cue whose source asks and whose Turkish has no question mark gets a
  `question lost` note for the reviewer. A tag, a suggestion, a name
  called out, an exclamation or a song gets none, but a Turkish line that
  still asks with a particle such as "mı" always gets it. The fixer never
  gets the note, and a fix round's gate never stops on it.
- The Turkish pack keeps a bare "Shall we?" a question, with the verb
  the scene calls for, and has a bare "Do you?" or "Can you?" ask back.

## 0.17.1 (2026-12-02)

A subtitle file in the film's own language is no longer turned down for
also subtitling song titles, signs and credits. On one 2023 film the
run turned down the right Japanese file for those extra lines and used
one machine-translated from English instead, which put three wrong
meanings in the Turkish. When a file is turned down, the reason now gives
the numbers of the attempt that came closest.

- `srt.py fit` lets a file through with 80% of its lines on speech,
  instead of 90%, when at most 7% sit only partly on speech: the rest
  are extras on silence. A line half off speech is a line timed wrong.
  `half_off` gives that share.
- Over 714 files from 51 earlier runs, every file that fitted had at
  most 4.5% half off. Three files held back by their extras had 3.3% to
  6.3% and now fit: that film's Japanese file and other-language tracks
  on two more films; a badly timed file, at 9.4%, is
  still turned down. Nothing else changed.
- When no frame-rate stretch fits, `fit` reports the attempt that covers
  the most lines. On that film it said "covers 78%" from the file as it
  was, while stretched it covered 94.8% and missed only the speech bar.

## 0.17.0 (2026-12-02)

Fewer sounds on screen. When one of two speakers in a line only makes a
sound ("- Hartley! / - Ah."), that sound is now left out, since the viewer
hears it anyway and it crowds busy scenes. It stays when the line before
or after needs it, and a sound that answers or asks a question always
stays. Lines that are only a pain, effort or laugh sound ("Oof!",
"Ouch!", "Ha-ha") are left out like "Oh." already was.

- `srt.py` adds pain, effort and laugh sounds to the bare sounds left
  out whole; "Shh", "Oops" and "Uh-oh" stay. `sound_turn` finds a
  two-speaker line whose one turn is only a sound, never right after a
  question and never one that asks.
- `prepare.py` marks that turn, shows it in the chunk as `sound turn: N`
  and counts the marks.
- The dash check lets a marked line lose that turn's dash, warns when the
  sound still stands as its own sentence, tells the reviewer whether
  each one was dropped or kept, and reports how many were. A line the
  human file joins with the next is not counted, since its dashes cannot
  tell.
- The translator drops a marked turn unless it gives a reason; the
  reviewer, listener and polish fixer follow the same rule.
- On ten test films' sources: 11 more sound-only lines left out and 50
  sound turns marked. On one test film's polish run all 15 marked sounds
  were gone from the delivered file, none of them needed.

## 0.16.1 (2026-12-02)

Five fixes found on one test film. A scene whose source timing falls many
seconds behind the speech is moved back, so its lines no longer appear
late. Time cards that speech follows at once are kept, and a song sung
between shouted lines or behind a singing label is treated as a song.

A name the film keeps as it is now stays that way in every line, and a
human subtitle that switches between sen and siz inside one scene is put
right. A hidden character left by a Windows file, which a TV shows as a
box, is turned back into the character meant.

- `retime.py` finds a scene where the timing track lags, by each line's
  first words said up to 30 s earlier, eases the lag in and out, and
  moves those lines back before the soundtrack placement. On that film
  the opening was 16 s late; its lines now land within about a second of
  the speech.
- `prepare.py` places a card shown in a pause and followed within a
  fraction of a second by other words, starting up to 1 s before its first
  frame when it has no room. A card whose words the timing file says is
  still left out.
- `srt.py` keeps plain speech between lyrics from joining or breaking a
  run that a singing tag or a repeated lyric shows is a song, and keeps a
  quoted line ending in ... in it. Nothing found before is lost on ten
  test films.
- The consistency check holds a name the bible keeps to the whole film,
  wherever the source writes it with its capital. In a polish run the
  reviewer gives the bible's sen or siz where the human file switches
  inside one scene for no reason.
- Every subtitle file read has C1 control characters (a Windows-1252
  apostrophe read as Latin-1 becomes U+0092) turned back into the
  character meant, and the build lists the repair.

## 0.16.0 (2026-11-30)

Lines that flash by too fast to read are now handled on purpose. When a
run polishes a human subtitle, the cues that subtitle says as one line
stay one line, instead of being split up and translated again as several
short, fast lines. In every run, a line that reads above 25 characters a
second is the one place where the review may leave something out, and the
report says what it left out. On one 2026 film, a polish run delivered 112
lines above 25 characters a second before and 1 now.

Lines now sit on the film's own sound. Line timing finds each line's
words in the soundtrack and starts the line just before them, or right
after the line before it when that one is still being said: on one 2026
film, late lines went from 347 to 11. A short sentence
that the source cuts into two quick cues is shown whole, and a word few
viewers would know is swapped for a plain one, in a human subtitle's own
lines too.

- New `align.py read` lays each line's words on the film's dialogue
  channel with a speech model (forced alignment) and writes
  `aligned.json`. A film in English is read by two models trained apart,
  any other language by one. It took 264 s for that film on a laptop GPU,
  and the first run downloads the models, about 1.2 GB each.
- `retime.py plan --aligned` trusts a line both models put within 100 ms
  of each other, or one model that Whisper backs (`sound.lines`). Such a
  line starts 80 ms before its first sound when it was late or more than
  250 ms early, or right after the line before it while that one is still
  being said. The line before ends sooner to make room, and the line stays
  until 200 ms after its last sound. Every other line goes the older way,
  by the transcript and the other tracks.
- On that film 1,778 of 2,047 spoken lines were placed by the soundtrack
  and 1,393 cues got new times. Lines that start from 250 ms before their
  sound to 50 ms after it went from 41% to 98%, lines more than 250 ms
  early from 446 to 1, and lines cut short from 76 to 31.
- `retime.py check` measures the delivered file against the soundtrack
  when the plan read it (`measured_against`), and gives `on_time`, `late`
  and `early` apart.
- `prepare.py build` joins a short sentence cut into two cues, in every
  run and before translation (`sentences_joined`, `whole_sentence` in
  `cues.json`). The second cue starts within 150 ms of the first, the
  first stops mid sentence, the second ends it in lower case, and the
  whole is at most 60 characters and 7 seconds. On 51 films the rule
  found from 0 to 26 such pairs a film. `polish.py seed` writes the human
  file's two halves as one sentence.
- The listener has a new kind, `rare`: a word many viewers would not
  know, in formal speech too. In a polish run `listengate` keeps a `rare`
  edit on a human line when it swaps at most 3 words in a row for at
  most 4 and changes nothing else (`human_cues_with_a_word_swapped`).

- `polish.py seed` keeps a human line that covers several cues together:
  an empty cue joins the neighbour whose human line covers at least 30% of
  its time (`CARRY_SHARE`), up to three cues, never a song or on-screen
  cue. The earliest cue holds the line, so it never starts later than the
  timing file has it; the others are carried (`carried` in
  `polish_placement.json`). On that film the cues with no Turkish after
  the seed went from 336 to 37.
- `assemble.load_film` gives every check and listing one cue per group.
  Text written for a carried cue is a `carried cue` warning and is left
  out. A holder keeps the human file's dashes and italics, or takes one
  line a speaker where the source has more dash lines.
- `layout.CEILING_CPS` is 25. A `reading speed` warning above it starts
  "above the ceiling"; `check` lists those lines in `above_25`, counts
  `above_30`, and lists `carried_cues` and `short_cuts`. Review parts show
  how many characters each cue `fits`, and the polish fixer's flags a
  `fits:` line.
- The reviewer's "Too fast?" question brings a line above the ceiling
  down by wording first, then by cutting the lesser of two people talking
  over each other to a word or two, then by dropping detail. It reports
  each cut on a `#short:` reason line. A `#short:` on a line the review
  was not shown above the ceiling is a `cut below the ceiling` warning.
  Translators, the polish fixer and the listener never cut.
- A listener's budget stops at what fits at the ceiling, so it cannot put
  back what the review cut.
- On that polish run: lines above 30 characters a second went from 44 to
  1, four cuts were reported, and no line in the film's most crowded
  scene reads above 24. Of the lines whose start could be measured
  against the speech, those more than 0.6 s late went from 9 to 6 and
  those as early from 8 to 6; lines cut short went from 9 to 2.
- On two parts of a full run of another film, the 58 lines above 25
  characters a second came down to 0 with four reported cuts, and a blind
  judge chose the new line for 52 of 57.

## 0.15.3 (2026-11-30)

"Görüşmek üzere." no longer turns up minutes into the end credits. When
a film shows its title again at the end of the credits, that title is
translated, and the goodbye used to wait for it. Over the earlier runs
this put the goodbye 2 to 7 minutes into the credits in 6 runs, once on
the start of a scene after the credits.

- On-screen text that starts more than 90 s after the end cards start
  (`LATE_TEXT_MS`, `late_on_screen`) no longer holds the goodbye back,
  and follows it in time order, unless it would start before the goodbye
  is over and half a second has passed. This narrows 0.13.2's rule that nothing
  translated follows the goodbye. Over the 51 earlier runs it moves the
  goodbye in those 6 runs only, 2 to 7 minutes earlier, and no spoken
  line or kept song ends up after it; what follows is a repeated title,
  a dedication card and a crew credit.
- `with_credit` and `goodbye_at` take the on-screen cue numbers;
  `deliver` passes them, and `credit_cues` can now name a goodbye that
  is not the last cue.

## 0.15.2 (2026-11-30)

Lyrics of songs that are left out no longer end up in the file when the
film's own-language subtitles write their songs without music marks.
A subtitler's credit from a downloaded file is no longer delivered as a
line either. On one 2023 film, about 90 lyric lines of left-out songs
and a Turkish subtitler's credit were delivered before.

- `prepare.py build` takes a cue as all song from the timing file's ♪
  when the source file marks no lyric anywhere. On that film 140 cues
  changed: 139 held the lyric in the source too, and one a name said
  over the song that the next cue also carries. Cues mixing a left-out
  song with speech went from 106 to 12, and cues the polish fixer must
  write from 183 to 89.
- `CREDIT_RE` knows subtitle credits in Turkish, Japanese, Chinese,
  Korean, Russian and Arabic. `build` leaves out a source credit where
  the timing file has only a sound, and `polish.py seed` leaves out the
  human Turkish file's credit (`turkish_credits_dropped`).

## 0.15.1 (2026-11-30)

A film in another language is now translated from its own language
more often: a run looks for the original even when the video has an
English track, and takes an original-language file made for a release
at another frame rate. On one 2023 film neither worked before, so the
run translated from English; its original-language file now fits. Lines
where a left-out song shares a cue with speech no longer fail every
check.

- Step 2 searches OpenSubtitles for the original language whenever the
  video has no file in it, even when an English one is there.
- `srt.py fit` tries the common frame-rate stretches (23.976, 24 and 25
  fps, both ways) when a file does not fit as it is, and gives the
  stretch as `scale`. `srt.py shift --scale` applies it, and
  `prepare.py build` and `retime.py` use it for the other tracks. A
  stretched track does not count towards the hint that the timing file
  sits off the speech.
- `srt.py fit` counts a line landing on a song of the timing file as
  landing on speech. A translation that subtitles the songs leaves the ♪
  off them, so on one test film 170 of 653 lines counted as landing in
  silence.
- `prepare.py songs` marks a cue that mixes speech with a line of a song
  left out (`lyric_left_out`). `assemble.py check` measures its italics
  and dashes against the speech alone, and fails a ♪ in its Turkish. On
  one test film 12 such lines failed three fix rounds, and one round put
  the song back in to pass.

## 0.15.0 (2026-11-30)

The last readers of a run now catch far more of the lines that sound
translated. They read the Turkish first, as a native viewer does, with
the film's own line beside every Turkish line, and rewrite each line a
Turkish person would not say that way. On one 2026 film, a blind judge
rated 140 of their changes better, against 62 for the old listeners; on
a second test film, 49 against 12, with no meaning lost.

- The `listener` brief is a native read. It has no quota and names
  seven kinds of problem: bookish words, idioms and curses put into
  Turkish word for word, English sentence shapes, a flat register, the
  wrong sen or siz, a sentence that does not flow over its cues, and a
  word read differently in daily speech. Its examples are invented.
- `assemble.py listenparts` puts `source` and `en` beside every line of
  a part file; the separate English files are gone. Parts are about 250
  cues, down from about 480.
- Each listener writes `W/listen/found_<NN>.jsonl`: one change a line,
  with the line it replaces, the new line, its kind, whether it is
  sure, and a short reason.
- `assemble.py listengate` turns those files into fix files. It drops a
  change whose old line is not its cue's line now, and keeps the kinds
  and reasons in `W/listen/notes.json`.
- The meaning check reads each change with its reason, and also writes
  back an edit that breaks the grammar or reads stiffer. `review.md`
  counts the kinds kept and how many were sure.

## 0.14.4 (2026-11-29)

Text a film shows on screen, such as chapter cards, is no longer lost
when only one subtitle track writes it down. Before, a line only one of
several tracks had was dropped without a look at the picture. On one
test film that cost all five chapter cards.

- `screen.py unsure_ids` now sends a one-language entry to the picture
  check, whatever the number of languages, when a track places it at
  the top of the screen (`{\an7}` to `{\an9}`, or the older `{\a5}` to
  `{\a7}`). Tracks caption text in the picture that way. Credits stay
  out, and so do lines at the bottom.

## 0.14.3 (2026-11-29)

When line timing moves a few lines near the start or end of the film,
only the frames that changed are read again. Before, one changed frame
sent every frame back to the readers. On one test film 1 of 189 frames
changed, and reading them all again cost about 200,000 tokens. Three
fixes from the last run come with it.

- `screen.py frames` keeps the reading of each new frame taken at the
  same time, with the same tone mapping and near the same entries, as a
  frame a reader already read. It writes those to
  `screen/read_kept.jsonl`, which `collect` reads like a reader's file,
  and sends only the other frames. The result's new `kept` counts them.
- The wait for a translator now ends only once each chunk's translation
  holds all of its cues. A translator that wrote its file in parts could
  end the wait early on a half-written file.
- A lyric that no track marks as a song, with no italics in its source,
  is plain speech. The check and the language pack now agree, so the
  agents no longer add and remove its italics in turn.
- A bible term answer that maps several terms itself (one rendering per
  term, split by semicolons) gives no rule. Before, each term was
  checked against the whole answer and warned on every cue.

## 0.14.2 (2026-11-29)

A run with line timing no longer reads the film's frames twice. The run
used the few minutes it waits for the film's words to read the frames,
and the step that corrects the line times then deleted them, so they
were all read again. On one test film that cost about 110,000 tokens and
3 minutes in each of two runs. The frames are now read while the run
waits, and kept whenever the corrected times ask for the same frames.

- The picture step saves the frames and starts the readers right after
  the first `build`, and the timing file is checked against the speech
  while they read. Before, the skill put the check first.
- When the check changes the times, a `build` with the new
  `--keep-screen` takes them and `screen.py frames` runs again. It keeps
  the frames and what the readers wrote when it would save the very same
  frames (`unchanged`), and saves new ones otherwise.
- On that film the frames picked before and after line timing were the
  same 155 frames.
- A shift of the whole file, or line timing that moves the film's first
  or last spoken line, asks for other frames: they are read again, as
  before this release.

## 0.14.1 (2026-11-29)

A line the film says twice on purpose now reads the same both times.
When one character throws another's words back at them an hour later,
the viewer should hear the same line again. The two places are
translated by different agents that never see each other's work, so
until now they could come out in other words. The film bible now gives
one Turkish wording for each such line, and a new check compares the
places even when the line is cut over other cues the second time. On one
2026 film, a line said in one cue came back 50 minutes later over two
cues in another word order: the check now names it, and is quiet once
the two match.

- The bible has a new section, "Repeated lines": each line the film says
  again on purpose, the cues of each time it is said, and its Turkish.
  The translator writes that Turkish in every place.
- `bible.py` reads a repeated-line note by its brackets. Before, a ";"
  inside brackets cut one line in two and paired cues of different
  lines. On that film it built 2 wrong groups from a note of 3 lines; it
  now builds the 3 right ones.
- `assemble.py check` compares each such line place by place. A place is
  the cues that say the line once, up to 3. `repeat drift` matches one
  cue against one cue with the same source words, so it could not see a
  line cut over other cues.
- Where the source says the same words each time, a difference is a
  `bible repeat`. Where a word changes, it is the new warning
  `bible echo`, which goes to the reviewer and not to the polish fixer.
  A place that holds every word of the bible's Turkish, with any ending,
  passes, and may say a word more than the bible quotes when its source
  does. Where the source says the same words each time, such places must
  still agree with each other.
- Where the bible gives a line's Turkish, that is the wording to match.
  `repeat drift` names no cue of such a line.
- A bible note that names two cues for another reason ("terse both
  times") is no repeated line: the places must say the same source
  words, or share a word of four letters or more.
- A repeated-line note may give each place its own brackets. A number
  inside the quoted line is not read as a cue, and neither is one in the
  words around two such brackets ("50 minutes later").
- The note quotes the Turkish to match, so the reviewer of one part can
  match a line in a part it never reads. A repeat note in a review part
  is cut at 250 characters, not 100, so the wording, its cue and the
  cues the line goes over here all stay. Every cue of the place to match
  is told to keep its wording. The listener's file lists such places
  under `echo`, and an edit that makes them differ is dropped.
- Docs: `cue_map.json` maps the draft's numbers, not the delivered
  file's. A credit cue at the top moves every delivered number up by
  one, and `delivered_map.json` is the map for those. The skill and
  `ARCHITECTURE.md` said otherwise.

## 0.14.0 (2026-11-29)

A line now shows when it is said. Some subtitle files start every line
the moment the one before ends, so a line can show a second or more
before its speaker opens their mouth, or after they are done. A run now
listens to the whole film on your computer, compares each line with the
subtitle tracks in other languages, and gives such a line its own time.
The text of a line never changes, only its times. On one 2026 film,
lines more than 0.6 seconds off their speech fell from 42 to 17, and the
run took no longer than before.

- New setting `Line timing` (`yes`, `no`, `auto`; default `auto`). `auto`
  runs it when an NVIDIA GPU is found. A preferences file without the
  section means `auto`.
- `transcribe.py words` transcribes the whole film once and saves every
  word with its time as `words.json` in the work folder. A later run on
  the same video reads the file. On that film it took 3 minutes 50
  seconds on a laptop GPU, beside the other steps.
- `transcribe.py sync --words` checks the timing file against the whole
  film from those words, in place of six 3-minute stretches.
- New script `retime.py`. `plan` reads each line against two witnesses:
  where the speech says the line's own first and last words, and a start
  that tracks in other languages share. A line moves when both agree, or
  when the speech alone is clear. It stays when other languages share a
  start at its own time, and when a move would leave a neighbour no
  room. A line also stays on screen until its last word is said.
- `prepare.py build --retime` applies the plan. Cue numbers and text stay
  as they were. Its result gains `timing_chained`, the share of lines
  that start within 50 ms of the end of the one before, and
  `retimed_cues`.
- `retime.py check` measures the delivered file against the speech. The
  report has a new "Line timing" part, and "Check after watching" lists
  each line still more than 0.6 seconds off, by its time.
- Without line timing, the report warns when `timing_chained` is 0.3 or
  more.
- On that film, 229 of 2,047 lines got a new start, 29 of them by more
  than 0.6 seconds. Of the 997 lines the speech reads clearly, those
  within 0.3 seconds of it rose from 72.0% to 90.5%, and lines cut off
  before their last word fell from 39 to 9. The run took 40.2 minutes
  against 41.5, with the same agents.
- Not fixed, by design: lines in fast exchanges, where they overlap or
  leave each other no room. They stay as the timing file has them.
- On-screen text that prints who says a line, as a recap does, keeps the
  name as `Mara: ...`: ordinary letters, a colon, on the line with the
  speech. The language pack and the translator and reviewer briefs say
  so. A new warning, `bare name`, goes to the reviewer for on-screen
  text that opens with a name in capitals and no colon. On that film it
  finds the 3 lines of the opening recap, among 48 on-screen texts.
- The doc pages under `docs/` are merged into three files: `README.md`
  for using the plugin, `ARCHITECTURE.md` for how it works inside, and
  `CONTRIBUTING.md` for sending a change. An old link to a `docs/...md`
  page no longer works, and `docs/` now holds only the pictures.
- The translate and learn skills point to the README's Install section
  when a tool is missing. That section was called Quick start before.

## 0.13.9 (2026-11-28)

The docs are easier to read, and nothing in the repository points at a
real film any more. Every doc page now opens with a picture and a short
summary, with the exact rules folded below it. Runs behave as before:
this release changes how no script or check behaves.

- Every page under `docs/`, and the README, puts a picture and a short
  summary first. The long rules sit in collapsed sections below it.
- The root `ARCHITECTURE.md` moved to `docs/reference/ARCHITECTURE.md`.
  Its steps are split over four act pages under `docs/reference/run/`
  with new headings, and the README has fewer sections, so an old link
  to a section of either file no longer lands on it.
- Examples and test text use an invented film, "Harbour Lights", with
  invented people and lines. This covers the agent briefs, the Turkish
  pack, script comments and the test fixtures.
- `AGENTS.md` and `CONTRIBUTING.md` state the rule: never name a film, and
  never borrow a film's character names, lines, song words or plot.
- `tests/test_no_film_names.py` fails when a doc or a code comment gives a
  title followed by its year in brackets.
- Download figures in the docs are totals only.

## 0.13.8 (2026-11-26)

Two changes from one 2026 film. Reading the text on screen
cost about a fifth of that run's tokens, mostly on frames that were black
or showed the same card again. Those frames now go to no reader, and they
still keep their reading. The run also shipped terms written two ways
("polis memuru" next to the bible's "Şerif Yardımcısı") and 22 repeated
lines worded two ways. The term check now covers more of the bible and
needs every word of a rendering. Lines the bible says are said word for
word now go to the fixer.

- `screen.py frames` marks a frame `dark` when no pixel is brighter than
  grey 20 of 255. It marks a frame `same_as` the frame that opened its run
  when every tile of a 96x54 grid stays within 4 grey levels of it.
  Neither is sent to a reader; `collect` gives a dark frame no text and a
  repeat its run's reading. On that film, 241 of 300 frames
  were sent (21 dark, 38 repeats), and the readings came out the same.
- The screen reader may answer `shows_entry` with a list when one card
  shows several entries. A single id or `null` still parses.
- `term rendering` also checks name decisions on the cues each one cites,
  and the bible's own `"term" → "rendering"` lines in World, Glossary and
  Titles. It now needs every word of a rendering in any form, so
  "Liman Meclisi Başkanı" fails where the bible says "Liman Kurulu
  Başkanı".
- A repeated line in a group the bible says is said word for word is a
  `bible repeat` warning. `polish.py flags` sends it to the polish fixer
  with the wording to match. Each repeat warning records the cue it should
  match, and `reviewparts` tells that cue's reviewer to keep its wording.

## 0.13.7 (2026-11-26)

Two of the automatic checks fought the translation rules. Songs the pack
puts in italics failed the italics check when the source file showed the
lyric plain, so a fix round took the italics off again. And Danish,
Norwegian and Swedish files mark a sentence that runs on into the next
cue with " -" at the end of one cue and "- " at the start of the next;
the dash check took that "- " for a speaker, so closing cards in Turkish
started with a dash and read like dialogue. Both now pass as they
should. One 2026 film hit both: song cues 853 to 857 and
the closing cards 2091, 2094 and 2098.

- The `italic tags` check lets a song cue be in italics where the source
  is plain. A cue is a song when the build marked it `song`, or when any
  source track (the timing file, the source or the English track) shows
  a ♪ or ♫ on it. Italics added to speech still fail.
- The `dialogue dashes` check no longer counts a leading `- ` when the
  cue before it, in time order, ends with ` -` and the words after the
  `- ` go on in lower case (`srt.continues_from`, `srt.dialogue_dashes`).
  A cut-off word (`I was-`), an interruption followed by a new speaker in
  a capital (`If you don't -` / `- I won't.`) and an on-screen card with
  two real speakers keep their dash check.
- `polish` follows both rules when it seeds a delivered Turkish file: it
  keeps a song's italics and drops a continuation `- `.
- The Turkish pack, the translator and polish-fixer prompts and
  `ARCHITECTURE.md` state both exceptions.

## 0.13.6 (2026-11-23)

A subtitle built into the video can still sit a fraction of a second off
the speech. The plugin now checks the timing file against the film's own
speech when the other subtitle tracks hint that it is off, or when the
file's timing is not certain (it is not a built-in track or an
OpenSubtitles hash match), and moves it onto the speech before the
translation starts. One 2026 film was delivered 0.65 s late on
every line; this check finds it and fixes it.

- `transcribe.py sync --video V --timing T --language xx` transcribes six
  3-minute stretches with Whisper large-v3-turbo and matches each timing
  cue's first three words to where they are said within 20 s. A cue whose
  opening the transcript says twice there, or that a nearby cue shares,
  is left out. It reports the median gap less Whisper's 150 ms lead
  (`offset_ms`), the middle half's spread, the share within 400 ms of the
  median, the offset per stretch, a verdict and `shift_ms`. It shifts
  only with 30 or more lines matched, half of them near the median, and
  no two stretches with 15 or more matches over 700 ms apart.
- Measured: that film's built-in English track, 579 ms late (raw
  median gap 729 ms, 103 lines, stretches 398 to 670 ms; shift −580).
  Two films whose tracks are in sync: raw gap 158 ms and 164 ms. Whisper's own
  transcript of the late film against the same audio: 5 ms. The 150 ms
  lead comes from the two films in sync.
- `prepare.py build` reports `on_screen.tracks_offset`: how many other
  tracks fit, how many put the timing file more than 300 ms off the same
  way, their median, and `check_audio` when at least three do and they
  are more than half of those that fit. Forced tracks and tracks in the
  timing file's own language are left out. A `--shift-ms` rebuild drops
  the field, since the tracks were lined up with the unshifted file.
- `speakers.py run --expect-offset-ms N` takes a best offset within
  300 ms of N that beats every offset away from it, even when it does not
  stand out from chance on its own, and sets `sync.agrees_with_tracks`.
  On the late film its best offset, 700 ms, matched 58 speech starts
  against 52 for the next and was thrown away. `sync.best_offset_ms` is
  now always reported.
- The translate skill runs the check after step 2's first `build`, before
  the picture is read and before anything cites a cue number, so a shift
  is a plain `build` again with the shifted files. It skips the speakers
  sync check once this check has measured the file, and the report gives
  the offset, the lines matched and whether the files were shifted.

## 0.13.5 (2026-11-21)

The plugin now says plainly that it translates into Turkish, the README is
easier to scan, and every version from here on gets its own GitHub release
with notes a user can read.

- The README, the plugin and marketplace descriptions, `ARCHITECTURE.md`
  and the title card say the plugin translates from any language into
  Turkish, the only target language for now. Nothing promises more.
- The README has status badges, Quick start straight after "What you get",
  and shorter "What you get" bullets; the exact rules stay in
  `ARCHITECTURE.md`. `docs/assets/social-preview.png` is the title card
  at 1280x640, for the repository's social preview.
- A push to `main` with a new version in `plugin.json` tags that commit
  and publishes its release (`.github/workflows/release.yml`). The notes
  come from the changelog entry through `.github/scripts/release_notes.py`:
  the opening paragraph, the bullets folded under "Technical notes", how to
  update, and links to the entry and the changes since the last release.
- Bug reports and feature requests have issue forms; security problems go
  to `SECURITY.md`. `CONTRIBUTING.md` says how a release is made and what
  a changelog entry and a bug report should hold.

## 0.13.4 (2026-11-21)

The on-screen text `build` finds no longer depends on the order the
session lists the other subtitle tracks in.

- `prepare.py build` puts the `--track` files in order itself
  (`prepare.order_tracks`): the first one given (the original language)
  stays first, then every English track, then the rest. The English
  tracks and the rest each go by file number, so `track2.ar.srt` comes
  before `track10.fin.srt`, with downloads after them by name. Forced
  tracks are ordered the same way, after the tracks. A sign's text and
  times, its id and the track list in `build.json` now come out the
  same however the tracks after the first are listed, and the build with
  `--screen` finds the ids `screen.py frames` saw.
- Two runs of one 2026 film with 39 other tracks had listed them
  in number order and in name order. The old code gave 32 of the 53
  on-screen entries different text or times: the title card came from
  the Arabic track in one run and the Hebrew track in the other, and was
  delivered as two different titles. Both orders, and the reverse, now
  give byte for byte the files of the run that used number order.

## 0.13.3 (2026-11-21)

Finding a film's sources and building its work folder take seconds
instead of minutes, and the picture check costs fewer tokens. Every file
the steps write is the same as before.

- `sources.py local` reads the video once for all its text subtitle
  tracks: one ffmpeg call writes every track. A track that call leaves
  missing or empty, and every track of a call that fails, is extracted
  again on its own as before, so one bad track never loses the others.
  A command line that would pass Windows' 32,767-character limit is
  split over a few calls. On a film with 41 text tracks this step took
  11 s instead of 114 s on a warm disk (310 s in a real run).
- `srt.fit` scores the 260 or so offsets it tries on whole milliseconds,
  without building shifted cues and their timestamp text for each one.
  It gives exactly the answers it gave before (checked on 221 pairs of
  nine films). `prepare.py build` with 39 tracks took 12 s instead of
  59 s on one film and 22 s instead of 95 s on another, with the same
  files written; `build` runs two or three times a film.
- One `screen-reader` reads at most 40 frames (`screen.PER_READER`), not
  150, so more readers run at once and none carries a long conversation:
  in the measured runs each of two readers re-read about 184,000 tokens
  on every call. Every batch holds 20 frames but the last (150 used to
  leave a batch of 10 at each reader's end), and every reader still
  reads each batch fresh.

## 0.13.2 (2026-11-20)

The goodbye waits for the film's real end, and a text the picture shows
once becomes one cue.

- "Görüşmek üzere." now comes after every translated line, and starts on
  the cut to black that leads into the end cards the frames showed
  (credits, a title card, closing text or a logo). With no such black it
  starts on the first end card, and with no end cards 3 s after the last
  line. A card counts only when a card with other text follows within
  10 s, or it is still up in the last frame saved from a tail that ended
  with the video, so a stray logo inside the story does not count. A fade to black inside the
  last scene no longer takes it: on a test film it had come a minute
  before the credits. This reverses 0.13.1's rule that put the goodbye
  before an end title; the title is translated, so it now comes first.
- `deliver`'s `goodbye` names the rule that placed it: `cut to black
  before the end cards`, `first end card`, `after the last line` or `no
  room`. The report lists the last two under "Check after watching" for
  a video input.
- `screen.py collect` joins neighbouring frames whose text differs only
  in case, punctuation or line breaks, and a sign read once as a caption,
  so one sign no longer becomes two cues. A text read from the picture
  stays up until the next saved frame (1.5 s at least, at most 1.5 s
  past its last frame), never into the next cue.

## 0.13.1 (2026-11-19)

Fewer background signs become subtitles, and the goodbye lands on the
film's cut to black even after a long epilogue.

- With six or more other languages among the tracks that fit, a line
  the timing file lacks is added only when three quarters of them show
  it (`prepare.SHARE`), not any two; the timing file's own language does
  not count. A line shown by fewer is left out as `too few languages`,
  and `screen.py frames` sends it to the picture check, so a sign the
  film wants read still comes back. Below six languages, two still
  prove a line. On a test film with 31 other languages this kept the 18
  story texts and dropped 19 shop signs and credits shown by 5 to 21.
- Basque subtitle credits ("Azpitituluak:", "Ikuskatzailea:") are read
  as subtitle credits. With six or more other languages, a line shown at
  the same time as another track's subtitle credit is left out with it
  as a credit, since a credit reads as one in some languages only
  ("Creative supervisor" does not); the picture can still bring it back,
  and the cue then takes the text of a line that is not a credit.
- `screen.py ends` finds black with up to 2% of the picture lit
  (`pic_th=0.98`, was 1.0), so a title fading in over the cut to black
  no longer hides it.
- `assemble.py deliver` also puts the goodbye on a black stretch more
  than 30 s after the story when the frames show a title card, closing
  text or the credits within 12 s of its start. Without that, the 30 s
  rule stands.

## 0.13.0 (2026-11-19)

Title cards and signs are now read from the picture itself: when the
tracks hold exactly one other language, the texts only it shows are
checked against the video, and story texts no track holds are added as
cues of their own.

- `sources.py others` counts the other languages among the usable
  subtitle candidates and names one download, French then Spanish, only
  when fewer than two are found. `prepare.py build --timing-language L`
  records the count of tracks that fit in `build.json`.
- New `screen.py frames` saves frames with ffmpeg from the start to the
  first spoken line (2.5 minutes at most) and for 2.5 minutes after the
  story's end, plus, when the tracks hold exactly one other language, 5
  frames for each text only it shows outside those two stretches; 300
  frames at most, HDR tone-mapped when ffmpeg can. It writes
  `W/screen/frames.json` and batches of 20 frames.
- New agent `agents/screen-reader.md` reads the frames and writes one
  line per frame: the text word for word, its kind, whether the film
  wants it read, and the entry it shows. `screen.py collect` checks the
  lines, sends missing or bad frames back once, and joins neighbouring
  frames into readings.
- `prepare.py build --screen` adds an unsure or left-out entry as a cue
  when the picture shows it, and adds a story text no track holds as a
  cue of its own under the usual coverage and room rules. Credits, logos
  and background text are never added.
- In a `--shift-ms` rebuild a picture entry keeps its video time and its
  cue number, and is shown at its own time when the shifted lines leave
  room there, even before a cue with a lower number. No cue is ever
  renumbered, so the bible's cue citations stay true. The draft and the
  delivered file are written in time order, and `check` and the listen
  parts measure gaps, reading speed and sentences in time order.
- `deliver`'s report lists every entry the picture looked at, and each
  picture text the shift left with no room, with its video time, to be
  added by hand.
- The translate skill runs all of this in step 2 for a video input.

## 0.12.0 (2026-11-19)

Every on-screen text the other subtitle tracks show is now recorded, the
closing credit starts on the cut to black after the story, and delivered
files lose three kinds of stray marks.

- `prepare.py build` writes `W/on_screen.json` on every build: each text
  the other tracks show, with its time and its state, added as a cue or
  left out with a reason (one language only, no room, a subtitle credit,
  a song line, or shown during a song or a sound). A cue that is
  on-screen text is never marked a song, a sound or a bare sound, and
  `check` fails when one is not delivered.
- `build --shift-ms N` moves the earlier build's on-screen entries by N
  instead of finding them again, so a sync rebuild keeps every cue number,
  and running it twice gives the same files.
- `deliver` returns the report's on-screen section and stops before any
  file moves when `on_screen.json` is malformed. The review and listen
  parts mark on-screen cues.
- New `screen.py ends` reads the 2.5 minutes after the story's last line
  with ffmpeg and records the black stretches in `W/screen/ends.json`.
  The translate skill runs it in the background for a video input.
  `deliver` then starts "Görüşmek üzere." on the first black stretch
  within 30 s after the story, and falls back to the old rule when there
  is none or ffmpeg is missing. The result's `goodbye` says which placed it.
- A `♪` that opens a lyric and is not closed on its line now covers the
  rest of the cue, so a lyric cut off by speech is left out like any song;
  a `♪` at the end of a line closes the lyric.
- `check` fails a Turkish line with a listing slash (` / `) that the
  source and English lines lack, removes `{\an8}`-style position tags so
  every line stays at the bottom of the screen, and a film marked
  `"musical": true` in `songs.json` is delivered without music notes.

## 0.11.0 (2026-11-19)

Title cards and signs the English track leaves to the picture are now
translated when other subtitle tracks show them, and the closing credit
follows the story instead of the last end title.

- `prepare.py build --track LANG=PATH` and `--forced-track LANG=PATH`
  (both repeatable) add lines the timing file lacks as cues of their own,
  marked `on_screen` in `cues.json`. A line is added when tracks in two
  languages show it at the same time, or a forced track shows it; a line
  in one language only is counted in `build.json`, not added. Subtitle
  credits, song lines and bare sounds are never added, and an added cue
  needs 700 ms of room between its neighbours.
- The translate skill passes every other non-Turkish track as `--track`
  (forced-only ones as `--forced-track`), repeats them on the sync
  rebuild, and reports what was added. Chunks mark such a cue
  `[on-screen text]` with the other languages' wording below it.
- The closing credit "Görüşmek üzere." starts 3 s after the story's last
  line, the last cue that is not on-screen text (a kept song counts), in
  the first free 2 s from there, and ends 0.1 s before the next cue. With
  no free 2 s, or no story cue, it follows the last cue by 3 s as before.
  With `--video` it still stays inside the video's length.
- `delivered_map.json` numbers the draft around the credits wherever they
  fall, so `where` stays right when the closing credit is not the last cue.
- `build` clears `W/screen/` of an earlier run.

## 0.10.1 (2026-11-18)

The credits get more room at both ends.

- The opening credit "İyi seyirler." starts at 3 s instead of 1 s, so it
  shows from 0:03 to 0:07. A film that speaks before 7.5 s gets a shorter
  opening, 3 s at least, and one that speaks before 6.5 s none.
- The closing credit "Görüşmek üzere." starts 3 s after the last line
  instead of 1 s, so it no longer runs straight on from it.
- With `--video`, `deliver` reads the video's length with ffprobe and keeps
  the closing credit inside it: it moves earlier, to half a second after the
  last line at most, then ends with the video, kept for 3 s at least; with
  under 3.5 s between the last line and the video's end, there is none.

## 0.10.0 (2026-11-18)

The delivered file signs off with the translator's name, and a polish run
keeps the human file's wording unless a real check fails.

- The delivered file carries a short credit at both ends, one screen of
  4 s each: "İyi seyirler." over the translator's name from 1 s, and
  "Görüşmek üzere." over the name 1 s after the last line (the greeting
  alone when no name is set). A film that speaks before 5.5 s gets a
  shorter opening, 3 s at least, and one that speaks before 4.5 s none.
  Only the delivered file has it; the draft, the checks and the reviewers
  never see it.
- `assemble.py deliver --credit-name NAME` and `--no-credit`, set by the
  new `Credit` preference (`on` or `off`, with the name on the line below).
  The file holds no web address, since some subtitle sites remove files
  that do.
- `delivered_map.json` moves its numbers down past an opening credit and
  lists the credit cues under `credits`; `learn.py diff` skips them, so an
  edit to the credit teaches nothing.
- Polish run: a human line keeps its words unless it fails a real check; a
  word the bible prefers is not by itself a reason (reviewer item 15).
- Polish run: the listener now runs too. `listenparts` marks untouched
  human lines (`human` column) and skips parts that hold only such lines;
  `listengate` drops an edit to one.
- Polish run: repeat drift is a reviewer-only warning, like reading speed,
  so the polish fixer no longer copies one wording of a repeated line over
  every scene. Reviewers and translators match a line the viewer should
  recognise and word a stock phrase for its own scene.
- The bible writer gives address words ("abi", "dostum", "kanka") per pair
  of characters, never one word for every listener.
- Step 4 keeps the voice round's answers (`WORK/second.voices.json`) for
  step 5's `compare`, unless `bible.py voices` gave up.

## 0.9.0 (2026-11-16)

Lines read the way Turkish people say them: a listener reads the finished
Turkish as a viewer before delivery, and a fast line gets more time on
screen instead of a stiffer wording. On a full rerun of one 2026 film the
listen step changed about 1 line in 42 and the meaning check made fewer
errors than the delivered file; the delivered file, after about nine fix
rounds, still read slightly better.

- New step 11, Listen: one `listener` per part of about 480 cues reads
  the Turkish alone and rewrites lines that do not sound like the
  character speaking Turkish (`agents/listener.md`). `assemble.py
  listenparts` writes the parts with each cue's character budget, its
  sentence group and its repeated lines; `listengate` drops an edit that
  is over budget or gives its cue, sentence or repeated line a new
  problem in the checks; one reviewer (the meaning check) keeps each edit
  or writes the old line back; `listendrop` drops an edit the last check
  fails. `review.md` ends with the listener's counts. Not in a polish run.
- The meaning check writes back an edit that loses a clause, a tense, a
  "not" or the stance, makes a plural singular, narrows a word, adds a
  thing the source does not say, or loses who tells whom. The usage
  report counts it as its own kind, `listen-check`.
- The pack's "How Turkish people say it" gives three principles with one
  example each, plus one line per English habit, in fewer characters than
  before. The bible gets the film's world and register, a `speaks` note
  for up to 8 main characters and a tone note for a pair whose form
  misleads. Reviewer question 6 asks whether a Turkish person would say
  the line this way.
- New warnings: `repeat drift` (one source line written two ways in the
  film; it names the wording most of its cues use, the earliest on a tie,
  and warns only the cues off it) and `ve opening` (a spoken line opening
  with "Ve"; left to the reviewers in a polish run).
- A cue whose Turkish reads above 17 characters a second stays on screen
  until it reads at 17: at most half a second longer, keeping the file's
  usual gap before the next cue, 7 seconds on screen at most. Both
  speeds are measured over that time.
- Reviewer question 7 puts natural Turkish before reading speed: a line
  reaches 17 a second only by a shorter natural wording or by dropping
  filler, never by a stiffer shape, and is otherwise kept and listed as
  kept on purpose. The shortening formula is gone.
- The translators run at medium effort again: low effort tied medium on
  meaning, but not on how natural the Turkish sounds.
- A capitals speaker label followed directly by a tag
  ("HARTLEY:<i>Wait for me.</i>") is stripped.
- A sen/siz reason line survives a later fix file that keeps the form but
  writes no reason, so `check` no longer warns on it. The usage report
  names step 10 "review in parts".

## 0.8.0 (2026-11-15)

Every line gets a careful look: the review runs in parts of about 250
cues, each with its own reviewer, and on the polish path the human Turkish
file decides sen and siz. Long films cost more: about 250,000 review tokens
per 1,000 cues.

- In a polish run the human Turkish file is the evidence for sen and siz.
  The fixer gets no address flags and the part reviewers no address notes;
  both keep a human line's form unless the English line shows the other
  one, and give the reason on an `#address:` line in their fix file.
  `bible.py compare` counts the human file's forms per pair for the judge,
  and `check` lists every changed form (`address_changes`), warning on
  those with no reason. The same-scene address flag is gone.
- A line the part reviewer or the polish fixer rewrites must read as a
  Turkish speaker would say it, not follow English word order or idiom,
  and drops a word the neighbouring cue already carries when Turkish
  would.
- The "story" song setting stays the default. The bible writer brief now
  says that in a musical every song the characters sing is translated, and
  that opening, end-credits and background songs are left out unless their
  words carry the plot.

- The sync check finds an offset in fast, overlapping talk. It now asks
  the best offset to stand out from chance (the median count over all
  offsets tried) instead of beating the runner-up by half again. On a
  test film 10.5 seconds off, the old rule said "no clear offset".
- Songs marked only with italics are found: a run of at least four
  whole-italic cues that end no sentence, in a file that marks no lyric
  with `♪`, `♫` or `#`.
- A built-in track flagged forced that holds the full dialogue is used as
  a source. `sources.py local` marks a candidate `forced_only` only when
  it also holds few cues (under 4 a minute of video).
- The `term rendering` check knows which cues each bible decision covers.
  Term decisions take `applies_to` (`"film"` or cue numbers and ranges);
  older bibles fall back to the evidence cues for one sense of a word and
  for a family word about one pair. Notes after a `;` or in parentheses
  no longer hide a decision, and cue numbers in them exempt those cues.
  A term the next cue of the same sentence carries counts. On four saved
  test runs this removed 23 of 24 term warnings (22 false, one arguable)
  and kept the one real one.
- Every line gets a careful look. The whole-film review is split into
  parts of about 250 cues (`assemble.py reviewparts`), each with its own
  reviewer, who compares every Turkish line with its source: missing
  meaning, text on the wrong cue, case endings and verb forms, sen/siz,
  names and terms, and lines only the Turkish makes too fast. In a polish
  run they rewrite human lines that leave out part of what is said.
  `assemble.py reviews` joins the parts' notes into `review.md`. The
  single side-by-side file and its command are gone.
- The part reviewers run at medium reasoning effort (`effort: medium` in
  `agents/reviewer.md`), whatever effort the session uses. That is the
  effort the split review was tested at: about 50,000 tokens per part.
- The reading speed warning says when only the Turkish is fast, so the
  reviewers know which lines a shorter wording can fix.
- The sen/siz check guesses the listener when a speaker uses different
  forms to different people and the line names nobody: the one other
  character speaking right before or after, in the same scene. On a test
  film this found a judged slip the check missed before.

## 0.7.3 (2026-11-14)

Fixes for warnings the checks raised on correct Turkish in a full run,
13 of them at delivery on one film.

- Family words win over generic terms: when a bible decision gives
  "brother" one rendering for the whole film and a pair's family-word
  decision gives "abi", the `term rendering` and `term variant` checks
  accept the pair's word. `bible.py apply` lists such clashes as
  `term_conflicts` for the report, and the bible writer is told never to
  give a bare family word one rendering for the whole film. The Turkish
  choices a family question quotes ("abi" or "kardeş") are no longer
  read as source terms.
- One word, several senses: decisions that quote a term with and without
  an article ("the bridge", "bridge") count as one term, so either sense's
  rendering passes. The run's three `term rendering` warnings on this were
  all correct Turkish.
- The address check stays silent on a cue that is most likely the other
  person's turn: its speaker comes from the voice alone, the cue next to
  it has the same voice, its form is the one the other side of the pair
  uses back, and that person is in the scene. The cost: a speaker's own
  slip into the other side's form, on two cues in a row with that person
  in the scene, is silent too. The reviewer still reads sen and siz for
  the whole film.
- The README has a Languages section: from any language, into Turkish
  today, a list meant to grow. The plugin and marketplace descriptions
  say the same.

## 0.7.2 (2026-11-14)

Fixes from a side-by-side reading of two full runs on one film: lines
that lost meaning to reading speed, sentences split badly over cues, and
words the film did not write one way.

- Meaning before reading speed: the translator, the polish fixer, the
  reviewer and the Turkish pack shorten a fast line only by rephrasing or
  by dropping filler. A clause, a question, a name or a second sentence is
  never dropped; a fast line that keeps the meaning stays a warning.
- Split sentences: a new `split sentence` warning covers each run of cues
  whose source sentence goes on without a full stop. It fires when the
  Turkish writes one part twice, leaves a cue with nothing of its own, or
  puts a name in another cue than the one that says it. The fixer and the
  reviewer take the run as one unit: the whole sentence first, then each
  part exactly once.
- The bible lists slang and idioms with their meaning in the film
  ("lemon" for a bad car, "a rain check", "the back of the house" for the
  kitchen), and decides once who is older in each pair of siblings, with
  one spelling ("abi", not "abi" and "ağabey").
- One rendering per term: `term rendering` warns when a cue's source says
  a term the bible decided and the Turkish has none of its rendering;
  `term drift` warns on a second form of a word the film otherwise writes
  one way (abi/ağabey, celp/celpname).
- Name suffixes follow how the name sounds: `name suffix` warns on
  "Casey'in" (write "Casey'nin") and "John'nun" (write "John'un").
- TDK spellings: `spelling` warns on common slips such as "sağol",
  "herşey", "bir çok", "yanlız" and "malesef".
- The address-form check no longer warns when it may have the wrong
  speaker: a question and its answer heard as one voice, a two-speaker
  cue, or a name spoken about rather than to ("you and Captain Lund").
- The run goes on as soon as an agent's output files are written and
  stop changing (`usage.py wait`), rather than waiting for the agent's
  completion notice, which can come many minutes later. A notice that
  comes late is still recorded; one that never comes is recorded as `-`.
- Earlier deliveries under another name, such as `Film.tr.srt` from before
  0.6.2 or from the plugin's old name turkish-subtitles, are recognised
  from every work folder's record. `sources.py local` marks them as this
  plugin's earlier delivery, and a delivery to the default name next to
  the video (`deliver --video`) moves them to the backups folder and says
  so in the report. A delivery to another destination moves nothing.
- `scripts/compare.py` is a local tool for blind comparisons: it writes
  shuffled side-by-side rows of two or three delivered files with the
  English, keeps the key apart, and turns a judge's verdicts back into
  per-version and head-to-head numbers. It refuses to write inside the
  repository, so no film text is committed.

## 0.7.1 (2026-11-14)

Four rules from the Netflix Turkish Timed Text Style Guide that change how
the subtitle reads.

- Reading speed: the check warns about every cue above 17 characters a
  second (I.17). It no longer lets a cue pass because the source line is as
  fast; the viewer reads Turkish.
- Line breaks (I.12): a new `turkish.py` holds the Turkish-only rules. The
  rewrap prefers a break after a sentence end or a comma, then one before a
  conjunction, and never starts the second line with a postposition or a
  particle ("gibi", "diye", "mi", "de") or leaves one word alone on a line.
  A two-line cue that already fits but breaks badly is rewrapped when a
  better break fits. The pack and the translator brief state the rule.
- Accents (I.22): the pack lists the circumflexes that change the meaning
  ("hâlâ" and "hala", "âşık", "kâr", "resmî"), and the check warns about a
  plain "hala" or "aşık" so the reviewer can tell "still" from "aunt".
- Family words (I.22): the bible writer decides "amca" or "dayı", "hala"
  or "teyze", "abi" or "kardeş" for each relation the film shows, as a
  checked `term` decision, and the pack says what to use when the film
  does not show the side.

## 0.7.0 (2026-11-14)

Feedback from one test film: some scenes were too formal, background songs
were translated, and some lines were word for word and slow to read. The
fixes follow the Netflix Turkish Timed Text Style Guide where it has a rule.

- sen/siz follows the scene, not only the pair. The bible records each
  pair's usual form and the scenes where it shifts. When unsure, siz is
  kept for formal relations, and adults of about the same age at ease say
  sen. The reviewer no longer turns a translator's natural sen into siz to
  match the bible; it lists each cue where it departs from the bible.
- Songs: a new `Songs` preference, `story` by default. Only songs that carry
  the story (sung on screen, or lyrics the scene plays against) are
  translated; the bible writer lists them in `songs.json`, and
  `prepare.py songs` leaves the rest out of the translation and the
  delivered file. `skip` translates none, `all` every one. Lyrics follow
  Netflix formatting: italics, `♪` at both ends, a capital at each line
  start, no comma or full stop at a line end.
- Readable at a glance: the language pack now opens with this rule, and
  has before/after examples. Lines are reshaped into fewer, plainer words
  without losing what is said, a phrase repeated in a row is written once,
  and the reviewer fixes reading-speed warnings with shorter wording
  instead of leaving them.
- Bare sounds: `prepare.py build` leaves out a cue that is only "Oh.",
  "Hmm?" or "Uh, um...". A yes or no said as a sound ("Uh-huh.") right
  after a question stays and is written as a word. The report counts the
  bare sounds and songs left out, and `assemble.py where` names the reason.

## 0.6.2 (2026-11-13)

- The Turkish subtitle is now delivered with exactly the video's name:
  `Film.mkv` gets `Film.srt`, not `Film.tr.srt`. Many TVs (Samsung, LG)
  only load a subtitle file named like the video, and showed the film's
  built-in English subtitles instead. For an `.srt` input the name still
  swaps the language part for `tr`, so the input is not written over.
- The delivered file is saved as UTF-8 with a BOM, so TVs show ş, ğ and ı
  instead of guessing another encoding.
- A file already at the destination, such as an English `Film.srt`, is
  moved to the backups folder as an old Turkish file was. The `deliver`
  result says what it was (`old_file`: `earlier delivery`, `Turkish` or
  `not Turkish`), and the run tells you where a non-Turkish one went.
- `sources.py local` no longer takes the plugin's own earlier delivery
  (`Film.srt`, or a `Film.tr.srt` from an older run) as a source or as a
  Turkish file to polish, and treats a `Film.srt` with Turkish text as an
  existing Turkish file. Learn mode still finds films delivered as
  `.tr.srt` before this release.

## 0.6.1 (2026-11-13)

- A subtitle file with a missing blank line between two cues is now read
  as two cues. Before, the second cue's number and timestamp became text
  of the first. A blank line in the middle of a cue no longer drops the
  text after it: that text stays with its cue. `prepare.py build` counts
  these repairs per file under `repairs` and `warnings`, and the run
  report says which file was malformed. `sources.py validate` and
  `srt.py info` show the count as `repairs`; a repaired file still passes
  validation.
- Delivering twice to the same file within one second no longer writes
  the second backup over the first: a backup name that is taken gets a
  counter (`Film.tr.20261113-120000-2.srt`).
- `opensubtitles.py` ends with its usual one-line error, and writes
  nothing, when the subtitle file link answers with an HTTP error or the
  network fails, when the API sends a reply that is not JSON, and when
  `credentials.json` is not valid JSON or has no API key. Before, each of
  these showed a Python traceback. A timeout is retried like other network
  errors.
- A download is cached through a temporary file, so a run stopped while
  writing it never leaves half a file that later runs would reuse.

## 0.6.0 (2026-11-13)

- The plugin is now called subtitle-it, since Turkish is the first
  supported language and more are planned. Every run still writes Turkish,
  to `<film>.tr.srt`. Install it with
  `claude plugin marketplace add specialone0007/subtitle-it` and
  `claude plugin install subtitle-it@subtitle-it`. The plugin's data
  folder follows the new name, so work folders from earlier runs under the
  old name (`turkish-subtitles`) are not carried over: the learn command
  cannot find films delivered before the rename.
- Upgrading: the old plugin stays installed beside the new one until you
  remove it. If you want rules from fixes to a film delivered before the
  rename, run the old plugin's `/turkish-subtitles:subtitle learn <film>`
  first, since uninstalling it deletes its work folders. Then run
  `claude plugin uninstall turkish-subtitles@turkish-subtitles` and
  `claude plugin marketplace remove turkish-subtitles`. Your settings
  folder is kept and moves on its own.
- The command is now `/subtitle-it:translate <film>`, and learning from
  your fixes has its own command, `/subtitle-it:learn <film>`, instead of
  `learn` as the first argument. With no film named, the learn command
  lists the delivered files you edited and asks which one. It reads the
  language pack and the preferences template from the translate skill's
  folder.
- Settings now live in `~/.config/subtitle-it`. The first command that
  needs them renames `~/.config/turkish-subtitles` to it when the new
  folder does not exist yet, without opening the files inside. If the
  rename fails, the old folder is used and the command says why.
- `NOTICE` carries the new name.

## 0.5.1 (2026-11-13)

- A sound description that runs over two lines (`[Woman calling out,` /
  `indistinct]`) is now read as one and taken out. Before, each
  half was read alone, matched nothing, and the cue stayed in the work as
  if it were speech. Parentheses get the same treatment in a
  hearing-impaired file, unless the whole of them reads as speech.
- When the source is a separate file that has only sounds on a cue, the
  cue is now left out even if the timing file's text there is a sound in
  parentheses that a plain file keeps (`(Laughs)`).
- `assemble.py check` now cleans the text of every cue again, so a cue
  that holds only sounds is caught even in a work folder built by an
  older version. Turkish text for such a cue is rejected: it is never
  delivered and is no longer sent to the polish fixer.
- In a polish run, a cue with no Turkish now shows
  `tr: <none: write this cue>`, its flag says to write it, and the second
  line of `polish_flags.txt` lists every such cue by number. `polish.py
  flags` returns them as `missing_cues`, and so does `assemble.py check`,
  which before named only the first 30 hard fails. The polish fixer's
  brief starts with these cues and has it check the list before it
  replies.
- When the reviewer and the polish fixer both write a cue, the
  reviewer's version now wins, whichever of them finished first. The
  reviewer fixes that cue's flags too when it rewrites one. Before, the
  fixer won, while the fixer's brief said nothing about it.
- A dialogue line that starts with a description, `- (Laughs) - What?`,
  now becomes `- What?` instead of `- - What?`.
- WAIT, NO, HEY and YES (and BEKLE, HAYIR, EVET, SON DAKİKA) before a
  colon or in brackets are no longer read as a speaker's name. A label is
  matched whole as well as by its first word, and in Turkish capitals too
  (`[Dikkat]`). A place with a number (`[Pier 12]`, `[Gate 3]`) is no
  longer a speaker either; `[Guard 2]` still is.

## 0.5.0 (2026-11-12)

- Hearing-impaired text is now taken out before any agent sees it.
  Sound descriptions in square brackets (`[door slams]`) and bracketed
  names (`[Mara] text`, `[1. Man] text`, `[Guard 2] text`) go from every
  file. Descriptions in parentheses (`(sighs)`) and labels in capitals
  (`MARA:`) go only from a file that is hearing-impaired; elsewhere they
  stay, since plain files use them for dialogue. Even there a parenthesis
  that ends in ? or !, or holds a sentence with words on both sides, is
  kept, and capitals before a colon count as a label only when they look
  like a name: letters only, at most 3 words, and not a word such as OK,
  WARNING, DAY or PART. Each label stays as the cue's speaker hint. A cue
  that is only sounds is left out of the translation and of the delivered
  file; a cue with sounds and speech keeps the speech, and song lines with
  words stay. The new preference `Hearing-impaired tags: keep` turns this
  off and keeps today's behaviour. With `remove`, the default, a Turkish
  cue with square brackets is a hard fail, and so is a label or a
  description in parentheses where the source cue had tags removed.
- A file is now called hearing-impaired by its content, when at least 3%
  of its cues hold such tags or labels, not only by its name or track tag.
  The build result and the report say so.
- Every delivered cue now has at most 2 lines of 42 characters, and a cue
  with two speakers one line per speaker. A cue that does not fit is
  rewrapped, or, when it has two speakers, split at the speaker change
  into one cue per speaker, with the time shared by length (a part that
  would get under a second gets a second) and the file's usual gap
  between them. A split needs every part to last at least a second and
  read at 17 characters a second or less; otherwise the cue goes back to
  be shortened. The language pack no longer allows 3 lines.
- The delivered file is now numbered on its own. `cue_map.json` (and
  `delivered_map.json` after delivery, and a `.map.json` beside a backed-up
  earlier delivery) leads each delivered cue back to the timing file's
  cue. The new `assemble.py where` command gives a cue's delivered numbers
  and time for the report, and `learn.py diff` names both numbers.
- A polish run now seeds a two-speaker cue that an earlier delivery split
  back as one line per speaker.
- A Turkish file to polish now needs to cover 80% of the spoken cues
  instead of 90%, and the run tries at most 2 files instead of 3, a hash
  match first. The reason a file does not fit now reads, for example,
  "covers 89.5% of the spoken cues, needs 80.0%". Cues the file does not
  cover are translated by the polish fixer, as before.
- A voice from the audio that mixes several characters (six or more
  labelled cues, none of them two thirds) now gives no speaker hint at
  all, so the address-form check no longer judges its cues. The audio
  step's result counts these in `voices_dropped`.
- `bible.py compare` now lists the questions the second reader left
  unanswered, and the skill asks it those once more.
- The translator and the polish fixer may now rewrite their own output
  file when they spot a mistake in it.
- Each run now records its time and usage. The new `scripts/usage.py`
  marks the start of each step group and keeps each subagent's tokens and
  time from its completion notice. `report.md` gets a "Time and usage"
  section with the wall-clock time per step group, and the agents' count,
  tokens and time per kind. It says which figures a run cannot see (the
  main session's own tokens, and new against cached tokens) instead of
  estimating them. The same figures go to `usage.json` in the work folder.

## 0.4.0 (2026-11-12)

- Path arguments that start with `~`, such as
  `--config ~/.config/turkish-subtitles`, now mean your home folder in
  every script, even when the shell passes the `~` through unexpanded.
- A built-in subtitle track whose language tag is not a plain two- or
  three-letter code is now saved as `und`, so the tag can no longer shape
  the file name.
- The skill now writes paths in commands inside single quotes, and stops
  and asks you to rename a file whose path holds `$`, a backtick or a line
  break.
- The credentials file is created readable only by you from the start,
  not made private after it is written. OpenSubtitles download links must
  be https, and the API host from the login is used only when it is
  `opensubtitles.com` or one of its subdomains, so your key and login
  token never go to another host.
- OpenSubtitles API requests, which carry your key and login token, now
  follow a redirect only to `opensubtitles.com` over https and stop with
  an error on any other. The subtitle file download sends no key or
  token and follows only https redirects.
- A downloaded subtitle file larger than 5 MB is refused with an error
  and not saved.
- The bible writer and second reader no longer have the web-fetch tool;
  a web search is enough for cast and plot.
- `SECURITY.md` now says the credentials file is plain text and that the
  audio hints load the pyannote checkpoints with full pickle loading. The
  README names the third-party models and tools and their terms.
- The README and `SECURITY.md` now say that the film's title and year go
  to a web search.
- The README and `SECURITY.md` also say that uv may download a Python
  build when no installed one fits, and that the subtitle file comes from
  the https host OpenSubtitles links to, with no key or token sent.
- Docs: the README is rewritten for a first-time reader, with pictures in
  a film look (an example scene, one run's numbers, the cast, a map of the
  whole run, link buttons and end credits). The architecture doc moved
  from `docs/architecture.md` to `ARCHITECTURE.md` at the top level, with
  one heading per step. The README's "Setup" section is now "Quick start".
  Nothing about a run changes.
- CI now also runs on macOS, and installs ffmpeg on every system. A new
  test, `tests/test_ffmpeg.py`, builds a 5-second video with a text subtitle
  track and reads it back with the real ffmpeg and ffprobe, so a difference
  between systems shows up in CI rather than in a run.
- The translators now run at low reasoning effort (`effort: low` in
  `agents/translator.md`), whatever effort the session uses. The fix rounds
  use the same agent, so they do too. On a 2-hour test film this cut the
  translators from $3.88 to $2.16 at list prices, about 17% of a film's
  cost, and steps 6 to 10 finished 1.4 minutes sooner. In a blind test of
  100 cues, three judges preferred the medium-effort file on 20, the
  low-effort file on 15 and found 65 equal, a gap within their disagreement
  (sign test p = 0.5). A Translator model of `sonnet` now also runs at low
  effort; that pairing is untested.
- Tidy-up: learn mode and the one-time setup steps (media folders,
  OpenSubtitles credentials, the Hugging Face token) moved out of
  `SKILL.md` into `learn.md` and `setup.md`. The skill points to the right
  section and reads those files only when it needs them. A run does the
  same steps as before; this keeps `SKILL.md` focused on the run itself
  and does not change what a run costs.
- The bible check starts earlier. The second reader now answers the bible
  writer's questions as soon as the bible is written, while the audio step
  may still be running. The voice questions come from the audio step's
  voices (`bible.py voice-questions`), and a second reader round answers
  them beside the voice mapper. On a 2-hour test film this cut the steps
  from the audio step to the judged bible from 13.1 to 9.2 minutes, about
  2.5 minutes of it from the change itself; agreed, judged and tie counts
  stayed the same within run-to-run spread.
- Fix rounds 1 and 2 now say which model they use: the preferences'
  "Translator model", the same as the translators. The skill named a model
  only for round 3 (Opus), so the first two rounds could run on either.
- The audio step's sync check now catches subtitles that are a second or
  more off the speech. It used to match each cue to the nearest speech
  start, and once the shift neared the gap between lines that start belonged
  to the neighbouring line: on a 2-hour test film, shifts of 1.5 to 5
  seconds either way all read as in sync. It now tries every constant offset
  within 20 seconds and keeps the one under which most speech starts land on
  a cue, as `srt.py fit` does for two files. On a 2-hour test film every
  shift from 0.6 to 5 seconds is found within 5 ms of its size (measured
  from the unshifted file, which sits 100 ms early), and the unshifted file
  stays in sync. When no offset clearly beats the rest it says so instead of
  guessing.
- A polish run is faster. The polish fixer and the whole-film reviewer now
  work at the same time on one film instead of one after the other, and
  the audio step's sync check transcribes five 3-minute stretches instead
  of the whole film (about 30 seconds instead of 2.5 minutes on a GPU).
  The skill also tells the main conversation never to wait with `sleep`.
- The skill now always pairs an English hearing-impaired file as the
  cross-check when one exists besides the timing file, even when the
  timing file is itself English. Its speaker names feed the sen/siz checks,
  which had none before on such a film.
- The skill now tries up to 3 Turkish results before translating from
  scratch. A first result cut from another version of the film no longer
  turns a polish run into a full translation.
- A polish run now also lists the cues around a wrong sen or siz. When the
  address check finds the wrong form on one cue, the other cues of that
  scene that use the same form go to the fixer too, if the bible cannot say
  who they address. A scene ends at a pause of more than 6 seconds. Human
  files often keep one form through a whole quarrel, and the check alone
  caught only 9 of the reviewer's 40 sen/siz changes on a 2-hour test film.
- A polish run no longer leaves a line softer than the source's swearing.
  The toned-down check now knows strong and mild words, so "fuck" turned
  into "lanet olsun" is flagged. After the review, `polish.py soft` lists
  the lines still soft, the polish fixer restores them, and the report lists
  any left. On a 2-hour test film the human file had 52 such lines; 11 were
  left after the fixer and the reviewer, before this last pass.
- The bible check now counts two voice answers as the same when they name
  the same character first or read the same up to a bracket, semicolon or
  comma, so "Harlan Pike" and "Uncle Harlan Pike" no longer go to the judge.
  A name followed by 's, as in "Sam's mother", names no one. On a 2-hour
  test film the readers now agree on 23 of 32 voices instead of 8.
- `learn.py scan` no longer lists an older run's work folder as edited by
  you when a later run delivered to the same file. Only the last delivery
  to each file counts.
- The README's token note now gives the measured numbers.
- A run now starts from a human-made Turkish subtitle when one fits the
  film's timing: from the video's own files, else from OpenSubtitles. It
  skips the translators. A polish fixer agent changes only the flagged cues,
  and the reviewer also restores toned-down lines and checks lines on the
  wrong cue. On a 2-hour test film that used about half the subagent tokens
  of a full run. Without a fitting Turkish file the run translates as
  before.
- New `scripts/polish.py` for that path. `seed` puts the Turkish text on the
  timing file's cues and copies the timing file's italics and dialogue
  dashes where that is a mechanical change. `flags` lists only the cues a
  fixer must change: hard check fails, glossary and sen/siz warnings, long
  lines, lines left in English, crude or sexual lines the Turkish tones
  down, and cues where a Turkish line may sit on the wrong cue. On a 2-hour
  test film it flags 134 of 1,838 cues.
- Another subtitle file is now paired onto the timing file when
  `srt.py fit` says it lines up after one constant shift, found by searching
  ±60 s. It ignores sound descriptions and songs, and allows lines that are
  split differently. The old check (`paired_share` above 0.8) refused 5 of
  7 files that fit in a test on real films, mostly because of a different
  intro length or hearing-impaired sound cues.
- Each subagent now runs as its own agent type (`agents/`), with only the
  tools it needs and without the general Claude Code instructions or your
  CLAUDE.md files. Each subagent used to start with about 54k tokens of
  context before reading anything; the instructions it actually follows
  are about 1k. The briefs moved from `skills/subtitle/briefs/` into those
  files.
- The audio step now runs in the background while the bible writer works
  from the text. A voice mapper then matches each voice to a character, and
  `bible.py voices` adds those answers to the bible before it is checked.
  The two steps used to run one after the other.
- When no usable subtitle file exists on disk or on OpenSubtitles, the run
  makes one from the film's own speech with Whisper
  (`scripts/transcribe.py`), the last resort. Translators are told the text
  may be misheard, and the report says the subtitles came from the audio.
- A film given by path from a folder that is not in your media folders adds
  that folder, so later runs find films there by name
  (`sources.py remember`). A film in its own folder adds the folder above
  it.
- When no film matches, the run names any media folder that was not there,
  such as an unplugged drive, instead of only saying nothing was found.
- Step 2 also reads subtitle files in a `Subs` or `Subtitles` folder beside
  the video, up to two levels down, where a film's subtitles often sit
  (`Subs/English.srt`, or numbered subtitle files in a subfolder). Before,
  only files next to the video and named after it were found, so the run
  fell back to OpenSubtitles.

## 0.3.0

- A second reader answers the bible's questions blind, and a judge settles
  any difference from the cited cues (`scripts/bible.py`, step 5 of the
  skill).
- A normal run no longer asks anything after setup. It asks only which film
  you mean when the name matches several different films.
- Out-of-sync subtitles are shifted to match the audio, and the voices are
  matched again.
- `assemble.py check` warns when a line uses sen where the bible gives siz,
  or the reverse.
- `report.md` ends with "Check after watching", and the chat message has no
  spoilers.
- CI runs the tests, lint and format checks on Linux and Windows.

## 0.2.0

- Audio hints: a voice per cue from the film's audio, and a check that the
  subtitles are in sync with it (`scripts/speakers.py`).
- Each script saves its JSON result to a file, so output filters in the
  shell cannot cut it.

## 0.1.0

- First version: find the film and its source subtitles, build the film
  bible, translate in parallel chunks, check, review and deliver.
- Learn mode turns your edits into rules for the next film.
