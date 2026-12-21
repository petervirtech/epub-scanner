#!/usr/bin/env python3
"""
EPUB metadata scanner.
Leest EPUB-bestanden, extraheert metadata en covers, en importeert dit in SQLite.

Gebruik:
    python scan.py "pad/naar/epub-folder" [--db pad/naar/db] [--covers pad/naar/covers]
"""
import argparse
import json
import sys
from pathlib import Path

# voeg project root toe aan PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from scanner import db, epub, normalize
from scanner.cover import extract_cover


def scan_folder(folder_path, db_path=None, covers_dir=None, keep_existing=False):
    """
    Scan een folder voor EPUBs en importeer in database.
    Geeft het aantal verwerkte bestanden terug.
    """
    folder_path = Path(folder_path)
    if not folder_path.is_dir():
        print(f"Error: {folder_path} is geen folder")
        return 0

    epub_files = sorted(folder_path.glob("**/*.epub"))
    print(f"Gevonden {len(epub_files)} EPUB-bestanden.")

    if db_path is None:
        db_path = config.DB_PATH
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    if not keep_existing and db_path.exists():
        db_path.unlink()

    if covers_dir is None:
        covers_dir = config.COVERS_DIR
    covers_dir = Path(covers_dir)
    covers_dir.mkdir(parents=True, exist_ok=True)

    db.init_db(db_path)
    conn = db.get_connection(db_path)

    scanned = 0
    errors = 0
    for epub_file in epub_files:
        try:
            meta = epub.read_epub(epub_file)
            file_path = str(epub_file.resolve())

            # Titel/auteur: metadata eerst, anders bestandsnaam.
            fn_author, fn_title, fn_series, fn_number = normalize.parse_filename(epub_file.name)
            title = meta.get("title") or fn_title
            if not title:
                title = epub_file.stem

            # Auteurs: creators uit metadata, anders bestandsnaam-auteur.
            # Als een creator alleen initialen heeft ("Achternaam, J.") en de
            # bestandsnaam-auteur dezelfde achternaam draagt (na normalisatie
            # van spaties en streepjes), gebruik de volledige naam uit de
            # bestandsnaam.
            creators = meta.get("creators") or []
            if fn_author:
                fn_display = normalize.format_author_name(fn_author)
                fn_last_norm = normalize._surname_key(fn_author.split(",", 1)[0])
                expanded = []
                for c in creators:
                    if "," in c:
                        last_part, first_part = (p.strip() for p in c.split(",", 1))
                        if (
                            first_part
                            and all(tok.rstrip(".").isalpha() and len(tok.rstrip(".")) == 1 for tok in first_part.split())
                            and normalize._surname_key(last_part) == fn_last_norm
                        ):
                            expanded.append(fn_display)
                            continue
                    expanded.append(c)
                creators = expanded or [fn_author]
            if not creators:
                creators = ["Onbekend"]

            author_names = [normalize.format_author_name(c) for c in creators]
            author_name = "; ".join(author_names)
            display, sortname, lf_name, front_name = normalize.parse_author_name(author_names[0])

            # Serie: metadata heeft geen serieveld; gebruik bestandsnaam.
            series = fn_series or ""
            try:
                series_number = float(fn_number) if fn_number else 0.0
            except ValueError:
                series_number = 0.0

            genre = normalize.find_first_subject(meta.get("subjects", []))
            tags = normalize.normalize_subject(meta.get("subjects", []))
            language_code = normalize.normalize_language(meta.get("language", ""))
            publisher = meta.get("publisher", "") or ""
            published_date = meta.get("date", "") or ""
            pub_year = normalize.parse_pub_year(published_date)
            isbn = normalize.extract_isbn(meta.get("identifier", ""))

            cover_path = extract_cover(epub_file, covers_dir, meta.get("cover_href"))
            main_title, subtitle = normalize.split_title_substring(title)

            book_id, is_new = db.upsert_book(conn, {
                "title": main_title,
                "sort_title": normalize.make_sort_title(main_title),
                "subtitle": subtitle,
                "series": series,
                "series_number": series_number,
                "genre": genre,
                "publisher": publisher,
                "published_date": published_date,
                "language_code": language_code,
                "author_name": author_name,
                "author_sortname": sortname,
                "author_lf_name": lf_name,
                "author_front_name": front_name,
                "pub_year": pub_year,
                "publisher_place": "",
                "isbn": isbn,
                "description": meta.get("description", ""),
                "cover_image": cover_path or "",
                "file_path": file_path,
                "epub_version": meta.get("epub_version", ""),
                "opf_metadata": json.dumps({
                    "title": meta.get("title", ""),
                    "creators": meta.get("creators", []),
                    "publisher": publisher,
                    "date": published_date,
                    "language": meta.get("language", ""),
                    "subjects": meta.get("subjects", []),
                    "identifier": meta.get("identifier", ""),
                    "cover_href": meta.get("cover_href"),
                    "epub_version": meta.get("epub_version", ""),
                }, ensure_ascii=False),
                "file_size": epub_file.stat().st_size if epub_file.exists() else 0,
                "file_mtime": epub_file.stat().st_mtime if epub_file.exists() else 0,
            })

            # Link auteurs
            for name in author_names:
                d, s, lf, front = normalize.parse_author_name(name)
                db.link_book_author(conn, book_id, db.ensure_author(conn, name, s, lf, front))

            # Link series
            if series:
                db.link_book_series(conn, book_id, db.ensure_series(conn, series))

            # Link tags
            for tag in tags:
                db.link_book_tag(conn, book_id, db.ensure_tag(conn, tag))

            # Entiteiten zonder link-tabel: alleen registreren.
            if language_code:
                db.ensure_language(conn, language_code)
            if publisher:
                db.ensure_publisher(conn, publisher)

            conn.commit()
            scanned += 1
            if scanned <= 10 or scanned % 500 == 0:
                print(f"  [{scanned}/{len(epub_files)}] {epub_file.name[:60]}")
        except Exception as e:
            errors += 1
            print(f"Fout bij {epub_file.name}: {e}", file=sys.stderr)

    db.recompute_counts(conn)
    conn.close()

    print(f"Klaar: {scanned} verwerkt, {errors} fouten. Database: {db_path}")
    return scanned


def main():
    parser = argparse.ArgumentParser(description="Scan EPUB-folder")
    parser.add_argument("folder", help="Pad naar EPUB-folder")
    parser.add_argument("--db", help="Pad naar SQLite database (default: config.DB_PATH)")
    parser.add_argument("--covers", help="Map voor geëxtraheerde covers (default: config.COVERS_DIR)")
    parser.add_argument("--keep-existing", action="store_true",
                        help="Houd bestaande database; update bestaande boeken in plaats van opnieuw te bouwen")

    args = parser.parse_args()

    scan_folder(
        Path(args.folder),
        db_path=Path(args.db) if args.db else None,
        covers_dir=Path(args.covers) if args.covers else None,
        keep_existing=args.keep_existing,
    )


if __name__ == "__main__":
    main()
