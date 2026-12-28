"""Turkish-only rules for laying out and checking the delivered subtitle,
kept in one place so another target language gets its own module.

From the Netflix Turkish Timed Text Style Guide:

- I.12 line breaks: never start the second line with a postposition or a
  particle that belongs to the word before it ("gibi", "diye", "mi", "de"),
  break before a conjunction rather than after it, and never leave one
  word alone on a line. A break right after a sentence end is always
  fine ("Güzel bir gündü." / "Değil mi?"). "bir" stays with the word after it. Song lines
  keep the song's own line breaks.
- I.22 accents: "hâlâ" (still) and "hala" (aunt), "âşık" (in love) and
  "aşık" (knucklebone) differ only by the circumflex, and the plain
  spelling is the common slip.
- I.13 numbers: measures are written in SI units, unless the unit itself
  matters to the story: "30 fit" is "dokuz metre".

From the TDK spelling rules, for the checks:

- Common spelling slips: "herşey" for "her şey", "sağol" for "sağ ol",
  "bir çok" for "birçok", "yanlız" for "yalnız".
- Name suffixes follow how the name sounds: "Casey'nin", "Ray'in".
- One form of a word with two ("abi" or "ağabey", "celp" or "celpname")
  for the whole film, and the bible's rendering of each term it decided.
"""

from __future__ import annotations

import re

# Words that lean on the word before them: a line must not start with one.
POSTPOSITIONS = {
    "gibi", "diye", "kadar", "için", "ile", "göre", "rağmen", "beri", "dek",
    "değil", "üzere", "karşın", "dolayı", "ötürü", "boyunca", "benzeri",
}  # fmt: skip
PARTICLES = {"de", "da", "ki", "mi", "mı", "mu", "mü"}
# Question particles with a person or tense ending ("misin", "mıydı").
QUESTION_RE = re.compile(r"m[ıiuü](y?[ıiuü]m|s[ıiuü]n|y?[ıiuü]z|s[ıiuü]n[ıiuü]z|d[ıiuü]r|yd[ıiuü]|ym[ıiuü]ş)?")
# Nouns spelled like a question particle with an ending ("müdür", director).
NOT_PARTICLES = {"müdür"}
# A second line may well start with one of these.
CONJUNCTIONS = {"ve", "ama", "fakat", "ancak", "çünkü", "yoksa", "veya", "ya", "hem", "eğer", "yani", "oysa"}

WORD_RE = re.compile(r"[\wçğıöşüÇĞİÖŞÜâîûÂÎÛ]+")
TAG_RE = re.compile(r"<[^>]*>|\{[^}]*\}")
POSSESSIVE_ENDINGS = ("sı", "si", "su", "sü")


def lower(word: str) -> str:
    """Turkish lower case: "I" is "ı" and "İ" is "i"."""
    return word.replace("I", "ı").replace("İ", "i").lower()


# A part number written as an ordinal: "birinci bölüm", "2. bölüm". A title
# card reads "BÖLÜM İKİ".
ORDINAL_PART_RE = re.compile(
    r"(?:\b(?:birinci|ikinci|üçüncü|dördüncü|beşinci|altıncı|yedinci|sekizinci|dokuzuncu|onuncu)|\d+\.)\s*bölüm"
)


def ordinal_part(text: str) -> bool:
    """The text writes a part number as an ordinal ("İKİNCİ BÖLÜM")."""
    return bool(ORDINAL_PART_RE.search(lower(text)))


# The openings that stand for an English "Uh", "Oh" or "Well".
OPENERS = set(
    "a aa aaa ah aha ay e ee eee eh ey eyvah h ha hah haa hay hı hıh hıı hım hımm hmm hm ı ıı ııı ıh işte iyi mm "
    "mmm neyse o of off oh oha oo ooo öf peki pekâlâ pekala şey tamam uf üf vah valla vallahi vay ya yahu yani".split()
)


def opens_with_sound(text: str) -> bool:
    """The text opens with a sound or a word that says what an English
    "Uh", "Oh" or "Well" says ("Şey, ...", "Neyse, ..."). "Neyse ki" is
    "luckily", so it is neither."""
    words = [lower(w) for w in WORD_RE.findall(TAG_RE.sub("", text))[:2]]
    return bool(words) and words[0] in OPENERS and words != ["neyse", "ki"]


def _first_word(text: str) -> str:
    m = WORD_RE.search(TAG_RE.sub("", text))
    return lower(m.group()) if m else ""


def leans_back(word: str) -> bool:
    """The word belongs to the one before it, so no line may start with it."""
    if word in NOT_PARTICLES:
        return False
    return word in POSTPOSITIONS or word in PARTICLES or bool(QUESTION_RE.fullmatch(word))


def starts_with_conjunction(text: str) -> bool:
    return _first_word(text) in CONJUNCTIONS


def bad_break(first: str, second: str) -> str | None:
    """Why breaking a line between `first` and `second` reads badly, or None."""
    first, second = TAG_RE.sub("", first), TAG_RE.sub("", second)
    if "♪" in first + second:
        return None  # a lyric keeps the song's own lines
    if first.rstrip().endswith((".", "!", "?", "…")):
        return None  # a break after a sentence end is always a good one ("Değil mi?")
    if [lower(w) for w in WORD_RE.findall(first)[-1:]] == ["bir"]:
        return 'the first line ends with "bir", which belongs to the line below'
    if leans_back(_first_word(second)):
        return f'the second line starts with "{_first_word(second)}", which belongs to the line above'
    for line in (first, second):
        if len(WORD_RE.findall(line)) == 1:
            return f'"{line.strip()}" stands alone on a line'
    return None


# Plain spellings that are almost always a missing circumflex, with the
# word that was most likely meant.
ACCENT_SLIPS = {
    "hala": 'hâlâ ("still"), unless it means "aunt"',
    "aşık": 'âşık ("in love"), unless it means "knucklebone"',
    "aşığım": "âşığım",
    "aşıksın": "âşıksın",
    "aşığı": "âşığı",
    "aşığın": "âşığın",
}


def accent_slips(text: str) -> list[tuple[str, str]]:
    """Each plain spelling in `text` that probably lacks its circumflex,
    with what was most likely meant."""
    words = WORD_RE.findall(TAG_RE.sub("", text))
    return [(w, ACCENT_SLIPS[lower(w)]) for w in words if lower(w) in ACCENT_SLIPS]


# Spellings the TDK dictionary writes otherwise, which slip into subtitles
# often: words written together that are two ("her şey", "sağ ol"), two
# that are one ("birçok", "hiçbir"), and common misspellings. A pattern
# matches a whole word in lower case and keeps any ending after it
# ("herşeyi" -> "her şeyi").
SPELLING_SLIPS = [
    (re.compile(r"(hiç)?(bir|her)şey(\w*)"), lambda m: f"{m[1] or ''}{m[2]} şey{m[3]}"),
    (re.compile(r"bişey(\w*)"), lambda m: f"bir şey{m[1]}"),
    (re.compile(r"sağol(\w*)"), lambda m: f"sağ ol{m[1]}"),
    (re.compile(r"birarada"), lambda m: "bir arada"),
    (re.compile(r"herzaman"), lambda m: "her zaman"),
    (re.compile(r"hergün"), lambda m: "her gün"),
    (re.compile(r"birdaha"), lambda m: "bir daha"),
    (re.compile(r"birsürü"), lambda m: "bir sürü"),
    (re.compile(r"şuan(da)?"), lambda m: f"şu an{m[1] or ''}"),
    (re.compile(r"yinede"), lambda m: "yine de"),
    (re.compile(r"yada"), lambda m: "ya da"),
    (re.compile(r"yanlız(\w*)"), lambda m: f"yalnız{m[1]}"),
    (re.compile(r"yalnış(\w*)"), lambda m: f"yanlış{m[1]}"),
    (re.compile(r"herkez(\w*)"), lambda m: f"herkes{m[1]}"),
    (re.compile(r"malesef"), lambda m: "maalesef"),
    (re.compile(r"orjinal(\w*)"), lambda m: f"orijinal{m[1]}"),
    (re.compile(r"deyil(\w*)"), lambda m: f"değil{m[1]}"),
    (re.compile(r"pekala"), lambda m: "pekâlâ"),
]
# Two words the TDK writes as one.
JOINED = {("bir", "çok"): "birçok", ("hiç", "bir"): "hiçbir", ("hiç", "biri"): "hiçbiri", ("her", "hangi"): "herhangi",
          ("bir", "kaç"): "birkaç"}  # fmt: skip


def spelling_slips(text: str) -> list[tuple[str, str]]:
    """Each spelling in `text` that the TDK writes otherwise, with the
    TDK form, a capital kept: [("herşey", "her şey"), ("Bir çok", "Birçok")]."""
    plain = TAG_RE.sub("", text)
    out = []
    words = list(WORD_RE.finditer(plain))
    for m in words:
        low = lower(m.group())
        for rx, fix in SPELLING_SLIPS:
            hit = rx.fullmatch(low)
            if hit:
                out.append((m.group(), _same_case(m.group(), fix(hit))))
                break
    for a, b in zip(words, words[1:]):
        pair = (lower(a.group()), lower(b.group()))
        if pair in JOINED and plain[a.end() : b.start()] == " ":
            out.append((f"{a.group()} {b.group()}", _same_case(a.group(), JOINED[pair])))
    return out


def _same_case(found: str, fix: str) -> str:
    """`fix` with a capital first letter when `found` starts with one, so a
    slip that opens a sentence keeps its capital: "Sağol" -> "Sağ ol"."""
    if not found[:1].isupper():
        return fix
    first = "İ" if fix[0] == "i" else fix[0].upper()
    return first + fix[1:]


# --- units -----------------------------------------------------------------

# A number said as a word, or written in digits, before a unit.
NUMBER_RE = re.compile(
    r"\d+|(?:bir|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|yirmi|otuz|kırk|elli|altmış|yetmiş|seksen|doksan|yüz|bin|milyon)"
    r"(?:lerce|larca)?|birkaç|kaç|buçuk|yarım"
)
# Imperial units in Turkish spelling, and the metric unit each one
# becomes. Only after a number: "fit" alone also means "in shape". A
# nautical mile ("56 deniz mili") has "deniz" between the number and the
# unit, so it stays. A unit takes a possessive ("yardası", "galonu"), a
# case after it ("yardasında") and case, plural and "-lik" endings
# ("fitteyiz", "millik"), so a word that merely starts like one ("bir
# yardakçı", "bir libretto", "fitil") is not a measure.
_CASE = r"(?:y?[ıiuüae]|n?[ıiuü]n|[dt][ae]\w*|y?l[ae]|l[ıiuü]k\w*|l[ae]r\w*)"
UNIT_ENDING = rf"(?:s?[ıiuü](?:n{_CASE}|y?l[ae])?|{_CASE})?"
IMPERIAL_UNITS = [
    (re.compile(r"fit" + UNIT_ENDING), "metres (1 fit = 30 cm)"),
    (re.compile(r"inç" + UNIT_ENDING), "cm (1 inç = 2,5 cm)"),
    (re.compile(r"mil" + UNIT_ENDING), "km (1 mil = 1,6 km)"),
    (re.compile(r"libre" + UNIT_ENDING), "kilos (1 libre = 450 g)"),
    (re.compile(r"galon" + UNIT_ENDING), "litres (1 galon = 3,8 l)"),
    (re.compile(r"yarda" + UNIT_ENDING), "metres (1 yarda = 90 cm)"),
]
FAHRENHEIT_RE = re.compile(r"fahrenh(?:eit|ayt)\w*")


def imperial_units(text: str) -> list[tuple[str, str]]:
    """Each measure in `text` left in an imperial unit, with the metric unit
    it becomes: [("30 fit", "metres (1 fit = 30 cm)")]. Netflix Turkish
    style guide I.13: measures are written in SI units."""
    plain = TAG_RE.sub("", text)
    out = []
    words = list(WORD_RE.finditer(plain))

    def is_number(i: int) -> bool:
        return bool(NUMBER_RE.fullmatch(lower(words[i].group())))

    for i in range(1, len(words)):
        a, b = words[i - 1], words[i]
        if not is_number(i - 1) or not plain[a.end() : b.start()].isspace():
            continue
        unit = next((metric for rx, metric in IMPERIAL_UNITS if rx.fullmatch(lower(b.group()))), None)
        if unit is None:
            continue
        # The amount is quoted whole: "Otuz bin fit", not "bin fit".
        j = i - 1
        while j > 0 and is_number(j - 1) and plain[words[j - 1].end() : words[j].start()].isspace():
            j -= 1
        start = words[j].start()
        # A number in digits keeps its separators: "120.000 fit", not "000 fit".
        if words[j].group().isdigit():
            start = re.search(r"[\d.,]*$", plain[: words[j].end()]).start()
        out.append((plain[start : b.end()], unit))
    for m in words:
        if FAHRENHEIT_RE.fullmatch(lower(m.group())):
            out.append((m.group(), "Celsius ((°F − 32) × 5/9; a gap × 5/9)"))
    return out


# --- apostrophe suffixes on names -----------------------------------------

NAME_SUFFIX_RE = re.compile(r"(?<![\w'’])([A-ZÇĞİÖŞÜ][\wçğıöşüâîû]*)['’]([a-zçğıöşüâîû]+)")
VOWELS = set("aeıioöuüâîû")
GENITIVE = {"in", "ın", "un", "ün"}


def ends_in_vowel_sound(name: str) -> bool | None:
    """Whether a name ends in a vowel when said aloud, which decides the
    suffix after its apostrophe: "Casey'nin", "Ray'in". None when the
    spelling cannot tell: a final "e" is silent in "Mike" and said in
    "Ayşe", and a final "h" or "w" may be either."""
    low = lower(name)
    last = low[-1]
    if low == "bey":
        return False  # the title in "Ahmet Bey'in": its "y" is a consonant
    if last == "y":
        # "Casey", "Benny", "Riley" end in an "i" sound; "Ray", "Roy" and
        # "Guy" in a "y" that Turkish hears as a consonant.
        return len(low) < 2 or low[-2] not in "aou"
    if last == "e":
        return True if low.endswith(("ie", "ee")) else None
    if last in "hw":
        return None
    return last in VOWELS


def name_suffix_slips(text: str) -> list[tuple[str, str]]:
    """Each name whose apostrophe suffix does not fit how the name ends
    when said aloud, with the suffix it needs: after a vowel sound a
    suffix that starts with a vowel takes "n" (genitive) or "y"
    ("Casey'in" -> "Casey'nin", "Casey'e" -> "Casey'ye"); after a consonant
    it takes neither ("John'nun" -> "John'un"). Names in capitals (FBI)
    are read letter by letter and left alone."""
    out = []
    for m in NAME_SUFFIX_RE.finditer(TAG_RE.sub("", text)):
        name, suffix = m.group(1), m.group(2)
        if name.isupper():
            continue  # a letter or an acronym, said by its letter names ("D'yi", "FBI'ın")
        vowel = ends_in_vowel_sound(name)
        if vowel and suffix[0] in VOWELS:
            buffer = "n" if suffix[:2] in GENITIVE and suffix[2:] in ("", "ki") else "y"
            out.append((m.group(), f"{name}'{buffer}{suffix}"))
        elif vowel is False and len(suffix) > 1 and suffix[1] in VOWELS:
            if (suffix[0] == "n" and suffix[:3] in {"nin", "nın", "nun", "nün"}) or suffix[0] == "y":
                out.append((m.group(), f"{name}'{suffix[1:]}"))
    return out


# --- one rendering per term ------------------------------------------------

# Words with two accepted spellings or forms that a film should not mix:
# whichever the draft uses most wins, and the others are flagged. Each
# pattern matches a whole word in lower case, endings included.
VARIANT_FAMILIES = [
    {"abi": re.compile(r"abi(?:[mn]|si|ler\w*|y[ei]|nin|ciğim|cim)?"), "ağabey": re.compile(r"ağabey\w*")},
    {"celp": re.compile(r"cel(?:p|bi\w*|be|pler\w*)"), "celpname": re.compile(r"celpname\w*")},
    {"abla": re.compile(r"abla(?:[mn]|sı|lar\w*|y[aı]|nın|cığım|cım)?"), "ablacım": re.compile(r"ablacı(?:m|ğım)")},
]


def family_drift(texts: dict[int, list[str]], bible_text: str = "") -> list[tuple[int, str, str, int]]:
    """Cues that use a less common member of a variant family than the rest
    of the film: (cue, word used, the film's usual form, how many cues use
    that). A member the bible's answers use (`bible_text`) wins whatever
    the counts."""
    bible_words = [lower(w) for w in WORD_RE.findall(bible_text)]
    out = []
    for family in VARIANT_FAMILIES:
        prefer = {m for m, rx in family.items() if any(rx.fullmatch(w) for w in bible_words)}
        used: dict[str, list[int]] = {}
        for n, lines in texts.items():
            words = [lower(w) for w in WORD_RE.findall(TAG_RE.sub("", " ".join(lines)))]
            for member, rx in family.items():
                if any(rx.fullmatch(w) for w in words):
                    used.setdefault(member, []).append(n)
        if len(used) < 2:
            continue
        order = list(family)
        main = max(used, key=lambda k: (k in prefer, len(used[k]), -order.index(k)))
        for member, cues in used.items():
            if member != main:
                out += [(n, member, main, len(used[main])) for n in cues if n not in used[main]]
    return sorted(out)


def stem(word: str) -> str:
    """The part of a Turkish word its endings attach to, loosely: a last
    vowel or a last hard consonant that softens ("celp" -> "celbi") is
    dropped from words of four letters or more."""
    w = lower(word)
    if len(w) >= 5 and w.endswith(("mek", "mak")):
        return w[:-3]  # a verb: "ötmek" -> "öt" ("ötecek", "öttü")
    return w[:-1] if len(w) >= 4 and w[-1] in "pçtkaeıioöuü" else w


# Verbs whose last "t" turns to "d" before a vowel ("gitmek", "gidiyor"),
# and the stems of etmek's compounds ("hissetmek", "hissediyor").
SOFTENING_VERBS = {"git", "tat", "güt", "et"}
SOFTENING_ET_FROM = 5
# Verbs whose "e" turns to "i" before -yor ("demek", "diyor").
NARROWING_VERBS = {"de": "di", "ye": "yi"}


def _verb_stems(word: str) -> list[str]:
    """The other stems a verb's tenses use, for an infinitive: the last "a"
    or "e" dropped before -iyor ("beklemek", "bekliyor") where three
    letters or more are left, so "aramak" does not match "arkada"; "de" and
    "ye" as "di" and "yi"; and a last "t" softened to "d"."""
    w = lower(word)
    if len(w) < 5 or not w.endswith(("mek", "mak")):
        return []
    s = w[:-3]
    out = []
    if s in NARROWING_VERBS:
        out.append(NARROWING_VERBS[s])
    elif s[-1] in "ae" and len(s) - 1 >= 3:
        out.append(s[:-1])
    if s in SOFTENING_VERBS or (len(s) >= SOFTENING_ET_FROM and s.endswith("et")):
        out.append(s[:-1] + "d")
    return out


def _word_stems(word: str) -> list[str]:
    # A verb in its dictionary form matches each of its tenses: the bible
    # gives a repeated line's changing verb so ("gelgit beklemek").
    out = [stem(word), *_verb_stems(word)]
    # The last word of a compound name carries a possessive ending that
    # another ending replaces: "Fener Mahallesi", "Mahallelerinden".
    if len(word) >= 7 and lower(word).endswith(POSSESSIVE_ENDINGS):
        out.append(stem(word[:-2]))
    # A plural answer holds for one of them too: "balıkçı tekneleri", "teknesine".
    out += [s[:-3] for s in out if len(s) >= 6 and s.endswith(("ler", "lar"))]
    return out


def has_rendering(text: str, answer: str, every: bool = False) -> bool:
    """`text` holds a form of `answer`, by the stem of any of its words of
    three letters or more, or with `every` of each of them: "Liman
    Meclisi Başkanı" is no form of "Liman Kurulu Başkanı". An answer with
    no such word ("S ve D") cannot be checked and always passes."""
    wanted = [_word_stems(w) for w in WORD_RE.findall(answer) if len(w) >= 3]
    words = [lower(w) for w in WORD_RE.findall(TAG_RE.sub("", text))]
    found = [any(w.startswith(s) for s in stems for w in words) for stems in wanted]
    return not wanted or (all(found) if every else any(found))


# --- questions ----------------------------------------------------------------

# "değil mi" asks, whatever comes after it.
ISNT_IT_RE = re.compile(r"\bdeğil mi\b")
# A particle followed by "diye" reports a question ("gelir mi diye sordu")
# and is not one.
REPORTED_RE = re.compile(r"\s+diye\b")
# "Otursana.", "Gelsene.": a command a question often becomes in Turkish.
COMMAND_RE = re.compile(r"\w+(?:sana|sene|sanıza|senize)\b")
# Words that end like that command and are not one.
NOT_COMMANDS = {"insana", "masana", "kasana", "hasana"}
WHY_RE = re.compile(r"\b(?:neden|niye|niçin|ne diye)\b")


def asks_with_a_word(text: str) -> bool:
    """The Turkish asks with a word: a question particle (mı, mi, mu, mü
    with their endings, "misin", "mıydı") that no "diye" follows, or
    "değil mi". "Müdür burada." asks nothing."""
    t = lower(TAG_RE.sub("", text))
    if ISNT_IT_RE.search(t):
        return True
    for m in WORD_RE.finditer(t):
        w = m.group()
        if w not in NOT_PARTICLES and QUESTION_RE.fullmatch(w) and not REPORTED_RE.match(t, m.end()):
            return True
    return False


def is_a_suggestion(text: str) -> bool:
    """The Turkish is a friendly command, as a question often becomes
    ("Why don't you sit?" → "Otursana.")."""
    return any(m.group() not in NOT_COMMANDS for m in COMMAND_RE.finditer(lower(TAG_RE.sub("", text))))


def asks_why(text: str) -> bool:
    """The Turkish says "why": neden, niye, niçin, ne diye."""
    return bool(WHY_RE.search(lower(TAG_RE.sub("", text))))
