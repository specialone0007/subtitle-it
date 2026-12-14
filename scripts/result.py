"""Print a script's result as JSON and, with --result FILE, save the same
JSON to that file.

Some shells and command wrappers shorten what a command prints, down to a
single "ok" for a command that succeeded. The skill passes --result and
reads the file, so it always sees the whole result.

Also the small helpers every script shares: `path` for path arguments,
`write_private` for the credentials file, and `busy` and `progress` for a
script that can run long.
"""

from __future__ import annotations

import argparse
import json
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

BUSY_DIR = "busy"
BEAT_S = 60.0


def path(text: str) -> Path:
    """A path argument with a leading ~ expanded: `--config ~/.config/x`
    arrives unexpanded when the shell quotes it."""
    return Path(text).expanduser()


def write_private(dest: Path, text: str) -> None:
    """Write text to dest through a temporary file that only the owner can
    read from the moment it exists, then move it into place. Newlines are
    written as given, so the file is the same on every platform."""
    tmp = dest.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, dest)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


_last_progress = _now()


def progress() -> None:
    """Note that the script just moved on: a long step calls this once per
    piece of work it finishes (a transcribed segment, a chunk of audio
    read, a step of diarization). `busy` records the latest one."""
    global _last_progress
    _last_progress = _now()


@contextmanager
def busy(work: Path, name: str, beat_s: float = BEAT_S) -> Iterator[None]:
    """While a script that can run long works, keep WORK/busy/<name>-<pid>.json
    saying when it started, when it last made progress (its latest call to
    `progress`) and, under "progress", each beat's latest call where it had
    moved on since the beat before. It is rewritten every beat_s seconds
    and once more at the end. usage.py reads those times as signs of work,
    so a slow transcription on a CPU is not taken for idle time, while a
    script stuck alive, such as on a stalled model download, adds none and
    its wait counts as idle. A script done within one beat writes nothing;
    a failed write is skipped, never fatal."""
    started = _now()
    progress()
    moved = [_last_progress]
    dest = work / BUSY_DIR / f"{name}-{os.getpid()}.json"
    stop = threading.Event()
    beats = []

    def beat() -> None:
        if _last_progress != moved[-1]:
            moved.append(_last_progress)
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".tmp")
            record = {"name": name, "started": started, "last": moved[-1], "progress": moved}
            tmp.write_text(json.dumps(record), encoding="utf-8")
            os.replace(tmp, dest)
            beats.append(1)
        except OSError:
            pass

    def loop() -> None:
        while not stop.wait(beat_s):
            beat()

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
        if beats:
            progress()  # finishing is progress too
            beat()


def add_argument(p: argparse.ArgumentParser) -> None:
    p.add_argument("--result", type=path, help="also write the JSON result to this file (read it instead of the output)")


def clear(path: Path | None) -> None:
    if path is not None:
        path.unlink(missing_ok=True)


def parse(p: argparse.ArgumentParser, argv: list[str] | None) -> argparse.Namespace:
    """Remove an earlier result file, then parse the arguments. The file goes
    first because argparse exits on a usage error, and an old file left
    behind would be read as this run's answer."""
    early = argparse.ArgumentParser(add_help=False)
    add_argument(early)
    clear(early.parse_known_args(argv)[0].result)
    return p.parse_args(argv)


def emit(obj, path: Path | None) -> None:
    text = json.dumps(obj, ensure_ascii=False, indent=1)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    print(text)
