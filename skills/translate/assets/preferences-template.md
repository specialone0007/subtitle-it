# Subtitle It preferences

The skill reads this file at the start of every run. Edit it freely.
Learned rules are added at the bottom only after you say yes.

## Media folders

Folders searched when you give a film name instead of a path, one per line.

-

## Translator model

`session` uses the same model as your conversation. Or one of: sonnet, opus, haiku, fable.

session

## Audio hints

Find who speaks each line from the film's audio (needs a free Hugging Face
token; see the setup guide). One of: yes, no, auto. `auto` runs them when an
NVIDIA GPU is found; without one they take about as long as the film.

auto

## Line timing

Give a line its own time when it starts well before or after its speech.
Some subtitle files start every line the moment the one before ends. The
film's speech is transcribed on your computer and compared with the
subtitle tracks in other languages. It also puts back names and short
phrases that are said in the film but missing from the subtitle. One of:
yes, no, auto. `auto` runs it when an NVIDIA GPU is found; without one it
takes about as long as the film, or more.

auto

## Hearing-impaired tags

Sound descriptions (`[door slams]`) and speaker labels (`MARA:`,
`[Mara]`) from a hearing-impaired source file. `remove` takes them out
of the text and of the Turkish, and leaves out cues that are only sounds.
Square brackets and notes in parentheses all in capitals (`(INAUDIBLE)`)
go from every file; other parentheses and labels in capitals only from a
file that is hearing-impaired.
`keep` leaves the text as the source has it. One of: remove, keep.

remove

## Songs

Which song lyrics are translated. `story` translates only the songs that
carry the story (sung by a character on screen, or lyrics that speak to
the scene), as the Netflix Turkish style guide does. `skip` translates
none and `all` translates every one. One of: story, skip, all.

story

## Swearing

match the source

## Titles

How people are addressed by title. Default: Bay/Bayan + surname ("Bayan Kaya").
Or write first name + Bey/Hanım ("Ayşe Hanım").

Bay/Bayan + surname

## Credit

A short credit added to the delivered file: "İyi seyirler." over your
name before the first line (shorter or left out when the film speaks in
its first 7.5 seconds), and "Görüşmek üzere." over your name after the
last translated line, on the cut to black or the first end card when the
picture shows one. On-screen text well into the end credits, such as the
title shown again, may follow it. Write `on` or `off` on the first line, and
on the line below it the name to credit (42 characters at most). With no
name, the greeting shows alone.

on

## Learned rules

