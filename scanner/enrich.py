"""Enrichment via externe bronnen: Google Books en Open Library.

Zoekt voor een boek (op ISBN, anders op titel + auteur) in externe bronnen
en geeft genormaliseerde kandidaten terug, gescoord op overeenkomst met de
huidige metadata. Het toepassen van een kandidaat gebeurt in app.py.
"""
import difflib
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from scanner import normalize

TIMEOUT = 10
USER_AGENT = "epub-scanner/1.0"


def _fetch_json(url, params=None):
    """Haal JSON op; geeft None terug bij een fout."""
    try:
        resp = requests.get(
            url, params=params, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"Enrichment fetch mislukt ({url}): {e}")
        return None


def _parse_year(value):
    if not value:
        return 0
    m = re.search(r"(\d{4})", str(value))
    return int(m.group(1)) if m else 0


def _clean_isbn(value):
    cleaned = re.sub(r"[-\s]", "", str(value or ""))
    if re.fullmatch(r"\d{9}[\dXx]", cleaned) or re.fullmatch(r"97[89]\d{10}", cleaned):
        return cleaned
    return ""


def _upgrade_google_cover(url):
    """Google Books thumbnails met zoom=1 -> zoom=4 voor een grotere afbeelding."""
    if not url:
        return ""
    return re.sub(r"zoom=\d", "zoom=4", url)


def _google_isbn(volume_info):
    for ident in volume_info.get("industryIdentifiers") or []:
        if ident.get("type") == "ISBN_13":
            cleaned = _clean_isbn(ident.get("identifier"))
            if cleaned:
                return cleaned
    for ident in volume_info.get("industryIdentifiers") or []:
        if ident.get("type") == "ISBN_10":
            cleaned = _clean_isbn(ident.get("identifier"))
            if cleaned:
                return cleaned
    return ""


def search_google_books(isbn=None, title=None, author=None, max_results=None):
    """Zoek in Google Books; probeer eerst ISBN, anders titel + auteur."""
    queries = []
    if isbn:
        queries.append(f"isbn:{isbn}")
    if title or author:
        parts = []
        if title:
            parts.append(f'intitle:"{title}"')
        if author:
            parts.append(f'inauthor:"{author}"')
        queries.append(" ".join(parts))

    for q in queries:
        data = _fetch_json(
            config.GOOGLE_BOOKS_API,
            {"q": q, "maxResults": max_results or config.ENRICH_MAX_RESULTS},
        )
        if data and data.get("items"):
            return _parse_google_items(data["items"])
    return []


def _parse_google_items(items):
    candidates = []
    for item in items:
        vi = item.get("volumeInfo") or {}
        image_links = vi.get("imageLinks") or {}
        candidates.append(
            {
                "source": "Google Books",
                "source_key": "google",
                "source_url": vi.get("infoLink")
                or f"https://books.google.com/books?id={item.get('id', '')}",
                "title": vi.get("title", ""),
                "authors": vi.get("authors") or [],
                "publisher": vi.get("publisher", ""),
                "pub_year": _parse_year(vi.get("publishedDate")),
                "language": normalize.normalize_language(vi.get("language", "")),
                "description": vi.get("description", ""),
                "genres": vi.get("categories") or [],
                "isbn": _google_isbn(vi),
                "cover_url": _upgrade_google_cover(image_links.get("thumbnail", "")),
                "score": 0.0,
            }
        )
    return candidates


def search_openlibrary(isbn=None, title=None, author=None, max_results=None):
    """Zoek in Open Library; probeer eerst ISBN, anders titel + auteur."""
    queries = []
    if isbn:
        queries.append(f"isbn:{isbn}")
    if title or author:
        parts = []
        if title:
            parts.append(f'title:"{title}"')
        if author:
            parts.append(f'author:"{author}"')
        queries.append(" ".join(parts))

    for q in queries:
        data = _fetch_json(
            config.OPENLIBRARY_SEARCH,
            {
                "q": q,
                "limit": max_results or config.ENRICH_MAX_RESULTS,
                "fields": "title,author_name,publish_year,publisher,language,cover_i,isbn,key",
            },
        )
        docs = (data or {}).get("docs") or []
        if docs:
            return _parse_ol_docs(docs)
    return []


def _parse_ol_docs(docs):
    candidates = []
    for doc in docs:
        cover_i = doc.get("cover_i")
        key = doc.get("key") or ""
        candidates.append(
            {
                "source": "Open Library",
                "source_key": "openlibrary",
                "source_url": f"https://openlibrary.org{key}" if key else "https://openlibrary.org",
                "title": doc.get("title", ""),
                "authors": doc.get("author_name") or [],
                "publisher": (doc.get("publisher") or [""])[0],
                "pub_year": doc.get("publish_year") or 0,
                "language": normalize.normalize_language((doc.get("language") or [""])[0]),
                "description": "",
                "genres": [],
                "isbn": _clean_isbn((doc.get("isbn") or [""])[0]) if doc.get("isbn") else "",
                "cover_url": f"https://covers.openlibrary.org/b/id/{cover_i}-L.jpg" if cover_i else "",
                "score": 0.0,
            }
        )
    return candidates


def _last_names(names):
    return {n.split()[-1].lower() for n in names if n and n.split()}


def _score(candidate, book):
    score = 0.0
    if candidate.get("isbn") and book.get("isbn") and candidate["isbn"] == book["isbn"]:
        score += 5.0
    if candidate.get("title") and book.get("title"):
        score += 3.0 * difflib.SequenceMatcher(
            None, candidate["title"].lower(), book["title"].lower()
        ).ratio()
    if candidate.get("authors") and book.get("author_name"):
        book_authors = [a.strip() for a in book["author_name"].split(";") if a.strip()]
        if any(
            a.lower() in {b.lower() for b in book_authors}
            or _last_names([a]) & _last_names(book_authors)
            for a in candidate["authors"]
        ):
            score += 2.0
    if (
        candidate.get("language")
        and book.get("language_code")
        and candidate["language"] == book["language_code"]
    ):
        score += 1.0
    return score


def search_all(book):
    """Zoek in beide bronnen en geef gescoorde, gededupliceerde kandidaten."""
    isbn = book.get("isbn") or None
    title = book.get("title") or None
    author = (book.get("author_name") or "").split(";")[0].strip() or None

    candidates = search_google_books(isbn=isbn, title=title, author=author)
    time.sleep(config.ENRICH_DELAY)
    candidates += search_openlibrary(isbn=isbn, title=title, author=author)

    for candidate in candidates:
        candidate["score"] = _score(candidate, book)

    candidates.sort(key=lambda c: c["score"], reverse=True)

    seen = set()
    result = []
    for candidate in candidates:
        key = (
            candidate.get("source_key"),
            candidate.get("title", "").strip().lower(),
            (candidate["authors"][0].lower() if candidate.get("authors") else ""),
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(candidate)
    return result


def download_cover(url, output_path):
    """Download een cover-afbeelding naar output_path; geeft het pad of None."""
    if not url:
        return None
    try:
        resp = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        if not resp.headers.get("Content-Type", "").startswith("image/"):
            return None
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return str(output_path)
    except Exception as e:
        print(f"Cover download mislukt ({url}): {e}")
        return None
