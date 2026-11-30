# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = [
#   "charset-normalizer>=3.3",
#   "numpy>=1.24",
#   "torch>=2.4,<2.9",
#   "torchaudio>=2.4,<2.9",
# ]
#
# [[tool.uv.index]]
# name = "pytorch-cu124"
# url = "https://download.pytorch.org/whl/cu124"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch-cu124", marker = "sys_platform != 'darwin'" }
# torchaudio = { index = "pytorch-cu124", marker = "sys_platform != 'darwin'" }
# ///
"""Where in the soundtrack each line is said.

    uv run align.py read --video V --work W --timing T [--language xx]

Whisper writes down what it hears and its word times come with that
guess: on three films its word starts sat about a quarter of a second
before the sound, and only one in four within 50 ms of that. `read` asks
the other question. The words are known, from the timing file T, so a
speech model only has to say where in the sound they are (forced
alignment). That is steadier: two in three starts within 50 ms.

It takes the film's dialogue channel (the centre of a surround mix, else
a mono mix), and for every FRAME_MS of it asks a model how likely each
letter is. Each line's letters are then laid on the sound near the line's
own times, PAD_MS either side, a few neighbouring lines at a time so they
keep their order (read_lines). One model alone is sometimes wrong and
sure of itself, so a film in English is read by two that were trained
apart (MODELS); `retime.py plan` trusts a line both put at the same
moment. Any other language is read by the one model that knows it, and
`plan` asks Whisper to back each reading.

The result is W/aligned.json: for each spoken line the (start ms, end ms,
score) each model found, the model to trust first coming first. It is
kept for the same video, timing file and models. Both models are
downloaded the first time (about 1.2 GB each). A film takes about five
minutes on a GPU; on a CPU about a quarter of its length for each model.
Nothing leaves the machine. Progress goes to stderr.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import result  # noqa: E402
import speakers  # noqa: E402
import srt  # noqa: E402
import transcribe  # noqa: E402

ALIGNED_FILE = "aligned.json"

# The models, by the name the result gives them. "english" knows English
# only; "many" (Meta's MMS aligner) was trained on over a thousand
# languages written in Latin letters.
ENGLISH, MANY = "english", "many"
MODELS = {"en": (ENGLISH, MANY)}
OTHER = (MANY,)

FRAME_MS = 20  # both models give one set of letter odds for every 20 ms
SAMPLE_RATE = 16000
# A line is looked for this far before its start and after its end.
PAD_MS = 4000
# Lines read together, so each keeps its place among its neighbours. A
# silence longer than RUN_GAP_MS ends a group: lines either side of it
# have nothing to say about each other.
SPAN = 5
RUN_GAP_MS = 2 * PAD_MS
# The sound goes through a model in pieces of CHUNK frames, with CONTEXT
# frames either side that are heard and then dropped.
CHUNK = 1500
CONTEXT = 50
FRAME_SAMPLES = 320
WINDOW_SAMPLES = 400

# Letters the models' alphabets lack, and what stands in for them. Accents
# come off on their own (é to e); these do not.
LETTERS = str.maketrans({"ı": "i", "ß": "ss", "ø": "o", "æ": "ae", "œ": "oe", "đ": "d", "ł": "l", "þ": "th", "ð": "d", "’": "'"})


def letters(word: str) -> str:
    """The word in the models' alphabet: a to z and the apostrophe."""
    plain = unicodedata.normalize("NFKD", word.casefold().translate(LETTERS))
    return "".join(ch for ch in plain if "a" <= ch <= "z" or ch == "'")


def spell(c: srt.Cue, labels: dict[str, int]) -> list[list[int]]:
    """The cue's words as the model's letter numbers. A word with no
    letter the model knows (a number, another script) is left out."""
    out = []
    for word in transcribe.cue_words(c):
        ids = [labels[ch] for ch in letters(word) if ch in labels]
        if ids:
            out.append(ids)
    return out


def viterbi(em, tokens: list[int], blank: int = 0, lo: list[int] | None = None, hi: list[int] | None = None):
    """Lay `tokens` on the frames of `em` (frames x letters, log odds) in
    order, each on one frame or more, with `blank` frames allowed between
    them, so that the odds are the best possible. `lo` and `hi` give each
    token the first and last frame it may sit on. Returns for each token
    (first frame, one past its last frame, mean odds as 0 to 1), or None
    when the tokens do not fit."""
    import numpy as np

    never = -1e30
    frames, count = em.shape[0], len(tokens)
    states = 2 * count + 1
    if not count or frames < count:
        return None
    tok = np.full(states, blank, dtype=np.int64)
    tok[1::2] = tokens
    # A blank between two tokens may be skipped unless they are the same
    # letter: a doubled letter needs a blank to be heard twice.
    skip = np.zeros(states, dtype=bool)
    skip[3::2] = np.asarray(tokens[1:]) != np.asarray(tokens[:-1])
    first_ok = np.zeros(states, dtype=np.int64)
    last_ok = np.full(states, frames - 1, dtype=np.int64)
    if lo is not None and hi is not None:
        first_ok[1::2], last_ok[1::2] = lo, hi
    scores = em[:, tok]
    alpha = np.full(states, never)
    alpha[0], alpha[1] = scores[0, 0], scores[0, 1]
    alpha[first_ok > 0] = never
    back = np.zeros((frames, states), dtype=np.int8)
    column = np.arange(states)
    for t in range(1, frames):
        one = np.concatenate(([never], alpha[:-1]))
        two = np.concatenate(([never, never], alpha[:-2]))
        two[~skip] = never
        cand = np.stack((alpha, one, two))
        pick = cand.argmax(axis=0)
        alpha = cand[pick, column] + scores[t]
        alpha[(first_ok > t) | (last_ok < t)] = never
        back[t] = pick
    s = int(states - 1 if alpha[states - 1] >= alpha[states - 2] else states - 2)
    if alpha[s] <= never / 2:
        return None
    first = np.full(count, -1, dtype=np.int64)
    last = np.full(count, -1, dtype=np.int64)
    total = np.zeros(count)
    for t in range(frames - 1, -1, -1):
        if s % 2:
            k = s // 2
            if last[k] < 0:
                last[k] = t
            first[k] = t
            total[k] += np.exp(scores[t, s])
        s -= int(back[t, s])
    if (first < 0).any():
        return None
    return [(int(a), int(b) + 1, float(p / (b - a + 1))) for a, b, p in zip(first, last, total)]


def groups(cues: list[srt.Cue]) -> list[list[srt.Cue]]:
    """The cues in the groups they are read in: SPAN neighbours at most,
    never across a silence longer than RUN_GAP_MS."""
    out: list[list[srt.Cue]] = []
    for c in sorted(cues, key=lambda c: (c.start, c.n)):
        if out and len(out[-1]) < SPAN and c.start - max(x.end for x in out[-1]) <= RUN_GAP_MS:
            out[-1].append(c)
        else:
            out.append([c])
    return out


def read_lines(em, labels: dict[str, int], cues: list[srt.Cue]) -> dict[int, tuple[int, int, float]]:
    """(start ms, end ms, score) for each cue the model could place. `em`
    is the film's letter odds, one row for every FRAME_MS; `labels` maps
    each letter to its column, "*" to the column that fits any sound and
    "|", when the model has it, to the gap between words. A group is laid
    as: anything, the first line's letters, anything, the next line's
    letters, and so on; each line's letters may sit only within PAD_MS of
    the line's own times. The score is the mean odds of its letters."""
    star, gap = labels["*"], labels.get("|")
    said = {c.n: spell(c, labels) for c in cues}
    out: dict[int, tuple[int, int, float]] = {}
    for group in groups([c for c in cues if said[c.n]]):
        a = max(0, (group[0].start - PAD_MS) // FRAME_MS)
        b = min(len(em), (max(c.end for c in group) + PAD_MS) // FRAME_MS + 1)
        if b - a < 2:
            continue
        end = b - a - 1
        tokens, lo, hi, where = [star], [0], [end], {}
        for c in group:
            flat: list[int] = []
            for k, word in enumerate(said[c.n]):
                flat += ([gap] if k and gap is not None else []) + word
            where[c.n] = (len(tokens), len(tokens) + len(flat))
            tokens += [*flat, star]
            first = min(end, max(0, (c.start - PAD_MS) // FRAME_MS - a))
            last = max(first, min(end, (c.end + PAD_MS) // FRAME_MS - a))
            lo += [first] * len(flat) + [0]
            hi += [last] * len(flat) + [end]
        got = viterbi(em[a:b], tokens, 0, lo, hi)
        if got is None:
            continue
        for n, (i, j) in where.items():
            part = got[i:j]
            score = sum(x[2] for x in part) / len(part)
            out[n] = ((a + part[0][0]) * FRAME_MS, (a + part[-1][1]) * FRAME_MS, round(score, 3))
    return out


def dialogue_audio(video: Path, dest: Path) -> str:
    """Write the film's dialogue as 16 kHz mono to `dest` and say what it
    was taken from. A surround mix keeps speech in its centre channel,
    apart from most of the music and noise; anything else is mixed down."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of", "csv=p=0", str(video)],
        capture_output=True,
        text=True,
        check=True,
    )
    found = probe.stdout.strip().split(",")[0]
    centre = found.isdigit() and int(found) >= 6
    how = ["-af", "pan=mono|c0=FC"] if centre else ["-ac", "1"]
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(video),
            "-map",
            "0:a:0",
            "-vn",
            *how,
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            str(dest),
        ],
        check=True,
    )
    return "centre channel" if centre else "mono mix"


def pieces(samples: int) -> list[tuple[int, int, int, int]]:
    """How a film of `samples` samples goes through a model: for each
    piece (first sample, end sample, frames to drop, frames to keep). A
    piece is CHUNK frames with CONTEXT frames of sound on either side, and
    the frames kept, laid end to end, are every frame of the film once."""
    total = max(0, (samples - WINDOW_SAMPLES) // FRAME_SAMPLES + 1)
    out = []
    for first in range(0, total, CHUNK):
        left = min(CONTEXT, first)
        end = min(samples, (first + CHUNK + CONTEXT) * FRAME_SAMPLES + WINDOW_SAMPLES)
        out.append(((first - left) * FRAME_SAMPLES, end, left, min(CHUNK, total - first)))
    return out


def letter_columns(letters) -> dict[str, int]:
    """Each letter of a model's own list by its column, in lower case,
    with "*" as one more column after them: the one that fits any sound."""
    labels = {c.lower(): i for i, c in enumerate(letters)}
    labels["*"] = len(labels)
    return labels


def emissions(samples, name: str, device: str):
    """The letter odds of the whole film from the model `name`, as (frames
    x letters, log odds) with a last column, "*", that fits any sound, and
    the model's letters by column."""
    import numpy as np
    import torch
    import torchaudio.pipelines as pipes

    if name == MANY:
        bundle = pipes.MMS_FA
        model = bundle.get_model(with_star=True)
        labels = dict(bundle.get_dict(star="*"))
    else:
        bundle = pipes.WAV2VEC2_ASR_LARGE_LV60K_960H
        model = bundle.get_model()
        labels = letter_columns(bundle.get_labels())
    model = model.to(device).eval()
    audio = torch.from_numpy(samples)
    parts = []
    for a, b, drop, keep in pieces(len(audio)):
        with torch.inference_mode():
            em, _ = model(audio[a:b].unsqueeze(0).to(device))
            if name != MANY:
                # This model gives raw scores and has no "any sound" column.
                em = torch.log_softmax(em, dim=-1)
                em = torch.cat((em, torch.zeros((1, em.size(1), 1), device=em.device)), dim=-1)
        parts.append(em[0, drop : drop + keep].float().cpu().numpy())
    del model
    if device == "cuda":
        torch.cuda.empty_cache()
    return (np.concatenate(parts) if parts else np.zeros((0, len(labels)), dtype=np.float32)), labels


def models_for(language: str | None) -> tuple[str, ...]:
    return MODELS.get((language or "").strip().lower().split("-")[0], OTHER)


def read(video: Path, work: Path, timing_path: Path, language: str | None) -> dict:
    """Read every spoken line of the timing file in the film's sound, and
    save the readings as W/aligned.json; or read that file again when it
    was made for this video, timing file and models."""
    names = models_for(language)
    dest = work / ALIGNED_FILE
    key = {
        "video": str(video.resolve()),
        "size": video.stat().st_size,
        "timing_sha1": hashlib.sha1(timing_path.read_bytes()).hexdigest(),
        "models": list(names),
    }
    cues, _ = srt.parse(timing_path)
    spoken = sum(1 for c in cues if transcribe.cue_words(c))

    def summary(found: dict, cached: bool) -> dict:
        lines = found["lines"]
        return {
            "file": str(dest),
            "cached": cached,
            **{k: found.get(k) for k in ("models", "device", "audio", "seconds")},
            "spoken": spoken,
            "lines": len(lines),
            "read_by_all": sum(1 for rs in lines.values() if len(rs) == len(names)),
        }

    if dest.exists():
        try:
            old = json.loads(dest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        if all(old.get(k) == v for k, v in key.items()) and isinstance(old.get("lines"), dict):
            return summary(old, True)
    began = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        speakers._say("align: extracting the dialogue")
        audio = dialogue_audio(video, Path(tmp) / "dialogue.wav")
        samples = speakers.read_wav(Path(tmp) / "dialogue.wav")
    lines: dict[int, list] = {}
    device = "cpu"
    for name in names:
        speakers._say(f"align: reading the film with the {name} model (about a minute on a GPU, far longer on a CPU)")
        (em, labels), device = transcribe.on_gpu_or_cpu(lambda d, name=name: emissions(samples, name, d))
        speakers._say(f"align: placing {spoken} lines")
        for n, reading in read_lines(em, labels, cues).items():
            lines.setdefault(n, []).append(list(reading))
        del em
    out = {
        **key,
        "device": device,
        "audio": audio,
        "seconds": round(time.time() - began),
        "lines": {str(n): rs for n, rs in sorted(lines.items())},
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return summary(out, False)


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("read")
    a.add_argument("--video", type=result.path, required=True)
    a.add_argument("--work", type=result.path, required=True)
    a.add_argument(
        "--timing", type=result.path, required=True, help="the timing file as `prepare.py build` gets it, after any shift"
    )
    a.add_argument("--language", help="the timing file's language, which must be the one the film is spoken in")
    result.add_argument(p)
    args = result.parse(p, argv)
    result.emit(read(args.video, args.work, args.timing, args.language), args.result)


if __name__ == "__main__":
    main()
