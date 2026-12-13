# /// script
# requires-python = ">=3.11"
# dependencies = ["charset-normalizer>=3.3"]
# ///
"""Subtitle sites: search OpenSubtitles, SubSource and SubDL as one list,
and download from any of them.

    uv run subsites.py search   --config CONFIG_DIR [--video V] [--imdb ID] [--query NAME] [--year Y] --languages en,fr
    uv run subsites.py download --config CONFIG_DIR --site SITE --id ID --out FILE --cache DIR

OpenSubtitles allows 20 downloads a day with a free login; SubSource and
SubDL allow far more. Only OpenSubtitles can tell that a file was made for
this exact video (its hash match), so `search` lists, best first:

1. OpenSubtitles results that match the video's hash,
2. SubSource then SubDL results, the release name closest to the video's
   file name first,
3. the other OpenSubtitles results,

and keeps the first MAX_PER_LANGUAGE of each language. A file every site
has then comes from SubSource or SubDL, and an OpenSubtitles download is
spent only on a hash match or when nothing else is left.

Each site needs its own free key in CONFIG_DIR/credentials.json, which
`opensubtitles.py setup` asks for. A site with no key, or one that fails,
is named in `skipped` and the others still count; with no key at all,
`search` stops with the setup command. SubSource and SubDL search by IMDb
id or title, never by hash, and only films. Left out: machine and AI
translations (OpenSubtitles marks them; on the other two the uploader's
note or the release name says so), files of only the foreign-language
parts, and subtitles in several files.

`download` saves the subtitle as .srt at --out and in the cache, by site
and id. SubSource and SubDL send a zip, which must hold exactly one
subtitle file; an .ass or .vtt one is converted with ffmpeg.

Each key goes only to its own site over https: the SubSource key in a
header to subsource.net, the SubDL key in the address to subdl.com, which
asks for it on downloads too. A redirect anywhere else is refused. No
result, message or error holds a key.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import opensubtitles  # noqa: E402
import result  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

ApiError = opensubtitles.ApiError
USER_AGENT = opensubtitles.USER_AGENT
MAX_BYTES = opensubtitles.MAX_SUBTITLE_BYTES

SUBSOURCE_API = "https://api.subsource.net/api/v1"
SUBDL_API = "https://api.subdl.com/api/v1/subtitles"
SUBDL_DOWNLOAD = "https://dl.subdl.com/subtitle"

# Search order, and the field of credentials.json that holds each key.
SITES = ("opensubtitles", "subsource", "subdl")
KEY_FIELD = {"opensubtitles": "api_key", "subsource": "subsource_key", "subdl": "subdl_key"}
NAME = {"opensubtitles": "OpenSubtitles", "subsource": "SubSource", "subdl": "SubDL"}
DOMAIN = {"subsource": "subsource.net", "subdl": "subdl.com"}
CACHE_PREFIX = {"opensubtitles": "os", "subsource": "ss", "subdl": "sdl"}
ID_RE = {"opensubtitles": r"\d+", "subsource": r"\d+", "subdl": r"\d+-\d+"}

# Results kept per language: the skill takes the first one or two.
MAX_PER_LANGUAGE = 10

# SubSource names a language in words. A code missing here is not searched there.
SUBSOURCE_LANGUAGE = {
    "en": "english",
    "tr": "turkish",
    "fr": "french",
    "es": "spanish",
    "de": "german",
    "it": "italian",
    "pt": "portuguese",
    "nl": "dutch",
    "sv": "swedish",
    "da": "danish",
    "no": "norwegian",
    "fi": "finnish",
    "pl": "polish",
    "ru": "russian",
    "ar": "arabic",
    "fa": "farsi_persian",
    "ja": "japanese",
    "ko": "korean",
    "el": "greek",
    "he": "hebrew",
    "hu": "hungarian",
    "cs": "czech",
    "ro": "romanian",
    "uk": "ukrainian",
}
FROM_SUBSOURCE = {v: k for k, v in SUBSOURCE_LANGUAGE.items()}

# An uploader's note or release name that says the text came from a
# machine. SubSource and SubDL have no field for it. Each phrase names the
# translating, so a film whose title holds "Machine" is not caught.
MACHINE_RE = re.compile(
    r"machine[ -]?(?:translat|generated)|google[ -]?translat|\bdeepl\b|chat ?gpt|\bai[ -]?(?:translat|generated|subtit)"
    r"|auto[ -]?translat|makine çevir|otomatik çevir|google[ -]?çevir|yapay zek[aâ](?: ile|yla| çevir| tarafından)",
    re.IGNORECASE,
)

SUB_SUFFIXES = {".srt", ".ass", ".ssa", ".vtt"}


# --- http ------------------------------------------------------------------


def _on(host: str | None, domain: str) -> bool:
    host = (host or "").lower()
    return host == domain or host.endswith("." + domain)


class _SiteRedirect(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to https on the site's own domain: the request
    carries the site's key, and urllib would resend it to any host."""

    def __init__(self, domain: str):
        super().__init__()
        self.domain = domain

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        if u.scheme != "https" or not _on(u.hostname, self.domain):
            raise ApiError(
                f"{self.domain} redirected a request to {u.scheme}://{u.hostname}, which is not {self.domain} "
                "over https. The request was stopped, so the key was not sent there."
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(req: urllib.request.Request, timeout: int, domain: str):
    return urllib.request.build_opener(_SiteRedirect(domain)).open(req, timeout=timeout)


def _hide(text: str, key: str) -> str:
    return text.replace(key, "<key>") if key else text


def _get(site: str, url: str, key: str, headers: dict | None = None) -> bytes:
    """GET url from the site, retrying a 429 or a network error twice. The
    error names the path only, never the address with its key."""
    where = f"{NAME[site]} {urllib.parse.urlsplit(url).path}"
    for attempt in range(3):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*", **(headers or {})})
        try:
            with _open(req, 60, DOMAIN[site]) as r:
                raw = r.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as e:
            text = _hide(e.read().decode("utf-8", errors="replace"), key)[:300]
            if e.code == 429 and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise ApiError(f"{where} failed with HTTP {e.code}: {text}") from None
        except OSError as e:  # no connection, a refused one or a timeout
            if attempt < 2:
                time.sleep(2)
                continue
            raise ApiError(f"{NAME[site]} unreachable: {_hide(str(getattr(e, 'reason', None) or e), key)}") from None
        if len(raw) > MAX_BYTES:
            raise ApiError(f"{where} sent more than {MAX_BYTES // 1_000_000} MB, so it was not used")
        return raw
    raise ApiError(f"{NAME[site]}: too many retries")


def _json(raw: bytes, site: str) -> dict:
    try:
        reply = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        reply = None
    if not isinstance(reply, dict):
        raise ApiError(f"{NAME[site]} sent a reply that is not a JSON object")
    return reply


# --- ranking ---------------------------------------------------------------


def _words(text: str) -> set[str]:
    return set(sources.norm(text).split())


def release_match(video_name: str | None, releases: list[str], title: str | None) -> int:
    """How many words of the video's file name a release name shares, leaving
    out the title and the year, which every result of the film shares, and
    single characters ("2.0" is not two words). The best of the result's
    release names counts."""
    if not video_name:
        return 0
    want = {w for w in _words(video_name) - _words(title or "") if len(w) > 1 and not re.fullmatch(r"(19|20)\d\d", w)}
    return max((len(want & _words(r)) for r in releases if r), default=0)


def _machine(*texts) -> bool:
    return any(isinstance(t, str) and MACHINE_RE.search(t) for t in texts)


def rank(results: list[dict]) -> list[dict]:
    """OpenSubtitles hash matches first, then SubSource and SubDL by release
    match, then the other OpenSubtitles results; MAX_PER_LANGUAGE of each
    language."""
    site_order = {s: i for i, s in enumerate(SITES)}

    def key(item: dict):
        i, x = item
        if x["site"] == "opensubtitles":
            return (0 if x["moviehash_match"] else 2, 0, 0, 0, i)
        return (1, -x["release_match"], site_order[x["site"]], -(x.get("downloads") or 0), i)

    ordered = [x for _, x in sorted(enumerate(results), key=key)]
    kept, count = [], {}
    for x in ordered:
        n = count.get(x["language"], 0)
        if n < MAX_PER_LANGUAGE:
            kept.append(x)
            count[x["language"]] = n + 1
    return kept


# --- the sites -------------------------------------------------------------


def _imdb(imdb: str) -> str:
    return f"tt{int(imdb.lower().lstrip('t')):07d}"


def from_opensubtitles(config: Path, video: Path | None, query, imdb, year, languages: list[str]) -> list[dict]:
    found = opensubtitles.search(config, video, query, imdb, year, ",".join(languages))
    return [
        {
            "site": "opensubtitles",
            "id": str(x["file_id"]),
            "language": (x.get("language") or "").lower(),
            "release": x.get("release") or "",
            "moviehash_match": x["moviehash_match"],
            "hearing_impaired": x["hearing_impaired"],
            "downloads": x.get("downloads"),
            "release_match": release_match(video.stem if video else None, [x.get("release") or ""], x.get("title")),
        }
        for x in found
    ]


def subsource_search(key: str, video_name, query, imdb, year, languages: list[str]) -> list[dict]:
    headers = {"x-api-key": key}
    if imdb:
        params = {"searchType": "imdb", "imdb": _imdb(imdb)}
    else:
        params = {"searchType": "text", "q": query, **({"year": str(year)} if year else {})}
    url = f"{SUBSOURCE_API}/movies/search?" + urllib.parse.urlencode(params)
    films = [m for m in _json(_get("subsource", url, key, headers), "subsource").get("data") or [] if isinstance(m, dict)]
    if year and not imdb:
        films = [m for m in films if m.get("releaseYear") == year] or films
    if not films or films[0].get("type") != "movie" or not isinstance(films[0].get("movieId"), int):
        return []
    film = films[0]
    out = []
    for lang in languages:
        name = SUBSOURCE_LANGUAGE.get(lang)
        if not name:
            continue
        url = f"{SUBSOURCE_API}/subtitles?" + urllib.parse.urlencode({"movieId": film["movieId"], "language": name, "limit": 100})
        for x in _json(_get("subsource", url, key, headers), "subsource").get("data") or []:
            if not isinstance(x, dict) or not isinstance(x.get("subtitleId"), int):
                continue
            releases = [r for r in x.get("releaseInfo") or [] if isinstance(r, str)]
            if x.get("foreignParts") or (x.get("files") or 1) > 1 or _machine(x.get("commentary"), *releases):
                continue
            out.append(
                {
                    "site": "subsource",
                    "id": str(x["subtitleId"]),
                    "language": FROM_SUBSOURCE.get(x.get("language"), lang),
                    "release": releases[0] if releases else "",
                    "moviehash_match": False,
                    "hearing_impaired": bool(x.get("hearingImpaired")),
                    "downloads": x.get("downloads") if isinstance(x.get("downloads"), int) else None,
                    "release_match": release_match(video_name, releases, film.get("title")),
                }
            )
    return out


def subdl_search(key: str, video_name, query, imdb, year, languages: list[str]) -> list[dict]:
    codes = [x.upper() for x in languages if re.fullmatch(r"[a-z]{2}", x)]
    if not codes:
        return []
    params = {"api_key": key, "type": "movie", "languages": ",".join(codes), "subs_per_page": 30, "comment": 1, "releases": 1}
    if imdb:
        params["imdb_id"] = _imdb(imdb)
    else:
        params["film_name"] = query
        if year:
            params["year"] = year
    reply = _json(_get("subdl", f"{SUBDL_API}?" + urllib.parse.urlencode(params), key), "subdl")
    if not reply.get("status"):
        error = str(reply.get("error") or reply.get("message") or "no reason given")
        if "can't find" in error.lower():
            return []
        raise ApiError(f"SubDL: {_hide(error, key)[:200]}")
    titles = [r.get("name") for r in reply.get("results") or [] if isinstance(r, dict)]
    out = []
    for x in reply.get("subtitles") or []:
        if not isinstance(x, dict):
            continue
        # The link carries the key; only the id is kept.
        m = re.fullmatch(r"/subtitle/(\d+-\d+)\.zip(?:\?.*)?", str(x.get("url") or ""))
        if not m:
            continue
        releases = [r for r in [x.get("release_name"), *(x.get("releases") or [])] if isinstance(r, str)]
        if _machine(x.get("comment"), *releases):
            continue
        out.append(
            {
                "site": "subdl",
                "id": m.group(1),
                "language": str(x.get("language") or "").lower(),
                "release": releases[0] if releases else "",
                "moviehash_match": False,
                "hearing_impaired": bool(x.get("hi")),
                "downloads": None,
                "release_match": release_match(video_name, releases, titles[0] if titles else None),
            }
        )
    return out


# --- commands --------------------------------------------------------------


def _setup_message(config: Path) -> str:
    return "No subtitle site is set up. Ask the user to run this in their own terminal:\n" + opensubtitles._setup_hint(config)


def load_keys(config: Path) -> dict:
    """The credentials file, or nothing when there is none yet. A broken
    file stops the run, as it does in opensubtitles.py."""
    if not opensubtitles._cred_path(config).exists():
        return {}
    return opensubtitles.load_creds(config, need_key=False)


def search(config: Path, video: Path | None, query, imdb, year, languages: str) -> dict:
    creds = load_keys(config)
    if not any(creds.get(KEY_FIELD[s]) for s in SITES):
        raise ApiError(_setup_message(config))
    langs = sorted({x.strip().lower() for x in languages.split(",") if x.strip()})
    video_name = video.stem if video else None
    found, skipped = [], []
    for site in SITES:
        key = creds.get(KEY_FIELD[site])
        if not key:
            skipped.append({"site": site, "reason": "no key"})
            continue
        if site != "opensubtitles" and not (imdb or query):
            skipped.append({"site": site, "reason": "searches by IMDb id or title only"})
            continue
        try:
            if site == "opensubtitles":
                found += from_opensubtitles(config, video, query, imdb, year, langs)
            elif site == "subsource":
                found += subsource_search(key, video_name, query, imdb, year, langs)
            else:
                found += subdl_search(key, video_name, query, imdb, year, langs)
        except (ApiError, ValueError) as e:
            skipped.append({"site": site, "reason": _hide(str(e), key)})
    return {"results": rank(found), "skipped": skipped}


def one_subtitle(raw: bytes, site: str) -> tuple[str, bytes]:
    """The one subtitle file in a site's zip: its name and its bytes."""
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ApiError(f"{NAME[site]} sent a file that is not a zip, so nothing was saved") from None
    subs = [
        i
        for i in z.infolist()
        if not i.is_dir()
        and Path(i.filename).suffix.lower() in SUB_SUFFIXES
        and not i.filename.startswith("__MACOSX/")
        and not Path(i.filename).name.startswith("._")
    ]
    if not subs:
        raise ApiError(f"the {NAME[site]} zip holds no subtitle file, so nothing was saved")
    if len(subs) > 1:
        raise ApiError(f"the {NAME[site]} zip holds {len(subs)} subtitle files (parts or versions), so none was taken")
    with z.open(subs[0]) as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ApiError(f"the subtitle file is larger than {MAX_BYTES // 1_000_000} MB, so it was not saved")
    return Path(subs[0].filename).name, data


def download(config: Path, site: str, sub_id: str, out: Path, cache: Path) -> dict:
    if site not in SITES:
        raise ApiError(f"unknown site {site!r}: one of {', '.join(SITES)}")
    if not re.fullmatch(ID_RE[site], sub_id):
        raise ApiError(f"{sub_id!r} is not a {NAME[site]} subtitle id")
    if site == "opensubtitles":
        return {**opensubtitles.download(config, int(sub_id), out, cache), "site": site}
    cached = cache / f"{CACHE_PREFIX[site]}_{sub_id}.srt"
    out.parent.mkdir(parents=True, exist_ok=True)
    if cached.exists():
        out.write_bytes(cached.read_bytes())
        return {"file": str(out), "site": site, "from_cache": True}
    key = load_keys(config).get(KEY_FIELD[site])
    if not key:
        hint = opensubtitles._setup_hint(config)
        raise ApiError(f"No {NAME[site]} key. Ask the user to run this in their own terminal:\n{hint}")
    if site == "subsource":
        raw = _get(site, f"{SUBSOURCE_API}/subtitles/{sub_id}/download", key, {"x-api-key": key})
    else:
        raw = _get(site, f"{SUBDL_DOWNLOAD}/{sub_id}.zip?" + urllib.parse.urlencode({"api_key": key}), key)
    inside, data = one_subtitle(raw, site)
    cache.mkdir(parents=True, exist_ok=True)
    if Path(inside).suffix.lower() != ".srt":
        src = cached.with_name(f"{cached.stem}.in{Path(inside).suffix.lower()}")
        conv = cached.with_name(f"{cached.stem}.conv.srt")
        try:
            src.write_bytes(data)
            sources.to_srt(src, conv)
            data = conv.read_bytes()
        finally:
            src.unlink(missing_ok=True)
            conv.unlink(missing_ok=True)
    # The cache is trusted from then on, so a run cut off while writing it
    # must leave either the whole file or none.
    tmp = cached.with_name(cached.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, cached)
    out.write_bytes(data)
    return {"file": str(out), "site": site, "from_cache": False, "inside": inside}


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--config", type=result.path, required=True)
    s.add_argument("--video", type=result.path)
    s.add_argument("--query")
    s.add_argument("--imdb")
    s.add_argument("--year", type=int)
    s.add_argument("--languages", required=True)
    d = sub.add_parser("download")
    d.add_argument("--config", type=result.path, required=True)
    d.add_argument("--site", required=True, choices=SITES)
    d.add_argument("--id", required=True)
    d.add_argument("--out", type=result.path, required=True)
    d.add_argument("--cache", type=result.path, required=True)
    result.add_argument(p)
    a = result.parse(p, argv)
    a.config = settings.ensure_for(a.config)
    if a.cmd == "search":
        if not (a.video or a.query or a.imdb):
            raise SystemExit("give --video, --query or --imdb")
        out = search(a.config, a.video, a.query, a.imdb, a.year, a.languages)
    else:
        out = download(a.config, a.site, a.id, a.out, a.cache)
    result.emit(out, a.result)


if __name__ == "__main__":
    main()
