"""The real ffmpeg and ffprobe, on whatever system runs the tests.

The other tests replace both tools with fakes. These build a short video with
a text subtitle track and read it back the way a run does, so CI shows that
the tools behave the same on Linux, macOS and Windows. Skipped when ffmpeg is
not installed, except in CI, which installs it on every system.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import prepare
import screen
import sources
import speakers
import srt
import transcribe

pytestmark = pytest.mark.skipif(
    not os.environ.get("CI") and (shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None),
    reason="ffmpeg and ffprobe are not installed",
)

SRT = """1
00:00:00,500 --> 00:00:01,500
Good morning.

2
00:00:02,000 --> 00:00:03,200
<i>The train is late again.</i>

3
00:00:03,600 --> 00:00:04,800
- Coming?
- In a minute.
"""


def make_video(folder: Path) -> Path:
    """The audio is plain PCM. With AAC, ffmpeg 6 on Ubuntu moved every cue
    23 ms later (the encoder's start-up delay) while newer versions did not,
    and this test is about the scripts, not that difference."""
    sub = folder / "track.srt"
    sub.write_text(SRT, encoding="utf-8")
    video = folder / "Harbour Lights (2026).mkv"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=160x90:d=5",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=5",
            "-i", str(sub),
            "-map", "0:v", "-map", "1:a", "-map", "2:s",
            "-c:v", "mpeg4", "-c:a", "pcm_s16le", "-c:s", "srt",
            "-metadata:s:s:0", "language=eng",
            str(video),
        ],
        check=True,
    )  # fmt: skip
    sub.unlink()
    return video


def test_local_reads_a_real_text_track(tmp_path: Path):
    films = tmp_path / "films"
    films.mkdir()
    video = make_video(films)

    out = sources.local(video, tmp_path / "work")

    assert 4_500 <= out["duration_ms"] <= 5_500
    [track] = out["candidates"]
    assert track["source"] == "built-in track"
    assert track["language"] == "en"
    assert track["text"] is True
    cues, _ = srt.parse(track["path"])
    assert [c.start for c in cues] == [500, 2000, 3600]
    assert [c.end for c in cues] == [1500, 3200, 4800]
    assert cues[2].lines == ["- Coming?", "- In a minute."]


@pytest.mark.parametrize(
    "name, out",
    [("Film.mkv", ["-c:v", "mpeg4"]), ("Film.ts", ["-c:v", "mpeg2video", "-output_ts_offset", "10", "-f", "mpegts"])],
)
def test_screen_ends_finds_a_real_cut_to_black(tmp_path: Path, name: str, out: list[str]):
    # White to 6 s, black from 6 s to 9 s, white again to 12 s. The story
    # ends at 3 s, so ffmpeg seeks there and the times must be moved back.
    # The .ts starts its own clock at 10 s; its tracks are extracted from
    # 0 s, so the black must be found at 6 s there too.
    video = tmp_path / name
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=white:s=160x90:r=25:d=6",
            "-f", "lavfi", "-i", "color=c=black:s=160x90:r=25:d=3",
            "-f", "lavfi", "-i", "color=c=white:s=160x90:r=25:d=3",
            "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0",
            *out, str(video),
        ],
        check=True,
    )  # fmt: skip
    w = tmp_path / "work"
    w.mkdir()
    (w / "draft.tr.srt").write_text("1\n00:00:00,500 --> 00:00:03,000\nMerhaba.\n", encoding="utf-8")
    (w / "cues.json").write_text("[]", encoding="utf-8")
    found = screen.ends(w, video)
    [(start, end)] = found["black"]
    assert found["story_end_ms"] == 3_000 and abs(start - 6_000) <= 80 and abs(end - 9_000) <= 80


def test_screen_frames_saves_real_frames_fitted_into_960x540(tmp_path: Path):
    # 12 s of 1280x720. One spoken line from 6 s to 7 s: the head is 0-6 s
    # (4 frames, one every 1.5 s) and the tail 7-12 s (4 frames).
    video = tmp_path / "Film.mkv"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc=s=1280x720:r=5:d=12",
            "-c:v", "mpeg4", str(video),
        ],
        check=True,
    )  # fmt: skip
    timing = tmp_path / "en.srt"
    timing.write_text("1\n00:00:06,000 --> 00:00:07,000\nGood morning.\n", encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, timing, None, None)
    out = screen.frames(w, video)
    assert "error" not in out, out
    assert (out["frames"], out["head"], out["tail"], out["notes"]) == (8, 4, 4, [])
    listed = json.loads((w / prepare.FRAMES_FILE).read_text(encoding="utf-8"))["frames"]
    assert [f["ms"] for f in listed] == [0, 1_500, 3_000, 4_500, 7_000, 8_500, 10_000, 11_500]
    for f in listed:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", f["path"]],
            capture_output=True, text=True, check=True,
        )  # fmt: skip
        assert probe.stdout.strip() == "960,540"


def test_screen_frames_skip_black_and_send_one_frame_per_held_card(tmp_path: Path):
    # Black to 2.25 s, then a faint grey title (level 48) on black, a card
    # "2020" and the same card with its last digit changed, 3 s each, then
    # black. One spoken line at 12-13 s: head frames at 0, 1.5 ... 10.5 s,
    # two on each part, and one tail frame at 13 s on the black.
    video = tmp_path / "Film.mkv"
    digits = ",".join(f"drawbox=x={100 + 30 * k}:y=70:w=20:h=36:color=white:t=fill" for k in range(3))
    parts = [
        "color=c=black:s=320x180:r=4:d=2.25",
        "color=c=black:s=320x180:r=4:d=3,drawbox=x=120:y=80:w=60:h=12:color=0x303030:t=fill",
        f"color=c=black:s=320x180:r=4:d=3,{digits},drawbox=x=190:y=70:w=20:h=36:color=white:t=fill",
        f"color=c=black:s=320x180:r=4:d=3,{digits},drawbox=x=190:y=70:w=20:h=36:color=white:t=4",
        "color=c=black:s=320x180:r=4:d=2.75",
    ]
    inputs = [arg for p in parts for arg in ("-f", "lavfi", "-i", p)]
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y", *inputs,
            "-filter_complex", "".join(f"[{k}:v]" for k in range(5)) + "concat=n=5:v=1:a=0",
            "-c:v", "mpeg4", "-q:v", "2", "-g", "1", str(video),
        ],
        check=True,
    )  # fmt: skip
    timing = tmp_path / "en.srt"
    timing.write_text("1\n00:00:12,000 --> 00:00:13,000\nGood morning.\n", encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, timing, None, None)
    out = screen.frames(w, video)
    assert "error" not in out, out
    assert (out["frames"], out["sent"], out["dark"], out["repeats"], out["notes"]) == (9, 3, 3, 3, [])
    listed = json.loads((w / prepare.FRAMES_FILE).read_text(encoding="utf-8"))["frames"]
    marks = [("dark" if f.get("dark") else f.get("same_as")) for f in listed]
    assert marks == ["dark", "dark", None, "frame_0003.jpg", None, "frame_0005.jpg", None, "frame_0007.jpg", "dark"]
    [batch] = [b for r in out["readers"] for b in r["batches"]]
    sent = json.loads(Path(batch).read_text(encoding="utf-8"))["frames"]
    assert [f["file"] for f in sent] == ["frame_0003.jpg", "frame_0005.jpg", "frame_0007.jpg"]


def test_screen_ends_finds_black_with_a_small_title_on_it(tmp_path: Path, monkeypatch):
    # White to 6 s, then black from 6 s to 9 s with a white box of 1.5% of
    # the picture, as a title fading in over the cut to black, then white.
    # pic_th=0.98 lets 2% be lit; the 1.0 it replaced found nothing here.
    video = tmp_path / "Film.mkv"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=white:s=160x90:r=25:d=6",
            "-f", "lavfi", "-i", "color=c=black:s=160x90:r=25:d=3",
            "-f", "lavfi", "-i", "color=c=white:s=160x90:r=25:d=3",
            "-filter_complex",
            "[1:v]drawbox=x=70:y=40:w=18:h=12:color=white:t=fill[t];[0:v][t][2:v]concat=n=3:v=1:a=0",
            "-c:v", "mpeg4", "-q:v", "2", str(video),
        ],
        check=True,
    )  # fmt: skip
    w = tmp_path / "work"
    w.mkdir()
    (w / "draft.tr.srt").write_text("1\n00:00:00,500 --> 00:00:03,000\nMerhaba.\n", encoding="utf-8")
    (w / "cues.json").write_text("[]", encoding="utf-8")
    [(start, end)] = screen.ends(w, video)["black"]
    assert abs(start - 6_000) <= 80 and abs(end - 9_000) <= 80
    monkeypatch.setattr(screen, "BLACK_FILTER", "blackdetect=d=2:pic_th=1.0:pix_th=0.10")
    assert screen.ends(w, video)["black"] == []


def test_the_audio_comes_from_the_track_in_the_films_language(tmp_path: Path):
    """The dub is silent and the film's own track is a tone, so the sound
    itself shows which one was read, by each way of reading it."""
    video = tmp_path / "two.mkv"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-map", "0:a", "-map", "1:a", "-c:a", "pcm_s16le",
            "-metadata:s:a:0", "language=ita", "-metadata:s:a:1", "language=eng",
            str(video),
        ],
        check=True,
    )  # fmt: skip
    for language, loud in (("en", True), ("it", False)):
        track = sources.audio_track(video, language)
        wavs = [tmp_path / f"{language}{i}.wav" for i in range(3)]
        speakers.extract_audio(video, wavs[0], track)
        transcribe.dialogue_audio(video, wavs[1], track)
        transcribe._cut(video, 0, 1_000, wavs[2], track)
        assert [any(w.read_bytes()[1_000:]) for w in wavs] == [loud] * 3


def _loud_ms(wav: Path) -> list[tuple[int, int]]:
    """The (start, end) ms of each loud stretch, in steps of 10 ms."""
    samples = speakers.read_wav(wav)
    loud = [bool(abs(samples[i : i + 160]).max() > 0.01) for i in range(0, len(samples), 160)]
    edges = [i for i in range(len(loud) + 1) if (loud[i - 1] if i else False) != (loud[i] if i < len(loud) else False)]
    return [(a * 10, b * 10) for a, b in zip(edges[::2], edges[1::2])]


@pytest.mark.parametrize(
    "channels, suffix, codec", [("mono", ".mkv", "pcm_s16le"), ("5.1", ".mkv", "pcm_s16le"), ("mono", ".ts", "mp2")]
)
def test_sound_that_starts_late_or_stops_keeps_its_place_in_the_film(tmp_path: Path, channels: str, suffix: str, codec: str):
    """The picture starts at 0 and the sound at 1.07 s, and the audio track
    holds nothing from 2 s to 3 s. A player waits both times. Without the
    film's clock the wav starts at the first sound, and every line of one
    test film came 1.07 s early."""
    video = tmp_path / f"late{suffix}"
    tone = "sine=frequency=440:sample_rate=48000:samples_per_frame=480:duration=4"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=160x90:r=25:d=4",
            "-f", "lavfi", "-i", tone,
            "-map", "0:v", "-map", "1:a", "-c:v", "mpeg4", "-c:a", codec,
            "-af", f"pan={channels}|{'c0' if channels == 'mono' else 'FC'}=c0",
            "-bsf:a", "noise=drop='lt(pts*tb,1.07)+between(pts*tb,2,2.995)'",
            str(video),
        ],
        check=True,
    )  # fmt: skip

    def near(found: list[tuple[int, int]], wanted: list[tuple[int, int]]) -> bool:
        flat, want = [t for s in found for t in s], [t for s in wanted for t in s]
        return len(flat) == len(want) and all(abs(a - b) <= 40 for a, b in zip(flat, want))

    wav = tmp_path / "a.wav"
    whole = [(1_070, 2_000), (3_000, 4_000)]
    speakers.extract_audio(video, wav)
    assert near(_loud_ms(wav), whole), _loud_ms(wav)
    assert transcribe.dialogue_audio(video, wav) == ("mono mix" if channels == "mono" else "centre channel")
    assert near(_loud_ms(wav), whole), _loud_ms(wav)
    # A stretch is in its own time: from its first ms, sound or no sound.
    transcribe._cut(video, 500, 3_500, wav)
    assert near(_loud_ms(wav), [(570, 1_500), (2_500, 3_000)]), _loud_ms(wav)
    transcribe._cut(video, 0, 1_500, wav)
    assert near(_loud_ms(wav), [(1_070, 1_500)]), _loud_ms(wav)
    transcribe._cut(video, 1_500, 3_500, wav)
    assert near(_loud_ms(wav), [(0, 500), (1_500, 2_000)]), _loud_ms(wav)
    transcribe._cut(video, 0, 500, wav)
    assert _loud_ms(wav) == [] and abs(len(speakers.read_wav(wav)) - 8_000) <= 160


def test_a_long_gap_in_a_ts_file_is_kept(tmp_path: Path):
    """ffmpeg takes a jump of over 10 s in a .ts for a broken clock."""
    video = tmp_path / "gap.ts"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=160x90:r=25:d=22",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=22",
            "-c:v", "mpeg4", "-c:a", "mp2", "-bsf:a", "noise=drop='between(pts*tb,5,19.99)'",
            str(video),
        ],
        check=True,
    )  # fmt: skip
    (_, stop), (start, _) = _loud_ms(speakers.extract_audio(video, tmp_path / "a.wav"))
    assert abs(stop - 5_000) <= 60 and abs(start - 20_000) <= 60


def test_a_ts_joined_from_parts_gets_no_false_silence(tmp_path: Path):
    """Each part starts its own clock at 0, so the times step back."""
    part, joined = tmp_path / "part.ts", tmp_path / "joined.ts"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=160x90:r=25:d=40",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=40",
            "-c:v", "mpeg2video", "-c:a", "ac3", str(part),
        ],
        check=True,
    )  # fmt: skip
    joined.write_bytes(part.read_bytes() * 2)
    loud = _loud_ms(speakers.extract_audio(joined, tmp_path / "a.wav"))
    assert abs(loud[-1][1] - 80_000) <= 150
    assert all(b[0] - a[1] <= 150 for a, b in zip(loud, loud[1:])), loud


def test_a_file_with_sound_and_no_picture_is_read(tmp_path: Path):
    sound = tmp_path / "sound.mka"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=1", str(sound)], check=True)
    assert _loud_ms(speakers.extract_audio(sound, tmp_path / "a.wav"))[0][0] == 0
