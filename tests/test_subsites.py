import io
import json
import shutil
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import pytest

import opensubtitles
import subsites

SRT = b"1\n00:00:01,000 --> 00:00:02,000\nWhere is the boat?\n"
VIDEO = Path("Harbour.Lights.2023.1080p.BluRay.x264-NORTHGRP.mkv")


def _zip(*files: tuple[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files:
            z.writestr(name, data)
    return buf.getvalue()


def _header(req: urllib.request.Request, name: str) -> str | None:
    return {k.lower(): v for k, v in req.header_items()}.get(name)


def _keys(tmp_path: Path, **keys) -> Path:
    config = tmp_path / "cfg"
    opensubtitles.save_creds(config, keys)
    return config


def _network(monkeypatch, answers: dict) -> list[urllib.request.Request]:
    """Fake the network: a request gets the answer whose key is in its URL,
    raising it when it is an exception. Returns the requests made."""
    seen: list[urllib.request.Request] = []

    def fake_open(req, timeout, domain):
        seen.append(req)
        for part, answer in answers.items():
            if part in req.full_url:
                if isinstance(answer, BaseException):
                    raise answer
                return io.BytesIO(answer if isinstance(answer, bytes) else json.dumps(answer).encode())
        raise AssertionError(f"unexpected request {req.full_url}")

    monkeypatch.setattr(subsites, "_open", fake_open)
    monkeypatch.setattr(subsites.time, "sleep", lambda s: None)
    return seen


def _in_order(monkeypatch, answers: list) -> list[urllib.request.Request]:
    """Fake the network: each request gets the next answer, raising it when
    it is an exception. Returns the requests made."""
    seen: list[urllib.request.Request] = []

    def fake_open(req, timeout, domain):
        seen.append(req)
        answer = answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(subsites, "_open", fake_open)
    monkeypatch.setattr(subsites.time, "sleep", lambda s: None)
    return seen


SUBSOURCE_FILM = {"data": [{"movieId": 7, "title": "Harbour Lights", "type": "movie", "releaseYear": 2023}]}


def _ss(sub_id: int, release: str, **extra) -> dict:
    return {
        "subtitleId": sub_id,
        "language": "english",
        "releaseInfo": [release],
        "commentary": "",
        "files": None,
        "hearingImpaired": False,
        "foreignParts": False,
        "downloads": 10,
        **extra,
    }


def _sdl(sub_id: str, release: str, **extra) -> dict:
    return {
        "url": f"/subtitle/{sub_id}.zip?api_key=SECRET-SDL",
        "release_name": release,
        "releases": [release],
        "language": "EN",
        "hi": False,
        "comment": "",
        **extra,
    }


# --- the two sites' replies ---------------------------------------------------


def test_subsource_results_drop_foreign_parts_several_files_and_machine_translations(monkeypatch):
    subs = [
        _ss(1, "Harbour.Lights.2023.1080p.BluRay.x264-NORTHGRP", hearingImpaired=True),
        _ss(2, "Harbour.Lights.2023.720p.WEB", foreignParts=True),
        _ss(3, "Harbour.Lights.2023.2160p.UHD", files=2),
        _ss(4, "Harbour.Lights.2023.WEB", commentary="Machine translated from French"),
        _ss(5, "Harbour.Lights.2023.WEB-DL"),
    ]
    seen = _network(monkeypatch, {"/movies/search": SUBSOURCE_FILM, "/subtitles?": {"data": subs}})
    found = subsites.subsource_search("SECRET-SS", VIDEO.stem, None, "tt1234567", None, ["en"])
    assert [x["id"] for x in found] == ["1", "5"]
    assert found[0] == {
        "site": "subsource",
        "id": "1",
        "language": "en",
        "release": "Harbour.Lights.2023.1080p.BluRay.x264-NORTHGRP",
        "moviehash_match": False,
        "hearing_impaired": True,
        "downloads": 10,
        "release_match": 4,
    }
    assert all(_header(r, "x-api-key") == "SECRET-SS" for r in seen)
    assert "imdb=tt1234567" in seen[0].full_url and "language=english" in seen[1].full_url


def test_subsource_skips_a_title_that_is_not_a_film_and_a_language_it_does_not_name(monkeypatch):
    _network(monkeypatch, {"/movies/search": {"data": [{"movieId": 7, "title": "Harbour Lights", "type": "tvseries"}]}})
    assert subsites.subsource_search("k", None, None, "tt1", None, ["en"]) == []
    seen = _network(monkeypatch, {"/movies/search": SUBSOURCE_FILM})
    assert subsites.subsource_search("k", None, None, "tt1", None, ["xx"]) == []
    assert len(seen) == 1


def test_subsource_title_search_takes_the_film_of_the_year_asked(monkeypatch):
    films = {
        "data": [
            {"movieId": 6, "title": "Harbour Lights", "type": "movie", "releaseYear": 1998},
            {"movieId": 7, "title": "Harbour Lights", "type": "movie", "releaseYear": 2023},
        ]
    }
    seen = _network(monkeypatch, {"/movies/search": films, "/subtitles?": {"data": [_ss(1, "Harbour.Lights.2023.WEB")]}})
    found = subsites.subsource_search("k", None, "Harbour Lights", None, 2023, ["en"])
    assert [x["id"] for x in found] == ["1"]
    search = urllib.parse.parse_qs(urllib.parse.urlsplit(seen[0].full_url).query)
    assert search == {"searchType": ["text"], "q": ["Harbour Lights"], "year": ["2023"]}
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(seen[1].full_url).query)["movieId"] == ["7"]


def test_subdl_results_keep_the_id_and_never_the_link_with_its_key(monkeypatch):
    reply = {
        "status": True,
        "results": [{"name": "Harbour Lights", "year": 2023}],
        "subtitles": [
            _sdl("100-200", "Harbour.Lights.2023.1080p.BluRay.x264-NORTHGRP", hi=True),
            _sdl("100-201", "Harbour.Lights.2023.WEB", comment="çeviri: yapay zeka ile"),
            {"url": "https://elsewhere.example/x.zip", "release_name": "Harbour.Lights.2023", "language": "EN"},
            _sdl("100-202", "Harbour.Lights.2023.720p.HDTV", language="TR"),
        ],
    }
    seen = _network(monkeypatch, {"api.subdl.com": reply})
    found = subsites.subdl_search("SECRET-SDL", VIDEO.stem, None, "1234567", None, ["en", "tr"])
    assert [(x["id"], x["language"], x["hearing_impaired"]) for x in found] == [("100-200", "en", True), ("100-202", "tr", False)]
    assert found[0]["release_match"] == 4
    assert "SECRET-SDL" not in json.dumps(found)
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(seen[0].full_url).query)
    assert query["imdb_id"] == ["tt1234567"] and query["languages"] == ["EN,TR"] and query["type"] == ["movie"]


def test_subdl_finding_no_film_is_no_result_and_another_refusal_is_an_error(monkeypatch):
    _network(monkeypatch, {"api.subdl.com": {"status": False, "error": "can't find movie or tv"}})
    assert subsites.subdl_search("k", None, None, "tt1", None, ["en"]) == []
    seen = _network(monkeypatch, {"api.subdl.com": {"status": False, "error": "key SECRET-SDL is not allowed"}})
    with pytest.raises(subsites.ApiError, match="SubDL: key <key> is not allowed"):
        subsites.subdl_search("SECRET-SDL", None, "Harbour Lights", None, 2023, ["en"])
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(seen[0].full_url).query)
    assert query["film_name"] == ["Harbour Lights"] and query["year"] == ["2023"] and "imdb_id" not in query


def test_a_subdl_refusal_cut_short_still_hides_the_key(monkeypatch):
    _network(monkeypatch, {"api.subdl.com": {"status": False, "error": "x" * 195 + "SECRET-SDL"}})
    with pytest.raises(subsites.ApiError) as e:
        subsites.subdl_search("SECRET-SDL", None, "Harbour Lights", None, None, ["en"])
    assert "SECRET" not in str(e.value) and "SECR" not in str(e.value)


def test_a_film_title_holding_machine_is_not_taken_for_a_machine_translation():
    assert not subsites._machine("The.Rain.Machine.2023.1080p.BluRay")
    assert subsites._machine("Google Translate, fixed by hand")
    assert subsites._machine("AI-generated subtitles")
    assert subsites._machine("Google Çeviri ile çevrildi")
    assert subsites._machine("yapay zekâ çevirisi")
    assert subsites._machine("Makine Çevirisi")
    assert subsites._machine("yapay zekâyla çevrildi")
    assert not subsites._machine("Yapay Zeka Kulübü (2023) Türkçe altyazı")


# --- ranking ------------------------------------------------------------------


def _item(site, sub_id, match=0, hash_match=False, downloads=None, language="en"):
    return {
        "site": site,
        "id": sub_id,
        "language": language,
        "release": "",
        "moviehash_match": hash_match,
        "hearing_impaired": False,
        "downloads": downloads,
        "release_match": match,
    }


def test_rank_puts_a_hash_match_first_then_the_other_sites_then_opensubtitles():
    results = [
        _item("opensubtitles", "o1", match=5, downloads=900),
        _item("opensubtitles", "o2", hash_match=True),
        _item("subdl", "d1", match=3),
        _item("subsource", "s1", match=3, downloads=5),
        _item("subsource", "s2", match=1, downloads=99),
        _item("subdl", "d2", match=4),
    ]
    assert [x["id"] for x in subsites.rank(results)] == ["o2", "d2", "s1", "d1", "s2", "o1"]


def test_rank_keeps_ten_results_per_language():
    results = [_item("subsource", str(i), downloads=i) for i in range(15)] + [_item("subdl", "fr1", language="fr")]
    ranked = subsites.rank(results)
    assert len(ranked) == 11 and ranked[0]["id"] == "14" and ranked[-1]["id"] == "fr1"


def test_release_match_leaves_out_the_title_and_the_year():
    assert subsites.release_match(VIDEO.stem, ["Harbour Lights (2023) [WEB]"], "Harbour Lights") == 0
    assert subsites.release_match(VIDEO.stem, ["Other.2023.1080p.BluRay", "x"], "Harbour Lights") == 2
    assert subsites.release_match(None, ["anything"], "Harbour Lights") == 0


# --- search over the sites ----------------------------------------------------


def test_search_with_no_key_for_any_site_asks_for_setup(tmp_path: Path):
    with pytest.raises(subsites.ApiError, match="No subtitle site is set up") as e:
        subsites.search(tmp_path / "cfg", None, None, "tt1", None, "en")
    assert "setup" in str(e.value)
    with pytest.raises(subsites.ApiError, match="No subtitle site is set up"):
        subsites.search(_keys(tmp_path, hf_token="h"), None, None, "tt1", None, "en")


def test_search_skips_a_site_without_a_key_and_one_that_fails(tmp_path: Path, monkeypatch):
    config = _keys(tmp_path, subsource_key="SECRET-SS", subdl_key="SECRET-SDL")
    _network(
        monkeypatch,
        {
            "/movies/search": SUBSOURCE_FILM,
            "subsource.net/api/v1/subtitles?": {"data": [_ss(1, "Harbour.Lights.2023.WEB")]},
            "api.subdl.com": urllib.error.HTTPError("https://api.subdl.com", 500, "error", {}, io.BytesIO(b"down")),
        },
    )
    out = subsites.search(config, None, None, "tt1", None, "en")
    assert [x["id"] for x in out["results"]] == ["1"]
    assert out["skipped"][0] == {"site": "opensubtitles", "reason": "no key"}
    assert out["skipped"][1]["site"] == "subdl" and "HTTP 500" in out["skipped"][1]["reason"]
    assert "SECRET" not in json.dumps(out)


def test_search_by_hash_alone_leaves_the_other_sites_out(tmp_path: Path, monkeypatch):
    config = _keys(tmp_path, api_key="k", subsource_key="s", subdl_key="d")
    found = [{"file_id": 9, "language": "en", "release": "r", "moviehash_match": True, "hearing_impaired": False}]
    monkeypatch.setattr(subsites.opensubtitles, "search", lambda *a: found)
    _network(monkeypatch, {})
    out = subsites.search(config, VIDEO, None, None, None, "en")
    assert [(x["site"], x["id"]) for x in out["results"]] == [("opensubtitles", "9")]
    assert {x["site"] for x in out["skipped"]} == {"subsource", "subdl"}


# --- downloads ----------------------------------------------------------------


def test_a_subsource_download_unzips_the_one_subtitle_and_caches_it(tmp_path: Path, monkeypatch):
    config = _keys(tmp_path, subsource_key="SECRET-SS")
    seen = _network(monkeypatch, {"/subtitles/55/download": _zip(("Harbour Lights.eng.srt", SRT), ("readme.txt", b"hi"))})
    info = subsites.download(config, "subsource", "55", tmp_path / "out" / "a.srt", tmp_path / "cache")
    assert info == {
        "file": str(tmp_path / "out" / "a.srt"),
        "site": "subsource",
        "from_cache": False,
        "inside": "Harbour Lights.eng.srt",
    }
    assert (tmp_path / "out" / "a.srt").read_bytes() == SRT == (tmp_path / "cache" / "ss_55.srt").read_bytes()
    assert _header(seen[0], "x-api-key") == "SECRET-SS"
    _network(monkeypatch, {})
    again = subsites.download(config, "subsource", "55", tmp_path / "b.srt", tmp_path / "cache")
    assert again["from_cache"] is True and (tmp_path / "b.srt").read_bytes() == SRT


def test_a_subdl_download_sends_the_key_to_subdl_only(tmp_path: Path, monkeypatch):
    config = _keys(tmp_path, subdl_key="SECRET-SDL")
    seen = _network(monkeypatch, {"dl.subdl.com/subtitle/100-200.zip": _zip(("a.srt", SRT))})
    subsites.download(config, "subdl", "100-200", tmp_path / "a.srt", tmp_path / "cache")
    url = urllib.parse.urlsplit(seen[0].full_url)
    assert url.scheme == "https" and url.hostname == "dl.subdl.com"
    assert urllib.parse.parse_qs(url.query) == {"api_key": ["SECRET-SDL"]}


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (_zip(("cd1.srt", SRT), ("cd2.srt", SRT)), "holds 2 subtitle files"),
        (_zip(("notes.txt", b"x"), ("__MACOSX/._a.srt", b"x")), "holds no subtitle file"),
        (b"<html>busy</html>", "not a zip"),
    ],
)
def test_a_zip_without_exactly_one_subtitle_saves_nothing(tmp_path: Path, monkeypatch, reply, message):
    config = _keys(tmp_path, subsource_key="k")
    _network(monkeypatch, {"/download": reply})
    with pytest.raises(subsites.ApiError, match=message):
        subsites.download(config, "subsource", "55", tmp_path / "a.srt", tmp_path / "cache")
    assert not (tmp_path / "a.srt").exists() and not (tmp_path / "cache" / "ss_55.srt").exists()


def test_a_subtitle_larger_than_the_cap_inside_the_zip_is_refused(tmp_path: Path, monkeypatch):
    config = _keys(tmp_path, subsource_key="k")
    _network(monkeypatch, {"/download": _zip(("a.srt", b"x" * (subsites.MAX_BYTES + 1)))})
    with pytest.raises(subsites.ApiError, match="larger than 5 MB"):
        subsites.download(config, "subsource", "55", tmp_path / "a.srt", tmp_path / "cache")
    assert not (tmp_path / "a.srt").exists()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_an_ass_subtitle_in_the_zip_is_converted_to_srt(tmp_path: Path, monkeypatch):
    ass = (
        b"[Script Info]\nScriptType: v4.00+\n\n[V4+ Styles]\n"
        b"Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        b"Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        b"MarginR, MarginV, Encoding\n"
        b"Style: Default,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,2,2,10,10,10,1\n\n"
        b"[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        b"Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,Where is the boat?\n"
    )
    config = _keys(tmp_path, subdl_key="k")
    _network(monkeypatch, {"/subtitle/1-2.zip": _zip(("a.ass", ass))})
    subsites.download(config, "subdl", "1-2", tmp_path / "a.srt", tmp_path / "cache")
    text = (tmp_path / "a.srt").read_text(encoding="utf-8")
    assert "00:00:01,000 --> 00:00:02,000" in text and "Where is the boat?" in text
    assert sorted(p.name for p in (tmp_path / "cache").iterdir()) == ["sdl_1-2.srt"]


@pytest.mark.parametrize(("site", "sub_id"), [("subdl", "../../x"), ("subsource", "12a"), ("opensubtitles", "1-2")])
def test_an_id_that_is_not_the_site_s_is_refused_before_any_request(tmp_path: Path, monkeypatch, site, sub_id):
    _network(monkeypatch, {})
    with pytest.raises(subsites.ApiError, match="is not a"):
        subsites.download(_keys(tmp_path, subdl_key="k", subsource_key="k"), site, sub_id, tmp_path / "a.srt", tmp_path / "c")


def test_an_opensubtitles_download_goes_through_opensubtitles_py(tmp_path: Path, monkeypatch):
    calls = []

    def fake_download(config, file_id, out, cache):
        calls.append((config, file_id, out, cache))
        return {"file": str(out), "from_cache": False}

    monkeypatch.setattr(subsites.opensubtitles, "download", fake_download)
    _network(monkeypatch, {})
    config = tmp_path / "cfg"
    info = subsites.download(config, "opensubtitles", "42", tmp_path / "a.srt", tmp_path / "c")
    assert calls == [(config, 42, tmp_path / "a.srt", tmp_path / "c")]
    assert info == {"file": str(tmp_path / "a.srt"), "from_cache": False, "site": "opensubtitles"}


def test_a_download_without_the_site_s_key_asks_for_setup(tmp_path: Path, monkeypatch):
    _network(monkeypatch, {})
    with pytest.raises(subsites.ApiError, match="No SubDL key") as e:
        subsites.download(_keys(tmp_path, subsource_key="k"), "subdl", "1-2", tmp_path / "a.srt", tmp_path / "c")
    assert "setup" in str(e.value)


def test_an_http_error_names_the_path_and_never_the_key(tmp_path: Path, monkeypatch):
    config = _keys(tmp_path, subdl_key="SECRET-SDL")
    body = b'{"error": "download_token_required", "echo": "SECRET-SDL"}'
    _network(monkeypatch, {"dl.subdl.com": urllib.error.HTTPError("https://dl.subdl.com/x", 403, "no", {}, io.BytesIO(body))})
    with pytest.raises(subsites.ApiError) as e:
        subsites.download(config, "subdl", "1-2", tmp_path / "a.srt", tmp_path / "c")
    assert "SubDL /subtitle/1-2.zip failed with HTTP 403" in str(e.value) and "SECRET" not in str(e.value)


def test_an_http_error_cut_short_still_hides_the_key(tmp_path: Path, monkeypatch):
    config = _keys(tmp_path, subdl_key="SECRET-SDL")
    body = b"x" * 295 + b"SECRET-SDL"
    _network(monkeypatch, {"dl.subdl.com": urllib.error.HTTPError("https://dl.subdl.com/x", 403, "no", {}, io.BytesIO(body))})
    with pytest.raises(subsites.ApiError) as e:
        subsites.download(config, "subdl", "1-2", tmp_path / "a.srt", tmp_path / "c")
    assert "SECR" not in str(e.value)


def _busy() -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://api.subsource.net/x", 429, "busy", {}, io.BytesIO(b"slow down"))


def test_a_busy_site_or_a_dropped_connection_is_tried_three_times(monkeypatch):
    seen = _in_order(monkeypatch, [_busy(), _busy(), b"{}"])
    assert subsites._get("subsource", "https://api.subsource.net/api/v1/x", "k") == b"{}"
    assert len(seen) == 3
    seen = _in_order(monkeypatch, [_busy(), _busy(), _busy()])
    with pytest.raises(subsites.ApiError, match="HTTP 429"):
        subsites._get("subsource", "https://api.subsource.net/api/v1/x", "k")
    assert len(seen) == 3
    reason = urllib.error.URLError("refused for https://api.subdl.com/?api_key=SECRET-SDL")
    seen = _in_order(monkeypatch, [reason, reason, reason])
    with pytest.raises(subsites.ApiError, match="SubDL unreachable") as e:
        subsites._get("subdl", "https://api.subdl.com/api/v1/subtitles?api_key=SECRET-SDL", "SECRET-SDL")
    assert len(seen) == 3 and "SECRET" not in str(e.value)
    seen = _in_order(monkeypatch, [reason, b"{}"])
    assert subsites._get("subdl", "https://api.subdl.com/api/v1/subtitles", "k") == b"{}"


def test_a_reply_over_the_cap_is_refused(monkeypatch):
    _in_order(monkeypatch, [b"x" * (subsites.MAX_BYTES + 1)])
    with pytest.raises(subsites.ApiError, match="more than 5 MB"):
        subsites._get("subsource", "https://api.subsource.net/api/v1/x", "k")
    _in_order(monkeypatch, [b"x" * subsites.MAX_BYTES])
    assert len(subsites._get("subsource", "https://api.subsource.net/api/v1/x", "k")) == subsites.MAX_BYTES


# --- redirects ----------------------------------------------------------------


@pytest.mark.parametrize(
    "target",
    ["https://other.example/x", "http://dl.subdl.com/x", "https://subdl.com.evil.example/x", "https://evilsubdl.com/x"],
)
def test_a_redirect_off_the_site_over_https_is_refused(target):
    req = urllib.request.Request("https://api.subdl.com/api/v1/subtitles?api_key=k")
    with pytest.raises(subsites.ApiError, match="key was not sent there"):
        subsites._SiteRedirect("subdl.com").redirect_request(req, io.BytesIO(), 302, "Found", {}, target)


def test_a_redirect_within_the_site_is_followed():
    req = urllib.request.Request("https://api.subsource.net/api/v1/subtitles/1/download", headers={"x-api-key": "k"})
    new = subsites._SiteRedirect("subsource.net").redirect_request(
        req, io.BytesIO(), 302, "Found", {}, "https://cdn.subsource.net/files/1.zip"
    )
    assert new.full_url == "https://cdn.subsource.net/files/1.zip"


# --- the command line ---------------------------------------------------------


def test_the_search_command_saves_its_result(tmp_path: Path, monkeypatch):
    config = _keys(tmp_path, subsource_key="k")
    _network(monkeypatch, {"/movies/search": SUBSOURCE_FILM, "/subtitles?": {"data": [_ss(1, "Harbour.Lights.2023.WEB")]}})
    res = tmp_path / "r.json"
    subsites.main(["--result", str(res), "search", "--config", str(config), "--imdb", "tt1", "--languages", "EN"])
    saved = json.loads(res.read_text(encoding="utf-8"))
    assert [x["id"] for x in saved["results"]] == ["1"] and saved["skipped"][0]["site"] == "opensubtitles"
