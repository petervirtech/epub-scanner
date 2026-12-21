"""Normalizeer en parse EPUB metadata."""
import re
import html
from pathlib import Path


def strip_html(text):
    """Verwijder HTML tags en decode HTML entities."""
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def split_title_substring(title):
    """
    Split een titel in hoofdtitel en ondertitel.
    'De zwartrijder: een thriller' -> ('De zwartrijder', 'een thriller')
    """
    if not title:
        return "", ""

    if ":" in title:
        parts = title.split(":", 1)
        return parts[0].strip(), parts[1].strip()

    return title, ""


def parse_filename(filename):
    """
    Parse 'Achternaam, Voornaam - Titel.ext'.
    Geeft terug: (auteur, titel, reeks, series_nummer).

    Ondersteunt ook seriesvormen:
      'Auteur - Serie Q - 1 - Titel'   (nummer als apart segment)
      'Auteur - Titel [Serie 3]'       (in haakjes)
    """
    if not filename:
        return "", "", "", ""

    name = Path(filename).stem
    parts = [p.strip() for p in name.split(" - ")]

    if len(parts) < 2:
        return "", name, "", ""

    auteur = parts[0]
    rest = parts[1:]

    # Numerieke seriesvorm: 'Serie Q - 1 - Titel'
    if len(rest) >= 3 and rest[1].isdigit():
        return auteur, " - ".join(rest[2:]), rest[0], rest[1]

    title_part = " - ".join(rest)
    reeks = ""
    series_nummer = ""

    series_match = re.search(r"\[([^\]]+)\]", title_part)
    if series_match:
        reeks_info = series_match.group(1)
        title_part = re.sub(r"\s*\[[^\]]+\]", "", title_part).strip()
        number_match = re.search(r"(\d+)$", reeks_info)
        if number_match:
            series_nummer = number_match.group(1)
            reeks = re.sub(r"\s*\d+$", "", reeks_info).strip()
        else:
            reeks = reeks_info.strip()

    return auteur, title_part, reeks, series_nummer


def normalize_language(code):
    """Normalize taalcodes naar ISO 639-1 (zonder regio-suffix)."""
    if not code:
        return ""

    code = code.strip().lower().replace("_", "-").split("-")[0]

    mapping = {
        "b": "nl",
        "dut": "nl",
        "nld": "nl",
        "dutch": "nl",
        "eng": "en",
        "en": "en",
        "nl": "nl",
        "fr": "fr",
        "fre": "fr",
        "de": "de",
        "du": "de",
        "deu": "de",
        "ger": "de",
        "ru": "ru",
        "rus": "ru",
        "it": "it",
        "ita": "it",
        "es": "es",
        "spa": "es",
        "pt": "pt",
        "por": "pt",
        "und": "und",
        "??": "und",
        "zle": "zle",
        "zho": "zh",
        "chi": "zh",
        "jpn": "ja",
        "kor": "ko",
        "ara": "ar",
        "ukr": "uk",
        "ind": "id",
        "vie": "vi",
        "tha": "th",
        "heb": "he",
        "fas": "fa",
        "hrv": "hr",
        "slk": "sk",
        "cze": "cs",
        "ces": "cs",
        "slv": "sl",
        "nob": "no",
        "nno": "nn",
        "ice": "is",
        "urdu": "ur",
        "ben": "bn",
        "tam": "ta",
        "tel": "te",
        "kan": "kn",
        "mal": "ml",
        "pan": "pa",
        "mar": "mr",
        "guj": "gu",
        "hin": "hi",
        "sin": "si",
        "nep": "ne",
        "mon": "mn",
        "uzb": "uz",
        "kat": "ka",
        "hye": "hy",
        "arm": "hy",
        "som": "so",
        "sun": "su",
        "jav": "jv",
        "ban": "ba",
        "msa": "ms",
        "may": "ms",
        "bur": "my",
        "lao": "lo",
        "khm": "km",
        "tib": "bo",
        "cz": "cs",
        "sl": "sl",
        "pl": "pl",
        "lv": "lv",
        "lt": "lt",
        "hu": "hu",
        "et": "et",
        "fi": "fi",
        "sv": "sv",
        "da": "da",
        "is": "is",
        "no": "no",
        "el": "el",
        "tr": "tr",
        "cs": "cs",
        "sk": "sk",
        "bs": "bs",
        "sr": "sr",
        "sh": "sh",
        "bg": "bg",
        "la": "la",
        "az": "az",
        "kk": "kk",
        "hy": "hy",
        "ka": "ka",
        "ro": "ro",
    }

    return mapping.get(code, code)


def normalize_subject(subjects):
    """Normaliseer subjecten/genres tot een gededupliceerde lijst."""
    if not subjects:
        return []

    if isinstance(subjects, str):
        parts = [s.strip() for s in subjects.split(",")]
    else:
        parts = [str(s).strip() for s in subjects]

    seen = set()
    result = []
    for p in parts:
        if p and p not in seen:
            seen.add(p)
            result.append(p)
    return result


def format_author_name(name):
    """
    'Achternaam, Voornaam' -> 'Voornaam Achternaam'
    'Pieter Aspe' -> 'Pieter Aspe'
    """
    if not name:
        return ""
    name = name.strip()
    if "," in name:
        parts = name.split(",", 1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            return f"{parts[1].strip()} {parts[0].strip()}"
    return name


def parse_author_name(name):
    """
    Parse een auteur-naam naar (display, sortname, lf_name, front_name).

    'Achternaam, Voornaam' -> ('Voornaam Achternaam', 'Achternaam, Voornaam',
                                'Voornaam Achternaam', 'Voornaam')
    'Voornaam Achternaam'  -> ('Voornaam Achternaam', 'Achternaam, Voornaam',
                                'Voornaam Achternaam', 'Voornaam')
    """
    name = (name or "").strip()
    if not name:
        return "", "", "", ""

    if "," in name:
        last, first = (p.strip() for p in name.split(",", 1))
        if last and first:
            return f"{first} {last}", f"{last}, {first}", f"{first} {last}", first

    parts = name.split()
    if len(parts) >= 2:
        return name, f"{parts[-1]}, {' '.join(parts[:-1])}", name, parts[0]
    return name, name, name, name


def make_sort_title(title):
    """Verwijder een vooraanstaand lidwoord voor sortering ('De ...' -> '...')."""
    if not title:
        return ""
    m = re.match(
        r"^(de|het|een|the|a|an|der|die|das|el|la|le|les|un|une|il|lo)\s+",
        title,
        re.IGNORECASE,
    )
    if m and len(title) > m.end():
        return title[m.end():]
    return title


def parse_pub_year(date_str):
    """Haal het eerste jaartal (4 cijfers) uit een datumstring; 0 als er geen is."""
    if not date_str:
        return 0
    m = re.search(r"(\d{4})", str(date_str))
    if m:
        year = int(m.group(1))
        if 0 < year <= 2100:
            return year
    return 0


def extract_isbn(identifier):
    """
    Haal een geldige ISBN-10 of ISBN-13 uit een identifier-string.
    Geeft '' terug als de identifier geen ISBN is.
    """
    if not identifier:
        return ""
    cleaned = re.sub(r"(?i)^isbn[:\s]*", "", str(identifier).strip())
    cleaned = re.sub(r"[-\s]", "", cleaned)
    if re.fullmatch(r"\d{9}[\dXx]", cleaned) or re.fullmatch(r"97[89]\d{10}", cleaned):
        return cleaned
    return ""


def _surname_key(surname):
    """Normaliseer een achternaam voor vergelijking: geen spaties/streepjes."""
    return re.sub(r"[\s\-_]+", "", surname or "").lower()


def split_creators(creator_str):
    """Split een creator-string op ';' in individuele auteursnamen."""
    if not creator_str:
        return []
    return [p.strip() for p in creator_str.split(";") if p.strip()]


def find_first_subject(subj_list):
    """Vind het eerste onderwerp in een lijst."""
    if not subj_list:
        return ""
    for first in subj_list:
        if first and isinstance(first, str):
            return first.strip()
    return ""


def split_author_names(name):
    """
    Split auteurstrings op komma's.
    'A, B, C' -> ['A', 'B', 'C']
    """
    if not name:
        return []
    parts = [p.strip() for p in name.split(",")]
    return [p for p in parts if p]
