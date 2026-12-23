"""Languages as video files name them, and as Tatami keeps and shows them. Pure.

Files name a track's language in ISO 639-2, mostly: MKV in its bibliographic form ("fre", "ger"),
MP4 in its terminology form ("fra", "deu"), and some files in two letters ("en") or with a region
("en-US"). Tatami keeps one form of each, ISO 639-2/T ("fra"), so the same language is the same
however a file names it, and writes each file's own form back into a copy (`written`). Whisper
names languages in two letters ("ja"), and a track with no language says "und" or nothing.
"""

from typing import Final, cast

# The languages Tatami names: ISO 639-1 (Whisper's own code where it differs), ISO 639-2/T, its
# bibliographic form where that differs, and its name. Whisper's 99 first, in its order, then a
# few more that files carry.
_TABLE: Final[tuple[tuple[str, str, str | None, str], ...]] = (
    ("en", "eng", None, "English"),
    ("zh", "zho", "chi", "Chinese"),
    ("de", "deu", "ger", "German"),
    ("es", "spa", None, "Spanish"),
    ("ru", "rus", None, "Russian"),
    ("ko", "kor", None, "Korean"),
    ("fr", "fra", "fre", "French"),
    ("ja", "jpn", None, "Japanese"),
    ("pt", "por", None, "Portuguese"),
    ("tr", "tur", None, "Turkish"),
    ("pl", "pol", None, "Polish"),
    ("ca", "cat", None, "Catalan"),
    ("nl", "nld", "dut", "Dutch"),
    ("ar", "ara", None, "Arabic"),
    ("sv", "swe", None, "Swedish"),
    ("it", "ita", None, "Italian"),
    ("id", "ind", None, "Indonesian"),
    ("hi", "hin", None, "Hindi"),
    ("fi", "fin", None, "Finnish"),
    ("vi", "vie", None, "Vietnamese"),
    ("he", "heb", None, "Hebrew"),
    ("uk", "ukr", None, "Ukrainian"),
    ("el", "ell", "gre", "Greek"),
    ("ms", "msa", "may", "Malay"),
    ("cs", "ces", "cze", "Czech"),
    ("ro", "ron", "rum", "Romanian"),
    ("da", "dan", None, "Danish"),
    ("hu", "hun", None, "Hungarian"),
    ("ta", "tam", None, "Tamil"),
    ("no", "nor", None, "Norwegian"),
    ("th", "tha", None, "Thai"),
    ("ur", "urd", None, "Urdu"),
    ("hr", "hrv", None, "Croatian"),
    ("bg", "bul", None, "Bulgarian"),
    ("lt", "lit", None, "Lithuanian"),
    ("la", "lat", None, "Latin"),
    ("mi", "mri", "mao", "Māori"),
    ("ml", "mal", None, "Malayalam"),
    ("cy", "cym", "wel", "Welsh"),
    ("sk", "slk", "slo", "Slovak"),
    ("te", "tel", None, "Telugu"),
    ("fa", "fas", "per", "Persian"),
    ("lv", "lav", None, "Latvian"),
    ("bn", "ben", None, "Bengali"),
    ("sr", "srp", None, "Serbian"),
    ("az", "aze", None, "Azerbaijani"),
    ("sl", "slv", None, "Slovenian"),
    ("kn", "kan", None, "Kannada"),
    ("et", "est", None, "Estonian"),
    ("mk", "mkd", "mac", "Macedonian"),
    ("br", "bre", None, "Breton"),
    ("eu", "eus", "baq", "Basque"),
    ("is", "isl", "ice", "Icelandic"),
    ("hy", "hye", "arm", "Armenian"),
    ("ne", "nep", None, "Nepali"),
    ("mn", "mon", None, "Mongolian"),
    ("bs", "bos", None, "Bosnian"),
    ("kk", "kaz", None, "Kazakh"),
    ("sq", "sqi", "alb", "Albanian"),
    ("sw", "swa", None, "Swahili"),
    ("gl", "glg", None, "Galician"),
    ("mr", "mar", None, "Marathi"),
    ("pa", "pan", None, "Punjabi"),
    ("si", "sin", None, "Sinhala"),
    ("km", "khm", None, "Khmer"),
    ("sn", "sna", None, "Shona"),
    ("yo", "yor", None, "Yoruba"),
    ("so", "som", None, "Somali"),
    ("af", "afr", None, "Afrikaans"),
    ("oc", "oci", None, "Occitan"),
    ("ka", "kat", "geo", "Georgian"),
    ("be", "bel", None, "Belarusian"),
    ("tg", "tgk", None, "Tajik"),
    ("sd", "snd", None, "Sindhi"),
    ("gu", "guj", None, "Gujarati"),
    ("am", "amh", None, "Amharic"),
    ("yi", "yid", None, "Yiddish"),
    ("lo", "lao", None, "Lao"),
    ("uz", "uzb", None, "Uzbek"),
    ("fo", "fao", None, "Faroese"),
    ("ht", "hat", None, "Haitian Creole"),
    ("ps", "pus", None, "Pashto"),
    ("tk", "tuk", None, "Turkmen"),
    ("nn", "nno", None, "Norwegian Nynorsk"),
    ("mt", "mlt", None, "Maltese"),
    ("sa", "san", None, "Sanskrit"),
    ("lb", "ltz", None, "Luxembourgish"),
    ("my", "mya", "bur", "Burmese"),
    ("bo", "bod", "tib", "Tibetan"),
    ("tl", "tgl", None, "Tagalog"),
    ("mg", "mlg", None, "Malagasy"),
    ("as", "asm", None, "Assamese"),
    ("tt", "tat", None, "Tatar"),
    ("haw", "haw", None, "Hawaiian"),
    ("ln", "lin", None, "Lingala"),
    ("ha", "hau", None, "Hausa"),
    ("ba", "bak", None, "Bashkir"),
    ("jw", "jav", None, "Javanese"),
    ("su", "sun", None, "Sundanese"),
    ("yue", "yue", None, "Cantonese"),
    ("nb", "nob", None, "Norwegian Bokmål"),
    ("fil", "fil", None, "Filipino"),
    ("ga", "gle", None, "Irish"),
    ("gd", "gla", None, "Scottish Gaelic"),
    ("eo", "epo", None, "Esperanto"),
    ("zu", "zul", None, "Zulu"),
    ("xh", "xho", None, "Xhosa"),
    ("st", "sot", None, "Sotho"),
    ("tn", "tsn", None, "Tswana"),
    ("ku", "kur", None, "Kurdish"),
    ("ky", "kir", None, "Kyrgyz"),
    ("ug", "uig", None, "Uyghur"),
    ("ig", "ibo", None, "Igbo"),
    ("rw", "kin", None, "Kinyarwanda"),
    ("ny", "nya", None, "Chichewa"),
    ("ti", "tir", None, "Tigrinya"),
    ("om", "orm", None, "Oromo"),
    ("qu", "que", None, "Quechua"),
    ("jv", "jav", None, "Javanese"),
)
# Codes that name no one language, with what they mean.
_SPECIAL: Final[dict[str, str]] = {
    "mul": "Several languages",
    "zxx": "No speech",
    "mis": "Another language",
}
NO_LANGUAGE = "No language"
# Containers whose files name languages in ISO 639-2's bibliographic form.
_BIBLIOGRAPHIC = frozenset({"mkv", "webm", "ts", "m2ts", "mts"})

_SHORT: Final[dict[str, str]] = {short: code for short, code, _, _ in _TABLE}
_LONG: Final[dict[str, str]] = {
    **{code: code for _, code, _, _ in _TABLE},
    **{old: code for _, code, old, _ in _TABLE if old is not None},
}
_NAMES: Final[dict[str, str]] = {code: name for _, code, _, name in reversed(_TABLE)}
_BY_NAME: Final[dict[str, str]] = {name.casefold(): code for _, code, _, name in _TABLE}
_FORMS: Final[dict[str, str]] = {code: old for _, code, old, _ in _TABLE if old is not None}


def canonical(code: str | None) -> str | None:
    """A language as Tatami keeps it ("fra" for "fre", "fr", "fr-CA" or "French"), or None for
    none ("und", nothing). A code Tatami doesn't know is kept as it's written, in lowercase."""
    if code is None:
        return None
    found = code.strip().casefold().replace("_", "-")
    if found in _BY_NAME:
        return _BY_NAME[found]
    found = found.split("-")[0]
    if found in ("", "und"):
        return None
    return _SHORT.get(found) or _LONG.get(found) or found


def name_of(code: str | None) -> str:
    """A language's name in English: "Japanese"; "No language" for none."""
    if code is None:
        return NO_LANGUAGE
    kept = canonical(code)
    if kept is None:
        return NO_LANGUAGE
    return _NAMES.get(kept) or _SPECIAL.get(kept) or kept.upper()


def from_whisper(code: str) -> str | None:
    """A language Whisper names ("ja", "haw"), as Tatami keeps it ("jpn")."""
    return _SHORT.get(code.casefold())


def written(code: str, container: str) -> str:
    """A language as a copy in `container` names it: MKV and transport streams in ISO 639-2's
    bibliographic form ("fre"), MP4 and MOV in its terminology form ("fra")."""
    kept = canonical(code) or code
    return _FORMS.get(kept, kept) if container in _BIBLIOGRAPHIC else kept


def chosen(value: object) -> tuple[str, ...] | None:
    """The languages "Only these languages" keeps, as Tatami keeps them, each once, from what was
    kept or sent (a list of codes); None ("Keep all") for anything else, or for none at all."""
    if not isinstance(value, list | tuple):
        return None
    found: list[str] = []
    for each in cast("list[object] | tuple[object, ...]", value):
        code = canonical(each) if isinstance(each, str) else None
        if code is not None and code not in found:
            found.append(code)
    return tuple(found) or None
