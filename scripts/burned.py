# /// script
# requires-python = ">=3.11"
# dependencies = ["charset-normalizer>=3.3", "numpy>=1.24"]
# ///
"""Subtitles burned into the picture, found with ffmpeg.

    uv run burned.py scan    --work W --video V
    uv run burned.py confirm --work W --answer yes|no

Some videos carry subtitles in the picture itself: a film's lines in
another language are often subtitled that way. A Turkish line shown over
them, or a TV's subtitle box that covers them only in part, leaves the
burned text in view. So a line said while burned text shows is shown
for as long as that text is (`layout.schedule`).

`scan` reads the bottom 30% of the picture (BAND) at FPS frames a second,
grey and 640 wide, decoded on the graphics card where ffmpeg can (HDR is
tone-mapped as `screen.py` does). In each frame, subtitle text is bright
(above BRIGHT) with a dark outline or shadow (below DARK) 2 px to the
side. A frame shows text when that mask covers at least MIN_SHARE of the
band and at least KEEP of it stays put in the frame before or the frame
after: text holds still while the picture moves. A run of such frames is
one subtitle; it ends where the text goes, or changes (less than CHANGE
of the mask stays). Runs under MIN_FRAMES frames are noise. Each run is
widened by one frame on each side, since the text came and went between
two frames.

A still shot of a bright shape with dark edges looks the same to these
numbers, so the runs are not used until someone has looked. `scan`
saves one sheet of up to SHEET frames, the middle of the longest runs
that fall on a spoken line, spread over the film, to W/burned/sheet.jpg.
`confirm --answer yes` (most frames show subtitle text in the picture)
lets `assemble.py check` use the runs (`assemble.burned_runs`); `no` sets them aside. With no
run on a spoken line there is no sheet and nothing to confirm.

W/burned.json holds the runs in ms, `confirmed` (null until `confirm`)
and the sheet. ffmpeg missing or failing never stops a run: the result
says why in `error` and no burned.json is left.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import result  # noqa: E402
import screen  # noqa: E402

FPS = 4
STEP_MS = 1000 // FPS
WIDTH = 640
BAND = 0.3
BRIGHT = 200
DARK = 70
MIN_SHARE = 0.001
KEEP = 0.4
CHANGE = 0.3
MIN_FRAMES = 2
SHEET = 12
SHEET_MIN_MS = 1000
FILE = "burned.json"
FOLDER = "burned"


def mask(band: np.ndarray) -> np.ndarray:
    """The pixels that look like subtitle text: bright, with a dark pixel
    2 px to the left or right."""
    dark = band < DARK
    side = np.zeros_like(dark)
    side[:, 2:] |= dark[:, :-2]
    side[:, :-2] |= dark[:, 2:]
    return (band > BRIGHT) & side


def runs(counts: list[int], shared: list[int], size: int) -> list[tuple[int, int]]:
    """The runs of text frames as (first, last) frame numbers. `counts[i]`
    is frame i's mask size, `shared[i]` how much of it frame i-1's mask
    shares (0 for the first frame)."""
    n = len(counts)
    text = []
    for i in range(n):
        c = counts[i]
        before = shared[i] / c if c else 0.0
        after = shared[i + 1] / c if c and i + 1 < n else 0.0
        text.append(c >= MIN_SHARE * size and max(before, after) >= KEEP)
    out: list[tuple[int, int]] = []
    i = 0
    while i < n:
        if not text[i]:
            i += 1
            continue
        j = i + 1
        while j < n and text[j] and shared[j] >= CHANGE * counts[j]:
            j += 1
        if j - i >= MIN_FRAMES:
            out.append((i, j - 1))
        i = j
    return out


def to_ms(frames: list[tuple[int, int]]) -> list[list[int]]:
    """Frame runs as times, one frame wider on each side."""
    return [[max(0, (a - 1) * STEP_MS), (b + 1) * STEP_MS] for a, b in frames]


def _filters(exe: str, video: Path) -> tuple[str, list[str]]:
    _, hdr = screen._probe(exe, video)
    notes = []
    tone = ""
    if hdr:
        if screen._has_zscale(exe):
            tone = screen.TONE_MAP + ","
        else:
            notes.append("HDR video: this ffmpeg has no zscale (zimg), so the picture was read without tone mapping")
    return f"{tone}fps={FPS},scale={WIDTH}:-2,format=gray", notes


def _size(exe: str, video: Path, vf: str) -> tuple[int, int] | None:
    """The width and height of one frame after `vf`."""
    cmd = [exe, "-hide_banner", "-v", "error", "-i", str(video), "-map", "0:v:0", "-frames:v", "1"]
    cmd += ["-vf", vf, "-f", "rawvideo", "-"]
    try:
        run = subprocess.run(cmd, capture_output=True, timeout=screen.TIMEOUT_S)
    except (OSError, subprocess.SubprocessError):
        return None
    if run.returncode or not run.stdout:
        return None
    return WIDTH, len(run.stdout) // WIDTH


def read_picture(work: Path, exe: str, video: Path, vf: str, height: int) -> tuple[list[int], list[int], int] | None:
    """Each frame's mask size and what it shares with the frame before,
    over the whole video; None when ffmpeg fails."""
    top = height - round(height * BAND)
    size = (height - top) * WIDTH
    cmd = [exe, "-hide_banner", "-nostats", "-v", "error", "-hwaccel", "auto", "-i", str(video)]
    cmd += ["-map", "0:v:0", "-an", "-sn", "-vf", f"{vf},crop={WIDTH}:{height - top}:0:{top}", "-f", "rawvideo", "-"]
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except (OSError, ValueError):
        return None
    counts: list[int] = []
    shared: list[int] = []
    prev = None
    with result.busy(work, "burned"):
        while True:
            chunk = proc.stdout.read(size)
            if len(chunk) < size:
                break
            m = mask(np.frombuffer(chunk, np.uint8).reshape(-1, WIDTH))
            counts.append(int(m.sum()))
            shared.append(int((m & prev).sum()) if prev is not None else 0)
            prev = m
            if len(counts) % 240 == 0:
                result.progress()
    if proc.wait() != 0 or not counts:
        return None
    return counts, shared, size


def spoken(work: Path) -> list[tuple[int, int]]:
    rows = json.loads((work / "cues.json").read_text(encoding="utf-8"))
    return [(r["start"], r["end"]) for r in rows if not r.get("sound_only") and not r.get("left_out")]


def on_lines(found: list[list[int]], lines: list[tuple[int, int]]) -> list[list[int]]:
    """The runs that fall on a spoken line: over half of the run, or of the
    line, inside it."""
    out = []
    for a, b in found:
        for s, e in lines:
            if min(b, e) - max(a, s) > 0.5 * min(b - a, e - s):
                out.append([a, b])
                break
    return out


def pick_sheet(found: list[list[int]], k: int = SHEET) -> list[int]:
    """The middle of up to k runs of SHEET_MIN_MS or more, spread over the
    film: the longest run of each of k equal stretches of the runs in time
    order."""
    long = [r for r in found if r[1] - r[0] >= SHEET_MIN_MS]
    if not long:
        return []
    k = min(k, len(long))
    out = []
    for g in range(k):
        part = long[g * len(long) // k : (g + 1) * len(long) // k]
        a, b = max(part, key=lambda r: r[1] - r[0])
        out.append((a + b) // 2)
    return out


def _sheet(exe: str, video: Path, times: list[int], folder: Path) -> Path | None:
    files = []
    for k, ms in enumerate(times):
        dest = folder / f"frame_{k + 1:02d}.jpg"
        screen._save_one(exe, video, ms, "scale=480:270:force_original_aspect_ratio=decrease,pad=480:270:-1:-1", dest)
        if dest.exists():
            files.append(dest)
    if not files:
        return None
    cols = 3 if len(files) > 4 else len(files)
    dest = folder / "sheet.jpg"
    cmd = [exe, "-hide_banner", "-v", "error", "-y"]
    for f in files:
        cmd += ["-i", str(f)]
    layout = "|".join(f"{(k % cols) * 480}_{(k // cols) * 270}" for k in range(len(files)))
    stack = "".join(f"[{k}]" for k in range(len(files))) + f"xstack=inputs={len(files)}:layout={layout}:fill=black"
    if len(files) == 1:
        stack = "null"
    cmd += ["-filter_complex", stack, "-q:v", "3", str(dest)]
    screen._run(cmd)
    return dest if dest.exists() else None


def scan(work: Path, video: Path) -> dict:
    # An earlier scan's runs never outlive this one, and the lines are read
    # now: the builds that run beside the scan rewrite cues.json.
    (work / FILE).unlink(missing_ok=True)
    said = spoken(work)
    exe = shutil.which("ffmpeg")
    if not exe:
        return {"runs": 0, "error": "ffmpeg not found on PATH"}
    folder = work / FOLDER
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    vf, notes = _filters(exe, video)
    dims = _size(exe, video, vf)
    read = read_picture(work, exe, video, vf, dims[1]) if dims else None
    if read is None:
        return {"runs": 0, "error": "ffmpeg could not read the picture", "notes": notes}
    counts, shared, size = read
    found = to_ms(runs(counts, shared, size))
    lines = on_lines(found, said)
    times = pick_sheet(lines)
    sheet = _sheet(exe, video, times, folder) if times else None
    data = {
        "video": str(video),
        "frames": len(counts),
        "runs": found,
        "on_lines": len(lines),
        "sheet": str(sheet) if sheet else None,
        "sheet_times": times if sheet else [],
        "confirmed": None if sheet else False,
    }
    (work / FILE).write_text(json.dumps(data, indent=0), encoding="utf-8")
    return {
        "runs": len(found),
        "on_lines": len(lines),
        "sheet": data["sheet"],
        "frames_on_sheet": len(times) if sheet else 0,
        "confirmed": data["confirmed"],
        "notes": notes,
    }


def confirm(work: Path, answer: str) -> dict:
    path = work / FILE
    if not path.exists():
        return {"confirmed": None, "error": f"no {FILE}: run scan first"}
    data = json.loads(path.read_text(encoding="utf-8"))
    data["confirmed"] = answer == "yes"
    path.write_text(json.dumps(data, indent=0), encoding="utf-8")
    return {"confirmed": data["confirmed"], "runs": len(data["runs"])}


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--work", type=result.path, required=True)
    s.add_argument("--video", type=result.path, required=True)
    c = sub.add_parser("confirm")
    c.add_argument("--work", type=result.path, required=True)
    c.add_argument("--answer", choices=("yes", "no"), required=True)
    result.add_argument(p)
    a = result.parse(p, argv)
    if a.cmd == "scan":
        result.emit(scan(a.work, a.video), a.result)
    else:
        result.emit(confirm(a.work, a.answer), a.result)


if __name__ == "__main__":
    main()
