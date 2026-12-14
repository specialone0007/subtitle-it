# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = [
#   "charset-normalizer>=3.3",
#   "faster-whisper>=1.1",
#   "numpy>=1.24",
#   "torch>=2.4,<2.9",
# ]
#
# [[tool.uv.index]]
# name = "pytorch-cu124"
# url = "https://download.pytorch.org/whl/cu124"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch-cu124", marker = "sys_platform != 'darwin'" }
# ///
"""Subtitles made from the film's own audio: the last resort when no usable
subtitle file exists on disk or on the subtitle sites.

    uv run transcribe.py run   --video V --work W [--language xx] [--model NAME]
    uv run transcribe.py words --video V --work W [--language xx] [--model NAME]
    uv run transcribe.py sync  --timing T (--video V | --words W/words.json) [--language xx] [--model NAME]
    uv run transcribe.py relisten --video V --work W [--language xx] [--model NAME]
    uv run transcribe.py cover --words W/words.json --timing A [--timing B ...]

`run` extracts the audio with ffmpeg and transcribes it with faster-whisper
(default model large-v3-turbo) on the GPU when there is one, else on the
CPU. Words are grouped into cues of at most two lines, split at pauses and
sentence ends, and written to W/sources/asr.<language>.srt in the film's
own language. --language skips the language guess; without it Whisper
detects the language from the first 30 seconds. The timing comes from the
audio itself, so no sync check is needed. Nothing leaves the machine except
the one-time model download from Hugging Face, which needs no token.
Progress goes to stderr.

`words` transcribes the whole film once and saves every word with its
times as W/words.json. The file is kept for the same video, model and
language, so a second call, `run` and `retime.py` all read it instead of
transcribing again.

`sync` measures how far the timing file T sits from the film's speech. It
transcribes SYNC_WINDOWS short stretches spread over the film (about a
minute on a GPU), finds each timing cue whose first words the transcript
says nearby, and takes the gap between the cue's start and the moment
those words are spoken. Matching words, not mere speech starts, keeps a
neighbouring line from passing for the right one, so a sub-second offset
shows plainly in dense talk. It prints the median gap less Whisper's lead
(`offset_ms`, positive when the subtitles come late), how widely the gaps
spread, the number of lines matched, the offset per stretch (one that
changes means a different cut or drift, which no single shift fixes), a
verdict, and `shift_ms`, the `srt.py shift` amount that puts the file on
the speech (0 unless the verdict says the subtitles are late or early).
An offset that changes steadily gets a small stretch instead: the verdict
says the subtitles drift, and `scale` goes to `srt.py shift` with
`shift_ms`. `line_timing` says whether line timing may go on: it is also
true when the offset drifts but stays within reach of each line's own
words.
With --words it reads the whole film's words from that file instead of
transcribing stretches, and gives an offset for each sixth of the film.
--language is the timing file's language; the check needs the film's
speech to be in that language.

`relisten` listens again where a polish run's human Turkish file has a
line the timing file lacks: the entries of W/on_screen.json that `build
--human` left out (`evidence: human`), at most RELISTEN_MAX_LINES,
earliest first. It cuts each line's time and RELISTEN_PAD_MS on either
side from the dialogue (dialogue_input) and transcribes the cuts with one
model load, without Whisper's own speech filter. A word said in the line's
time that lies in no spoken cue's time is uncovered, and a line with
RELISTEN_MIN_WORDS of them is a candidate. W/heard.json lists the
candidates, each with its human line, what was heard and the lines around
it, for the speech-checker agent, which writes its verdicts to the file
named in `out`; `prepare.py build --heard` adds the lines it confirmed.

`cover` weighs candidate timing files in the film's spoken language,
listed most certain first, by the speech each holds: every word in
W/words.json that no cue saying something holds, once the file is moved
as the sync check says. It gives each file's verdict, `shift_ms`, `scale`,
`line_timing`, the share of the words it leaves out and the stretches of
speech it leaves out, and `pick`: the first file, unless another that line
timing can follow leaves out COVER_GAIN of the words less.

PyTorch is listed only so that its CUDA libraries are on hand for the GPU;
it is the same download the audio hints use.
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare  # noqa: E402
import result  # noqa: E402
import screen  # noqa: E402
import sources  # noqa: E402
import speakers  # noqa: E402
import srt  # noqa: E402

MODEL = "large-v3-turbo"
LINE = 42  # characters per line
MAX_GAP = 1.0  # seconds of silence that end a cue
MAX_DURATION = 7.0  # seconds a cue may stay on screen
SENTENCE_MIN = 30  # a sentence end closes the cue once it holds this many characters
MIN_DURATION = 700  # ms, so a short word stays readable
MAX_REPEATS = 2  # identical cues in a row kept before the rest count as a Whisper loop
SENTENCE_END = re.compile(r"[.!?…]['\"»”)]?$")


@dataclass
class Word:
    start: float  # seconds
    end: float
    text: str


def fits(text: str) -> bool:
    """True when text fits in two LINE-character lines: one line, or a
    space that leaves both halves short enough."""
    if len(text) <= LINE:
        return True
    return any(ch == " " and i <= LINE and len(text) - i - 1 <= LINE for i, ch in enumerate(text))


def words_to_cues(words: list[Word]) -> list[tuple[int, int, str]]:
    """Group words into (start_ms, end_ms, text) cues. A cue closes at a
    pause over MAX_GAP, before it would no longer fit in two LINE-character
    lines or pass MAX_DURATION, and at a sentence end once it holds
    SENTENCE_MIN characters."""
    cues: list[tuple[int, int, str]] = []
    cur: list[Word] = []

    def close() -> None:
        if cur:
            text = " ".join(w.text for w in cur)
            cues.append((round(cur[0].start * 1000), round(cur[-1].end * 1000), text))
            cur.clear()

    for w in words:
        w = Word(w.start, w.end, w.text.strip())
        if not w.text:
            continue
        if cur:
            text = " ".join(x.text for x in cur)
            if (
                w.start - cur[-1].end > MAX_GAP
                or not fits(text + " " + w.text)
                or w.end - cur[0].start > MAX_DURATION
                or (SENTENCE_END.search(cur[-1].text) and len(text) >= SENTENCE_MIN)
            ):
                close()
        cur.append(w)
    close()
    return cues


def wrap(text: str) -> list[str]:
    """One line when it fits in LINE characters, else two (`srt.wrap`)."""
    return srt.wrap(text, LINE)


def drop_repeats(cues: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    """Keep at most MAX_REPEATS identical cues in a row. Whisper sometimes
    loops on one phrase over music or silence; a real "No. No." survives."""
    kept: list[tuple[int, int, str]] = []
    run = 0
    for c in cues:
        same = bool(kept) and c[2].casefold() == kept[-1][2].casefold()
        run = run + 1 if same else 1
        if run <= MAX_REPEATS:
            kept.append(c)
    return kept


def to_srt_cues(cues: list[tuple[int, int, str]]) -> list[srt.Cue]:
    """Number the cues and give a short one MIN_DURATION on screen, never
    past the start of the next cue."""
    out = []
    for i, (start, end, text) in enumerate(cues):
        nxt = cues[i + 1][0] if i + 1 < len(cues) else None
        end = max(end, start + MIN_DURATION)
        if nxt is not None:
            end = max(min(end, nxt - 1), start + 1)
        out.append(srt.Cue(i + 1, start, end, f"{srt.fmt_ms(start)} --> {srt.fmt_ms(end)}", wrap(text)))
    return out


# --- sync check: the timing file against the speech (pure logic, tested) ---

# A timing cue is matched by its first ANCHOR_WORDS words, said in that
# order by the transcript within SYNC_SEARCH_MS of the cue's start. An
# anchor the transcript says twice in that span, or that another cue near
# it also opens with ("I don't know"), is left out: it could pair the
# wrong line.
ANCHOR_WORDS = 3
SYNC_SEARCH_MS = 20_000
# At least SYNC_MIN_MATCHES lines must match, and SYNC_MIN_AGREEING of them
# must lie within SYNC_AGREE_MS of the median, or there is no one offset.
SYNC_MIN_MATCHES = 30
SYNC_MIN_AGREEING = 0.5
SYNC_AGREE_MS = 400
# Within this the file counts as in sync, as speakers.py judges it.
SYNC_MAX_IN_SYNC_MS = 300
# A stretch with this many matches gets an offset of its own; offsets
# further apart than SYNC_MAX_DRIFT_MS mean the offset changes through the
# film. A stretch's offset is noisy: on two films in sync, stretches of 15
# to 40 matches lay up to 440 ms apart, and fewer matches strayed further.
# A different cut moves lines by seconds.
SYNC_WINDOW_MIN_MATCHES = 15
SYNC_MAX_DRIFT_MS = 700
# An offset that changes steadily through the film (a file timed on a copy
# that ran a little fast or slow) is fitted by a straight line through the
# offsets of at least SYNC_STRETCH_MIN_PARTS parts. The file is stretched
# by that line when it stretches by SYNC_MAX_STRETCH at most (a 24 fps
# file on a 23.976 fps video is 0.1%) and the file is in sync once
# stretched. On one 2003 test film the offset fell from +791 to -137 ms
# through the film, a stretch of 0.02%; once stretched, line timing
# started 99.5% of the lines it placed by the soundtrack on time, 1 late.
SYNC_STRETCH_MIN_PARTS = 3
SYNC_MAX_STRETCH = 0.0015
# With no stretch that fits, line timing can still read each line where its
# own words are said (align.py looks 4 s either side of a line), as long as
# every part's offset lies within SYNC_LINE_REACH_MS of the speech and
# SYNC_MIN_AGREEING of the lines lie within SYNC_AGREE_MS of their own
# part's offset. It does less well than a stretch, since it trusts a
# reading only near the line's own time: on that film, unstretched, 96.2%
# of those lines started on time and 20 late. Gaps that scatter, or a part
# moved by seconds, keep it off.
SYNC_LINE_REACH_MS = 1500
# Whisper's word starts come a little before a subtitle that starts with
# the voice. On two films whose timing tracks are in sync, the median
# gap was 158 and 164 ms. This much is taken off the median gap before it
# is judged, so the shift is a little under the raw gap.
WHISPER_LEAD_MS = 150
WORD_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*")


def tokens(text: str) -> list[str]:
    """Lowercase words without punctuation; curly apostrophes made straight."""
    return WORD_RE.findall(text.replace("’", "'").replace("‘", "'").casefold())


def cue_words(c: srt.Cue) -> list[str]:
    """The words a cue says: sound descriptions, speaker labels, dialogue
    dashes and tags out. A song line counts as saying nothing."""
    text = srt.strip_tags(" ".join(srt.strip_hi(c.lines, True)[0]))
    if "♪" in text or "♫" in text:
        return []
    return tokens(text)


def text_offsets(cues: list[srt.Cue], words: list[Word]) -> list[tuple[int, int]]:
    """(cue start, cue start minus speech start), in ms, for each cue whose
    first ANCHOR_WORDS words the transcript says exactly once within
    SYNC_SEARCH_MS of the cue's start, and which no other cue that near
    opens with."""
    flat = sorted(((round(w.start * 1000), t) for w in words for t in tokens(w.text)), key=lambda x: x[0])
    times = [ms for ms, _ in flat]
    anchors = sorted((c.start, tuple(ws[:ANCHOR_WORDS])) for c in cues if len(ws := cue_words(c)) >= ANCHOR_WORDS)
    starts = [s for s, _ in anchors]
    out = []
    for start, anchor in anchors:
        lo, hi = bisect.bisect_left(starts, start - SYNC_SEARCH_MS), bisect.bisect_right(starts, start + SYNC_SEARCH_MS)
        if sum(1 for _, a in anchors[lo:hi] if a == anchor) > 1:
            continue
        lo, hi = bisect.bisect_left(times, start - SYNC_SEARCH_MS), bisect.bisect_right(times, start + SYNC_SEARCH_MS)
        found = [
            flat[i][0]
            for i in range(lo, min(hi, len(flat) - ANCHOR_WORDS + 1))
            if tuple(t for _, t in flat[i : i + ANCHOR_WORDS]) == anchor
        ]
        if len(found) == 1:
            out.append((start, start - found[0]))
    return out


def stretch_fit(pairs: list[tuple[int, int]], spans: list[tuple[int, int]] | None, lead_ms: int) -> dict | None:
    """The small stretch that puts a file whose offset changes steadily
    through the film on the speech: a straight line through the offsets of
    the spans with enough matches. None unless SYNC_STRETCH_MIN_PARTS spans
    have one, the line stretches the file by SYNC_MAX_STRETCH at most, and
    the file is in sync once stretched; else the verdict, and the
    `shift_ms` and `scale` that `srt.py shift` takes."""
    points = []
    for a, b in spans or []:
        inside = [(s, g) for s, g in pairs if a <= s < b]
        if len(inside) >= SYNC_WINDOW_MIN_MATCHES:
            points.append((statistics.median(s for s, _ in inside), statistics.median(g for _, g in inside)))
    if len(points) < SYNC_STRETCH_MIN_PARTS:
        return None
    slope, intercept = statistics.linear_regression([x for x, _ in points], [y for _, y in points])
    if abs(slope) > SYNC_MAX_STRETCH:
        return None
    # The gap at time t is intercept + slope * t, so the cue belongs at
    # t * (1 - slope) - intercept, plus Whisper's lead.
    scale = round(1 - slope, 7)
    shift = round((lead_ms - intercept) / 10) * 10
    moved = []
    for s, g in pairs:
        t = round(s * scale) + shift
        moved.append((t, g + t - s))
    if sync_verdict(moved, spans, lead_ms, stretch=False)["verdict"] != "in sync":
        return None
    first, last = (round(intercept + slope * s) - lead_ms for s in (min(s for s, _ in pairs), max(s for s, _ in pairs)))
    return {"shift_ms": shift, "scale": scale, "verdict": f"subtitles drift from {first} to {last} ms through the film"}


def sync_verdict(
    pairs: list[tuple[int, int]], spans: list[tuple[int, int]] | None = None, lead_ms: int | None = None, stretch: bool = True
) -> dict:
    """Judge the gaps from text_offsets. `spans` are the stretches
    transcribed, as (start, end) ms of the film; each with enough matches
    gets an offset of its own, so one that changes shows. `offset_ms` is
    the median gap less `lead_ms`; positive means the subtitles come late.
    `shift_ms` is what `srt.py shift` should move the file by: minus the
    offset, to the nearest 10 ms, when the verdict says late or early,
    else 0. When the offset does not hold, `stretch` tries stretch_fit:
    its verdict says the subtitles drift, and `scale` is the stretch
    `srt.py shift` takes with `shift_ms` (1.0 otherwise). `line_timing`
    says whether line timing may go on (after that shift): always in sync,
    shifted or stretched, and through an offset that does not hold only
    when it stays within reach (SYNC_LINE_REACH_MS). `part_agreeing` is
    the share of the stretches' lines that lie near their own stretch's
    offset."""
    lead_ms = WHISPER_LEAD_MS if lead_ms is None else lead_ms
    gaps = [g for _, g in pairs]
    out: dict = {
        "matches": len(gaps),
        "median_gap_ms": None,
        "offset_ms": None,
        "spread_ms": None,
        "agreeing": None,
        "part_agreeing": None,
        "windows": [],
        "shift_ms": 0,
        "scale": 1.0,
        "line_timing": False,
    }
    if len(gaps) < SYNC_MIN_MATCHES:
        return {**out, "verdict": f"too little speech matched: {len(gaps)} lines (needs {SYNC_MIN_MATCHES})"}
    med = round(statistics.median(gaps))
    q = statistics.quantiles(gaps, n=4)
    agreeing = sum(1 for g in gaps if abs(g - med) <= SYNC_AGREE_MS) / len(gaps)
    offset = med - lead_ms
    out |= {"median_gap_ms": med, "offset_ms": offset, "spread_ms": round(q[2] - q[0]), "agreeing": round(agreeing, 3)}
    offsets = []
    near = measured = 0
    for a, b in spans or []:
        inside = [g for s, g in pairs if a <= s < b]
        entry = {"start_ms": a, "matches": len(inside), "offset_ms": None}
        if len(inside) >= SYNC_WINDOW_MIN_MATCHES:
            part = round(statistics.median(inside))
            entry["offset_ms"] = part - lead_ms
            offsets.append(entry["offset_ms"])
            near += sum(1 for g in inside if abs(g - part) <= SYNC_AGREE_MS)
            measured += len(inside)
        out["windows"].append(entry)
    if measured:
        out["part_agreeing"] = round(near / measured, 3)
    within_reach = (
        len(offsets) >= 2 and max(abs(o) for o in offsets) <= SYNC_LINE_REACH_MS and near / measured >= SYNC_MIN_AGREEING
    )
    changes = len(offsets) >= 2 and max(offsets) - min(offsets) > SYNC_MAX_DRIFT_MS
    if (agreeing < SYNC_MIN_AGREEING or changes) and stretch and (fit := stretch_fit(pairs, spans, lead_ms)):
        return {**out, **fit, "line_timing": True}
    if agreeing < SYNC_MIN_AGREEING:
        verdict = f"no steady offset: {round(agreeing * 100)}% of {len(gaps)} lines lie near the median"
        return {**out, "line_timing": within_reach, "verdict": verdict}
    if changes:
        verdict = f"offset changes through the film ({min(offsets)} to {max(offsets)} ms): a different cut or drift"
        return {**out, "line_timing": within_reach, "verdict": verdict}
    if abs(offset) <= SYNC_MAX_IN_SYNC_MS:
        return {**out, "line_timing": True, "verdict": "in sync"}
    shift = -round(offset / 10) * 10
    verdict = f"subtitles are {abs(offset)} ms {'late' if offset > 0 else 'early'}"
    return {**out, "shift_ms": shift, "line_timing": True, "verdict": verdict}


T = TypeVar("T")


def on_gpu_or_cpu(attempt: Callable[[str], T]) -> tuple[T, str]:
    """attempt(device) on the GPU when there is one, and on the CPU when the
    GPU's libraries fail; any other error is raised. Returns the result and
    the device used."""
    if speakers._device() == "cuda":
        try:
            return attempt("cuda"), "cuda"
        except Exception as e:
            if not any(w in str(e).lower() for w in speakers.CUDA_WORDS):
                raise
            speakers._say(f"GPU transcription failed ({type(e).__name__}); trying the CPU")
    return attempt("cpu"), "cpu"


def transcribe(wav: Path, model_name: str, language: str | None) -> tuple[list[Word], str, float, str]:
    from faster_whisper import WhisperModel

    audio = speakers.read_wav(wav)

    def attempt(device: str) -> tuple[list[Word], str, float]:
        model = WhisperModel(model_name, device=device, compute_type="float16" if device == "cuda" else "int8")
        segments, info = model.transcribe(
            audio,
            language=language,
            vad_filter=True,
            word_timestamps=True,
            # Each window starts fresh, so one misheard line cannot drag
            # the next ones into a loop.
            condition_on_previous_text=False,
        )
        # segments is lazy: CUDA library errors surface here, inside the try.
        words = []
        for s in segments:
            result.progress()
            words += [Word(w.start, w.end, w.word) for w in s.words or []]
        return words, info.language, info.language_probability

    found, device = on_gpu_or_cpu(attempt)
    return (*found, device)


WORDS_FILE = "words.json"


def film_words(video: Path, work: Path, language: str | None, model_name: str) -> dict:
    """Every word of the film with its times, as W/words.json holds them:
    read from that file when it was made from this video (same path and
    size) with this model and language, else transcribed and saved.
    `cached` says which."""
    dest = work / WORDS_FILE
    key = {"video": str(video.resolve()), "size": video.stat().st_size, "model": model_name, "language_asked": language}
    if dest.exists():
        try:
            old = json.loads(dest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        if all(old.get(k) == v for k, v in key.items()) and isinstance(old.get("words"), list):
            return {**old, "cached": True}
    with tempfile.TemporaryDirectory() as tmp:
        speakers._say("transcribe: extracting the audio")
        wav = speakers.extract_audio(video, Path(tmp) / "audio.wav")
        speakers._say("transcribe: transcribing (a few minutes on a GPU, about the film's length or more on a CPU)")
        words, lang, prob, device = transcribe(wav, model_name, language)
    out = {
        **key,
        "language": lang,
        "language_probability": round(prob, 3),
        "device": device,
        "words": [[round(w.start, 3), round(w.end, 3), w.text] for w in words],
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return {**out, "cached": False}


def read_words(path: Path) -> list[Word]:
    """The words `words` saved."""
    return [Word(*w) for w in json.loads(path.read_text(encoding="utf-8"))["words"]]


def words_command(video: Path, work: Path, language: str | None, model_name: str) -> dict:
    found = film_words(video, work, language, model_name)
    return {"path": str(work / WORDS_FILE), **{k: v for k, v in found.items() if k != "words"}, "words": len(found["words"])}


def run(video: Path, work: Path, language: str | None, model_name: str) -> dict:
    found = film_words(video, work, language, model_name)
    words = [Word(*w) for w in found["words"]]
    lang, prob, device = found["language"], found["language_probability"], found["device"]
    cues = to_srt_cues(drop_repeats(words_to_cues(words)))
    dest = work / "sources" / f"asr.{lang}.srt"
    srt.write(dest, cues)
    return {
        "path": str(dest),
        "language": lang,
        "language_probability": prob,
        "language_given": language is not None,
        "cues": len(cues),
        "words": len(words),
        "model": model_name,
        "device": device,
    }


# The sync check transcribes this many stretches of this many seconds.
SYNC_WINDOWS = 6
SYNC_WINDOW_S = 180
# Words this close to a stretch's cut edge are left out: a word cut by the
# edge gets a wrong start.
EDGE_MS = 2000


def sync_spans(duration_ms: int, count: int = SYNC_WINDOWS, seconds: int = SYNC_WINDOW_S) -> list[tuple[int, int]]:
    """(start, end) ms of `count` stretches centred at even steps through
    the film, or the whole film when they would cover most of it."""
    size = seconds * 1000
    if count * size * 2 >= duration_ms:
        return [(0, duration_ms)]
    mids = [duration_ms * (2 * i + 1) // (2 * count) for i in range(count)]
    return [(mid - size // 2, mid + size // 2) for mid in mids]


def dialogue_input(video: Path) -> tuple[list[str], str]:
    """The ffmpeg options that take the film's dialogue as mono from its
    first audio stream, and what they take it from. A surround mix keeps
    speech in its centre channel, apart from most of the music and noise;
    anything else is mixed down."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of", "csv=p=0", str(video)],
        capture_output=True,
        text=True,
        check=True,
    )
    found = probe.stdout.strip().split(",")[0]
    centre = found.isdigit() and int(found) >= 6
    return (["-af", "pan=mono|c0=FC"] if centre else ["-ac", "1"]), ("centre channel" if centre else "mono mix")


def _cut(video: Path, a: int, b: int, dest: Path, how: list[str] | None = None) -> Path:
    """The audio from a to b ms as 16 kHz mono wav: the first audio stream
    taken as dialogue_input says (`how`), or every stream mixed down.
    Seeking before -i is fast, and exact since the audio is decoded."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{a / 1000:.3f}", "-t", f"{(b - a) / 1000:.3f}", "-i", str(video)]
    take = ["-map", "0:a:0", *how] if how else ["-ac", "1"]
    subprocess.run([*cmd, "-vn", *take, "-ar", "16000", "-c:a", "pcm_s16le", str(dest)], check=True)
    return dest


def span_words(
    video: Path,
    spans: list[tuple[int, int]],
    model_name: str,
    language: str | None,
    how: list[str] | None = None,
    vad: bool = True,
) -> tuple[list[list[Word]], str]:
    """The words said in each span, in film time, one list per span, and
    the device used. `how` takes the audio (_cut); `vad` is Whisper's own
    speech filter, which can drop a quiet line from a short cut."""
    from faster_whisper import WhisperModel

    with tempfile.TemporaryDirectory() as tmp:
        audio = []
        for i, (a, b) in enumerate(spans):
            speakers._say(f"transcribe: cutting stretch {i + 1} of {len(spans)}")
            audio.append(speakers.read_wav(_cut(video, a, b, Path(tmp) / f"w{i}.wav", how)))

    def attempt(device: str) -> list[list[Word]]:
        model = WhisperModel(model_name, device=device, compute_type="float16" if device == "cuda" else "int8")
        out = []
        for (a, _), part in zip(spans, audio):
            segments, _ = model.transcribe(
                part, language=language, vad_filter=vad, word_timestamps=True, condition_on_previous_text=False
            )
            # segments is lazy: CUDA library errors surface here, inside the try.
            words = []
            for s in segments:
                result.progress()
                words += [Word(a / 1000 + w.start, a / 1000 + w.end, w.word) for w in s.words or []]
            out.append(words)
        return out

    return on_gpu_or_cpu(attempt)


def window_words(video: Path, spans: list[tuple[int, int]], model_name: str, language: str | None) -> tuple[list[Word], str]:
    """The words said in each span, in film time, and the device used.
    With several spans, words near a span's cut edges are left out."""
    per, device = span_words(video, spans, model_name, language)
    if len(spans) == 1:
        return per[0], device
    edge = EDGE_MS / 1000
    return [w for (a, b), ws in zip(spans, per) for w in ws if a / 1000 + edge <= w.start <= b / 1000 - edge], device


# With the whole film's words, each of this many equal parts of the film
# gets an offset of its own.
SYNC_PARTS = 6


def film_verdict(cues: list[srt.Cue], words: list[Word]) -> dict:
    """sync_verdict over the whole film, in SYNC_PARTS parts."""
    end = max([c.end for c in cues] + [round(w.end * 1000) for w in words], default=0)
    spans = [(end * i // SYNC_PARTS, end * (i + 1) // SYNC_PARTS) for i in range(SYNC_PARTS)]
    return sync_verdict(text_offsets(cues, words), spans)


def sync_from_words(timing: Path, words_path: Path) -> dict:
    """The sync check over the whole film, from the words `words` saved."""
    cues, _ = srt.parse(timing)
    found = json.loads(words_path.read_text(encoding="utf-8"))
    words = [Word(*w) for w in found["words"]]
    out = film_verdict(cues, words)
    made = {"model": found.get("model"), "device": found.get("device")}
    return {"timing": str(timing), **out, "words": len(words), **made, "whole_film": True}


def sync(video: Path, timing: Path, language: str | None, model_name: str) -> dict:
    cues, _ = srt.parse(timing)
    duration = sources.probe(video)["duration_ms"] or max((c.end for c in cues), default=0)
    spans = sync_spans(duration)
    speakers._say(f"sync: transcribing {len(spans)} stretches (about a minute on a GPU, several on a CPU)")
    words, device = window_words(video, spans, model_name, language)
    out = sync_verdict(text_offsets(cues, words), spans)
    return {"timing": str(timing), **out, "words": len(words), "model": model_name, "device": device}


# Choosing the timing file by the speech it holds (`cover`). A file can fit
# the film and still leave out the short lines of a busy scene. A word said
# is held when its middle lies within COVER_NEAR_MS of a cue that says
# something, once the file is moved as the sync check says. Another file in
# the same language takes the place of the most certain one when it can be
# lined up with the speech and leaves out COVER_GAIN of the words less. On
# one 2003 test film the hash-matched file left out 10.6% of the words said
# (101 stretches) and a hearing-impaired file 0.4% (2); on 10 other films
# with two or more files in the film's language, every file left out about
# as much as the most certain one, so none changed.
COVER_NEAR_MS = 300
COVER_GAIN = 0.02
# Words no cue holds, this many or more in a row with no pause over
# COVER_PAUSE_MS, are one stretch of speech the file leaves out.
COVER_RUN_WORDS = 3
COVER_PAUSE_MS = 1500


def speech_held(cues: list[srt.Cue], words: list[Word], shift_ms: int = 0, scale: float = 1.0) -> dict:
    """How much of the speech the cues hold once moved by `shift_ms` and
    `scale` as `srt.py shift` would: `left_out`, the share of the words said
    that no cue saying something holds (COVER_NEAR_MS either side), and
    `stretches`, the runs of COVER_RUN_WORDS or more such words."""
    spans = sorted(
        (round(c.start * scale) + shift_ms - COVER_NEAR_MS, round(c.end * scale) + shift_ms + COVER_NEAR_MS)
        for c in cues
        if cue_words(c)
    )
    merged: list[list[int]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    starts = [a for a, _ in merged]
    said = sorted(round((w.start + w.end) * 500) for w in words if is_speech(w.text))
    missed = stretches = run = 0
    last = None
    for t in said:
        i = bisect.bisect_right(starts, t) - 1
        if i >= 0 and t <= merged[i][1]:
            stretches += run >= COVER_RUN_WORDS
            run = 0
        else:
            missed += 1
            if last is not None and run and t - last > COVER_PAUSE_MS:
                stretches += run >= COVER_RUN_WORDS
                run = 0
            run += 1
            last = t
    stretches += run >= COVER_RUN_WORDS
    share = round(missed / len(said), 4) if said else None
    return {"words_said": len(said), "left_out_words": missed, "left_out": share, "stretches_left_out": stretches}


def pick_timing(rows: list[dict]) -> int:
    """Which of `rows` (the cover rows, most certain timing first) to time
    from: the first, unless another that line timing can follow
    (`line_timing`) leaves out COVER_GAIN of the speech less; then the one
    of those that leaves out least."""
    first = rows[0]["left_out"]
    able = [i for i, r in enumerate(rows) if r["line_timing"] and r["left_out"] is not None]
    if first is None or not able:
        return 0
    best = min(able, key=lambda i: (rows[i]["left_out"], i))
    # The shares are rounded, so round the gap too: 0.03 - 0.01 is just under 0.02.
    return best if round(first - rows[best]["left_out"], 4) >= COVER_GAIN else 0


def cover(timings: list[Path], words_path: Path) -> dict:
    """Each file's sync verdict and the speech it holds once moved as that
    verdict says, and the file to time from (pick_timing)."""
    found = json.loads(words_path.read_text(encoding="utf-8"))
    words = [Word(*w) for w in found["words"]]
    rows = []
    for path in timings:
        cues, _ = srt.parse(path)
        check = film_verdict(cues, words)
        held = speech_held(cues, words, check["shift_ms"], check["scale"])
        keep = ("verdict", "shift_ms", "scale", "line_timing")
        rows.append({"timing": str(path), "cues": len(cues), **{k: check[k] for k in keep}, **held})
    pick = pick_timing(rows)
    return {"pick": rows[pick]["timing"], "changed": pick != 0, "candidates": rows}


# Listening again at a polish run's human-only lines (`relisten`): at most
# this many lines, earliest first, each cut with this much on either side.
RELISTEN_MAX_LINES = 100
RELISTEN_PAD_MS = 2000
# A word is in the line when its middle lies this close to the line's
# time, and covered when it lies this close to a spoken cue's time.
RELISTEN_NEAR_MS = 300
# A line with this many uncovered words goes to the speech checker.
RELISTEN_MIN_WORDS = 3
# The timing and human lines shown with it, this far on either side.
RELISTEN_NEARBY_MS = 6000
# A token Whisper writes for a sound, not a word said: "[Music]",
# "(laughs)"; one with no letter or digit, such as "♪", is none either.
SOUND_TOKEN_RE = re.compile(r"[\[(].*[\])]\W*")


def is_speech(word: str) -> bool:
    w = word.strip()
    return bool(re.search(r"[^\W_]", w)) and not SOUND_TOKEN_RE.fullmatch(w)


def line_words(words: list[Word], start: int, end: int, spans: list[tuple[int, int]]) -> list[dict]:
    """The words said in a line's time, each with its middle (`at`, ms)
    and whether it lies outside every spoken cue's time."""
    near = RELISTEN_NEAR_MS
    out = []
    for w in words:
        mid = round((w.start + w.end) * 500)
        if start - near <= mid <= end + near and is_speech(w.text):
            outside = not any(a - near <= mid <= b + near for a, b in spans)
            out.append({"at": mid, "word": w.text.strip(), "outside_every_cue": outside})
    return out


def _nearby(lines: list[tuple[int, int, str]], start: int, end: int) -> list[dict]:
    span = RELISTEN_NEARBY_MS
    return [{"at": srt.fmt_ms(a), "text": text} for a, b, text in lines if a <= end + span and b >= start - span]


def relisten_candidates(
    entries: list[dict],
    heard: dict[str, list[Word]],
    spans: list[tuple[int, int]],
    timing_lines: list[tuple[int, int, str]],
    human_lines: list[dict],
) -> list[dict]:
    """The human-only entries whose time holds RELISTEN_MIN_WORDS or more
    uncovered words (line_words), with what the speech checker reads.
    `heard` holds the words of each entry's cut, by its id; `timing_lines`
    the spoken cues as (start, end, text)."""
    out = []
    for e in entries:
        words = heard.get(e["id"], [])
        found = line_words(words, e["start"], e["end"], spans)
        uncovered = sum(1 for w in found if w["outside_every_cue"])
        if uncovered < RELISTEN_MIN_WORDS:
            continue
        others = [(x["start"], x["end"], prepare._one_line(x["texts"]["tr"])) for x in human_lines if x["id"] != e["id"]]
        out.append(
            {
                "id": e["id"],
                "line_time": f"{srt.fmt_ms(e['start'])} --> {srt.fmt_ms(e['end'])}",
                "human_turkish": prepare._one_line(e["texts"]["tr"]),
                "heard_in_window": " ".join(w.text.strip() for w in words if is_speech(w.text)),
                "heard_words_in_line_time": [{**w, "at": srt.fmt_ms(w["at"])} for w in found],
                "uncovered": uncovered,
                "timing_file_lines_nearby": _nearby(timing_lines, e["start"], e["end"]),
                "human_turkish_lines_nearby": _nearby(others, e["start"], e["end"]),
            }
        )
    return out


def relisten(video: Path, work: Path, language: str | None, model_name: str) -> dict:
    """Listen again at the human-only entries and write W/heard.json (see
    the module docstring). The checker's verdicts of an earlier run go."""
    began = time.monotonic()
    entries = json.loads((work / prepare.ON_SCREEN_FILE).read_text(encoding="utf-8"))
    human = sorted(
        (e for e in entries if e.get("evidence") == prepare.HUMAN and e.get("state") != "cue"),
        key=lambda e: (e["start"], e["id"]),
    )
    listened = human[:RELISTEN_MAX_LINES]
    rows = json.loads((work / "cues.json").read_text(encoding="utf-8"))
    lines_path = work / prepare.HUMAN_LINES_FILE
    lines = json.loads(lines_path.read_text(encoding="utf-8")) if lines_path.exists() else []
    (work / prepare.HEARD_OUT).unlink(missing_ok=True)
    heard, device, audio = {}, None, None
    if listened:
        how, audio = dialogue_input(video)
        cuts = [(max(e["start"] - RELISTEN_PAD_MS, 0), e["end"] + RELISTEN_PAD_MS) for e in listened]
        speakers._say(f"relisten: transcribing {len(cuts)} short stretches")
        per, device = span_words(video, cuts, model_name, language, how=how, vad=False)
        heard = {e["id"]: words for e, words in zip(listened, per)}
    said = [r for r in rows if r.get("timing_lines") and not r.get("on_screen")]
    timing = [(r["start"], r["end"], prepare._one_line(r["timing_lines"])) for r in said]
    candidates = relisten_candidates(listened, heard, screen.spoken_spans(rows), timing, lines)
    data = {"audio": audio, "device": device, "model": model_name, "out": str(work / prepare.HEARD_OUT), "candidates": candidates}
    (work / prepare.HEARD_FILE).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return {
        "heard": str(work / prepare.HEARD_FILE),
        "entries": len(listened),
        "candidates": len(candidates),
        "skipped": len(human) - len(listened),
        "audio": audio,
        "device": device,
        "seconds": round(time.monotonic() - began, 1),
    }


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--video", type=result.path, required=True)
    r.add_argument("--work", type=result.path, required=True)
    r.add_argument("--language", help="the film's original language as a two-letter code; skips the guess")
    r.add_argument("--model", default=MODEL, help=f"faster-whisper model name (default {MODEL})")
    w = sub.add_parser("words")
    w.add_argument("--video", type=result.path, required=True)
    w.add_argument("--work", type=result.path, required=True)
    w.add_argument("--language", help="the film's original language as a two-letter code; skips the guess")
    w.add_argument("--model", default=MODEL, help=f"faster-whisper model name (default {MODEL})")
    y = sub.add_parser("sync")
    y.add_argument("--video", type=result.path)
    y.add_argument("--words", type=result.path, help="W/words.json from `words`: check the whole film without transcribing")
    y.add_argument("--timing", type=result.path, required=True)
    y.add_argument("--language", help="the timing file's language as a two-letter code")
    y.add_argument("--model", default=MODEL, help=f"faster-whisper model name (default {MODEL})")
    c = sub.add_parser("cover")
    c.add_argument("--words", type=result.path, required=True, help="W/words.json from `words`")
    c.add_argument(
        "--timing", type=result.path, action="append", required=True, help="a candidate timing file; most certain first"
    )
    h = sub.add_parser("relisten")
    h.add_argument("--video", type=result.path, required=True)
    h.add_argument("--work", type=result.path, required=True)
    h.add_argument("--language", help="the timing file's language as a two-letter code")
    h.add_argument("--model", default=MODEL, help=f"faster-whisper model name (default {MODEL})")
    result.add_argument(p)
    a = result.parse(p, argv)
    if a.cmd == "sync":
        if a.words is None and a.video is None:
            p.error("sync needs --video or --words")
        found = sync_from_words(a.timing, a.words) if a.words is not None else sync(a.video, a.timing, a.language, a.model)
        result.emit(found, a.result)
    elif a.cmd == "cover":
        result.emit(cover(a.timing, a.words), a.result)
    else:
        # The commands that transcribe a whole film can run for an hour on a CPU.
        do = {"words": words_command, "relisten": relisten, "run": run}[a.cmd]
        with result.busy(a.work, f"transcribe-{a.cmd}"):
            found = do(a.video, a.work, a.language, a.model)
        result.emit(found, a.result)


if __name__ == "__main__":
    main()
