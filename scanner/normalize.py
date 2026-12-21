"Normalizeer en parse EPUB metadata."""
import re
import html


def strip_html(text):
    """Verwijder HTML tags en decode HTML entities."""
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r'<[^>]+>', '', text)
    return text.strip()


def split_title_substring(title):
    """
    Split een titel in hoofdtitel en ondertitel.
    'De zwartrijder: een thriller' -> ('De zwartrijder', 'een thriller')
    """
    if not title:
        return "", ""

    # probeer op dubbele punt
    if ":" in title:
        parts = title.split(":", 1)
        return parts[0].strip(), parts[1].strip()

    return title, ""


def parse_filename(filename):
    """
    Parse 'Achternaam, Voornaam - Titel.ext'.
    Geeft terug: (auteur, titel, reeks, series_nummer)
    """
    if not filename:
        return "", "", "", ""

    # verwijder extensie
    name = filename.rsplit(".", 1)[0]

    # split op " - "
    parts = name.split(" - ")

    auteur = ""
    titel = ""
    reeks = ""
    series_nummer = ""

    if len(parts) >= 2:
        # eerste deel is auteur
        auteur_part = parts[0].strip()

        # laatste deel is titel, embedded series in haakjes
        title_part = " - ".join(parts[1:]).strip()

        # check for series in title
        series_match = re.search(r'\[([^\]]+)\]', title_part)
        if series_match:
            reeks_info = series_match.group(1)
            # remove '[...]' from title
            title_part = re.sub(r'\s*\[[^\]]+\]', '', title_part).strip()

            # check for series number
            number_match = re.search(r'(\d+)$', reeks_info)
            if number_match:
                series_nummer = number_match.group(1)
                reeks_naam = re.sub(r'\s*\d+$', '', reeks_info).strip()
            else:
                reeks_naam = reeks_info.strip()

            if reeks_naam:
                reeks = reeks_naam

        auteur = auteur_part
        titel = title_part

    return auteur, titel, reeks, series_nummer


def normalize_language(code):
    """Normalize taalcodes."""
    if not code:
        return ""

    code = code.lower().strip()

    # mapping van ISO 639-1 naar onze form
    mapping = {
        'b': 'nl',
        'eng': 'en',
        'en': 'en',
        'nl': 'nl',
        'fr': 'fr',
        'de': 'de',
        'ru': 'ru',
        'it': 'it',
        'es': 'es',
        'pt': 'pt',
        'und': 'und',
        'zle': 'zle',
        'cz': 'cs',
        'sl': 'sl',
        'pl': 'pl',
        'lv': 'lv',
        'lt': 'lt',
        'hu': 'hu',
        'et': 'et',
        'fi': 'fi',
        'sv': 'sv',
        'da': 'da',
        'is': 'is',
        'no': 'no',
        'el': 'el',
        'tr': 'tr',
        'cs': 'cs',
        'sk': 'sk',
        'bs': 'bs',
        'sr': 'sr',
        'sh': 'sh',
        'bg': 'bg',
        'la': 'la',
        'az': 'az',
        'kk': 'kk',
        'hy': 'hy',
        'ka': 'ka',
        'ro': 'ro',
    }

    return mapping.get(code, code)


def normalize_subject(subjects):
    """Normaliseer subjecten/genres."""
    if not subjects:
        return []

    # split op komma
    if isinstance(subjects, str):
        parts = [s.strip() for s in subjects.split(",")]
    else:
        parts = [str(s).strip() for s in subjects]

    # remove empty, dedupe, strip leading/trailing whitespace
    return [p for p in parts if p]


def format_author_name(name):
    """
    'Achternaam, Voornaam' -> 'Voornaam Achternaam'
    'Pieter Aspe' -> 'Pieter Aspe'
    """
    if not name:
        return ""

    # check for "Achternaam, Voornaam"
    if "," in name:
        parts = name.split(",", 1)
        if len(parts) == 2:
            achternaam = parts[0].strip()
            voornaam = parts[1].strip()

            # check for dubbele initialen
            if "." in voornaam:
                parts = voornaam.split(".")
                voornaam = ".".join([p.strip() for p in parts if p.strip()])

            return f"{voornaam} {achternaam}"

    # gewone "Voornaam Achternaam"
    return name.strip()


def find_first_subject(subj_list):
    """Vind het eerste onderwerp in een lijst."""
    if not subj_list or len(subj_list) == 0:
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