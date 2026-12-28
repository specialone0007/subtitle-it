"""Checks that keep a film consistent and its sentences whole: split
sentences, one rendering per term, name suffixes, TDK spellings, and the
address check's speaker in two-person scenes."""

import json
from pathlib import Path

import pytest

import assemble
import bible
import prepare
import srt
import turkish

# --- spelling slips --------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "slips"),
    [
        ("Herşeyi biliyorum.", [("Herşeyi", "Her şeyi")]),
        ("Sağol, dostum.", [("Sağol", "Sağ ol")]),
        ("Hiçbirşey yok.", [("Hiçbirşey", "Hiçbir şey")]),
        ("Yine de geldim, yinede gelirim.", [("yinede", "yine de")]),
        ("Bir çok insan geldi.", [("Bir çok", "Birçok")]),
        ("Hiç bir şey demedi.", [("Hiç bir", "Hiçbir")]),
        ("Yanlız kaldım.", [("Yanlız", "Yalnız")]),
        ("<i>Şuanda buradayım.</i>", [("Şuanda", "Şu anda")]),
        ("Her şey yolunda, sağ ol.", []),
        ("Birçok kez, hiçbir zaman.", []),
        ("Bir, çok uzak.", []),
    ],
)
def test_spelling_slips(text, slips):
    assert turkish.spelling_slips(text) == slips


# --- imperial units --------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Otuz fit.", ["Otuz fit"]),
        ("Houston, 120.000 fitteyiz.", ["120.000 fitteyiz"]),
        ("Saatte 20 millik bir hız.", ["20 millik"]),
        ("<i>bir iki inç gömülmüş.</i>", ["bir iki inç"]),
        ("Otuz bin fit.", ["Otuz bin fit"]),  # the amount is quoted whole
        ("Elli libre ve düşüyor.", ["Elli libre"]),
        ("On galon benzin, yüz yarda ileride.", ["On galon", "yüz yarda"]),
        ("Isı 3.000 derece Fahrenheit'a çıkacak.", ["Fahrenheit"]),
        ("Ay'a uzaklığınız 56 deniz mili.", []),  # nautical miles stay
        ("İki milyon dolar, bir milyar insan.", []),
        ("Fit kalmak için koşuyor.", []),  # "fit" with no number: in shape
        ("Sen bir yardakçısın.", []),  # a word that only starts like a unit
        ("Bir libretto yazdı.", []),
        ("İki fitil, bir milim, on milli.", []),
        ("Son 20 yardası kaldı, on yardasında durdu.", ["20 yardası", "on yardasında"]),
        ("Beş libresi gitti, iki galonunu içti.", ["Beş libresi", "iki galonunu"]),
        ("Otuz fitini, üç milini geçti.", ["Otuz fitini", "üç milini"]),
        ("İki galonluk bidon, beş yardadan, üç inçten.", ["İki galonluk", "beş yardadan", "üç inçten"]),
        ("Dokuz metre, yirmi kilo, 35 derece.", []),
    ],
)
def test_imperial_units(text, found):
    assert [f for f, _ in turkish.imperial_units(text)] == found


# --- name suffixes ---------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "slips"),
    [
        ("Casey'in kitapları.", [("Casey'in", "Casey'nin")]),
        ("Casey'e söyle.", [("Casey'e", "Casey'ye")]),
        ("Riley'in arabası.", [("Riley'in", "Riley'nin")]),
        ("John'nun evi.", [("John'nun", "John'un")]),
        ("Ray'yi gördüm.", [("Ray'yi", "Ray'i")]),
        ("Casey'nin kitapları, Casey'ye söyle.", []),
        ("Ray'in evi, John'un arabası.", []),
        ("Sophie'nin abisi.", []),
        ("Mike'ın arabası.", []),  # a final "e" may be silent: left alone
        ("FBI'ın adamı, D'yi bul.", []),  # letters and acronyms
        ("Casey'ninki burada.", []),
        ("Ahmet Bey'in evi, Benny Bey'e söyle.", []),  # the title "Bey" ends in a consonant
    ],
)
def test_name_suffix_slips(text, slips):
    assert turkish.name_suffix_slips(text) == slips


def test_ends_in_vowel_sound():
    assert turkish.ends_in_vowel_sound("Casey") and turkish.ends_in_vowel_sound("Sophie")
    assert turkish.ends_in_vowel_sound("Ayla")
    assert turkish.ends_in_vowel_sound("Ray") is False and turkish.ends_in_vowel_sound("John") is False
    assert turkish.ends_in_vowel_sound("Mike") is None and turkish.ends_in_vowel_sound("Hugh") is None


# --- one rendering per term ------------------------------------------------


def test_family_drift_flags_the_less_used_form():
    texts = {1: ["Abim geldi."], 2: ["Abi, dur!"], 3: ["Ağabeyin nerede?"], 4: ["Celbi aldım."], 5: ["Celpnameyi getir."]}
    got = turkish.family_drift(texts)
    # abi wins on count; celp and celpname tie, and the first listed wins.
    assert got == [(3, "ağabey", "abi", 2), (5, "celpname", "celp", 1)]


def test_family_drift_follows_the_bible_over_the_count():
    texts = {1: ["Abim geldi."], 2: ["Abi, dur!"], 3: ["Ağabeyin nerede?"]}
    assert turkish.family_drift(texts, bible_text="ağabey") == [(1, "abi", "ağabey", 1), (2, "abi", "ağabey", 1)]


def test_family_drift_is_quiet_with_one_form():
    assert turkish.family_drift({1: ["Abim geldi."], 2: ["Abiler burada."]}) == []


@pytest.mark.parametrize(
    ("text", "answer", "found"),
    [
        ("Celbi aldın mı?", "celp", True),
        ("Horoz gibi öttü.", "ötmek", True),
        ("Giriş kaydına gel.", "giriş kaydı", True),
        ("Celpname geldi.", "celp", True),
        ("Kâğıdı aldın mı?", "celp", False),
        ("Her şey yolunda.", "S ve D", True),  # no word to look for
        # The last word of a compound name loses its possessive ending to another one.
        ("Fener Mahallesi'nde oturuyor.", "Mahallesi", True),
        ("Bu mahallelerin hepsi boş.", "Mahallesi", True),
        ("Kasaba boş.", "Mahallesi", False),
    ],
)
def test_has_rendering(text, answer, found):
    assert turkish.has_rendering(text, answer) is found


def term_decisions(*decisions: dict) -> dict:
    return {"characters": [{"name": "Benny", "aliases": ["BENNY"]}], "decisions": list(decisions)}


def term(id: str, question: str, answer: str, kind: str = "term") -> dict:
    return {"id": id, "kind": kind, "question": question, "answer": answer, "evidence": [1], "confidence": "sure"}


def test_term_renderings_read_quoted_terms_and_skip_scene_answers(tmp_path: Path):
    data = term_decisions(
        term("term:subpoena", 'Turkish for "subpoena"?', "celp"),
        term("term:rooster", 'Turkish for "rooster" / "crow"?', "horoz / ötmek"),
        term("term:bridge", 'Turkish for "bridge"?', "köprüüstü for the ship; briç for the cards"),
        term("term:check-in", 'Turkish for "check-in"?', "giriş kaydı (sabah)"),
        term("name:father", 'How is "Father" said?', "Peder", kind="name"),
    )
    (tmp_path / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    assert bible.term_renderings(tmp_path) == {
        "subpoena": {"celp"},
        "rooster": {"horoz"},
        "crow": {"ötmek"},
        "check-in": {"giriş kaydı"},
    }


def test_term_renderings_join_the_senses_of_one_word_with_or_without_an_article(tmp_path: Path):
    data = term_decisions(
        term("term:bridge-ship", 'Turkish for "bridge" when it is where the captain stands?', "köprüüstü"),
        term("term:bridge-cards", 'Turkish for "the bridge" when it is the card game?', "briç"),
        term("term:hold", 'Turkish for "the hold" of a ship?', "ambar"),
    )
    (tmp_path / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    assert bible.term_renderings(tmp_path) == {
        "bridge": {"köprüüstü", "briç"},
        "the bridge": {"köprüüstü", "briç"},
        # Only the quoted form is looked for: "hold on" is not the ship's hold.
        "the hold": {"ambar"},
    }


@pytest.mark.parametrize(
    ("answer", "rendering", "exceptions"),
    [
        ("celp", "celp", set()),
        ("muhbir; 1290 keeps the pun", "muhbir", {1290}),
        ("Kaptan (the boat's name at cue 8 stays Skipper)", "Kaptan", {8}),
        # A ";" inside parentheses belongs to the note.
        ('ağ (güvertedeki ağ; "deck net": güverte ağı)', "ağ", set()),
        ("fener (lighthouse keeper: fener bekçisi)", "fener", set()),
        # A comma tail that says the word is kept is a note too.
        ("Harbour Watch, unchanged", "Harbour Watch", set()),
        ("Liman / Rıhtım, kept as is (pun at 527)", "Liman / Rıhtım", {527}),
        ("Pier Nine, not translated", "Pier Nine", set()),
        # A comma inside the Turkish stays part of it.
        ("Merhaba, yabancı", "Merhaba, yabancı", set()),
        ("Bay Arden, Bayan Cole", "Bay Arden, Bayan Cole", set()),
    ],
)
def test_rendering_and_exceptions_read_the_notes_apart(answer, rendering, exceptions):
    assert bible._rendering_and_exceptions(answer) == (rendering, exceptions)


def scoped(id: str, question: str, answer: str, evidence: list[int], **extra) -> dict:
    return {**term(id, question, answer), "evidence": evidence, **extra}


def rules_by_term(tmp_path: Path, *decisions: dict) -> dict[str, dict]:
    (tmp_path / "decisions.json").write_text(json.dumps(term_decisions(*decisions)), encoding="utf-8")
    return {r["term"]: r for r in bible.term_rules(tmp_path)}


def test_term_rules_take_the_cues_a_decision_applies_to(tmp_path: Path):
    got = rules_by_term(
        tmp_path,
        scoped("term:minutes", 'Turkish for "minutes"?', "tutanak", [5], applies_to=[5, "40-42"]),
        scoped("term:subpoena", 'Turkish for "subpoena" (the court paper)?', "celp", [3], applies_to="film"),
    )
    assert got["minutes"]["cues"] == {5, 40, 41, 42}
    # "film" wins over a question that names a sense.
    assert got["subpoena"]["cues"] is None


def test_term_rules_without_applies_to_keep_one_sense_to_its_evidence(tmp_path: Path):
    got = rules_by_term(
        tmp_path,
        scoped("term:minutes", 'Turkish for "minutes" (of the meeting)?', "tutanak", [506, 508]),
        scoped("term:rat", 'Turkish for "rat" when it is slang for an informer?', "muhbir; 1290 keeps the pun", [221, 1290]),
        scoped("term:rattled", 'Turkish for "rattled" in "You were completely rattled!"?', "allak bullak", [73]),
        scoped("term:watch", 'Turkish for "the watch"?', "nöbet", [30]),
        scoped("term:board", 'Turkish for "Harbour Safety Board" (the meetings)?', "Liman Güvenlik Kurulu", [9]),
    )
    assert got["minutes"]["cues"] == {506, 508}
    assert (got["rat"]["cues"], got["rat"]["except"]) == ({221, 1290}, {1290})
    # A quoted example line is no name: the decision still covers one sense.
    assert got["rattled"]["cues"] == {73}
    assert got["the watch"]["cues"] is None
    # A name holds for the whole film, whatever the question adds.
    assert got["harbour safety board"]["cues"] is None


def test_term_rules_pair_an_answer_that_maps_its_terms_by_their_labels(tmp_path: Path):
    # As in one test film: "sir" got the "ma'am" answer as its Turkish, and
    # "Miss" got "Mr. = Bay", so every cue that said them was warned.
    rules_by_term(
        tmp_path,
        # Name decisions reach the check through check_rules only.
        scoped(
            "name:address", 'How are "ma\'am" and "sir" rendered?', "ma'am = hanımefendi; sir = beyefendi", [3, 9], kind="name"
        ),
        # A map by other words pairs no term.
        scoped("term:half", 'Turkish for "my sister" and "half sister"?', "kız kardeşim -> üvey kardeşi", [4]),
        # A map in a note leaves the rendering itself to check.
        scoped("term:dance", 'Turkish for "dance"?', 'dans ("see you at the dance" = görüşürüz)', [5]),
        scoped("name:title", 'How is "Captain" rendered?', "Kaptan", [6], kind="name"),
    )
    got = {r["term"]: r["renderings"] for r in bible.check_rules(tmp_path)}
    assert got == {"ma'am": {"hanımefendi"}, "sir": {"beyefendi"}, "dance": {"dans"}, "captain": {"Kaptan"}}


@pytest.mark.parametrize(
    ("question", "answer", "renderings"),
    [
        # Both terms used to get the whole first label to find.
        (
            'Turkish for "lamplighter" / "lamplighting"?',
            "lamplighter: fenerci; lamplighting: fenercilik",
            {"lamplighter": "fenerci", "lamplighting": "fenercilik"},
        ),
        # A note that gives a term its own Turkish wins over the main one.
        (
            'Turkish for "guide dog" / "lead dog"?',
            'rehber köpek; "lead dog" → "lider köpek"',
            {"guide dog": "rehber köpek", "lead dog": "lider köpek"},
        ),
        (
            'Turkish for "skipper" / "old salt"?',
            'kaptan (insult "old salt" = "deniz kurdu")',
            {"skipper": "kaptan", "old salt": "deniz kurdu"},
        ),
        # Quoted Turkish runs to its closing quote; a note in it is dropped.
        (
            'Turkish for "tide" / "Turn, tide"?',
            'gelgit ("Turn, tide" = "Dön, ey gelgit")',
            {"tide": "gelgit", "turn, tide": "Dön, ey gelgit"},
        ),
        ('Turkish for "kid sister"?', '"kid sister" -> "küçük kardeş(im)"', {"kid sister": "küçük kardeş"}),
        # Each " / " alternative of a label is a rendering of its own.
        ('Turkish for "lamplighter"?', "lamplighter: fenerci / lambacı", {"lamplighter": {"fenerci", "lambacı"}}),
        # A label inside a longer phrase or a quoted line is not the term's.
        ('Turkish for "pier"?', "iskele (old pier: eski iskele)", {"pier": "iskele"}),
        ('Turkish for "God"?', 'Tanrı ("Oh, God" → "Tanrım")', {"god": "Tanrı"}),
        # A label followed by an English note gives nothing; the rest stand.
        ('Turkish for "Mr." / "Miss"?', "Mr. = Bay; Miss = Matmazel before a surname", {"mr.": "Bay"}),
        # A map that opens with other words pairs nothing.
        ('Turkish for "mate" / "champ"?', "To Ann: mate = dostum, champ = şampiyon", {}),
    ],
)
def test_term_rules_take_each_terms_own_label(tmp_path: Path, question: str, answer: str, renderings: dict):
    got = rules_by_term(tmp_path, scoped("term:x", question, answer, [5]))
    assert {t: r["renderings"] for t, r in got.items()} == {t: r if isinstance(r, set) else {r} for t, r in renderings.items()}


def test_term_rules_keep_a_pair_decision_to_its_evidence(tmp_path: Path):
    got = rules_by_term(
        tmp_path,
        scoped(
            "term:sisters",
            'Ann and Bea: who is older, and what does Bea call her "big sister" (and "Ann")?',
            "abla; Ann is older",
            [36, 45],
        ),
        scoped("term:brothers", 'Turkish for "brother"?', "kardeş", [7]),
    )
    assert got["ann"]["cues"] == got["big sister"]["cues"] == {36, 45}
    assert got["ann"]["renderings"] == {"abla"}
    # A decision on the bare family word still holds for the whole film.
    assert got["brother"]["cues"] is None


@pytest.mark.parametrize("value", ["scene", [], ["10-5"], ["a-b"], [0], [True], {"from": 1}])
def test_a_bad_applies_to_is_refused(value):
    d = {**term("term:x", 'Turkish for "x"?', "y"), "applies_to": value}
    assert any("applies_to" in p for p in bible.check_decision(d, "decisions.json term:x"))


@pytest.mark.parametrize("value", ["film", [3], ["3-9", 12]])
def test_a_good_applies_to_passes(value):
    d = {**term("term:x", 'Turkish for "x"?', "y"), "applies_to": value}
    assert not any("applies_to" in p for p in bible.check_decision(d, "decisions.json term:x"))


def test_check_follows_the_cues_each_sense_covers(tmp_path: Path):
    english = ["Read me the minutes.", "Give me five minutes.", "He's a rat.", "Feed the rat.", "A rat for a rat!"]
    tr = ["Bana süreyi oku.", "Bana beş dakika ver.", "O bir ispiyoncu.", "Hayvanı besle.", "Sıçana sıçan!"]
    w = make_work(tmp_path, english, tr)
    data = term_decisions(
        scoped("term:minutes", 'Turkish for "minutes" (of the meeting)?', "tutanak", [1]),
        scoped("term:rat-animal", 'Turkish for "rat" when it means the animal?', "sıçan", [4]),
        scoped("term:rat-informer", 'Turkish for "rat" when it means an informer?', "muhbir; 5 keeps the pun", [3, 5]),
    )
    (w / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    # Cue 2's "minutes" is time, outside the meeting sense; cue 5 is exempt.
    assert sorted(warned(w, "term rendering")) == [1, 3, 4]


def test_check_holds_a_name_the_bible_keeps_to_it_wherever_the_source_says_it(tmp_path: Path):
    english = [
        "Whatever you say, Rook.",  # 1: a translated name
        "Rook, wait!",  # 2: called out at the start: the name
        "It's Rook's car.",  # 3: kept, with a suffix
        "He moved a rook on the board.",  # 4: not the name
        '"Rook takes the pawn, he said.',  # 5: a word that starts a sentence
        "Ask Jo.",  # 6: a name too short to check
    ]
    tr = [
        "Sen ne dersen Kale.",
        "Kale, bekle!",
        "Rook'un arabası.",
        "Tahtada bir kale oynattı.",
        "Kale piyonu alır, dedi.",
        "Joe'ya sor.",
    ]
    w = make_work(tmp_path, english, tr)
    data = term_decisions(
        term("name:rook", 'Is the nickname "Rook" kept in English?', "Rook", kind="name"),
        term("name:jo", 'How is "Jo" rendered?', "Jo", kind="name"),
    )
    (w / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    assert sorted(warned(w, "term rendering")) == [1, 2]


def test_check_finds_a_term_in_the_next_cue_of_a_sentence_that_runs_on(tmp_path: Path):
    # Turkish puts the verb last, so the term may move to the next cue.
    english = ["They will serve you a subpoena", "before the ferry leaves.", "Another subpoena."]
    tr = ["Vapur kalkmadan önce", "sana celp tebliğ edecekler.", "Bir kâğıt daha."]
    w = make_work(tmp_path, english, tr)
    data = term_decisions(term("term:subpoena", 'Turkish for "subpoena"?', "celp"))
    (w / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    assert sorted(warned(w, "term rendering")) == [3]


def family_bible() -> dict:
    return term_decisions(
        term("term:sam-paul", 'Sam\'s brother Paul: is he his "abi" (older) or "kardeş" (younger)?', "abi (Paul is older)"),
        term("term:paul-sam", 'What does Paul call Sam, his "kid brother"?', "kardeş"),
        term("term:brothers", 'Turkish for "brother"?', "kardeş"),
    )


def test_a_family_word_takes_every_rendering_the_pair_decisions_give(tmp_path: Path):
    (tmp_path / "decisions.json").write_text(json.dumps(family_bible()), encoding="utf-8")
    got = bible.term_renderings(tmp_path)
    # The Turkish choices a family question quotes are no source terms.
    assert "abi" not in got and "kardeş" not in got
    assert got["brother"] == {"kardeş", "abi"} and got["kid brother"] == {"kardeş"}
    assert bible.term_conflicts(family_bible()) == [
        {"id": "term:brothers", "term": "brother", "answer": "kardeş", "family_words": ["abi", "kardeş"]}
    ]


def test_a_brothers_kardes_is_no_rendering_of_sister(tmp_path: Path):
    data = term_decisions(
        term("term:paul-sam", 'What does Paul call Sam, his younger brother: "abi" or "kardeş"?', "kardeş"),
        term("term:sisters", 'Turkish for "Sister" (the nuns at the school)?', "Rahibe"),
    )
    (tmp_path / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    assert bible.family_words(data) == {"brother": {"kardeş"}}
    assert bible.term_conflicts(data) == []
    assert bible.term_renderings(tmp_path) == {"sister": {"Rahibe"}}


def test_hala_meaning_still_is_no_family_word(tmp_path: Path):
    english = ["The deal is still on."]
    w = make_work(tmp_path, english, ["Anlaşma hala geçerli."])
    data = term_decisions(term("term:deal", 'Turkish for "the deal is still on"?', "anlaşma hala geçerli"))
    (w / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    (w / "glossary.json").write_text(json.dumps({"hâlâ": ["hala"]}), encoding="utf-8")
    assert bible.family_words(data) == {}
    assert warned(w, "term variant") == {1: "'hala' used; glossary says 'hâlâ'"}


def test_check_follows_the_family_word_over_a_generic_term_and_glossary(tmp_path: Path):
    english = ["My brother is a clever man.", "Your brother is here!", "Brother, wait."]
    w = make_work(tmp_path, english, ["Abim zeki bir adamdır.", "Kardeşin burada!", "Dostum, bekle."])
    (w / "decisions.json").write_text(json.dumps(family_bible()), encoding="utf-8")
    (w / "glossary.json").write_text(json.dumps({"kardeş": ["abi"]}), encoding="utf-8")
    # Cue 1 says "abi", as the pair's decision gives: no warning, from the
    # term check or the glossary. Cue 3 has no family word at all.
    assert sorted(warned(w, "term rendering")) == [3]
    assert warned(w, "term variant") == {}


def test_a_family_bible_without_a_generic_term_still_checks_nothing_else(tmp_path: Path):
    data = term_decisions(term("term:sam-paul", 'Sam\'s brother Paul: "abi" or "kardeş"?', "abi"))
    (tmp_path / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    assert bible.term_renderings(tmp_path) == {} and bible.term_conflicts(data) == []


def test_a_source_term_spelt_like_a_turkish_family_word_stays_a_term(tmp_path: Path):
    # "Nine" is a Turkish grandmother word, but a question naming no English
    # family word quotes it as the source term.
    data = term_decisions(term("term:nine", 'Turkish for "Nine"?', "Dokuz"))
    (tmp_path / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    assert bible.term_renderings(tmp_path) == {"nine": {"Dokuz"}}


# --- a work folder for run_checks ------------------------------------------


def make_work(tmp_path: Path, english: list[str], turkish_lines: list[str]) -> Path:
    blocks = []
    for i, en in enumerate(english, 1):
        s = (i - 1) * 3
        blocks.append(f"{i}\n00:00:{s:02d},000 --> 00:00:{s + 2:02d},500\n{en}\n")
    src = tmp_path / "film.en.srt"
    src.write_text("\n".join(blocks), encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, src, None, None)
    (w / "out").mkdir(exist_ok=True)
    tr = "".join(f"{i}\n{t}\n\n" for i, t in enumerate(turkish_lines, 1))
    (w / "out" / "tr_01.txt").write_text(tr, encoding="utf-8")
    return w


def warned(w: Path, kind: str) -> dict[int, str]:
    return {x["cue"]: x["detail"] for x in assemble.run_checks(w)["warnings"] if x["check"] == kind}


def test_check_warns_on_spelling_and_name_suffix(tmp_path: Path):
    w = make_work(tmp_path, ["Thanks, I know everything.", "Casey's keys."], ["Sağol, herşeyi biliyorum.", "Casey'in anahtarı."])
    assert sorted(warned(w, "spelling")) == [1] and "her şeyi" in warned(w, "spelling")[1]
    assert warned(w, "name suffix") == {2: '"Casey\'in": the name ends in another sound when said; write "Casey\'nin"'}


def test_check_warns_on_an_imperial_unit(tmp_path: Path):
    w = make_work(tmp_path, ["The wall is ten feet high.", "Ten metres."], ["Duvar on fit yüksekliğinde.", "On metre."])
    assert warned(w, "imperial unit") == {1: 'use metres (1 fit = 30 cm), unless the unit matters: "on fit"'}


def test_an_imperial_unit_note_fits_a_part_file(tmp_path: Path):
    # A part file shows "imperial unit: <note>" cut at NOTE_CHARS: the
    # reviewer must see it whole.
    lines = ["Isı 3.000 derece Fahrenheit'a çıkacak.", "Houston, yüz yirmi bin fitteyiz.", "Bir iki inç."]
    w = make_work(tmp_path, ["Line one.", "Line two.", "Line three."], lines)
    notes = warned(w, "imperial unit")
    assert sorted(notes) == [1, 2, 3]
    assert all(len(f"imperial unit: {n}") <= assemble.NOTE_CHARS for n in notes.values()), notes


def test_check_warns_when_a_term_lacks_the_bible_rendering_and_on_drift(tmp_path: Path):
    english = ["You got a subpoena.", "Subpoenas again?", "My brother is here.", "Where's your brother?", "Brother, wait."]
    tr = ["Sana celp geldi.", "Yine mi kâğıt?", "Abim burada.", "Ağabeyin nerede?", "Abi, bekle."]
    w = make_work(tmp_path, english, tr)
    data = term_decisions(term("term:subpoena", 'Turkish for "subpoena"?', "celp"))
    (w / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    assert sorted(warned(w, "term rendering")) == [2]
    assert warned(w, "term drift") == {4: "'ağabey' here, 'abi' in 2 other cues: use one form for the whole film"}


# --- a line said again ----------------------------------------------------


def test_check_warns_when_a_repeated_line_is_said_another_way(tmp_path: Path):
    english = ["Call the ship's doctor.", "Hello there.", "<i>Call the ship's doctor.</i>"]
    tr = ["Gemi tabibini çağırın.", "Merhaba.", "<i>Gemi doktorunu çağırın.</i>"]
    w = make_work(tmp_path, english, tr)
    got = warned(w, "repeat drift")
    # One wording to match, the earliest on a tie, and only the other cue
    # is named: two reviewers told to match each other could swap.
    # The Turkish to match comes first: the note is cut for the reviewer.
    assert list(got) == [3]
    assert got[3].startswith('"Gemi tabibini çağırın." at cue 1: same source line, say it this way here too')


def test_repeat_drift_names_the_cues_off_the_wording_most_cues_use(tmp_path: Path):
    english = ["Home before the tide.", "Heave.", "Home before the tide.", "Haul.", "Home before the tide."]
    tr = ["Gelgitten önce eve.", "Asıl.", "Sular çekilmeden eve.", "Çekin.", "Sular çekilmeden eve."]
    w = make_work(tmp_path, english, tr)
    got = warned(w, "repeat drift")
    assert list(got) == [1] and got[1].startswith('"Sular çekilmeden eve." at cue 3')


def test_repeat_drift_is_quiet_on_the_same_words_and_one_word_lines(tmp_path: Path):
    english = ["No, no, no.", "Before the tide.", "No!", "Wait.", "<i>Before the tide.</i>", "No more! No more!", "No more."]
    tr = ["Hayır, hayır.", "Gelgitten önce.", "Hayır!", "Dur.", "<i>gelgitten önce...</i>", "Yeter! Yeter!", "Yeter."]
    w = make_work(tmp_path, english, tr)
    # One word said again ("No"), and the same words with other case,
    # punctuation, italics or a word said twice, are not drift.
    assert warned(w, "repeat drift") == {}


def test_repeat_drift_keeps_apart_a_line_that_runs_on(tmp_path: Path):
    # "Past the lighthouse" that goes on into the next cue is another sentence.
    english = ["Past the lighthouse.", "Hold the course.", "Past the lighthouse", "you reach the pier."]
    tr = ["Feneri geç.", "Rotayı koru.", "Feneri geçince", "iskeleye varırsın."]
    w = make_work(tmp_path, english, tr)
    assert warned(w, "repeat drift") == {}


# --- bible terms on every cue ----------------------------------------------


@pytest.mark.parametrize(
    ("text", "answer", "found"),
    [
        ("Sayın Liman Meclisi Başkanı", "Sayın Liman Kurulu Başkanı", False),
        ("Sayın Liman Kurulu Başkanına sorayım.", "Sayın Liman Kurulu Başkanı", True),
        # A plural rendering holds for one of them, with any ending.
        ("Birden fazla balıkçı teknesine binen ekipler.", "balıkçı tekneleri", True),
        ("Balıkçı gemisine binen ekipler.", "balıkçı tekneleri", False),
        ("Kıyı ötesi HSB'yi kısarsak", "kıyı ötesi HSB", True),
        ("Açık denizdeki HSB'yi kısarsak", "kıyı ötesi HSB", False),
        # A verb in its dictionary form holds for each of its tenses, the
        # sound changes of -iyor and of a softened "t" included.
        ("Gelgit bekliyor.", "gelgit beklemek", True),
        ("Gelgit beklemedi.", "gelgit beklemek", True),
        ("Eve gidiyor.", "eve gitmek", True),
        ("Bunu hissediyorum.", "bunu hissetmek", True),
        ("Hep böyle diyor.", "böyle demek", True),
        ("Balık yiyor.", "balık yemek", True),
        ("Taşı atıyor.", "taşı atmak", True),
        ("Gelgit gidiyor.", "gelgit beklemek", False),
        # Never a stem so short that other words start with it: "ar" would
        # match "arkada".
        ("Arkadaşını arkada bıraktı.", "arkadaşını aramak", False),
    ],
)
def test_has_rendering_with_every_word(text, answer, found):
    assert turkish.has_rendering(text, answer, every=True) is found


BIBLE = """# Film (2026), original language: English
## World and register
- Harbour words: "witness" → "tanık"; "blockade" (5) → "abluka".
## Glossary
- "offshore HSB" → "açık deniz HSB"; "Code 4" (3) → "Gemi demirledi. Kaptan bekliyor."
## Slang and idioms
- "tab" → "hesap"
## Titles and names
- "Madam Board Chair" → "Sayın Liman Kurulu Başkanı"
## Tone notes
- Repeated lines take identical Turkish: the video (1-2, 7-8); "Who does this?" (3, 9).
- "kerosene" → "gazyağı"
"""


def test_check_rules_add_name_decisions_and_the_bibles_own_renderings(tmp_path: Path):
    (tmp_path / "bible.md").write_text(BIBLE, encoding="utf-8")
    data = term_decisions(
        scoped("term:offshore", 'Turkish for "offshore HSB"?', "kıyı ötesi HSB", [4], applies_to="film"),
        scoped("name:deputy", 'How is the rank "Deputy" rendered?', "Şerif Yardımcısı", [1, 2], kind="name"),
    )
    (tmp_path / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    got = {r["term"]: r for r in bible.check_rules(tmp_path)}
    # A name decision holds on the cues it cites: "her deputy" elsewhere is another sense.
    assert got["deputy"]["cues"] == {1, 2} and got["deputy"]["renderings"] == {"Şerif Yardımcısı"}
    # The decision wins over the bible's text for the same term.
    assert got["offshore hsb"]["renderings"] == {"kıyı ötesi HSB"}
    assert got["blockade"]["cues"] == {5} and got["blockade"]["renderings"] == {"abluka"}
    assert got["witness"]["cues"] is None
    assert got["madam board chair"]["renderings"] == {"Sayın Liman Kurulu Başkanı"}
    # Slang, tone notes and a scene's whole line are no terms to look for.
    assert not {"tab", "kerosene", "code 4"} & set(got)
    # The term listing the family-word check reads stays as it was.
    assert "deputy" not in bible.term_renderings(tmp_path)


def test_check_rules_let_one_decision_take_either_form_of_a_word(tmp_path: Path):
    data = term_decisions(term("term:reload", 'Turkish for "reload" / "reloads"?', "yeniden yükleme / yeniden yüklemek"))
    (tmp_path / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    got = {r["term"]: r["renderings"] for r in bible.check_rules(tmp_path)}
    assert got["reload"] == got["reloads"] == {"yeniden yükleme", "yeniden yüklemek"}


def test_check_rules_keep_a_one_word_title_with_no_cues_out(tmp_path: Path):
    extra = '## Titles and names\n- "Father" → "Peder"; "Sir" (4) → "Efendim"; "Mr. Chairman" → "Sayın Başkan"\n'
    (tmp_path / "bible.md").write_text(extra, encoding="utf-8")
    got = {r["term"]: r["cues"] for r in bible.check_rules(tmp_path)}
    # "Father" may be a dad on another cue; a title with cues or of two words holds.
    assert got == {"sir": {4}, "mr. chairman": None}


def test_check_rules_keep_bible_terms_that_start_alike_apart(tmp_path: Path):
    extra = '## Glossary\n- "pit" → "çukur"; "pitch" → "sunum"; "witness" → "tanık"; "witness stand" → "tanık kürsüsü"\n'
    (tmp_path / "bible.md").write_text(extra, encoding="utf-8")
    got = {r["term"]: r["renderings"] for r in bible.check_rules(tmp_path)}
    assert got["pitch"] == {"sunum"} and got["pit"] == {"çukur"}
    assert got["witness stand"] == {"tanık kürsüsü"}


def test_check_flags_a_bible_term_on_every_cue_that_says_it(tmp_path: Path):
    english = [
        "I'm Deputy Hartley.",
        "And this is Deputy Lund.",
        "Madam Board Chair.",
        "My station chief and her deputy.",
        "Blockade or no blockade.",
        "Madam Board Chair, thank you.",
    ]
    tr = [
        "Ben polis memuru Hartley.",
        "Bu da Şerif Yardımcısı Lund.",
        "Sayın Liman Meclisi Başkanı.",
        "İstasyon şefim ve yardımcısı.",
        "Kuşatma olsun ya da olmasın.",
        "Sayın Liman Kurulu Başkanı, teşekkürler.",
    ]
    w = make_work(tmp_path, english, tr)
    (w / "bible.md").write_text(BIBLE, encoding="utf-8")
    data = term_decisions(scoped("name:deputy", 'How is the rank "Deputy" rendered?', "Şerif Yardımcısı", [1, 2], kind="name"))
    (w / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    got = warned(w, "term rendering")
    # Cue 4's "her deputy" is not the rank; cue 6 has every word of the rendering.
    assert sorted(got) == [1, 3, 5]
    assert got[5] == "'blockade' is 'abluka' in the bible; this cue has no form of it"


# --- a line the bible says is said word for word ---------------------------


def test_same_word_groups_read_each_item_of_a_bible_line(tmp_path: Path):
    extra = '- "Sort of" (12, 14) → "Sayılır" both times; "Softie" (20) → "korkak"\n'
    (tmp_path / "bible.md").write_text(BIBLE + extra, encoding="utf-8")
    assert bible.same_word_groups(tmp_path) == [{1, 2, 7, 8}, {3, 9}, {12, 14}]


def test_same_word_groups_skip_looser_words(tmp_path: Path):
    # An address note over a long range is no repeated line.
    note = "## sen / siz\n- Joe says sen to Mara every time they are alone (410-800); same way at 900-950\n"
    (tmp_path / "bible.md").write_text(note, encoding="utf-8")
    assert bible.same_word_groups(tmp_path) == []


def test_a_semicolon_inside_brackets_parts_two_places_of_one_line(tmp_path: Path):
    # One note, three lines; each bracket holds the places of one of them.
    note = (
        "## Tone notes\n"
        '- "Fair winds" (2, Mara; 9, Joe): same Turkish both times. Likewise "Mind the tide" '
        '(4 Mara; 11-12 Joe) and "very seaworthy" (6, 14).\n'
    )
    (tmp_path / "bible.md").write_text(note, encoding="utf-8")
    assert [x["places"] for x in bible.same_word_lines(tmp_path)] == [[[2], [9]], [[4], [11, 12]], [[6], [14]]]
    assert bible.same_word_groups(tmp_path) == [{2, 9}, {4, 11, 12}, {6, 14}]


def test_every_entry_of_the_repeated_lines_section_counts_with_its_turkish(tmp_path: Path):
    note = (
        "## Repeated lines\n"
        '- "Fair winds, sailor" (2; 5-6) → "Rüzgârın bol olsun denizci"\n'
        '- "Mind the tide" (3, 8)\n'
        "## Tone notes\n"
        '- "Softie" (20, 30) → "korkak"\n'
    )
    # The heading alone, and as the bible writer's brief prints it.
    for heading in ("## Repeated lines", "## Repeated lines   (only when the film says a line again on purpose)"):
        (tmp_path / "bible.md").write_text(note.replace("## Repeated lines", heading), encoding="utf-8")
        assert bible.same_word_lines(tmp_path) == [
            {"places": [[2], [5, 6]], "turkish": "Rüzgârın bol olsun denizci"},
            {"places": [[3], [8]], "turkish": None},
        ]


def test_brackets_of_one_place_each_are_one_line_together(tmp_path: Path):
    note = (
        "## Tone notes\n"
        '- "Fair winds" (2), thrown back (5-6): identical Turkish; "very seaworthy" (8) comes back at 11\n'
        "## Repeated lines\n"
        '- "Mind the tide" (3), then (9) → "Akıntıya dikkat"; "Softie" (20)\n'
    )
    (tmp_path / "bible.md").write_text(note, encoding="utf-8")
    assert bible.same_word_lines(tmp_path) == [
        {"places": [[2], [5, 6]], "turkish": None},
        {"places": [[8], [11]], "turkish": None},
        {"places": [[3], [9]], "turkish": "Akıntıya dikkat"},
    ]


def test_a_number_in_the_prose_between_two_brackets_is_no_cue(tmp_path: Path):
    note = (
        "## Tone notes\n"
        '- "Fair winds" (2), thrown back 50 minutes later (5-6): identical Turkish\n'
        "## Repeated lines\n"
        '- "Mind the tide" (3), then 40 minutes on (9) → "Akıntıya dikkat"; "Softie" (20, 30) twice in 12 seconds\n'
    )
    (tmp_path / "bible.md").write_text(note, encoding="utf-8")
    assert bible.same_word_lines(tmp_path) == [
        {"places": [[2], [5, 6]], "turkish": None},
        {"places": [[3], [9]], "turkish": "Akıntıya dikkat"},
        {"places": [[20], [30]], "turkish": None},
    ]


def test_a_number_inside_a_quoted_line_is_no_cue(tmp_path: Path):
    note = '## Repeated lines\n- "Pier 12 at 9; not before" (3; 7) → "Saat 9\'da 12. iskele"\n'
    (tmp_path / "bible.md").write_text(note, encoding="utf-8")
    assert bible.same_word_lines(tmp_path) == [{"places": [[3], [7]], "turkish": "Saat 9'da 12. iskele"}]


def repeated(w: Path) -> dict[int, dict]:
    kinds = ("bible repeat", "bible echo")
    return {x["cue"]: x for x in assemble.run_checks(w, write=False)["warnings"] if x["check"] in kinds}


def part_rows(w: Path) -> dict[int, str]:
    """The rows of the first review part, by cue, from the checks last written."""
    part = Path(assemble.review_parts(w)["parts"][0]["file"]).read_text(encoding="utf-8")
    return {int(ln.split("\t")[0]): ln for ln in part.splitlines() if ln[:1].isdigit()}


def test_a_bible_line_cut_over_other_cues_each_time_is_matched_as_a_whole(tmp_path: Path):
    english = ["Hello there.", "Fair winds, and a calm sea to you.", "Hold on.", "Fair winds,", "and a calm sea to you.", "Okay."]
    tr = ["Merhaba.", "Rüzgârın bol, denizin sakin olsun.", "Dur.", "Denizin sakin,", "rüzgârın bol olsun.", "Peki."]
    w = make_work(tmp_path, english, tr)
    (w / "bible.md").write_text('## Repeated lines\n- "Fair winds, and a calm sea to you" (2; 4-5)\n', encoding="utf-8")
    # No cue says the same words as another, so `repeat drift` sees nothing.
    assert warned(w, "repeat drift") == {}
    got = repeated(w)
    assert sorted(got) == [4, 5] and {x["check"] for x in got.values()} == {"bible repeat"}
    assert got[4]["ref"] == 2 and got[4]["detail"] == (
        '"Rüzgârın bol, denizin sakin olsun." at cue 2, here over cues 4-5 together: '
        "the bible says this line is said word for word; write it so here"
    )
    # The reviewer's file cuts a note from its end, and keeps the cues
    # the line goes over.
    assemble.run_checks(w)
    assert "at cue 2, here over cues 4-5 together: the bible" in part_rows(w)[4]
    # Both places are in view of whoever listens to one of them.
    assert assemble._listen_frame(w)["echo"] == {2: [4, 5], 4: [2], 5: [2]}
    (w / "out" / "fix_r1_01.txt").write_text("4\nRüzgârın bol,\n\n5\ndenizin sakin olsun.\n", encoding="utf-8")
    assert repeated(w) == {}


def test_only_a_later_change_may_leave_the_bibles_turkish_at_every_place(tmp_path: Path):
    english = ["Hello there.", "Fair winds to you.", "Hold on.", "Fair winds to you.", "Okay."]
    tr = ["Merhaba.", "Yolun açık olsun.", "Dur.", "Yolun açık olsun!", "Peki."]
    w = make_work(tmp_path, english, tr)
    (w / "bible.md").write_text('## Repeated lines\n- "Fair winds to you" (2; 4) → "Rüzgârın bol olsun"\n', encoding="utf-8")
    # The translators left the bible's words at both places.
    assert sorted(repeated(w)) == [2, 4]
    # A listener's better line, written at both, is still one line.
    for name in ("fix_listen_01.txt", "fix_fast_01.txt"):
        (w / "out" / name).write_text("2\nYolun açık olsun.\n\n4\nYolun açık olsun!\n", encoding="utf-8")
        assert repeated(w) == {}
        (w / "out" / name).unlink()
    # The meaning check put the old lines back: they are the translators' again.
    listened = "2\nDenizin sakin olsun.\n\n4\nDenizin sakin olsun!\n"
    assemble.listen_parts(w, size=50)
    (w / "out" / "fix_listen_01.txt").write_text(listened, encoding="utf-8")
    assert repeated(w) == {}
    (w / "out" / "fix_listencheck.txt").write_text(listened.replace("Denizin sakin", "Yolun açık"), encoding="utf-8")
    assert sorted(repeated(w)) == [2, 4]
    for name in ("fix_listen_01.txt", "fix_listencheck.txt"):
        (w / "out" / name).unlink()
    (w / "out" / "fix_r1_01.txt").write_text("4\nRüzgârın bol olsun!\n", encoding="utf-8")
    assert sorted(repeated(w)) == [2]


def test_every_cue_of_the_place_to_match_is_told_to_keep_its_wording(tmp_path: Path):
    english = ["Hello there.", "Fair winds,", "and a calm sea to you.", "Hold on.", "Fair winds, and a calm sea to you.", "Okay."]
    tr = ["Merhaba.", "Rüzgârın bol,", "denizin sakin olsun.", "Dur.", "Denizin sakin, rüzgârın bol olsun.", "Peki."]
    w = make_work(tmp_path, english, tr)
    (w / "bible.md").write_text('## Repeated lines\n- "Fair winds, and a calm sea to you" (2-3; 5)\n', encoding="utf-8")
    got = assemble.run_checks(w)["warnings"]
    assert [(x["cue"], x["ref"], x["refs"]) for x in got if x["check"] == "bible repeat"] == [(5, 2, [2, 3])]
    rows = part_rows(w)
    assert all("repeat match: keep this wording; cue 5 says this line again" in rows[n] for n in (2, 3))


def test_a_place_of_more_cues_than_a_line_takes_is_left_to_repeat_drift(tmp_path: Path):
    whole = "We row to the far pier before the tide turns on us."
    english = ["We row", "to the far pier", "before the tide", "turns on us.", "Hold on.", whole]
    tr = ["Kürek çekeriz", "uzak iskeleye", "akıntı bize", "dönmeden.", "Dur.", "Akıntı dönmeden uzak iskeleye kürek çekeriz."]
    w = make_work(tmp_path, english, tr)
    (w / "bible.md").write_text('## Repeated lines\n- "We row to the far pier" (1-4; 6)\n', encoding="utf-8")
    # Four cues are a scene, which is matched cue by cue.
    assert assemble.bible_places(bible.same_word_lines(w), cue_rows(w)) == [] and repeated(w) == {}
    (w / "bible.md").write_text('## Repeated lines\n- "We row to the far pier" (2-4; 6)\n', encoding="utf-8")
    assert sorted(repeated(w)) == [6]


def cue_rows(w: Path) -> dict[int, dict]:
    return {r["n"]: r for r in json.loads((w / "cues.json").read_text(encoding="utf-8"))}


def test_a_note_that_names_two_cues_for_another_reason_is_no_repeated_line(tmp_path: Path):
    english = ["Hold fast, the storm is here.", "Calm down.", "Reef the sails now."]
    w = make_work(tmp_path, english, ["Sıkı tutun, fırtına geldi.", "Sakin ol.", "Yelkenleri camadana vur."])
    (w / "bible.md").write_text("## Tone notes\n- The two storms (1, 3): Mara is terse both times.\n", encoding="utf-8")
    # The note reads as a repeated line, but the two cues share no word.
    assert bible.same_word_lines(w) == [{"places": [[1], [3]], "turkish": None}]
    assert repeated(w) == {} and assemble._listen_frame(w)["echo"] == {}
    assert assemble.bible_places(bible.same_word_lines(w), cue_rows(w)) == []
    # With a word in common they are a line that comes back with a word changed.
    english[1] = "The storm is here again."
    (tmp_path / "again").mkdir()
    w = make_work(tmp_path / "again", english, ["Sıkı tutun, fırtına geldi.", "Yine fırtına.", "Yelkenleri camadana vur."])
    (w / "bible.md").write_text("## Tone notes\n- The two storms (1, 2): Mara is terse both times.\n", encoding="utf-8")
    assert {n: x["check"] for n, x in repeated(w).items()} == {2: "bible echo"}
    assert assemble._listen_frame(w)["echo"] == {1: [2], 2: [1]}


def test_a_bible_entry_with_a_cue_the_check_cannot_read_is_left_out(tmp_path: Path):
    english = ["Fair winds, sailor.", "Hold on.", "♪ Fair winds, sailor ♪", "Mind the tide.", "Mind the tide."]
    # Cue 5 has no Turkish yet, which the check is run to report.
    w = make_work(tmp_path, english, ["Rüzgârın bol olsun denizci.", "Dur.", "♪ Yolun açık olsun denizci ♪", "Akıntıya dikkat."])
    note = (
        "## Repeated lines\n"
        '- "Fair winds, sailor" (1; 3) → "Rüzgârın bol olsun denizci"\n'
        '- "Mind the tide" (4; 5) → "Akıntıya dikkat"\n'
        '- "Hold on" (2; 40) → "Dur"\n'
    )
    (w / "bible.md").write_text(note, encoding="utf-8")
    rows = cue_rows(w)
    assert rows[3]["song"] and 40 not in rows and 5 not in assemble.load_translation(w)[0]
    # A sung line, a line with a cue still to write and one with a cue
    # the film lacks: the check runs, and names none of them by place.
    assert repeated(w) == {}
    assert assemble.bible_worded(bible.same_word_lines(w), assemble.load_translation(w)[0], rows) == set()
    # The same entries on cues that are spoken and written are read.
    (w / "bible.md").write_text('## Repeated lines\n- "Mind the tide" (4; 5) → "Akıntıya dikkat"\n', encoding="utf-8")
    (w / "out" / "fix_r1_01.txt").write_text("5\nAkıntıyı kolla.\n", encoding="utf-8")
    assert sorted(repeated(w)) == [5]


ARREST_ENGLISH = ["You're under arrest.", "Calm down.", "You're under arrest."]


def test_the_bibles_turkish_and_not_the_first_cue_is_the_wording_to_match(tmp_path: Path):
    w = make_work(tmp_path, ARREST_ENGLISH, ["Tutuklusun.", "Sakin olun.", "Tutuklusunuz."])
    (w / "bible.md").write_text('## Repeated lines\n- "You\'re under arrest" (1; 3) → "Tutuklusunuz"\n', encoding="utf-8")
    # Cue 3 already says the bible's words: only cue 1 is named, and no
    # `repeat drift` tells cue 3 to copy it.
    got = repeated(w)
    assert sorted(got) == [1] and "ref" not in got[1] and warned(w, "repeat drift") == {}
    assert got[1]["detail"] == ('"Tutuklusunuz" in the bible: the bible says this line is said word for word; write it so here')
    # With no Turkish in the bible, the earliest cue is the one to match.
    (w / "bible.md").write_text('## Repeated lines\n- "You\'re under arrest" (1; 3)\n', encoding="utf-8")
    got = repeated(w)
    assert sorted(got) == [3] and got[3]["ref"] == 1


FAIR_ENGLISH = ["Hello there.", "Well, fair winds, sailor.", "Hold on.", "Well, fair winds, sailor.", "Okay."]
FAIR_BIBLE = '## Repeated lines\n- "Fair winds, sailor" (2; 4) → "Rüzgârın bol olsun denizci"\n'


def test_a_place_may_say_a_word_more_than_the_bible_quotes(tmp_path: Path):
    tr = ["Merhaba.", "Eh, rüzgârın bol olsun denizci.", "Dur.", "Eh, rüzgârın bol olsun denizci.", "Peki."]
    w = make_work(tmp_path, FAIR_ENGLISH, tr)
    (w / "bible.md").write_text(FAIR_BIBLE, encoding="utf-8")
    # Both places hold the bible's words and agree with each other.
    assert repeated(w) == {} and warned(w, "repeat drift") == {}
    # They still have to agree: the later one is told to match the first.
    (w / "out" / "fix_r1_01.txt").write_text("4\nHadi, rüzgârın bol olsun denizci.\n", encoding="utf-8")
    got = repeated(w)
    assert sorted(got) == [4] and got[4]["check"] == "bible repeat" and got[4]["ref"] == 2
    assert got[4]["detail"].startswith('"Eh, rüzgârın bol olsun denizci." at cue 2: the bible says')
    # A place that says exactly the bible's words is the one to match.
    (w / "out" / "fix_r1_01.txt").write_text("4\nRüzgârın bol olsun denizci.\n", encoding="utf-8")
    got = repeated(w)
    assert sorted(got) == [2] and got[2]["detail"].startswith('"Rüzgârın bol olsun denizci" in the bible: ')
    # A place that lacks a word of it is named, whatever the others say.
    (w / "out" / "fix_r1_01.txt").write_text("4\nEh, yolun açık olsun denizci.\n", encoding="utf-8")
    got = repeated(w)
    assert sorted(got) == [4] and got[4]["detail"].startswith('"Rüzgârın bol olsun denizci" in the bible: ')


ECHO_ENGLISH = [
    "Hello there.",
    "Such a long way, rowing to the far pier.",
    "Hold on.",
    "It's a long way",
    "rowing to the far pier.",
    "Okay.",
]
ECHO_TR = [
    "Merhaba.",
    "Uzak iskeleye kürek çekmek ne uzun yol.",
    "Dur.",
    "Uzun yoldur",
    "uzak iskeleye kürek çekmek.",
    "Peki.",
]


def test_a_line_that_comes_back_with_a_word_changed_is_a_bible_echo(tmp_path: Path):
    w = make_work(tmp_path, ECHO_ENGLISH, ECHO_TR)
    (w / "bible.md").write_text('## Repeated lines\n- "a long way rowing to the far pier" (2; 4-5)\n', encoding="utf-8")
    got = repeated(w)
    assert sorted(got) == [4, 5] and {x["check"] for x in got.values()} == {"bible echo"}
    assert got[5]["detail"] == (
        f'"Uzak iskeleye kürek çekmek ne uzun yol." at cue 2, here over cues 4-5 together: {assemble.BIBLE_ECHO_ASK}'
    )
    assert "tense, person and mood this cue's source means" in assemble.BIBLE_ECHO_ASK
    assemble.run_checks(w)
    part = Path(assemble.review_parts(w)["parts"][0]["file"]).read_text(encoding="utf-8")
    rows = {int(ln.split("\t")[0]): ln for ln in part.splitlines() if ln[:1].isdigit()}
    assert "bible echo: " in rows[4] and "repeat match: keep this wording; cue 4, 5 says this line again" in rows[2]


def test_a_bible_echo_is_quiet_where_each_place_holds_the_bibles_turkish(tmp_path: Path):
    w = make_work(tmp_path, ECHO_ENGLISH, ECHO_TR)
    line = '## Repeated lines\n- "a long way rowing to the far pier" (2; 4-5) → "uzak iskeleye kürek çekmek"\n'
    (w / "bible.md").write_text(line, encoding="utf-8")
    # The words around the part that stays differ, as the source's do.
    assert repeated(w) == {}
    (w / "out" / "fix_r1_01.txt").write_text("2\nKarşı iskeleye kürek çekmek ne uzun yol.\n", encoding="utf-8")
    got = repeated(w)
    assert sorted(got) == [2] and "ref" not in got[2]
    assert got[2]["detail"].startswith('"uzak iskeleye kürek çekmek" in the bible: the bible says this line comes back')


TIDE_ENGLISH = ["Hello there.", "The tide won't wait.", "Hold on.", "The tide didn't wait.", "Okay.", "The tide isn't waiting."]
TIDE_TR = ["Merhaba.", "Gelgit beklemez.", "Dur.", "Gelgit beklemedi.", "Peki.", "Gelgit bekliyor."]


def test_the_bible_gives_a_changing_verb_in_its_dictionary_form(tmp_path: Path):
    w = tmp_path / "w"
    w.mkdir()
    entry = '"the tide won\'t wait" (300; 910, said in the past) → "gelgit beklemek", the verb in each place\'s own tense'
    (w / "bible.md").write_text(f"## Repeated lines\n- {entry}\n", encoding="utf-8")
    assert bible.same_word_lines(w) == [{"places": [[300], [910]], "turkish": "gelgit beklemek"}]


def test_a_repeated_line_keeps_each_places_own_tense(tmp_path: Path):
    w = make_work(tmp_path, TIDE_ENGLISH, TIDE_TR)
    entry = '"the tide won\'t wait" (2; 4; 6, said in the past and now) → "gelgit beklemek"'
    (w / "bible.md").write_text(f"## Repeated lines\n- {entry}\n", encoding="utf-8")
    # The verb in its dictionary form: each place says it in its own tense.
    assert repeated(w) == {}
    # A finite verb in the bible holds for its own tense only, so the places
    # in another tense are told to match it.
    (w / "bible.md").write_text('## Repeated lines\n- "the tide won\'t wait" (2; 4; 6) → "gelgit beklemez"\n', encoding="utf-8")
    assert sorted(repeated(w)) == [4, 6]


def repeat_work(tmp_path: Path) -> Path:
    english = ["You're under arrest.", "Calm down.", "Who does this?", "Hold on.", "Thank you.", "Okay.", "Calm down.",
               "You're under arrest.", "Who does this?", "Thank you."]  # fmt: skip
    tr = ["Tutuklusunuz.", "Sakin olun.", "Bunu kim yapar?", "Dur.", "Teşekkürler.", "Peki.", "Sakin olun.",
          "Tutuklusun.", "Bunu kim yapar ya?", "Sağ ol."]  # fmt: skip
    w = make_work(tmp_path, english, tr)
    (w / "bible.md").write_text(BIBLE, encoding="utf-8")
    return w


def test_a_repeat_the_bible_names_is_a_bible_repeat(tmp_path: Path):
    warnings = assemble.run_checks(repeat_work(tmp_path))["warnings"]
    bound = {x["cue"]: x for x in warnings if x["check"] == "bible repeat"}
    loose = {x["cue"]: x for x in warnings if x["check"] == "repeat drift"}
    assert sorted(bound) == [8, 9] and bound[8]["ref"] == 1
    assert bound[8]["detail"].startswith('"Tutuklusunuz." at cue 1: the bible says this line is said word for word')
    # "Thank you." is in no bible group: the reviewer tells it from a callback.
    assert sorted(loose) == [10] and loose[10]["ref"] == 5


def test_a_bible_repeat_shows_both_sides_to_the_reviewer(tmp_path: Path):
    w = repeat_work(tmp_path)
    assemble.run_checks(w)
    part = Path(assemble.review_parts(w)["parts"][0]["file"]).read_text(encoding="utf-8")
    rows = {int(ln.split("\t")[0]): ln for ln in part.splitlines() if ln[:1].isdigit()}
    # The cue to match is told to keep its wording; the other to match it.
    assert "repeat match: keep this wording; cue 10 says this line again" in rows[5]
    assert "repeat match: keep this wording; cue 8 says this line again" in rows[1]
    assert 'repeat drift: "Teşekkürler." at cue 5' in rows[10]


# --- split sentences -------------------------------------------------------


def test_sentence_groups_follow_the_punctuation(tmp_path: Path):
    english = ["I went down to the market", "and I saw him there.", "Hello.", "If you go", "to the roof", "♪ la la", "Fine.",
               "- Wait... / - What?", "Nothing."]  # fmt: skip
    w = make_work(tmp_path, english, ["x"] * len(english))
    timing, _ = srt.parse(w / "timing.srt")
    rows = {r["n"]: r for r in json.loads((w / "cues.json").read_text(encoding="utf-8"))}
    rows[8]["en"] = ["- Wait...", "- What?"]
    # A run cut off by a song (cues 4-5) is no sentence to check; a
    # two-speaker cue whose first turn trails off runs on (cues 8-9).
    assert assemble.sentence_groups(timing, rows) == [[1, 2], [8, 9]]


def test_split_sentence_flags_a_part_written_twice(tmp_path: Path):
    english = ["When the ferry leaves tomorrow", "you will tell them everything."]
    tr = ["Yarın vapur kalkınca her şeyi anlatacaksın.", "Vapur kalkınca her şeyi anlatacaksın."]
    w = make_work(tmp_path, english, tr)
    got = warned(w, "split sentence")
    assert sorted(got) == [1, 2]
    assert '"vapur kalkınca" is in cue 1 and cue 2' in got[1]
    assert got[1].endswith("so each part appears exactly once")


def test_two_dots_at_the_end_of_a_line_run_on_too(tmp_path: Path):
    english = ["If the harbour is closed tonight..", "..we sleep on the boat.", "Is it?"]
    w = make_work(tmp_path, english, ["x"] * len(english))
    timing, _ = srt.parse(w / "timing.srt")
    rows = {r["n"]: r for r in json.loads((w / "cues.json").read_text(encoding="utf-8"))}
    assert assemble.sentence_groups(timing, rows) == [[1, 2]]


def test_split_sentence_lets_a_name_move_to_the_next_cue(tmp_path: Path):
    """Turkish puts the verb last, so the name comes a cue early here."""
    english = ["I finally understood", "that Benny had sold the boat."]
    w = make_work(tmp_path, english, ["Benny'nin tekneyi sattığını", "sonunda anladım."])
    assert warned(w, "split sentence") == {}


def test_split_sentence_flags_an_empty_part_and_a_moved_name(tmp_path: Path):
    english = ["I told the whole story to everyone at the bar", "and then", "Benny walked out."]
    tr = ["Barda herkese bütün hikâyeyi Benny anlattım", "<i></i>-", "sonra da çıkıp gitti."]
    w = make_work(tmp_path, english, tr)
    problems = assemble.split_sentence_problems(
        [1, 2, 3],
        {1: [tr[0]], 2: ["-"], 3: [tr[2]]},
        {r["n"]: r for r in json.loads((w / "cues.json").read_text(encoding="utf-8"))},
    )
    assert "cue 2 has no words for its part" in problems
    assert '"Benny" is said in cue 3 but written in cue 1' in problems


def test_split_sentence_is_quiet_when_each_part_is_once(tmp_path: Path):
    english = ["When the ferry leaves tomorrow", "you will tell them everything."]
    w = make_work(tmp_path, english, ["Yarın vapur kalkınca", "onlara her şeyi anlatacaksın."])
    assert warned(w, "split sentence") == {}


def test_split_sentence_allows_a_repeat_the_source_repeats_too(tmp_path: Path):
    english = ["The boxes on the roof", "and the boxes in the cellar are mine."]
    w = make_work(tmp_path, english, ["Damdaki kutular", "ve kilerdeki kutular benim."])
    assert warned(w, "split sentence") == {}


# --- the address check in two-person scenes --------------------------------


def address_work(tmp_path: Path, lines: list[str], speakers: dict) -> tuple[Path, dict]:
    rows = []
    for i, en in enumerate(lines, 1):
        s = (i - 1) * 3
        rows.append(
            {"n": i, "ts": "", "start": s * 1000, "end": (s + 2) * 1000, "timing_lines": [en], "source": [en], "en": None}
        )
    (tmp_path / "cues.json").write_text(json.dumps(rows), encoding="utf-8")
    (tmp_path / "speakers.json").write_text(json.dumps(speakers), encoding="utf-8")
    data = {
        "characters": [{"name": "Benny", "aliases": ["BENNY"]}, {"name": "Sophie", "aliases": ["SOPHIE"]}],
        "decisions": [
            {"id": "address:Benny>Sophie", "kind": "address", "speaker": "Benny", "listener": "Sophie", "question": "?",
             "answer": [{"from_cue": 1, "form": "siz"}], "evidence": [1], "confidence": "sure"},
            {"id": "address:Sophie>Benny", "kind": "address", "speaker": "Sophie", "listener": "Benny", "question": "?",
             "answer": [{"from_cue": 1, "form": "sen"}], "evidence": [1], "confidence": "sure"},
            {"id": "voice:V9", "kind": "voice", "question": "?", "answer": "Benny", "evidence": [1], "confidence": "likely"},
        ],
    }  # fmt: skip
    (tmp_path / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    return tmp_path, {r["n"]: r for r in rows}


def test_a_question_and_its_answer_with_one_voice_are_unsure(tmp_path: Path):
    lines = ["Are you going to the dance?", "No, I can't.", "Why not?"]
    w, rows = address_work(tmp_path, lines, {"1": {"voice": "V9"}, "2": {"voice": "V9"}, "3": {"voice": "V9", "label": "Benny"}})
    assert bible.unsure_turns(rows, json.loads((w / "speakers.json").read_text(encoding="utf-8"))) == {1, 2}
    # Cue 2 is Sophie's answer heard as Benny's voice: sen there is no warning.
    texts = {1: ["Dansa gidiyor musun?"], 2: ["Hayır, gidemem. Sen?"]}
    assert bible.address_warnings(w, texts, rows) == []


def test_a_name_spoken_about_is_not_the_listener(tmp_path: Path):
    w, rows = address_work(tmp_path, ["You and Sophie and the rest of them."], {"1": {"voice": "V9"}})
    reading = bible.address_readings(w, {1: ["Sen, Sophie ve diğerleri."]}, rows)[0]
    assert reading["speaker"] == "Benny" and reading["listener"] is None


def test_the_other_sides_turn_heard_as_one_voice_is_no_warning(tmp_path: Path):
    # Benny says siz to Sophie and she says sen to him. One voice holds the
    # whole exchange: cue 2 is Sophie's reply, though the audio gave it Benny.
    lines = ["Sophie, I have come to warn you.", "What for? I told you to stay away.", "Please listen to me."]
    speakers = {"1": {"voice": "V9"}, "2": {"voice": "V9"}, "3": {"voice": "V9"}}
    w, rows = address_work(tmp_path, lines, speakers)
    texts = {1: ["Sophie, sizi uyarmaya geldim."], 2: ["Ne için? Sana uzak dur dedim."], 3: ["Lütfen beni dinleyin."]}
    assert bible.address_warnings(w, texts, rows) == []
    assert bible.address_readings(w, texts, rows)[1]["speaker"] is None


def test_a_slip_by_a_known_voice_still_warns(tmp_path: Path):
    lines = ["Sophie, I have come to warn you.", "What for? I told you to stay away."]
    texts = {1: ["Sophie, sizi uyarmaya geldim."], 2: ["Ne için? Sana uzak dur dedim."]}
    # The cue next to it has another voice, so cue 2 is Benny's own line.
    w, rows = address_work(tmp_path, lines, {"1": {"voice": "V2"}, "2": {"voice": "V9"}})
    assert [x["cue"] for x in bible.address_warnings(w, texts, rows)] == [2]
    # A speaker named by a label is known whatever the voices say.
    (w / "speakers.json").write_text(json.dumps({"1": {"voice": "V9"}, "2": {"voice": "V9", "label": "Benny"}}), encoding="utf-8")
    assert [x["cue"] for x in bible.address_warnings(w, texts, rows)] == [2]


def test_the_next_cue_alone_sharing_the_voice_is_enough(tmp_path: Path):
    lines = ["Sophie, I have come to warn you.", "What for? I told you to stay away.", "Please listen to me."]
    w, rows = address_work(tmp_path, lines, {"1": {"voice": "V2"}, "2": {"voice": "V9"}, "3": {"voice": "V9"}})
    texts = {1: ["Sophie, sizi uyarmaya geldim."], 2: ["Ne için? Sana uzak dur dedim."], 3: ["Lütfen beni dinleyin."]}
    assert bible.address_warnings(w, texts, rows) == []


def test_a_cue_that_names_its_listener_still_warns(tmp_path: Path):
    lines = ["Sophie, I have come to warn you.", "Sit down, Sophie."]
    w, rows = address_work(tmp_path, lines, {"1": {"voice": "V9"}, "2": {"voice": "V9"}})
    texts = {1: ["Sophie, sizi uyarmaya geldim."], 2: ["Otur, Sophie, sen de dinle."]}
    assert [(x["cue"], x["detail"]) for x in bible.address_warnings(w, texts, rows)] == [
        (2, "Benny → Sophie: bible says siz, Turkish uses sen")
    ]


def test_the_other_side_must_be_in_the_scene(tmp_path: Path):
    lines = ["I have come to warn you.", "What for? I told you to stay away."]
    w, rows = address_work(tmp_path, lines, {"1": {"voice": "V9"}, "2": {"voice": "V9"}})
    texts = {1: ["Sizi uyarmaya geldim."], 2: ["Ne için? Sana uzak dur dedim."]}
    assert [x["cue"] for x in bible.address_warnings(w, texts, rows)] == [2]


def test_a_two_speaker_cue_has_no_speaker(tmp_path: Path):
    w, rows = address_work(tmp_path, ["- Sophie, sit down. - You sit down."], {"1": {"voice": "V9"}})
    rows[1]["timing_lines"] = rows[1]["source"] = ["- Sophie, sit down.", "- You sit down."]
    assert bible.address_readings(w, {1: ["- Sophie, sen otur.", "- Sen otur."]}, rows)[0]["speaker"] is None


def scene_work(tmp_path: Path, lines: list[str], speakers: dict, gap_ms: int = 1000) -> tuple[Path, dict]:
    """Benny says sen to Sophie and siz to Captain Lund; nobody is named in
    the lines, so only the scene can tell whom he speaks to."""
    w, rows = address_work(tmp_path, lines, speakers)
    for i, r in enumerate(sorted(rows.values(), key=lambda r: r["n"])):
        r["start"] = i * (2000 + gap_ms)
        r["end"] = r["start"] + 2000
    (w / "cues.json").write_text(json.dumps(list(rows.values())), encoding="utf-8")
    data = json.loads((w / "decisions.json").read_text(encoding="utf-8"))
    data["characters"].append({"name": "Captain Lund", "aliases": ["LUND"]})
    data["decisions"] = [d for d in data["decisions"] if d["id"] != "address:Benny>Sophie"] + [
        {"id": "address:Benny>Sophie", "kind": "address", "speaker": "Benny", "listener": "Sophie", "question": "?",
         "answer": [{"from_cue": 1, "form": "sen"}], "evidence": [1], "confidence": "sure"},
        {"id": "address:Benny>Captain Lund", "kind": "address", "speaker": "Benny", "listener": "Captain Lund",
         "question": "?", "answer": [{"from_cue": 1, "form": "siz"}], "evidence": [1], "confidence": "sure"},
        {"id": "voice:V4", "kind": "voice", "question": "?", "answer": "Captain Lund", "evidence": [1], "confidence": "likely"},
    ]  # fmt: skip
    (w / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    return w, rows


def test_the_only_other_speaker_in_the_scene_is_the_listener(tmp_path: Path):
    lines = ["Will you come down to the pier tonight?", "I will think about it.", "You have to tell them."]
    w, rows = scene_work(tmp_path, lines, {"1": {"voice": "V4"}, "2": {"voice": "V9"}, "3": {"voice": "V4"}})
    texts = {2: ["Düşüneceğim, sen merak etme."]}
    assert [(x["cue"], x["detail"]) for x in bible.address_warnings(w, texts, rows)] == [
        (2, "Benny → Captain Lund (the only other speaker in the scene): bible says siz, Turkish uses sen")
    ]


def test_no_listener_guess_with_two_others_or_across_a_pause(tmp_path: Path):
    lines = ["Will you come down?", "I will think about it.", "Come on, Benny."]
    texts = {2: ["Düşüneceğim, sen merak etme."]}
    # Sophie and Captain Lund both speak here: the listener stays unknown.
    speakers = {"1": {"voice": "V4"}, "2": {"voice": "V9"}, "3": {"label": "Sophie"}}
    w, rows = scene_work(tmp_path, lines, speakers)
    assert bible.address_warnings(w, texts, rows) == []
    assert bible.address_readings(w, texts, rows)[0]["listener"] is None
    # Captain Lund speaks in the scene but not right before or after.
    lines4 = ["Will you come down?", "Then what?", "I will think about it.", "Fine."]
    speakers = {"1": {"voice": "V4"}, "3": {"voice": "V9"}}
    w, rows = scene_work(tmp_path, lines4, speakers)
    assert bible.address_warnings(w, {3: ["Düşüneceğim, sen merak etme."]}, rows) == []
    # Captain Lund alone, but after a pause of 12 seconds: another scene.
    w, rows = scene_work(tmp_path, lines, {"1": {"voice": "V4"}, "2": {"voice": "V9"}}, gap_ms=12_000)
    assert bible.address_warnings(w, texts, rows) == []


def test_a_guessed_listener_lets_siz_through_as_plural(tmp_path: Path):
    # Benny says sen to Sophie; siz to her may be to the whole group.
    lines = ["Are you coming?", "I will come, you go ahead.", "All right."]
    w, rows = scene_work(tmp_path, lines, {"1": {"label": "Sophie"}, "2": {"voice": "V9"}, "3": {"label": "Sophie"}})
    texts = {2: ["Gelirim, siz önden gidin."]}
    reading = bible.address_readings(w, texts, rows)[0]
    assert reading["listener"] == "Sophie" and reading["guessed"] and reading["expected"] == "sen"
    assert bible.address_warnings(w, texts, rows) == []


# --- an English "And" opening a line ---------------------------------------


def test_ve_opening_warns_on_a_spoken_line_only(tmp_path: Path):
    english = ["And we left.", "- And you?\n- Me too.", "Goodbye.", "♪ And the sea ♪", "And then?"]
    turkish = ["Ve gittik.", "- Ve sen?\n- Ben de.", "Veda ediyorum.", "♪ Ve deniz ♪", "Sonra?"]
    w = make_work(tmp_path, english, turkish)
    warned = sorted(x["cue"] for x in assemble.run_checks(w)["warnings"] if x["check"] == "ve opening")
    assert warned == [1, 2]


def title_bible(cards) -> dict:
    return term_decisions(
        {
            **term(bible.TITLE_ID, 'Turkish release title for "Harbour Lights" on title cards?', "Liman Işıkları: Bölüm İki"),
            "applies_to": cards,
        }
    )


def test_title_cards_carry_the_turkish_release_title(tmp_path: Path):
    # The card's source is in another language: no term is said, the
    # cards the decision lists are checked all the same.
    source = ["FAROS DEL PUERTO", "Hold the line.", "FAROS DEL PUERTO", "FAROS DEL PUERTO", "FAROS DEL PUERTO"]
    source += ["FAROS DEL PUERTO"]
    tr = [
        "LİMAN IŞIKLARI: BÖLÜM İKİ",  # 1: the release title, in capitals
        "Hattı tut.",  # 2: not a card
        "LİMAN FENERLERİ",  # 3: a word-for-word card
        "LİMAN IŞIKLARI: İKİNCİ BÖLÜM",  # 4: the part as an ordinal
        "LİMAN IŞIKLARI: BÖLÜM İKİ",  # 5: the closing card, as the opening one
        "LİMAN IŞIKLARI: BÖLÜM İKİ / 2. BÖLÜM",  # 6: the part as a numbered ordinal
    ]
    w = make_work(tmp_path, source, tr)
    (w / "decisions.json").write_text(json.dumps(title_bible([1, "3-6"])), encoding="utf-8")
    assert sorted(warned(w, "title card")) == [3, 4, 6]
    # The title is no term for the term check.
    assert not bible.term_rules(w)


@pytest.mark.parametrize("value", [None, "film", []])
def test_the_title_decision_lists_its_cards(value):
    d = {**term(bible.TITLE_ID, 'Turkish release title for "Harbour Lights"?', "Liman Işıkları"), "applies_to": value}
    assert any("title cards" in p for p in bible.check_decision(d, "decisions.json term:title"))


@pytest.mark.parametrize(
    ("answer", "refused"),
    [
        ("Liman Işıkları: Bölüm İki", False),
        ("Liman Işıkları: İkinci Bölüm", True),
        ("LİMAN IŞIKLARI: 2. BÖLÜM", True),
    ],
)
def test_the_title_decision_writes_the_part_as_bolum_iki(answer, refused):
    # Every card must hold every word of the answer: an ordinal answer
    # would warn on every card, however the card is written.
    d = {**term(bible.TITLE_ID, 'Turkish release title for "Harbour Lights"?', answer), "applies_to": [1]}
    assert any("part number" in p for p in bible.check_decision(d, "decisions.json term:title")) == refused


def test_title_cards_need_the_decision(tmp_path: Path):
    (tmp_path / "decisions.json").write_text(json.dumps(term_decisions()), encoding="utf-8")
    assert bible.title_cards(tmp_path) is None
    (tmp_path / "decisions.json").write_text(json.dumps(title_bible(["1-2"])), encoding="utf-8")
    assert bible.title_cards(tmp_path) == ("Liman Işıkları: Bölüm İki", {1, 2})


def test_a_question_that_quotes_the_earlier_films_word_keeps_one_rule(tmp_path: Path):
    # The bible writer says in the question what the first film used, so
    # the second reader and the judge see it; that Turkish is no source term.
    got = rules_by_term(
        tmp_path,
        {
            **term("term:pilot", 'Turkish for "the Pilot"? The first film\'s subtitle says "Kılavuz".', "Kılavuz"),
            "applies_to": "film",
        },
    )
    assert list(got) == ["the pilot"] and got["the pilot"]["renderings"] == {"Kılavuz"}
