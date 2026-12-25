import json
from pathlib import Path

import pytest

import opensubtitles
import sources
import srt


def test_find_matches_name_and_flags_extras(tmp_path: Path):
    d = tmp_path / "Movies" / "Harbour Lights (2023)"
    d.mkdir(parents=True)
    (d / "Harbour Lights (2023).mkv").write_bytes(b"x" * 2000)
    (d / "Harbour Lights Trailer.mp4").write_bytes(b"x" * 10)
    (d / "notes.txt").write_text("x")
    (tmp_path / "Other.Film.mkv").write_bytes(b"x")
    out = sources.find("harbour lights", [tmp_path])
    hits = out["matches"]
    assert [Path(h["path"]).name for h in hits] == ["Harbour Lights (2023).mkv", "Harbour Lights Trailer.mp4"]
    assert hits[1]["looks_like_extra"]
    assert out["missing_folders"] == []


def test_find_names_folders_that_are_not_there(tmp_path: Path):
    gone = tmp_path / "unplugged"
    (tmp_path / "Harbour.Lights.2023.mkv").write_bytes(b"x")
    out = sources.find("harbour", [gone, tmp_path])
    assert out["missing_folders"] == [str(gone)]
    assert [Path(h["path"]).name for h in out["matches"]] == ["Harbour.Lights.2023.mkv"]


TEMPLATE = """# Subtitle It preferences

## Media folders

Folders searched when you give a film name instead of a path, one per line.

-

## Translator model

session
"""


def test_remember_fills_the_empty_bullet_with_the_parent_of_a_film_folder(tmp_path: Path):
    prefs = tmp_path / "preferences.md"
    prefs.write_text(TEMPLATE, encoding="utf-8")
    film = tmp_path / "E" / "Films" / "Lantern Song (2019)" / "Lantern.Song.2019.2160p.mkv"
    film.parent.mkdir(parents=True)
    film.write_bytes(b"x")
    out = sources.remember(film, prefs)
    assert out == {"added": str((tmp_path / "E" / "Films").resolve()), "covered_by": None, "too_broad": None}
    assert sources.media_folders(prefs) == [out["added"]]
    text = prefs.read_text(encoding="utf-8")
    assert "\n-\n" not in text and "## Translator model\n\nsession" in text


def test_remember_adds_a_loose_film_folder_after_the_listed_ones(tmp_path: Path):
    prefs = tmp_path / "preferences.md"
    films = tmp_path / "Films"
    films.mkdir()
    prefs.write_text(TEMPLATE.replace("\n-\n", f"\n- {films}\n"), encoding="utf-8")
    film = tmp_path / "Videos" / "Harbour.Lights.2023.mkv"
    film.parent.mkdir()
    film.write_bytes(b"x")
    out = sources.remember(film, prefs)
    assert out["added"] == str(film.parent.resolve())
    assert sources.media_folders(prefs) == [str(films), out["added"]]


def test_remember_skips_a_film_already_inside_a_listed_folder(tmp_path: Path):
    prefs = tmp_path / "preferences.md"
    prefs.write_text(TEMPLATE.replace("\n-\n", f"\n- {tmp_path}\n"), encoding="utf-8")
    film = tmp_path / "Harbour Lights (2023)" / "Harbour.Lights.2023.mkv"
    film.parent.mkdir()
    film.write_bytes(b"x")
    before = prefs.read_text(encoding="utf-8")
    assert sources.remember(film, prefs) == {"added": None, "covered_by": str(tmp_path), "too_broad": None}
    assert prefs.read_text(encoding="utf-8") == before


def test_a_media_folder_written_with_a_tilde_means_the_home_folder(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    prefs = tmp_path / "preferences.md"
    prefs.write_text(TEMPLATE.replace("\n-\n", "\n- ~/Films\n"), encoding="utf-8")
    film = tmp_path / "Films" / "Harbour Lights (2023)" / "Harbour.Lights.2023.mkv"
    film.parent.mkdir(parents=True)
    film.write_bytes(b"x")
    before = prefs.read_text(encoding="utf-8")
    assert sources.remember(film, prefs) == {"added": None, "covered_by": "~/Films", "too_broad": None}
    assert prefs.read_text(encoding="utf-8") == before
    out = sources.find("harbour", [Path("~/Films")])
    assert out["missing_folders"] == [] and len(out["matches"]) == 1


def test_remember_creates_the_section_when_preferences_lack_it(tmp_path: Path):
    prefs = tmp_path / "preferences.md"
    prefs.write_text("# Subtitle It preferences\n", encoding="utf-8")
    film = tmp_path / "Videos" / "Harbour.Lights.2023.mkv"
    film.parent.mkdir()
    film.write_bytes(b"x")
    out = sources.remember(film, prefs)
    assert sources.media_folders(prefs) == [out["added"]]


def test_folder_to_remember_never_picks_a_drive_root_or_home(monkeypatch, tmp_path: Path):
    film_dir = tmp_path / "Harbour Lights (2023)"
    film_dir.mkdir()
    film = film_dir / "Harbour.Lights.2023.mkv"
    film.write_bytes(b"x")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert sources.folder_to_remember(film) == film_dir.resolve()


def test_sidecar_language():
    v = Path("Harbour Lights.mkv")
    assert sources.sidecar_language(Path("Harbour Lights.en.srt"), v) == "en"
    assert sources.sidecar_language(Path("Harbour Lights.French.forced.srt"), v) == "fr"
    assert sources.sidecar_language(Path("Harbour Lights.srt"), v) == "und"


def test_slug():
    assert sources.slug("Lueur d'un port (2023)") == "lueur-d-un-port-2023"


def test_validate_flags_partial_file(tmp_path: Path):
    p = tmp_path / "x.srt"
    p.write_text("1\n00:00:01,000 --> 00:00:02,000\nHi\n", encoding="utf-8")
    r = sources.validate(p, duration_ms=6_000_000)
    assert any("only 1 cues" in i for i in r["issues"])
    assert any("under 60%" in i for i in r["issues"])


def test_moviehash_known_value(tmp_path: Path):
    # Reference value computed independently: size + sum of first and last
    # 64 KiB as little-endian uint64, for a file of 131072 bytes of 0x01.
    p = tmp_path / "v.bin"
    p.write_bytes(b"\x01" * 131072)
    word = int.from_bytes(b"\x01" * 8, "little")
    expected = (131072 + 2 * 8192 * word) & 0xFFFFFFFFFFFFFFFF
    assert opensubtitles.moviehash(p) == f"{expected:016x}"


def _srt(n: int) -> str:
    return "".join(
        f"{i}\n00:{i // 60:02d}:{i % 60:02d},000 --> 00:{i // 60:02d}:{i % 60:02d},500\nLine {i}\n\n" for i in range(1, n + 1)
    )


def test_local_lists_tracks_and_sidecars(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    film.mkdir()
    video = film / "Film.mkv"
    video.write_bytes(b"x")
    (film / "Film.tr.srt").write_text(_srt(3), encoding="utf-8")
    (film / "Film.en.srt").write_text(_srt(60), encoding="utf-8")
    streams = [
        {"codec_type": "video", "codec_name": "h264"},
        {"codec_type": "subtitle", "codec_name": "subrip", "tags": {"language": "fre"}},
        {"codec_type": "subtitle", "codec_name": "hdmv_pgs_subtitle", "tags": {"language": "eng"}},
    ]
    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        if cmd[0] == "ffprobe":
            return json.dumps({"format": {"duration": "70.0"}, "streams": streams})
        for dest in _outputs(cmd).values():
            Path(dest).write_text(_srt(60), encoding="utf-8")
        return ""

    monkeypatch.setattr(sources, "_run", fake_run)
    r = sources.local(video, tmp_path / "work")
    by = {(c["source"], c["language"]): c for c in r["candidates"]}
    assert r["duration_ms"] == 70_000
    track = by[("built-in track", "fr")]
    assert track["confidence"] == "certain" and Path(track["path"]).name == "track0.fr.srt"
    assert track["check"]["cues"] == 60
    assert by[("built-in track", "en")]["confidence"] == "skipped: image subtitles"
    assert by[("file next to video", "tr")]["confidence"] == "existing Turkish file, not a source"
    en = by[("file next to video", "en")]
    assert en["confidence"] == "likely" and en["check"]["cues"] == 60
    # One ffprobe and one extraction: the image track and the .srt sidecars need no ffmpeg.
    assert [c[0] for c in calls] == ["ffprobe", "ffmpeg"]


def _outputs(cmd: list[str]) -> dict[int, str]:
    """The .srt files an ffmpeg call writes, by subtitle track number."""
    return {int(cmd[i + 1].split(":")[-1]): cmd[i + 4] for i, arg in enumerate(cmd) if arg == "-map"}


def _text_tracks(n: int) -> list[dict]:
    return [{"codec_type": "video", "codec_name": "h264"}] + [
        {"codec_type": "subtitle", "codec_name": "subrip", "tags": {"language": lang}}
        for lang in ["eng", "fre", "ger", "spa", "ita"][:n]
    ]


def _extraction(tmp_path: Path, monkeypatch, n: int, write):
    """Run local() on a film with n text tracks. `write(cmd, outputs)`
    plays ffmpeg for each extraction call; the calls are returned."""
    film = tmp_path / "Film"
    film.mkdir()
    video = film / "Film.mkv"
    video.write_bytes(b"x")
    calls = []

    def fake_run(cmd):
        if cmd[0] == "ffprobe":
            return json.dumps({"format": {"duration": "70.0"}, "streams": _text_tracks(n)})
        calls.append(cmd)
        write(cmd, _outputs(cmd))
        return ""

    monkeypatch.setattr(sources, "_run", fake_run)
    out = sources.local(video, tmp_path / "work")
    return out, calls


def test_local_reads_every_text_track_in_one_ffmpeg_call(tmp_path: Path, monkeypatch):
    def write(cmd, outputs):
        for k, dest in outputs.items():
            Path(dest).write_text(_srt(60 + k), encoding="utf-8")

    out, calls = _extraction(tmp_path, monkeypatch, 3, write)
    [cmd] = calls
    assert cmd[cmd.index("-i") + 1].endswith("Film.mkv") and cmd.count("-i") == 1
    names = {k: Path(v).name for k, v in _outputs(cmd).items()}
    assert names == {0: "track0.en.srt", 1: "track1.fr.srt", 2: "track2.de.srt"}
    assert all(cmd[cmd.index(f"0:s:{k}") + 1 : cmd.index(f"0:s:{k}") + 3] == ["-c:s", "srt"] for k in names)
    tracks = [c for c in out["candidates"] if c["source"] == "built-in track"]
    assert [(Path(c["path"]).name, c["check"]["cues"]) for c in tracks] == [
        ("track0.en.srt", 60),
        ("track1.fr.srt", 61),
        ("track2.de.srt", 62),
    ]


def test_local_extracts_each_track_alone_when_the_one_call_fails(tmp_path: Path, monkeypatch):
    def write(cmd, outputs):
        if len(outputs) > 1:
            # A bad track stops the call after it wrote part of another.
            Path(outputs[0]).write_text(_srt(60)[:40], encoding="utf-8")
            raise sources.subprocess.CalledProcessError(1, cmd)
        for k, dest in outputs.items():
            Path(dest).write_text(_srt(60 + k), encoding="utf-8")

    out, calls = _extraction(tmp_path, monkeypatch, 3, write)
    assert [sorted(_outputs(c)) for c in calls] == [[0, 1, 2], [0], [1], [2]]
    # The one call per track is the command used before.
    video, out_dir = str(tmp_path / "Film" / "Film.mkv"), tmp_path / "work" / "sources"
    assert calls[2] == [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        video,
        "-map",
        "0:s:1",
        "-c:s",
        "srt",
        str(out_dir / "track1.fr.srt"),
    ]
    tracks = [c for c in out["candidates"] if c["source"] == "built-in track"]
    assert [c["check"]["cues"] for c in tracks] == [60, 61, 62]


def test_local_extracts_again_only_the_tracks_the_one_call_left_out(tmp_path: Path, monkeypatch):
    def write(cmd, outputs):
        for k, dest in outputs.items():
            # In the shared call, track 1 comes out empty and track 2 not at all.
            if len(outputs) > 1 and k == 2:
                continue
            Path(dest).write_text("" if len(outputs) > 1 and k == 1 else _srt(60 + k), encoding="utf-8")

    out, calls = _extraction(tmp_path, monkeypatch, 3, write)
    assert [sorted(_outputs(c)) for c in calls] == [[0, 1, 2], [1], [2]]
    tracks = [c for c in out["candidates"] if c["source"] == "built-in track"]
    assert [c["check"]["cues"] for c in tracks] == [60, 61, 62]


def test_local_never_takes_an_earlier_runs_file_for_an_extracted_track(tmp_path: Path, monkeypatch):
    stale = tmp_path / "work" / "sources" / "track1.fr.srt"
    stale.parent.mkdir(parents=True)
    stale.write_text(_srt(5), encoding="utf-8")

    def write(cmd, outputs):
        for k, dest in outputs.items():
            if len(outputs) == 1 or k != 1:
                Path(dest).write_text(_srt(60 + k), encoding="utf-8")

    out, calls = _extraction(tmp_path, monkeypatch, 2, write)
    assert [sorted(_outputs(c)) for c in calls] == [[0, 1], [1]]
    assert [c["check"]["cues"] for c in out["candidates"] if c["source"] == "built-in track"] == [60, 61]


def test_local_splits_a_command_line_too_long_for_windows(tmp_path: Path, monkeypatch):
    def write(cmd, outputs):
        assert len(sources.subprocess.list2cmdline(cmd)) <= sources.MAX_COMMAND_CHARS
        for k, dest in outputs.items():
            Path(dest).write_text(_srt(60 + k), encoding="utf-8")

    out_dir = tmp_path / "work" / "sources"
    two = sources._track_cmd(tmp_path / "Film" / "Film.mkv", [(0, out_dir / "track0.en.srt"), (1, out_dir / "track1.fr.srt")])
    # Room for two tracks a call, not three.
    monkeypatch.setattr(sources, "MAX_COMMAND_CHARS", len(sources.subprocess.list2cmdline(two)))
    out, calls = _extraction(tmp_path, monkeypatch, 5, write)
    assert [sorted(_outputs(c)) for c in calls] == [[0, 1], [2, 3], [4]]
    assert [c["check"]["cues"] for c in out["candidates"] if c["source"] == "built-in track"] == [60, 61, 62, 63, 64]


@pytest.mark.parametrize(
    "tracks, language, want",
    [
        # A dub first, the film's own language second.
        ([("ita", ""), ("eng", "")], "en", 1),
        ([("ita", ""), ("eng", "")], "it", 0),
        ([("ita", ""), ("en-US", "")], "en-GB", 1),
        # A commentary comes before the film only when it is all there is.
        ([("ita", ""), ("eng", "Director's commentary"), ("eng", "Stereo")], "en", 2),
        ([("ita", ""), ("eng", "Audio Description")], "en", 1),
        # A language outside the short table, by either of its codes.
        ([("eng", ""), ("fin", "")], "fi", 1),
        ([("eng", ""), ("cze", "")], "cs", 1),
        ([("eng", ""), ("ces", "")], "cs", 1),
        ([("eng", ""), ("nob", "")], "no", 1),
        # Nothing to go by: the first track.
        ([("ita", ""), ("fre", "")], "en", 0),
        ([("", ""), ("", "")], "en", 0),
        ([], "en", 0),
        ([("ita", ""), ("eng", "")], None, 0),
    ],
)
def test_the_audio_track_is_the_one_in_the_films_language(monkeypatch, tracks, language, want):
    streams = [{"codec_type": "audio", "tags": {"language": lang, "title": title}} for lang, title in tracks]
    monkeypatch.setattr(sources, "_run", lambda cmd: json.dumps({"streams": streams}))
    assert sources.audio_track(Path("v.mkv"), language) == want


@pytest.mark.parametrize(
    "tracks, language, want",
    [
        # No track in the language: the one the video marks as its default.
        ([("", {}), ("", {"default": 1})], "en", 1),
        ([("ita", {}), ("eng", {"default": 1})], None, 1),
        ([("ita", {}), ("fre", {"default": 1})], "en", 1),
        # The film's language comes before the default mark.
        ([("ita", {"default": 1}), ("eng", {})], "en", 1),
        # The marks for a commentary and a description, with no title.
        ([("eng", {"comment": 1}), ("eng", {})], "en", 1),
        ([("eng", {"visual_impaired": 1}), ("eng", {})], "en", 1),
    ],
)
def test_the_audio_track_follows_the_marks_on_the_tracks(monkeypatch, tracks, language, want):
    streams = [{"codec_type": "audio", "tags": {"language": lang}, "disposition": marks} for lang, marks in tracks]
    monkeypatch.setattr(sources, "_run", lambda cmd: json.dumps({"streams": streams}))
    assert sources.audio_track(Path("v.mkv"), language) == want


TURKISH = ["Yarın limanda buluşalım.", "Işıkları kim söndürdü?", "Tamam."]


def _with_text(tmp_path: Path, monkeypatch, tracks: list[tuple[str, list[str]]]) -> list[dict]:
    """What `local` finds in a video with these (language tag, lines) tracks."""
    streams = [
        {"index": i, "codec_type": "subtitle", "codec_name": "subrip", "tags": {"language": tag}}
        for i, (tag, _) in enumerate(tracks, 1)
    ]

    def fake_run(cmd):
        if cmd[0] == "ffprobe":
            return json.dumps({"format": {"duration": "70.0"}, "streams": streams})
        for i, path in _outputs(cmd).items():
            text = _srt(60)
            for n in range(1, 61):
                text = text.replace(f"Line {n}\n", tracks[i][1][n % len(tracks[i][1])] + "\n")
            Path(path).write_text(text, encoding="utf-8")
        return ""

    monkeypatch.setattr(sources, "_run", fake_run)
    (tmp_path / "Film.mkv").write_bytes(b"x")
    return sources.local(tmp_path / "Film.mkv", tmp_path / "work")["candidates"]


def test_a_turkish_track_with_another_languages_tag_is_no_source(tmp_path: Path, monkeypatch):
    english, thai, turkish = _with_text(
        tmp_path,
        monkeypatch,
        [("eng", ["Meet me at the harbour."]), ("tha", TURKISH), ("tur", ["Зустрінемося в гавані."])],
    )
    assert (thai["language"], thai["tagged"], thai["confidence"]) == ("tr", "tha", sources.TURKISH_FILE)
    assert not sources.usable(thai) and sources.usable(english)
    # A wrong Turkish tag stays: nothing takes a Turkish track.
    assert turkish["language"] == "tr" and "tagged" not in turkish
    found = sources.others({"candidates": [english, thai, turkish]}, "en", [])
    assert found["languages"] == []


def test_languages_with_letters_near_turkish_ones_keep_their_tag(tmp_path: Path, monkeypatch):
    lines = [
        ("fra", ["Rendez-vous au port, ça va être bien."]),
        ("deu", ["Wir treffen uns am Hafen, schön früh."]),
        ("ron", ["Ne vedem în port, să știi."]),
        ("pol", ["Spotkajmy się w porcie, dobrze?"]),
        ("aze", ["Sabah limanda görüşərik, yaxşı?", "İşığı kim söndürdü?", "Gəmi çoxdan getdi."]),
    ]
    got = _with_text(tmp_path, monkeypatch, lines)
    assert not any("tagged" in c for c in got) and all(sources.usable(c) for c in got)


def test_local_keeps_a_forced_track_that_holds_the_full_dialogue(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    film.mkdir()
    video = film / "Film.mkv"
    video.write_bytes(b"x")
    # A 10-minute film: a full track has about 10 cues a minute, a real
    # forced track a few signs.
    streams = [
        {"codec_type": "video", "codec_name": "h264"},
        {
            "codec_type": "subtitle",
            "codec_name": "subrip",
            "tags": {"language": "eng", "title": "forced"},
            "disposition": {"forced": 1},
        },
        {"codec_type": "subtitle", "codec_name": "subrip", "tags": {"language": "eng"}, "disposition": {"forced": 1}},
    ]
    sizes = iter([100, 6])

    def fake_run(cmd):
        if cmd[0] == "ffprobe":
            return json.dumps({"format": {"duration": "600.0"}, "streams": streams})
        for dest in _outputs(cmd).values():
            Path(dest).write_text(_srt(next(sizes)), encoding="utf-8")
        return ""

    monkeypatch.setattr(sources, "_run", fake_run)
    tracks = [c for c in sources.local(video, tmp_path / "work")["candidates"] if c["source"] == "built-in track"]
    assert [(c["forced"], c["forced_only"], c["check"]["cues"]) for c in tracks] == [(True, False, 100), (True, True, 6)]


@pytest.mark.parametrize(
    ("candidate", "duration_ms", "forced_only"),
    [
        ({"forced": False, "check": {"cues": 5}}, 3_600_000, False),
        ({"forced": True, "check": {"cues": 5}}, 3_600_000, True),
        ({"forced": True, "check": {"cues": 239}}, 3_600_000, True),
        ({"forced": True, "check": {"cues": 240}}, 3_600_000, False),
        ({"forced": True, "check": {"cues": 299}}, None, True),
        ({"forced": True, "check": {"cues": 300}}, None, False),
        ({"forced": True}, None, True),
    ],
)
def test_forced_only_needs_the_flag_and_few_cues(candidate, duration_ms, forced_only):
    assert sources.forced_only(candidate, duration_ms) is forced_only


def _item(file_id, **attrs):
    return {"attributes": {"files": [{"file_id": file_id}], "download_count": 10, **attrs}}


def test_search_filters_and_ranks(tmp_path: Path, monkeypatch):
    seen = {}

    def fake_request(method, url, creds, body=None, auth=False):
        seen["url"] = url
        return {
            "data": [
                _item(1, download_count=900),
                _item(2, machine_translated=True),
                _item(3, ai_translated=True),
                _item(4, foreign_parts_only=True),
                {"attributes": {"files": [{"file_id": 5}, {"file_id": 6}]}},
                _item(7, moviehash_match=True),
                _item(8, from_trusted=True),
            ]
        }

    monkeypatch.setattr(opensubtitles, "load_creds", lambda config: {"api_key": "k"})
    monkeypatch.setattr(opensubtitles, "login", lambda config, creds, force=False: creds)
    monkeypatch.setattr(opensubtitles, "_request", fake_request)
    r = opensubtitles.search(tmp_path, None, "Film", "tt0123", None, "FR, en")
    assert [x["file_id"] for x in r] == [7, 8, 1]
    assert "imdb_id=123" in seen["url"] and "languages=en%2Cfr" in seen["url"] and "query" not in seen["url"]


def test_download_uses_cache_without_a_request(tmp_path: Path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "os_42.srt").write_bytes(b"cached")

    def no_request(*a, **k):
        raise AssertionError("a cached download must not call the API")

    monkeypatch.setattr(opensubtitles, "_request", no_request)
    monkeypatch.setattr(opensubtitles, "login", no_request)
    r = opensubtitles.download(tmp_path, 42, tmp_path / "out" / "x.srt", cache)
    assert r["from_cache"] and (tmp_path / "out" / "x.srt").read_bytes() == b"cached"


def test_remember_adds_nothing_for_a_loose_film_in_the_home_folder(monkeypatch, tmp_path: Path):
    prefs = tmp_path / "preferences.md"
    prefs.write_text(TEMPLATE, encoding="utf-8")
    film = tmp_path / "Harbour.Lights.2023.mkv"
    film.write_bytes(b"x")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    out = sources.remember(film, prefs)
    assert out == {"added": None, "covered_by": None, "too_broad": str(tmp_path.resolve())}
    assert prefs.read_text(encoding="utf-8") == TEMPLATE


def test_remember_adds_nothing_for_a_loose_film_at_a_drive_root(monkeypatch, tmp_path: Path):
    prefs = tmp_path / "preferences.md"
    prefs.write_text(TEMPLATE, encoding="utf-8")
    root = Path(tmp_path.anchor)
    monkeypatch.setattr(sources, "folder_to_remember", lambda file: root)
    out = sources.remember(tmp_path / "Harbour.Lights.2023.mkv", prefs)
    assert out == {"added": None, "covered_by": None, "too_broad": str(root)}
    assert prefs.read_text(encoding="utf-8") == TEMPLATE


def _no_tools(monkeypatch):
    def fake_run(cmd):
        assert cmd[0] == "ffprobe", "no track or .ass here, so only ffprobe runs"
        return json.dumps({"format": {"duration": "70.0"}, "streams": []})

    monkeypatch.setattr(sources, "_run", fake_run)


def test_local_reads_a_subs_folder_named_by_language(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film (2019)"
    (film / "Subs").mkdir(parents=True)
    video = film / "Film (2019).mkv"
    video.write_bytes(b"x")
    (film / "Subs" / "English.srt").write_text(_srt(60), encoding="utf-8")
    (film / "Subs" / "French.SDH.srt").write_text(_srt(60), encoding="utf-8")
    (film / "Subs" / "Turkish.srt").write_text(_srt(60), encoding="utf-8")
    (film / "Subs" / "notes.txt").write_text("x", encoding="utf-8")
    _no_tools(monkeypatch)
    r = sources.local(video, tmp_path / "work")
    by = {c["language"]: c for c in r["candidates"]}
    assert set(by) == {"en", "fr", "tr"}
    assert all(c["source"] == "file in a subtitle folder" for c in by.values())
    assert by["en"]["confidence"] == "likely" and by["en"]["check"]["cues"] == 60
    assert by["fr"]["hearing_impaired"]
    assert by["tr"]["confidence"] == "existing Turkish file, not a source"
    assert Path(by["en"]["path"]).parent == tmp_path / "work" / "sources"


def test_local_reads_a_folder_named_after_the_video_inside_subs(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    inner = film / "Subtitles" / "Film (2019)"
    inner.mkdir(parents=True)
    video = film / "Film (2019).mp4"
    video.write_bytes(b"x")
    (inner / "2_English.srt").write_text(_srt(60), encoding="utf-8")
    (inner / "3_English.srt").write_text(_srt(60), encoding="utf-8")
    _no_tools(monkeypatch)
    r = sources.local(video, tmp_path / "work")
    paths = {Path(c["path"]).name for c in r["candidates"]}
    assert len(paths) == 2, "two files with the same language keep separate copies"
    assert {c["language"] for c in r["candidates"]} == {"en"}


def test_local_keeps_files_apart_under_a_long_folder_name(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    inner = film / "Subs" / "Film (2019) subtitles in several languages, with notes"
    inner.mkdir(parents=True)
    video = film / "Film (2019).mkv"
    video.write_bytes(b"x")
    (inner / "2_English.srt").write_text(_srt(60), encoding="utf-8")
    (inner / "3_French.srt").write_text(_srt(70), encoding="utf-8")
    _no_tools(monkeypatch)
    r = sources.local(video, tmp_path / "work")
    by = {c["language"]: c for c in r["candidates"]}
    assert set(by) == {"en", "fr"}
    assert by["en"]["path"] != by["fr"]["path"]
    assert by["en"]["check"]["cues"] == 60 and by["fr"]["check"]["cues"] == 70


def test_local_keeps_any_inner_folder_when_this_is_the_only_video(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    inner = film / "Subs" / "Extras"
    inner.mkdir(parents=True)
    video = film / "Film (2019).mkv"
    video.write_bytes(b"x")
    (inner / "2_English.srt").write_text(_srt(60), encoding="utf-8")
    _no_tools(monkeypatch)
    r = sources.local(video, tmp_path / "work")
    assert [c["language"] for c in r["candidates"]] == ["en"]


def test_local_skips_another_episodes_file_directly_in_subs(tmp_path: Path, monkeypatch):
    show = tmp_path / "Show S01"
    (show / "Subs").mkdir(parents=True)
    for ep in ("Show.S01E01", "Show.S01E02"):
        (show / f"{ep}.mkv").write_bytes(b"x")
        (show / "Subs" / f"{ep}.English.srt").write_text(_srt(60), encoding="utf-8")
    _no_tools(monkeypatch)
    r = sources.local(show / "Show.S01E01.mkv", tmp_path / "work")
    assert [Path(c["original"]).name for c in r["candidates"]] == ["Show.S01E01.English.srt"]


def test_local_skips_another_episodes_file_named_only_by_episode(tmp_path: Path, monkeypatch):
    show = tmp_path / "Show S01"
    (show / "Subs").mkdir(parents=True)
    for ep in ("S01E01", "S01E02"):
        (show / f"Show {ep} (2020).mkv").write_bytes(b"x")
        (show / "Subs" / f"Show.{ep}.English.srt").write_text(_srt(60), encoding="utf-8")
    (show / "Subs" / "Show.1x02.French.srt").write_text(_srt(60), encoding="utf-8")
    (show / "Subs" / "English.srt").write_text(_srt(60), encoding="utf-8")
    _no_tools(monkeypatch)
    r = sources.local(show / "Show S01E01 (2020).mkv", tmp_path / "work")
    names = sorted(Path(c["original"]).name for c in r["candidates"])
    assert names == ["English.srt", "Show.S01E01.English.srt"], "a file with no episode code is still kept"


def test_episode_reads_the_usual_codes():
    assert sources.episode("Show.S01E02.English") == (1, 2)
    assert sources.episode("show 1x03 pilot") == (1, 3)
    assert sources.episode("Film.2019.1080p") is None


def test_local_reads_a_folder_spelled_the_turkish_way(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    (film / "Altyazılar").mkdir(parents=True)
    video = film / "Film.mkv"
    video.write_bytes(b"x")
    (film / "Altyazılar" / "English.srt").write_text(_srt(60), encoding="utf-8")
    _no_tools(monkeypatch)
    r = sources.local(video, tmp_path / "work")
    assert [c["language"] for c in r["candidates"]] == ["en"]


def test_local_reads_english_hi_as_hearing_impaired_english(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    (film / "Subs").mkdir(parents=True)
    video = film / "Film.mkv"
    video.write_bytes(b"x")
    (film / "Subs" / "English.HI.srt").write_text(_srt(60), encoding="utf-8")
    (film / "Subs" / "hi.srt").write_text(_srt(60), encoding="utf-8")
    _no_tools(monkeypatch)
    r = sources.local(video, tmp_path / "work")
    by = {Path(c["original"]).name: c for c in r["candidates"]}
    assert by["English.HI.srt"]["language"] == "en" and by["English.HI.srt"]["hearing_impaired"]
    assert by["hi.srt"]["language"] == "hi", "a file named only hi is still Hindi"


def test_local_skips_another_episodes_subtitle_folder(tmp_path: Path, monkeypatch):
    show = tmp_path / "Show S01"
    for ep in ("Show.S01E01", "Show.S01E02"):
        (show / "Subs" / ep).mkdir(parents=True)
        (show / f"{ep}.mkv").write_bytes(b"x")
        (show / "Subs" / ep / "2_English.srt").write_text(_srt(60), encoding="utf-8")
    _no_tools(monkeypatch)
    r = sources.local(show / "Show.S01E01.mkv", tmp_path / "work")
    assert [Path(c["original"]).parent.name for c in r["candidates"]] == ["Show.S01E01"]


def test_local_ignores_folders_that_are_not_subtitle_folders(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    (film / "Extras").mkdir(parents=True)
    video = film / "Film.mkv"
    video.write_bytes(b"x")
    (film / "Extras" / "English.srt").write_text(_srt(60), encoding="utf-8")
    _no_tools(monkeypatch)
    assert sources.local(video, tmp_path / "work")["candidates"] == []


def test_a_track_language_that_is_not_a_plain_code_becomes_und(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    film.mkdir()
    video = film / "Film.mkv"
    video.write_bytes(b"x")
    streams = [
        {"codec_type": "subtitle", "codec_name": "subrip", "tags": {"language": "../../x"}},
        {"codec_type": "subtitle", "codec_name": "subrip", "tags": {"language": "EN-us"}},
        {"codec_type": "subtitle", "codec_name": "subrip", "tags": {"language": "ger"}},
    ]

    def fake_run(cmd):
        if cmd[0] == "ffprobe":
            return json.dumps({"format": {"duration": "70.0"}, "streams": streams})
        Path(cmd[-1]).write_text(_srt(60), encoding="utf-8")
        return ""

    monkeypatch.setattr(sources, "_run", fake_run)
    r = sources.local(video, tmp_path / "work")
    names = [Path(c["path"]).name for c in r["candidates"]]
    assert [c["language"] for c in r["candidates"]] == ["und", "und", "de"]
    assert names == ["track0.und.srt", "track1.und.srt", "track2.de.srt"]
    assert all(Path(c["path"]).parent == tmp_path / "work" / "sources" for c in r["candidates"])


def _hi_srt(n: int, every: int) -> str:
    def text(i: int) -> str:
        return f"[Man] Line {i}" if i % every == 0 else f"Line {i}"

    return "".join(
        f"{i}\n00:{i // 60:02d}:{i % 60:02d},000 --> 00:{i // 60:02d}:{i % 60:02d},500\n{text(i)}\n\n" for i in range(1, n + 1)
    )


def test_validate_judges_hearing_impaired_by_content(tmp_path: Path):
    p = tmp_path / "x.srt"
    p.write_text(_hi_srt(60, every=10), encoding="utf-8")
    r = sources.validate(p, duration_ms=70_000)
    assert r["hearing_impaired"] is True and r["cues_with_tags_or_labels"] == 6
    p.write_text(_hi_srt(60, every=100), encoding="utf-8")
    assert sources.validate(p, duration_ms=70_000)["hearing_impaired"] is False


def test_local_marks_a_plainly_named_file_full_of_tags_as_hearing_impaired(tmp_path: Path, monkeypatch):
    film = tmp_path / "Film"
    film.mkdir()
    video = film / "Film.mkv"
    video.write_bytes(b"x")
    (film / "Film.en.srt").write_text(_hi_srt(60, every=5), encoding="utf-8")
    (film / "Film.fr.srt").write_text(_srt(60), encoding="utf-8")
    monkeypatch.setattr(sources, "_run", lambda cmd: json.dumps({"format": {"duration": "70.0"}, "streams": []}))
    r = sources.local(video, tmp_path / "work")
    by = {c["language"]: c for c in r["candidates"]}
    assert by["en"]["hearing_impaired"] is True and by["fr"]["hearing_impaired"] is False


def test_validate_counts_repairs_without_failing_the_file(tmp_path: Path):
    p = tmp_path / "x.srt"
    p.write_text(_hi_srt(60, every=100).replace("Line 5\n\n6", "Line 5\n6"), encoding="utf-8")
    r = sources.validate(p, duration_ms=70_000)
    # The file is read as meant, so the repair is counted but is no issue.
    assert r["cues"] == 60 and r["repairs"] == 1 and r["issues"] == []
    p.write_text(_hi_srt(60, every=100), encoding="utf-8")
    assert sources.validate(p, duration_ms=70_000)["repairs"] == 0


def _ending(text: str) -> str:
    """Sixty lines of a film over its 70 seconds, then one more cue that
    stays up from 1:05 to 3:20, far past the end of the video."""
    return _srt(60) + f"61\n00:01:05,000 --> 00:03:20,000\n{text}\n\n"


@pytest.mark.parametrize(
    "credit",
    [
        "***Subtitles by Nell Avery***",
        "Downloaded from www.harbour-subs.example",
        "Captioned by Harbour Access",
        "Çeviri: Nell Avery",
        "Altyazı Nell Avery",
    ],
)
def test_a_credit_or_advert_past_the_end_of_the_video_does_not_fail_the_file(tmp_path: Path, credit: str):
    p = tmp_path / "x.srt"
    p.write_text(_ending(credit), encoding="utf-8")
    r = sources.validate(p, duration_ms=70_000)
    assert r["issues"] == [] and r["end_credits"] == 1
    assert r["cues"] == 61 and r["last_end"] == "00:03:20,000"


@pytest.mark.parametrize("line", ["Goodbye, Mara.", "Let's sync our watches.", "Send it to harbour.com, Mara."])
def test_a_line_of_the_film_past_the_end_of_the_video_still_fails_the_file(tmp_path: Path, line: str):
    # A loose credit word ("sync", ".com") in dialogue is no credit.
    p = tmp_path / "x.srt"
    p.write_text(_ending(line), encoding="utf-8")
    r = sources.validate(p, duration_ms=70_000)
    assert r["end_credits"] == 0
    assert any("after the video ends" in i for i in r["issues"])


def test_a_credit_at_the_end_does_not_hide_a_partial_file(tmp_path: Path):
    # Sixty lines in the first minute of a 100-minute film, then a credit
    # near its end: the film's lines still stop at 1%.
    p = tmp_path / "x.srt"
    p.write_text(_srt(60) + "61\n01:39:50,000 --> 01:39:55,000\nSubtitles: Nell Avery\n\n", encoding="utf-8")
    r = sources.validate(p, duration_ms=6_000_000)
    assert r["end_credits"] == 1
    assert any("under 60%" in i and "00:01:00,500" in i for i in r["issues"])


def test_end_credits_never_counts_the_whole_file():
    cues = [srt.Cue(n=i, start=i * 1000, end=i * 1000 + 500, ts="", lines=["Subtitles by Nell Avery"]) for i in (1, 2)]
    assert sources.end_credits(cues) == 1
    assert sources.end_credits([]) == 0


TR_TEXT = "1\n00:00:01,000 --> 00:00:02,000\nBuraya gel.\n\n2\n00:00:03,000 --> 00:00:04,000\nIşık soğuk.\n"


def _film_folder(tmp_path: Path) -> tuple[Path, Path]:
    film = tmp_path / "Film"
    film.mkdir()
    video = film / "Film.mkv"
    video.write_bytes(b"x")
    return film, video


def test_local_takes_a_turkish_film_srt_as_an_existing_turkish_file(tmp_path: Path, monkeypatch):
    film, video = _film_folder(tmp_path)
    (film / "Film.srt").write_bytes(b"\xef\xbb\xbf" + TR_TEXT.encode("utf-8"))
    _no_tools(monkeypatch)
    [c] = sources.local(video, tmp_path / "work")["candidates"]
    assert c["language"] == "tr" and c["confidence"] == "existing Turkish file, not a source"
    assert c["path"] == str(film / "Film.srt")


def test_local_keeps_an_english_film_srt_as_a_source(tmp_path: Path, monkeypatch):
    film, video = _film_folder(tmp_path)
    (film / "Film.srt").write_text(_srt(60), encoding="utf-8")
    _no_tools(monkeypatch)
    [c] = sources.local(video, tmp_path / "work")["candidates"]
    assert c["confidence"] == "likely" and c["check"]["cues"] == 60


@pytest.mark.parametrize("name", ["Film.srt", "Film.tr.srt"])
def test_local_marks_this_plugins_earlier_delivery(tmp_path: Path, monkeypatch, name: str):
    film, video = _film_folder(tmp_path)
    (film / name).write_text(TR_TEXT, encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    (work / "delivered.json").write_text(json.dumps({"delivered_to": str(film / name)}), encoding="utf-8")
    _no_tools(monkeypatch)
    [c] = sources.local(video, work)["candidates"]
    assert c["language"] == "tr" and c["confidence"] == sources.EARLIER_DELIVERY


def test_local_marks_both_the_old_and_the_new_delivered_name(tmp_path: Path, monkeypatch):
    film, video = _film_folder(tmp_path)
    for name in ("Film.tr.srt", "Film.srt"):
        (film / name).write_text(TR_TEXT, encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    info = {"delivered_to": str(film / "Film.srt"), "earlier_deliveries": [str(film / "Film.tr.srt")]}
    (work / "delivered.json").write_text(json.dumps(info), encoding="utf-8")
    _no_tools(monkeypatch)
    out = sources.local(video, work)["candidates"]
    assert sorted(Path(c["path"]).name for c in out) == ["Film.srt", "Film.tr.srt"]
    assert all(c["confidence"] == sources.EARLIER_DELIVERY for c in out)


def test_local_keeps_an_english_file_at_the_delivered_path_as_a_source(tmp_path: Path, monkeypatch):
    film, video = _film_folder(tmp_path)
    (film / "Film.srt").write_text(_srt(60), encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    (work / "delivered.json").write_text(json.dumps({"delivered_to": str(film / "Film.srt")}), encoding="utf-8")
    _no_tools(monkeypatch)
    [c] = sources.local(video, work)["candidates"]
    assert c["confidence"] == "likely" and c["check"]["cues"] == 60


def test_local_marks_a_delivery_recorded_by_another_run_or_the_old_plugin(tmp_path: Path, monkeypatch):
    film, video = _film_folder(tmp_path)
    for name in ("Film.tr.srt", "Film.srt"):
        (film / name).write_text(TR_TEXT, encoding="utf-8")
    data = tmp_path / "plugins" / "data"
    work = data / "subtitle-it-subtitle-it" / "films" / "film-new"
    work.mkdir(parents=True)
    # An earlier run of this plugin under another work folder name, and a
    # run of the plugin when it was still called turkish-subtitles.
    other = data / "subtitle-it-subtitle-it" / "films" / "film"
    old = data / "turkish-subtitles-turkish-subtitles" / "films" / "film"
    for folder, name in ((other, "Film.srt"), (old, "Film.tr.srt")):
        folder.mkdir(parents=True)
        (folder / "delivered.json").write_text(json.dumps({"delivered_to": str(film / name)}), encoding="utf-8")
    _no_tools(monkeypatch)
    out = sources.local(video, work)["candidates"]
    assert sorted(Path(c["path"]).name for c in out) == ["Film.srt", "Film.tr.srt"]
    assert all(c["confidence"] == sources.EARLIER_DELIVERY for c in out)


def test_local_reads_no_other_records_outside_a_films_folder(tmp_path: Path, monkeypatch):
    film, video = _film_folder(tmp_path)
    (film / "Film.tr.srt").write_text(TR_TEXT, encoding="utf-8")
    other = tmp_path / "elsewhere" / "other"
    other.mkdir(parents=True)
    (other / "delivered.json").write_text(json.dumps({"delivered_to": str(film / "Film.tr.srt")}), encoding="utf-8")
    _no_tools(monkeypatch)
    [c] = sources.local(video, tmp_path / "elsewhere" / "work")["candidates"]
    assert c["confidence"] == "existing Turkish file, not a source"
