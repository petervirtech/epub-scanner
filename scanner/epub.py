"""Uitlezen van EPUB metadata uit content.opf.

De parser werkt op basis van element-locals (zonder namespace-prefix),
zodat zowel EPUB 2.0 (dc:)- als EPUB 3.0-stijlen worden ondersteund.
"""
import html
import posixpath
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


def _local(tag):
    """Strip namespace uit een ElementTree-tag: '{ns}title' -> 'title'."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _find_opf_path(zf):
    """Vind het pad van de OPF via META-INF/container.xml, anders eerste .opf."""
    try:
        if "META-INF/container.xml" in zf.namelist():
            root = ET.fromstring(zf.read("META-INF/container.xml"))
            for el in root.iter():
                if _local(el.tag) == "rootfile":
                    full_path = el.get("full-path")
                    if full_path:
                        return full_path
    except Exception:
        pass
    for name in zf.namelist():
        if name.lower().endswith(".opf"):
            return name
    return None


def _children_by_local(elem, local_name):
    return [child for child in elem if _local(child.tag) == local_name]


def _first_text(elem, local_name):
    for child in _children_by_local(elem, local_name):
        if child.text and child.text.strip():
            return child.text.strip()
    return ""


def _clean_text(text):
    """Verwijder HTML-tags/entities en normaliseer whitespace."""
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _find_cover_href(root, opf_dir):
    """Zoek de cover-href: meta name=cover, dan manifest properties, dan heuristiek."""
    # 1. <meta name="cover" content="..."/> (EPUB 2.0)
    for el in root.iter():
        if _local(el.tag) == "meta" and el.get("name") == "cover":
            href = el.get("content")
            if href:
                return posixpath.normpath(posixpath.join(opf_dir, href))

    # 2. manifest item met properties="cover-image" (EPUB 3.0)
    for el in root.iter():
        if _local(el.tag) == "item" and "cover-image" in (el.get("properties") or ""):
            href = el.get("href")
            if href:
                return posixpath.normpath(posixpath.join(opf_dir, href))

    # 3. eerste image-item waarvan de href 'cover' bevat
    for el in root.iter():
        if _local(el.tag) == "item" and (el.get("media-type") or "").startswith("image/"):
            if "cover" in (el.get("href") or "").lower():
                return posixpath.normpath(posixpath.join(opf_dir, el.get("href")))

    # 4. eerste image-item
    for el in root.iter():
        if _local(el.tag) == "item" and (el.get("media-type") or "").startswith("image/"):
            href = el.get("href")
            if href:
                return posixpath.normpath(posixpath.join(opf_dir, href))
    return None


def read_epub(path):
    """
    Lees metadata uit een EPUB.

    Geeft terug: dict met title, creators (lijst), publisher, date, language,
    subjects (lijst), description, identifier, cover_href, epub_version,
    file_path, file_size, file_mtime.
    """
    path = Path(path)
    result = {
        "title": "",
        "creators": [],
        "publisher": "",
        "date": "",
        "language": "",
        "subjects": [],
        "description": "",
        "identifier": "",
        "cover_href": None,
        "epub_version": "",
        "file_path": str(path),
        "file_size": path.stat().st_size if path.exists() else 0,
        "file_mtime": path.stat().st_mtime if path.exists() else 0,
    }

    try:
        with zipfile.ZipFile(path) as zf:
            opf_path = _find_opf_path(zf)
            if not opf_path:
                return result

            root = ET.fromstring(zf.read(opf_path).decode("utf-8", errors="replace"))
            result["epub_version"] = root.get("version", "")

            metadata = None
            for el in root.iter():
                if _local(el.tag) == "metadata":
                    metadata = el
                    break
            if metadata is None:
                return result

            result["title"] = _first_text(metadata, "title")
            result["publisher"] = _first_text(metadata, "publisher")
            result["date"] = _first_text(metadata, "date")
            result["language"] = _first_text(metadata, "language")

            result["creators"] = [
                c.text.strip()
                for c in _children_by_local(metadata, "creator")
                if c.text and c.text.strip()
            ]

            subjects = []
            for subj in _children_by_local(metadata, "subject"):
                if subj.text:
                    subjects.extend(p.strip() for p in subj.text.split(",") if p.strip())
            result["subjects"] = subjects

            desc_el = next(iter(_children_by_local(metadata, "description")), None)
            if desc_el is not None:
                result["description"] = _clean_text("".join(desc_el.itertext()))

            # Identifier: prefereer ISBN-scheme, anders eerste identifier.
            identifiers = _children_by_local(metadata, "identifier")
            chosen = ""
            for ident in identifiers:
                scheme = next(
                    (v for k, v in ident.attrib.items() if _local(k) == "scheme"), ""
                )
                if ident.text and "isbn" in scheme.lower():
                    chosen = ident.text.strip()
                    break
            if not chosen:
                for ident in identifiers:
                    if ident.text and ident.text.strip():
                        chosen = ident.text.strip()
                        break
            result["identifier"] = chosen

            opf_dir = posixpath.dirname(opf_path)
            result["cover_href"] = _find_cover_href(root, opf_dir)

    except Exception as e:
        print(f"Fout bij inlezen van {path}: {e}")

    return result
