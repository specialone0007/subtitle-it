# How Each Step Works

This page is for someone who changes the plugin. It says what each step of a run does, the rules it follows and why each rule is there. The architecture page is the short version, with pictures.

<p>
  <a href="../ARCHITECTURE.md"><img src="assets/button-architecture.svg" height="46" alt="Architecture"></a>
</p>

The exact rules and limits live in the scripts and in `skills/translate/`, and a change to one goes there. The step numbers are the ones in `skills/translate/SKILL.md`, the skill that Claude follows for `/subtitle-it:translate`. Harbour Lights, on this page, is an invented film.

| Section | What It Covers |
| --- | --- |
| Words Used on This Page | Cue, timing file, ceiling and the others |
| Act One: Find | Steps 0 to 2: the film, the subtitle files, the timing, words a file leaves out, text on the screen |
| Act Two: Understand | Steps 3 to 5: the voices, the film bible and its check |
| Act Three: Translate | Steps 6 to 9: songs, one subtitle at a time, every check by name, layout |
| Act Four: Check | Steps 10 to 12: review, listen, fast lines, delivery and the report |
| Scripts and Agents | All 23 scripts and 10 kinds of agent, one line each |
| The Runs Behind the Numbers | Tokens, shortest and longest runs, how each figure was counted |

## Words Used on This Page

| Word | Meaning |
| --- | --- |
| Cue | One subtitle as it appears on screen: a number, a start and an end time, and one or two lines of text |
| Timing file | The one subtitle file that gives every cue its time |
| *Sen* and *siz* | The two Turkish words for "you". *Sen* is for people at ease with each other. *Siz* is formal, and also the plural |
| Film bible | The film's decisions, written down once before anyone translates |
| Agent | A separate Claude started for one job. It reads its own files and replies with a short summary |
| Chunk | The stretch of the film that one translator gets, about 250 cues |
| Ceiling | 25 characters a second. No viewer can follow a cue that reads faster |
| Work folder | The folder a run keeps for one film, outside your film folders. The Guide says where it is, under Where Files Go |

## Act One: Find

### Steps 0 and 1: Start and Find the Film

The run checks that `uv` and `ffprobe` are installed and reads your preferences. Then a script searches your media folders for the name you gave.

| Rule | Why |
| --- | --- |
| For copies of one film, the run takes the biggest file and tells you which one | They are the same film, so there is nothing to ask |
| Different films with a matching name, such as *Harbour Lights* and *Harbour Lights 2*, make the run ask which one | The subtitle would land next to the wrong film. Apart from setup and a film it cannot find, this is the only question a run asks |

### Step 2: Choose the Subtitle Files

`sources.py local` reads the text tracks inside the video and the files beside it. When they hold no sure file in the film's own language, `subsites.py` searches three subtitle sites by IMDb id or title, and OpenSubtitles also by the video's hash, a short code worked out from the file. When nothing usable is found, `transcribe.py` writes the subtitles from the film's speech with Whisper, a speech-to-text model.

| Rule | Why |
| --- | --- |
| One file, the timing file, gives every cue its time. A track inside the video or a file that OpenSubtitles matches to this exact video comes first, then a file beside the video, another download, and the film's speech | The more certain the timing, the fewer cues have to move. Other files are paired onto it by time |
| The text of a track is read, not only its label. Turkish text is left out whatever the label says | One video's Turkish track was labelled as another language |
| Among downloads, an exact OpenSubtitles match comes first. Then SubSource and SubDL, the release name closest to the video's file name first. The rest of OpenSubtitles comes last | OpenSubtitles allows 20 downloads a day with a free login, and only it can match the exact video |
| The run looks for a file in the film's own language, even when the video has an English one | The translation starts from the original, and English stays the cross-check |
| When the files hold fewer than two languages besides the timing file's, the run makes one search for one more file, in French or else in Spanish. If that fails, it goes on without it | Files in other languages show on-screen text and cue starts that the timing file lacks |
| When line timing runs, a file that leaves out much more of the speech gives way to one in the film's language that holds it | A line that the timing file lacks is never translated |
| A file made for another cut than your video is turned down (`srt.py fit`). You are told that your copy is probably another cut, before the work starts and again at the end | An extended or TV cut has scenes that other releases lack. After each such scene, every line of the other file is early or late by a new amount, called the offset |

**How sure the last rule is.** The result is called `other_cut`. It needs stretches of ten minutes or more that match the timing file, each at another offset, and at least one minute in all of scenes that one file has and the other lacks. Of 98 saved files that did not fit, it named the three that were made for another cut.

**What it cannot see.** It needs a file from another release to compare with, and it can miss a file that was also made for another frame rate. A scene missing at the start or the end of the film is not counted, so the real number of minutes can be higher.

### Step 2: Build the Work Folder

`prepare.py` writes `cues.json`, which every later step uses, and `chunks.json` for the translators. For a video it builds the folder again after the timing check and the screen reading below, and cuts the chunks last.

| Rule | Why |
| --- | --- |
| Sound descriptions, such as `[door slams]`, come out first, unless your "Hearing-impaired tags" setting keeps them. A cue that is only a sound, such as "Oh.", always comes out | The viewer hears the sound |
| A short sentence that the timing file cuts into two back-to-back cues is shown as one | The first half alone is gone before it is read |
| The film is cut into chunks at the longest pause near every 250 cues | A long pause is usually a change of scene, so a scene is seldom split |

### Step 2: Check the Timing Against the Speech

A track inside the video can still sit a fraction of a second off the speech. So, for a video, `transcribe.py` compares the timing file with what a local model heard, and looks for the first 3 words of each cue near where it starts.

| Line Timing | What the Check Reads |
| --- | --- |
| On | The words of the whole film, which are already written down by then |
| Off | 6 stretches of 3 minutes, and only when the timing is not certain or most of the other tracks disagree with it |

| Rule | Why |
| --- | --- |
| When the cues are off by more than 300 ms, and by a steady amount through the film, every cue moves | One shift puts them all right |
| This runs before the film bible is written | Every later step refers to a cue by its number |
| It matches words, and not the start of speech | In dense talk many lines start close together, so one start could be taken for another |
| An offset that changes steadily is mended with a small stretch | The file was timed at a slightly different speed |
| When the offset jumps, or no steady one is found, nothing moves | The file may belong to another cut, and one shift cannot mend that |

When the offset jumps but every part of the film still stays close to its speech, line timing gives each cue its own time anyway. When a part is too far off, line timing does not run.

### Step 2: Put Back Words the File Leaves Out

A subtitle file often shortens quick speech: "Mara, wait" becomes "Wait", shown while the name is said. Line timing would then start the cue at "wait" and leave the name with nothing on screen. So `spoken.py add` runs first, and every later step gets the fuller file.

| Rule | Why |
| --- | --- |
| In surround sound, the speech models hear only the centre channel | It holds the speech. In the full mix, music and noise hide some of it: on one test film, the share of the file's words that were heard went from 72% to 80% |
| A track with no centre channel is heard with all its channels. So is one with hardly any speech in its centre, when that gives more words | Otherwise words would be lost |
| Whisper's words are laid beside the file's words. Words that only the film has count when they are a whole phrase or a name | Any other single word adds nothing that a viewer would miss |
| A second speech model writes down the same seconds, without being told what to expect. It hears each phrase alone, in its own place in the film | Whisper also mishears. On one test film the second model knew 96% of 250 phrases said there, and took 1 of 250 said elsewhere for one of them |
| A phrase counts only where the file has nothing between two words that were heard, and only when the file's sentences on both sides were heard as they are written | A file words much of the speech its own way. Counting shared words cannot tell a line said another way from a line left out |
| Beside a name, it is enough that the sentences were heard in part | A name is no other way to say a line |
| A phrase said while no cue is on screen counts too, unless a cue nearby says the same in other words. To rule that out, every cue within four seconds must have been heard word for word, or must sound like what was said in its place | A misheard name sounds like the written one |
| The file's own words stay. Only a capital letter can change, when a word no longer opens its sentence | This step adds what is missing. It does not edit |
| When it is not sure that a phrase is missing, the phrase stays out | A line shown twice reads worse than a phrase missed |
| Bare sounds, fillers and repeats stay out. So does a phrase that would make its cue too long or too fast to read | They cost reading time and add nothing |
| A phrase with a number in it, or a word in another script, is never added | The second model knows only the letters a to z |
| A phrase with two or more names that no spoken line of the file has stays out, and the report lists it | Noise and other languages come out as such names |
| Words that are mostly a song's own are passed over | They were sung, and the song has its own cue |
| Other speech over a song's cue stays out, and the report lists it | The song's cue is already on screen |

**How sounds are compared.** They are compared by letters, in any language. On words taken at random from two films, about 1 in 100 pairs came out alike by chance.

**How much is added.** On one test film with a shortened track it put back 28 phrases, and on eight others 30 in all. What stays out in doubt is written whole into `spoken.json`.

### Step 2: Give Each Cue Its Own Time

A file can fit the film as a whole while single cues start a second or more before or after their words. Line timing gives such a cue its own time, when the input is a video and the "Line timing" setting allows it. It never changes the text, the number or the order of the cues.

| Rule | Why |
| --- | --- |
| `align.py read` takes each cue's words and asks a speech model where in the film they are said. A film in English is read by two models that were trained apart. A cue counts as *heard* when they agree, or when Whisper backs one of them. The rows on the second and the first listen add two more ways | One model alone is sometimes wrong and sure of itself |
| Every script that listens takes the audio track marked with the language it was given. With none marked, it takes the video's default track, or else the first (`sources.audio_track`) | A video can hold a dub, and often lists it first |
| In a film in any language, a scene that runs late is moved back first (`retime.scene_times`) | Every later step then looks close to where the words are said |
| In an English film, both models then listen again, only close to each cue. Each gives its own answer, and the two together give a third. The cues that the first listen left unsure go to a vote (`retime.vote`). In that vote, a start that the subtitle files in other languages share counts for a later time | Where people talk over each other, the first listen often lands on someone else's words. The other files show which of two readings is right |
| In that vote, two models that agree count for more. When they would show the cue sooner, and the other files start it at its own time, they must agree in the same listen | One reading from each listen may be two guesses at the same noise |
| A cue is kept off words that the cue before it says, when both models find it elsewhere in the second listen. Then what the first listen found on those words is left out, and so is a transcript that points to them (`retime.own_readings`) | The models read a few cues at a time, so the last cue of one group and the first of the next can both land on the same words |
| For a cue shown a second or two after its words, the first listen counts alone, when both models are sure and the line is long enough | Its words are out of the second listen's reach |
| When the transcript hears a cue's opening just before the place the models found, the cue starts there (`retime.said_twice`) | An actor may say "No, no, we can't" where the subtitle writes one "No", and the models often find the second one |
| The end of a cue needs a second witness: its own last word in the transcript, or another reading (`retime.backed_ends`) | A model may place the last letters on a sound seconds later, and the cue would stay up in silence |
| A cue that the file keeps up at least a second longer than its speech and a slow reader need ends sooner (`retime.lingering`). It keeps its time when any reading still hears it after that | Nothing is being said any more |
| A heard cue may start a little early. It starts late only when the cue before it has no more time to give: a heard one stays until it can be read, and any other gives up 0.6 seconds or a third of its time at most | Late is the worst kind: the viewer hears the line before they can read it |
| For a cue that was not heard, `retime.py plan` compares two sources: where Whisper heard its words, and which start the subtitle files in other languages share | Neither is certain enough alone |
| For those cues, a start that the other files share is never overruled, unless the cue and its words do not meet at all | A subtitler may show a line early on purpose, on a picture cut |
| A cue that nothing in the soundtrack placed goes to the start that the other files share. This happens only in a film where they are right for 9 of 10 heard cues, and never past a word that Whisper heard (`retime.by_tracks`). It starts sooner than that when it would have no time to be read | A noisy scene hides the words, but in some films the other files start each line exactly on them |
| A move that rests on these two sources is given up when a neighbour would lose its room | The cue next to it must stay readable |

**Measured.** On one 2026 film, before the second listen was added, line timing placed 1,778 of 2,047 spoken cues. Of those, cues that start on time went from 41% to 98%, late ones from 347 to 11 and early ones from 446 to 1. On time means from 250 ms before the words to 50 ms after them, and late means more than 150 ms after them.

**On your films.** Reading the soundtrack takes about 6 minutes on a graphics card. `retime.py check` measures the delivered file of every run, and the report counts late and early cues apart. It also names the cues that nothing could confirm, because no count of late and early cues speaks for them.

### Step 2: Read Text on the Screen

The run looks for title cards and signs in two places: the film's other subtitle tracks, where it looks for a line that the timing file lacks, and the picture itself. A script saves still frames of the opening, the ending and each text it is unsure of, up to 5 frames across the time of each such text. An agent, the screen reader, writes down the text, its kind and whether the film wants it read.

The frames are saved before the timing is checked, and read while that check runs. A sign can become a new cue, and every cue number must be fixed before the film bible is written.

| What the Frame Shows | What Happens |
| --- | --- |
| Title cards, captions, dedications and closing text | Added when there is room |
| Signs, messages, letters and newspapers that the film wants read | Added when there is room |
| Credits and logos | Never added |
| Background text, and text the film does not want read | Never added |
| A promo for another show, which some streaming files play before the film | Never added |

| Rule | Why |
| --- | --- |
| Every text that a track shows and the timing file lacks, and every story text in the picture, becomes one row of `on_screen.json`. It is added as a cue of its own, or left out with a reason | You can look up why a text is missing |
| A reading counts for a row only when its reader says that the frame shows that row's text | A frame that is only close in time can show something else |
| A text is added when two other languages show it, or when a forced track does, which holds only the lines that every viewer needs. With six or more other languages, three quarters of them must show it. A text with less support is unsure, and the picture is read | Some tracks also subtitle shop signs in the background. In one test film with 31 other languages, 27 to 31 of them showed the story texts and 5 to 21 the background signs |
| A text that only one track shows is still looked for in the picture, when that track puts it at the top of the screen | In one test film, one French track alone showed five chapter cards, and the run had missed them all |
| Dark and repeated frames are skipped | On one film that sent 241 of 300 frames, and the readings were the same |

## Act Two: Understand

### Step 3: Hear the Voices

`speakers.py` finds which voice speaks each cue, with the pyannote speech models. It is optional, runs on your own computer, and works in the background while the film bible is written and checked.

| Rule | Why |
| --- | --- |
| A voice that gathers several characters gives no hint. That is a voice where no character has two thirds of the labelled cues | A hint that is wrong in one cue out of three is worse than none |
| Once the voices are in, an agent, the voice mapper, decides which character each voice is. `bible.py voices` adds the answers to the bible | The bible writer works from the text alone, so nobody waits for the audio |

### Step 4: Write the Film Bible

One agent reads the whole film once and writes the decisions that every translator, reviewer and listener starts from.

| File | What It Holds |
| --- | --- |
| `bible.md` | The characters, the film's world and how its people talk, who says *sen* or *siz* to whom, fixed terms |
| `glossary.json` | Each preferred Turkish term, with the wrong variants to avoid |
| `decisions.json` | Each decision as a question, its answer, the cues that support it, and how sure it is |
| `songs.json` | The songs that carry the story, by cue range |

| Rule | Why |
| --- | --- |
| *Sen* and *siz* are read from the tone of each scene, and not only from the relationship on paper | A pair can shift for one scene, such as a cold *siz* in a fight, and shift back |
| A swear word, a mild insult or an exclamation gets no fixed Turkish word. The bible says what it does in this film and how strong it is, and each scene gets its own Turkish | On two films the bible gave one word for each, and 12 of 61 such lines came out as the same "lanet". Translated again with this rule, the third of one film that held 7 of them had none |
| An idiom, a joke or a slang word gets its meaning and what the speaker does with it. It gets Turkish words only when people really say them in such a scene, and a pun when it works in Turkish. None of them is a fixed term | On one film the bible built a jab and its reply from the English picture, and fixed one word for a gangster's men. The check forced that word on 5 lines, and all of them read like a dubbed film. See the measurement below |
| Slang that names a person, a group or a thing gets one Turkish word for all its scenes, and every later agent keeps it. One person's nickname is a name, and so a fixed term | Translators work at the same time, and each later agent sees one part of the film. Without an agreed word, one translator picked a word that both judges misread |
| Slang never gets an arrow under World and register, and the second reader never adds it as a term | The check reads both as one fixed word for every cue |
| An old-style film leaves out today's slang, and also the words that people hear only in dubbed films | Such words were meant to sound old, and they sounded like a translation |
| The title cards carry the film's Turkish release title, found by web search | It is the name that viewers know |
| A sequel keeps the words of the earlier film, from that film's work folder. A film from a book uses the terms of the Turkish edition | Viewers already know them |
| A word seen only on a fan page or in a term list counts as not found, and is marked as a guess | On one film such a list gave a word that the film's own book does not use |
| The writer never copies song lyrics or a book passage into its files. It names them and gives their cues | The service's content filter can stop a message that copies them. On one film it stopped the writer, and these lines are the likely cause |
| Each file is written in a message of its own. A stopped writer is continued once, for the missing files only | On that film the writer sent all its files in one message, and all of them were lost |

**Measured.** The idiom lines of three films were translated twice, once with notes from the old rules and once with notes from the new ones. Two judges, who did not know which was which, compared the 293 lines that differed. Both liked the new wording better on 81 lines and the old wording on 48, and the new wording was ahead on each film.

An earlier wording of the rule left out nearly all Turkish. It was ahead on one film and level on another, where it had lost a good pun. That is why a pun that works in Turkish stays in the notes.

### Step 5: Check the Film Bible

`bible.py questions` takes the answers out of the decisions, and a second reader answers the same questions without seeing the bible. `bible.py compare` locks each answer that both give.

| Rule | Why |
| --- | --- |
| The second reader never sees the bible | A reader who saw the answer would tend to agree with it |
| The second reader searches the web once more for each invented word that the bible writer only guessed, and says where the word was found. A word that was found wins over a guess | On two films from a book this found all four words where the subtitle differed from the Turkish edition. It costs at most 3 searches a word, and 3 of 4 films have no such word |
| Where the two differ, a judge reads the cues that both readers name and settles it | The film decides, and not the surer reader |
| When those cues do not settle it, the judge picks a safe default, and the report lists it | You can check it after watching |
| The answers about the voices get their own round, with a second reader of their own, who works at the same time as the voice mapper | The voices come in later than the bible |

## Act Three: Translate

### Steps 6 and 7: Translate

One translator per chunk, and all of them start at once. Each gets the Turkish language pack (`pack-tr.md`), the film bible and your preferences. For context it also reads the 15 cues before its own chunk and the 15 after it.

| Rule | Why |
| --- | --- |
| Translators think at medium effort, whatever effort your session uses. Effort is how long a model thinks before it writes | At low effort they wrote lines that a Turkish speaker would not say |
| `prepare.py songs` applies the "Songs" setting before anyone translates. A song that is not translated gets no line in any chunk and is not delivered | By default only the songs that carry the story are translated, as the Netflix guide for Turkish asks |
| A line that two voices sing at once is one line, even where the file writes it once for each voice | The viewer reads it once |
| When no file marks the lyrics, the bible writer finds the songs in the film's lines | Some files show sung words as plain text |

**One subtitle at a time.** Some timing files give two voices heard at once a cue each. A player then stacks them into three or four lines, with nothing to tell the speakers apart.

| Rule | Why |
| --- | --- |
| Where a cue starts a little before the one before it ends, `overlaps.py` ends the earlier one there | They are said one after the other, so the earlier one loses only its last moment |
| An agent, the overlap judge, ranks the rest by what the story needs. The lower cue ends where the higher one starts, or is left out | Which line matters more is a question about the story |
| This step never moves a start time | Each line still appears when it is said |
| A cue that is cut short for a more important one gets a limit of characters. One whose sentence is cut off ends with "...". The check holds both | It must be readable in the time it has left, and look cut on purpose |
| `deliver` refuses a file with two cues on screen at once | A player would stack them, and no fix round can mend that |

### Steps 8 and 9: Join and Check

`assemble.py check` joins the chunks and checks every cue. A hard fail is a cue that a script can show is broken, and it goes back to a translator. A warning is a cue that a reviewer should look at.

| Rule | Why |
| --- | --- |
| A failing cue goes back with its checks, its source and its Turkish. Every round starts a new translator, which gets the chunk, its neighbour chunks and the film bible. Rounds 1 and 2 use your "Translator model" setting, and round 3 uses Claude Opus | After two failed rounds, a stronger model may find what the first did not |
| A cue that still fails after round 3 is delivered as it is, and the report lists it. A cue that fails after step 10, 11 or 11b gets one more round | One weak cue is no reason to hold back a whole film |
| When a cue is still missing after the last round, or a translator's file still cannot be read, the run stops and delivers nothing, and names the missing cues | Without them there is no whole subtitle to write |
| A cue that is only fast to read is a warning. It fails only when it holds more than its limit after a cut, or when it must be split and a part would be too fast | Shortening it needs judgment |
| Dialogue dashes count speakers. They are not copied from the source | Many files hide a change of speaker |
| `build` puts back a turn that the file hid: two speaker labels, a second name inside a line, a dash on the second speaker only, an en dash, or the same English cue with dashes. Where the text still shows none, it marks the cue `speakers: two`, or `speakers: maybe two` when it is less sure | The agents then see who speaks |
| A translator or reviewer who finds another number of speakers writes a speaker flag with its reason. The flag of the latest round wins | The check shows the reason to the reviewer |

### Every Check by Name

<details>
<summary><b>All the checks: what fails, and what gives a warning</b></summary>

**Hard fails**

| Check | Fails When |
| --- | --- |
| Missing, extra or empty cue | The Turkish has a cue the source lacks, lacks one, or leaves one empty |
| `italic tags` | Italics differ from the source |
| `song mark` | A kept song has no `♪`, or no italics in a musical, even where its source shows plain text |
| `left-out song` | A cue holds speech and a line of a song that is left out, and its Turkish has a `♪` |
| `dialogue dashes` | The dashes that mark two speakers differ from the source, counted after `build` put back a turn the file hid. Another count passes when the English cue or another source file shows two speakers within the cue's time, when a turn that is only a sound was left out, or when an agent's speaker flag gives a reason. Dashes that go against that flag fail |
| `conflicting speaker flags` | One round's flags call the same cue one speaker and two |
| Layout | The cue cannot be laid out in two lines of 42 characters |
| Square brackets | With hearing-impaired tags on `remove` (the default), the Turkish holds `[` or `]` |
| Speaker label or description | With tags on `remove`, the Turkish holds a speaker label, or words in parentheses, where the source cue had tags removed. A note in parentheses all in capitals fails on any cue. On-screen text is not checked for speaker labels |
| `line-join slash` | The Turkish holds a ` / ` that the source and English lines lack. The lists that agents read show a line break that way |
| Only a sound description | With tags on `remove`, the cue has no words left once labels and descriptions are taken out |
| `on-screen text` | The build added on-screen text as a cue, and that cue is missing from the finished subtitle |
| `overlap cut` | A cue that ended where another starts holds more than its limit |
| `overlap close` | A cue whose sentence is cut off by another does not end with "..." |
| `file format` | An output file is malformed, so its cues cannot be read |
| `timestamps` | The joined subtitle, read back from the disk, has other times than the ones written |

**Warnings about text that should not be there**

| Check | Warns When |
| --- | --- |
| `left-out cue` | The Turkish has text for a cue the build left out. That text is never delivered |
| `sound-only cue` | The same, for a cue that holds only sounds |
| `song mark on speech` | The Turkish puts `♪` on a cue that is no kept song and that no track marks as a lyric (`♪` or `#` in any track, italics in its source) |
| `sound turn` | A sound turn is one speaker's turn that is only a sound. Its dash was removed, but the sound still stands as a sentence of its own ("Kapı açık. Haa.") |
| `dialogue dashes overruled` | An agent's speaker flag set a dash count the source does not show. The warning gives the reason, so the reviewer can judge it |
| `speaker flag` | A flags file holds a speaker flag the check cannot read, such as one written over a range of cues |

**Warnings about reading**

| Check | Warns When |
| --- | --- |
| Reading speed | A cue reads above 17 characters a second, even when the source is as fast |
| `only the Turkish is fast` | The same, and the source reads at 17 or less |
| `above the ceiling` | A cue reads above the ceiling |
| `cut below the ceiling` | A reviewer cut content from a cue that was not above the ceiling, or a condenser from one not above 20 characters a second |
| `ve opening` | A line opens with "Ve" |
| `stray italics` | The Turkish keeps italics on a single word beside plain ones |
| `infinitive command` | A one-line cue is a bare infinitive, such as "Durmak." |
| `question lost` | The source asks and the Turkish has no "?". A question that Turkish often says without one, such as a tag ("..., right?") or a suggestion, gives no warning, unless the Turkish still asks with "mı" |
| `caps` | A line writes "TAMAM" or "HAYIR" in capitals |
| `bare name` | On-screen text opens with a name in capitals and no colon, then ordinary text: "MARA Limanda buluşalım." The pack writes it "Mara: Limanda buluşalım." |

**Warnings about spelling**

| Check | Example |
| --- | --- |
| A missing circumflex | A plain "hala" or "aşık" that probably needs one |
| A spelling slip against the Turkish Language Association (TDK) | "sağol" for "sağ ol" |
| A name suffix that does not fit how the name sounds | "Casey'in" for "Casey'nin" |
| `imperial unit`: a measure left in feet, inches, miles, pounds, gallons, yards or Fahrenheit | "30 fit" for "dokuz metre" |

**Warnings about consistency**

| Check | Warns When |
| --- | --- |
| Glossary variant | A glossary term is written another way |
| `term rendering` | The source says a term the bible decided, and the Turkish lacks a word of the bible's rendering |
| `title card` | A title card lacks a word of the Turkish release title the bible gives, or writes a part number as "İKİNCİ BÖLÜM" |
| `term drift` | A second form of a word the rest of the film writes one way: "ağabey" among "abi" |
| `repeat drift` | A line the film says again in the same words is written two ways in Turkish |
| `bible repeat` | The same, for a line the bible says is said word for word, also when it is cut over other cues each time |
| `bible echo` | A line the bible says comes back with a word changed does not share its Turkish with the first time |
| `split sentence` | A sentence that runs over several cues is broken badly: a part twice, a cue with none, or a name more than one cue from where it is said |
| *Sen* or *siz* | A line uses another form than the bible gives for that pair |

</details>

### Lay Out Each Cue

The last part of the check, `layout.py`, lays out every cue as it is shown.

| Rule | Why |
| --- | --- |
| A break moves to where Turkish reads well | A word such as "diye" leans on the word before it, so it cannot start a line |
| When a cue has two speakers and one of their lines is over 42 characters, it is split at the speaker change. Each part gets its share of the time, a second at least, and must read at 17 characters a second or less. A cue that cannot be split this way fails the check | Two lines of 42 characters are the most a cue can hold |
| A cue whose source opens with "Uh", "Oh" or "Well" and a comma or another mark waits for the next word when the Turkish leaves that sound out (`assemble.after_opener`). A sound that says something does not count: "Uh-huh", "Uh-oh", "Huh?". The cue never waits so long that it reads above 17 characters a second or stays less than a second. A cue that must be split into one part per speaker does not wait | An actor may say "Uh..." and think for two seconds. The whole answer would be on screen before it is said |
| A cue with a line per speaker shows the second line when that speaker starts to speak, if that is at least 1.4 seconds after the cue shows (`layout.in_turn`). The first line stays under it. The second line comes sooner when it needs the time to stay a second and read at 17 characters a second, and the first line is alone for a second at least | An answer must not be read before it is given. On four films this changes 1 to 3 cues in every 100, most of them a short reply that stood on screen up to 2 seconds before it was said |
| Some videos have subtitles burned into the picture, for lines in another language. A cue said over them is shown for as long as they are, 7 seconds at most | The Turkish, or the box a TV draws behind it, covers them |
| The run looks at a sheet of the frames that `burned.py` found before any cue moves | A still shot of a bright shape can look like text |

A cue that reads above 17 characters a second gets more time in three ways. Its reading speed is measured over the time it is shown.

| Way | How | Limit |
| --- | --- | --- |
| Longer | It stays into the silence after it | Half a second |
| Sooner | When it is still fast, it starts in the silence before it, and in the spare time of a slower cue before it | Half a second. The cue before still reads at 17 and stays a second on screen. A cue that line timing heard starts at most a quarter second before its words, because the line before may still be being said |
| Shown as one | It becomes one cue with the cue before or after it, when the joined cue reads slower than the faster of the two did | The two stand a quarter of a second apart at most, and it is known who speaks: one speaker's sentence runs on, both cues carry a speaker's name, or the condenser, the agent of step 11b, names the pair. The voices from the audio are never enough alone |

One speaker's joined text stands on two lines, and two speakers get a dash line each. On-screen text never starts sooner, but it can stay half a second longer like any cue. When a cue starts sooner to cover burned-in subtitles, the cue before it gives up time under the same limits as for a fast cue.

### Cue Numbers

| File | Leads From | To |
| --- | --- | --- |
| `cue_map.json` | Each cue of the draft, which is numbered from 1 | The work folder's cue, and which `part` of it this is when it is shown in more than one. Two cues shown as one lead to the first, and the other is listed under `with`. A cue that waits for its first translated word has the time of that word under `opens` |
| `delivered_map.json` | Each cue of the delivered file | The work folder's cue |

The delivered numbers move up by one when step 12 adds a greeting at the top. Every other file in the work folder uses the work folder's numbers, which differ from the timing file's once a sign or title card is added. `assemble.py where` turns a work folder number into its delivered number and time.

## Act Four: Check

### Step 10: Review

Each reviewer reads its part of the checked draft, about 250 cues, next to the source, with the language pack and the film bible. It asks seven questions of each line:

1. Is everything said there: each clause, question, name and number?
2. Is it on the right cue?
3. Are the case endings and verb forms right?
4. Is *sen* or *siz* right for who speaks to whom?
5. Are the names and terms the bible's?
6. Would a Turkish speaker say it this way?
7. Where only the Turkish is too fast, can it be shorter without losing anything?

| Rule | Why |
| --- | --- |
| A line that passes stays word for word | A change without a reason can only add a mistake |
| The scene decides *sen* and *siz*. A natural *sen* never becomes *siz* only to match the bible | The bible is the default, and a scene can differ |
| A fast line is shortened by other wording or by dropping filler. It never loses a clause, a question, a name or a second sentence | Meaning comes before reading speed |
| A line above the ceiling is the exception: wording first, then detail that the scene does not need. The report lists each cut under "Shortened on purpose" | A line that nobody can read says nothing |

### Step 11: Listen

The reviewers catch what is missing, but not always what sounds translated. So a listener reads the Turkish first, in order, as a native viewer does, with the source beside every line. The film is cut into parts of about 250 cues again, with one listener for each.

| Rule | Why |
| --- | --- |
| A line that reads like a translation gets a rewrite with a reason | The reason lets the second opinion judge the change |
| At the end of the part, the listener picks the 15 weakest lines it has not changed. It writes each one better. It may keep one when two other wordings are both worse, and says why | A careful reader forgives a line that is correct but flat. See the measurement below |
| The bible's Turkish for an idiom, a joke or a slang word is a suggestion. Names, terms and sen or siz stay as the bible gives them | The bible is written before anyone hears the scene in Turkish. On two parts, a listener with this rule replaced 2 such lines where a listener without it had kept the English picture, and a blind judge clearly liked both. The other changes came out level, 45 against 47 |
| A word that many viewers would not know gets a plain one | A viewer cannot stop to look it up |
| `assemble.py listengate` runs the checks without the changes and with them, and drops each change that adds a problem | A rewrite that sounds better can still break a rule |
| A change quotes the line it replaces. When the quote does not match the numbered line, the script looks at the line on that row of the file and at the lines just before and after. If one of them alone matches, the change goes there. Else it is dropped | Listeners sometimes write the row of their file as the number. In all saved films 13 changes were dropped this way, and this places 11 of them |
| The changes to one sentence are kept or dropped together, also when it runs over several cues | Half of the new sentence beside half of the old one can say one thing twice and the other not at all |
| Each cue has a limit of characters. It is never above what fits at the ceiling, or above the line's present length when that is already more | A listener cannot put back what a reviewer cut |
| A better line is written at each place where the film says the line again on purpose and it reads the same now, also when the bible gives its Turkish. When it does not fit at one place, it is dropped at all of them | Changed at one place alone, it would break the repeat and be dropped. On two films 13 of the lines that viewers stumbled on were repeated lines, and listeners were told to leave those alone |
| A line counts as said again on purpose when it, or its whole sentence, has five different words or more, when it comes back with at most one cue between, or when the bible says so | About four in five repeated lines are shorter, and most of those are stock phrases. "I'm sorry" is an apology in one scene and grief in the next |
| A change of sen or siz is copied only for a line that the bible says comes back | The form belongs to the two people of its scene. A line in the bible is one quote, whoever says it |
| One reviewer reads each kept change beside the old line and the reason. It keeps the change or writes the old line back, and never writes a third version | `listengate` would not see a third version |

**Measured.** Viewers of two films listed the lines they stumbled on. On four parts of those films, listeners without the second pick had changed 13 of these lines, and listeners with it changed 46. On two parts, the rule about two other wordings raised that again, from 25 lines to 36, and a blind judge liked the new wording better in 83 of the 92 it was shown, and the old wording in 9.

### Step 11b: Shorten Fast Lines

Some scenes talk faster than anyone can read, such as a quarrel. The review leaves many of their lines above 20 characters a second.

`assemble.py fastparts` takes every cue above 20, with three cues of context on each side, and puts them into parts of about 150 cues. An agent, the condenser, reads each part. In this order, it:

1. words a fast line shorter and keeps everything said;
2. names two back-to-back cues to show as one, with who says them;
3. leaves content out, on a cue above 20 only.

| Rule | Why |
| --- | --- |
| Content goes in this order: repeated swearing first, then repeats, then a minor turn of a cue with two speakers, then detail the scene does not need. The strongest swear of a turn stays | What the viewer would miss least goes first |
| Each cut gets a `#short:` line, and the report lists it under "Shortened on purpose" | You can see what was left out |
| `assemble.py fastcheck` puts each shortened line beside the line before it. A second condenser writes again each one that fails and at least the weakest one in five, or puts the old line back | On two films read by hand, 79 of 222 shortened lines were wrong. A short line easily turns into a telegram, and the one who cut it no longer sees that |
| `assemble.py fastgate` drops a change on a cue that the part did not offer, one that makes a cue longer, a cut on a cue at 20 or less, and any change or pair that breaks a check | It is the same safety net as the listener's |
| Where it refuses the second condenser's line, it tries the first one's, for the whole sentence. The changes to one sentence are kept or dropped together, as in step 11 | One bad second try would cost a good short line |
| 17 characters a second stays the target, and the review still holds the ceiling | 20 only decides which cues come here |

The script counts the cues above 17, 20 and 25 before and after.

**Measured.** Asked for the weakest one in five only, the second condenser changed 22 of the 79 wrong lines on those two films. Asked for each one that fails, it changed 37. A blind judge liked its new wording better in 44 of 52 lines, and the first condenser's in 7.

### Step 12: Deliver

`assemble.py deliver` writes `<film>.srt` next to the video.

| Property | Value | Why |
| --- | --- | --- |
| Name | Exactly the video's name | A TV that plays the film picks it up |
| Encoding | UTF-8 with a BOM, a mark at the start of the file | TVs show ş, ğ and ı |
| A file already there | Moved to the backups folder | Nothing of yours is overwritten |

**The two greeting lines.** Unless your preferences turn them off, "İyi seyirler." (Enjoy the film) sits in the silence before the first line. "Görüşmek üzere." (See you) comes after the last one. Each stays for 4 seconds, or 3 when there is less room, and is left out when there is none.

| What Follows the Last Line | Where the Goodbye Starts |
| --- | --- |
| The picture cuts to black, then the end cards | On the black, just before the end cards |
| End cards with no black before them | On the first end card |
| No end cards | 3 seconds after the last line |

The last line can be a spoken line, a kept song or story text on the screen. End cards are credits, a title card, closing text or a logo. On-screen text that starts more than 90 seconds after the end cards begin does not hold the goodbye back, because a title shown again at the end of the credits once put it minutes into them.

### The Report of a Run

`report.md` is written to the work folder, and the Guide says how to read it.

| Rule | Why |
| --- | --- |
| "Check after watching" is kept out of the chat | Nothing is spoiled |
| The report leaves out the main conversation's own tokens | A run does not know them |

<p>
  <a href="guide.md#the-report"><img src="assets/button-guide.svg" height="46" alt="Guide"></a>
</p>

## Scripts and Agents

Anything with one right answer is a script. Anything that needs a feel for language is an agent.

| Rule | Why |
| --- | --- |
| Every script has tests. Each script that a run starts prints a JSON result and saves it to a file | One right answer can be tested |
| The skill reads the result files, and not the printed output | A shell or tool that shortens output does not get in the way |
| Agents get paths, and not text. Each reads its own files, writes its own files and replies with a short summary | The conversation stays small, so a two-hour film fits in it |
| Each agent is its own agent type, with its instructions and the few tools it may use | It reads only what its job needs, because the general Claude Code instructions and your `CLAUDE.md` files are left out |
| Learn mode, `/subtitle-it:learn`, is a separate skill | A translate run does not carry its steps. It reads the Turkish language rules and the preferences template from `skills/translate/`, so there are no copies |

### Every Script

| Script | What It Is For |
| --- | --- |
| `sources.py` | Find films, extract subtitle tracks, validate sources |
| `opensubtitles.py` | OpenSubtitles login, search and download; the setup of every site's key |
| `subsites.py` | Search OpenSubtitles, SubSource and SubDL as one list; download from any of them |
| `srt.py` | Parse subtitle files, handle encodings, pair files by time, cut chunks |
| `transcribe.py` | Check the timing file against the speech; weigh the timing files by the speech they hold; save the film's words; write subtitles from audio as the last resort |
| `spoken.py` | Put back the names and short phrases the film says and the timing file leaves out |
| `align.py` | Find where in the soundtrack each cue's own words are said |
| `retime.py` | Give each cue its own time from the soundtrack, the speech and the other tracks; measure the delivered file |
| `speakers.py` | Find the voice of each cue from the audio; check the sync |
| `screen.py` | Read the picture with ffmpeg: frames for on-screen text, the cut to black |
| `burned.py` | Find subtitles burned into the picture, so the lines said over them cover them |
| `prepare.py` | Build the work folder and the chunks |
| `overlaps.py` | One subtitle on screen at a time: sort the cues shown together, apply the judge's answers |
| `bible.py` | Questions, blind comparison and judging for the film bible; adds the voices |
| `assemble.py` | Join, check, cut review, listen and fast-line parts, deliver |
| `layout.py` | Lay out each cue as it is shown: lines, splits, time on screen |
| `turkish.py` | Turkish rules as code: where a line may break, spelling, name suffixes, imperial units |
| `questions.py` | Find a question the Turkish no longer asks |
| `learn.py` | Find the lines you edited, for learn mode |
| `compare.py` | Blind side-by-side comparison of two or three delivered files |
| `usage.py` | Record the run's time per step, its idle stretches and each agent's tokens |
| `settings.py` | Find the settings folder |
| `result.py` | Print each script's JSON result and save it |

### Every Agent

| Agent | Step | What It Does |
| --- | --- | --- |
| Screen reader | 2 | Reads the text shown in frames from the video |
| Bible writer | 4 | Reads the film once and writes the film bible |
| Voice mapper | 3 | Decides which character each voice is |
| Second reader | 5 | Answers the bible's questions without seeing the bible |
| Bible judge | 5 | Settles the questions the two readers disagree on |
| Overlap judge | 6–7 | Decides which cue stays where the timing file shows two at once |
| Translator | 6–7, 9, and after 10, 11 and 11b | Translates one chunk; fixes cues that fail a check |
| Reviewer | 10, 11 | Compares one part with its source; checks the listener's changes |
| Listener | 11 | Reads the Turkish as a native viewer and rewrites lines that sound translated |
| Condenser | 11b | Makes the lines of a fast scene readable: shorter wording, careful cuts, two cues shown as one. A second one reads the shortened lines again |

## The Runs Behind the Numbers

The minutes on the architecture page, the minutes and tokens on the front page and the second table below are medians: half the runs were below them and half above. They come from 20 runs of 19 films, from 14 to 25 December 2026, on one Windows PC with an NVIDIA graphics card. No film is named, on purpose.

| Figure | Smallest | Middle Half of the Runs | Largest |
| --- | --- | --- | --- |
| Minutes of a run | 27 | 34 to 46 | 58 |
| Act One: Find | 9 | 10 to 17 | 33 |
| Act Two: Understand | 7 | 10 to 13 | 18 |
| Act Three: Translate | 3 | 5 to 7 | 8 |
| Act Four: Check | 5 | 7 to 9 | 15 |
| Tokens of a run | 14 million | 17 to 21 million | 45 million |

| Tokens of a Run | Million |
| --- | --- |
| Read back from the cache | 16.2 |
| Written to the cache | 2.2 |
| Written by Claude | 0.45 |
| All together: the median of the runs' totals, so the rows above do not add up to it | 18.9 |

- **Minutes of an act.** An act holds far more agents' work than its own minutes, because agents run side by side. In Act Three the join and the check of every line take about 1 minute. In Act Four the review takes about 3 minutes, and the listeners with the fast lines about 4.
- **Tokens** were counted from the saved sessions, the main conversation and every agent, between the start and the end of the run.
- **Your own report shows less.** `report.md` records each agent's size when it finished, and not every token it read on the way.
- **Downloads**, shown on the front page, add up the sites' own counters. The totals name no film, no site and no uploader. A subtitle that a site later removed still counts with its last count.
- **Limits.** One computer and a small set of films: your run will differ. 16 of the runs used Claude Opus 5.5 and the last 4 Claude Opus 5.6. Those 4 took longer, 46 to 58 minutes, with slightly fewer tokens.
