#!/usr/bin/env python3
"""
EPUB metadata scanner
LeestEPUBbestanden, extraheert metadata, en importeert in SQLite.
"""
import argparse
import sys
from pathlib import Path

# voeg toe aan PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from scanner import epub, normalize, db, queries


def scan_folder(folder_path, db_path=None, max_depth=3):
    """
    Scan een folder for EPUBs en importeer in database.
    """
    folder_path = Path(folder_path)
    if not folder_path.is_dir():
        print(f"Error: {folder_path} is geen folder")
        return 0

    # VindEPUBbestanden
    epub_files = list(folder_path.glob("**/*.epub"))
    print("GevondenEPUBs:")
    for EPUB in epub_files[:10]:
        print(f"  {EPUB.name}")
    if len(epub_files) > 10:
        print(f"  ... en {len(epub_files) - 10} meer")

    # Initialiseer database
    if db_path is None:
        db_path = config.DB_PATH
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # Verwijder bestaande database
    if db_path.exists():
        db_path.unlink()

    # Initialisedatabase
    conn = db.get_connection(db_path)

    scanned = 0

    for EPUB in epub_files:
        try:
            # Read metadata
            metadata = epub.read_epub(EPUB)

            # Extract file path
            file_path = str(EPUB.resolve())

            # Read dimensions from cover
            cover_path = extract_cover(EPUB, db_path)

            # Pure title from filename
            pure_title = delete_suffix(EPUB.name)

            # Get authors from metadata
            authors = []
            if metadata.get('creator'):
                authors = [author.strip() for author in metadata.get('creator', '').split(';')]
            if not authors:
                authors = ['Onbekend']
            author_str = '; '.join(authors)

            # Get ID via ISBN
            isbn = metadata.get('identifier', '')

            # Publisher from metadata
            publisher = metadata.get('publisher', [''])[0]

            # Publish date
            published = metadata.get('published', '')

            # Language
            language = metadata.get('language', '')

            # Subjects/genres
            subjects = metadata.get('subject', [])
            if subjects:
                subjects = [s.strip() for s in subjects]

            # Description
            description = metadata.get('description', '')
            if description:
                description = description.strip()

            # Store in database
            db.upsert_book(conn, {
                'title': metadata.get('title', ''),
                'author': author_str,
                'publisher': publisher,
                'language': language,
                'published': published,
                'isbn': isbn,
                'description': description,
                'tags': subjects,
                'file_path': file_path,
                'file_size': EPUB.stat().st_size if EPUB.exists() else 0,
                'file_mtime': EPUB.stat().st_mtime if EPUB.exists() else 0,
                'cover_path': cover_path,
            })

            scanned += 1
            print(f"  [{scanned}/{len(epub_files)}] {EPUB.name[:50]}")

        except Exception as e:
            print(f"Fout bij {EPUB.name}: {e}")

    conn.close()

    return scanned


def extract_cover(epub_path, output_dir):
    """
    Extract cover vanEPUB.
    Returns: pad naar opgeslagen cover, of None.
    """
    from PIL import Image
    import io

    epub_path = Path(epub_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(epub_path) as z:
            # vind alle image bestanden
            image_files = [n for n in z.namelist() if n.lower().endswith((".jpg", ".jpeg", ".png", ".gif"))]

            if not image_files:
                return None

            # first image met 'cover' erin, of de eerste
            cover_image = None
            for img in image_files:
                if "cover" in img.lower():
                    cover_image = img
                    break

            if cover_image is None:
                cover_image = image_files[0]

            output_path = output_dir / f"{epub_path.stem}_cover.jpg"

            with z.open(cover_image) as img_file:
                img_data = img_file.read()

            img = Image.open(io.BytesIO(img_data))

            # convert naar RGB
            if img.mode != "RGB":
                img = img.convert("RGB")

            # resize tot maximum breedte
            max_width = 1200
            if img.width > max_width:
                ratio = max_width / img.width
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

            # save
            img.save(output_path, "JPEG", quality=85, optimize=True)

            return str(output_path)

    except Exception as e:
        print(f"Fout bij extractie van cover van {epub_path}: {e}")
        return None


def delete_suffix(path):
    """
    Verwijder bestandsextensie.
    """
    return Path(path).stem


def main():
    parser = argparse.ArgumentParser(description='ScanEPUBfolder')
    parser.add_argument('folder', help='Pad naarEPUBfolder')
    parser.add_argument('--db', help='Pad naarSQLite database (default: ~/.epub_scanner/library.db)')

    args = parser.parse_args()

    if args.db:
        db_path = Path(args.db)
    else:
        db_path = config.DB_PATH

    scan_folder(Path(args.folder), db_path)


if __name__ == '__main__':
    main()