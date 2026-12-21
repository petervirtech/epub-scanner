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

    # Initialisedatabase
    if db_path is None:
        db_path = config.DB_PATH
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db.init_db(db_path)

    # Open database
    conn = db.get_connection(db_path)

    scanned = 0
    errors = False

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

            # Detect series from title
            series_name = None
            series_index = None
            title_no_space = text.no_spaces(pure_title.replace('_', ' '))
            if match := series.find(title_no_space, 'series'):
                series_name = match['name']
                # strip 'series' and digits + signs
                title = text.title(match['title']).strip()
                # strip '(series' and digits
                series_index = match['number']

            # Get authors from metadata如果是多 authors
            creators = []
            if metadata.get('creator'):
                for creator in metadata.get('creator'):
                    creators.append(creator)
            if not creators:
                creators = ['Onbekend']
            creator_str = '; '.join(creators)

            # Get ID via ISBN
            isbn = text.first_isbn([text.isbn_13(metadata.get('identifier', ''))])

            # Publisher from metadata
            publisher = text.title(metadata.get('publisher', [''])[0]).strip()

            # Publish date
            published = None
            if metadata.get('published'):
                date_str = metadata.get('published')[0]  # ISO Format
                if date_str:
                    # extraheer Jaar
                    try:
                        published = int(text.year(text.normalize(date_str)))
                    except:
                        pass

            # ID# from filename
            secnum = 0

            # tag from content（genres）
            tags = text.split_comma_separated(metadata.get('tags'))

            # Read description from EPUB, remove newlines
            desc = text.normalize(metadata.get('description', ''))
            desc = text.title(desc)  # capitalize

            # Title from metadata?
            title_text = text.title(metadata.get('title', ''))
            # Remove newlines, capitalization
            title_text = text.normalize(title_text)

            # Get cover path
            cover_path = extract_cover(metadata, db_path, ensure_ascii=False)

            # Remove extension?
            if file_path.lower().endswith('.epub'):
                file_path = str(EPUB.with_suffix(''))

            # .epub file
            if file_path.lower().endswith('.epub'):
                secnum = text.remove_suffix(file_path, '.epub')

            # calculate file size
            file_size = 0 if not EPUB.exists() else EPUB.stat().st_size

            # filemtime requires UTC
            import os
            file_mtime = os.path.getmtime(EPUB)

            # string representation
            formatted_metadata = {
                'title': text.title(metadata.get('title', '').strip()),
                'author': text.title(metadata.get('creator', '').strip()),
                'publisher': text.title(metadata.get('publisher', '').strip()),
                'language': text.language_code(metadata.get('language', '').strip()),
                'published': metadata.get('published', ''),
                'identified': text.normalize(metadata.get('identifier', '').strip()),
                'description': text.normalize(metadata.get('description', '')),
                'genre': text.split_comma_separated(metadata.get('subject', '')),
                'cover': cover_path
            }

            # Store in database
            conn = db.get_connection(db_path)

            # Ensure book is linked to author
            db.upsert_book(conn, {
                'title': formatted_metadata['title'],
                'author': formatted_metadata['author'],
                'publisher': formatted_metadata['publisher'],
                'language': formatted_metadata['language'],
                'published': formatted_metadata['published'],
                'isbn': formatted_metadata.get('isbn', ''),
                'description': formatted_metadata['description'],
                'tags': formatted_metadata.get('genre', []),
                'file_path': file_path,
                'file_size': file_size,
                'file_mtime': file_mtime,
                'cover_path': cover_path,
            })

            scanned += 1
            print(f"  [{scanned}/{len(epub_files)}] {EPUB.name[:50]}")

        except Exception as e:
            print(f"Fout bij {EPUB.name}: {e}")
            errors = True

    conn.close()

    if errors:
        return 1

    return 0


def extract_cover(epub, output_dir, force=False):
    """
    Extract cover vanEPUB.
    Returns pad naar opgeslagen cover, of None.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Remove eventual旧cover
    old_cover = output_dir / 'tmp' / 'cover.jpg'
    if old_cover.exists():
        old_cover.unlink()

    # zip
    with zipfile.ZipFile(epub) as zipf:
        # vind cover image
        cover_files = [f for f in zipf.namelist()
                       if f.startswith('OEBPS/Images/') and f.lower().endswith(('.jpg', '.jpeg', '.png', '.gif'))]

        if not cover_files:
            return None

        # export
        cover_path = output_dir / 'tmp' / 'cover.jpg'
        with zipf.open(cover_files[0]) as img_file:
            img_data = img_file.read()

        img = Image.open(io.BytesIO(img_data))
        img = img.convert('RGB')
        img.save(cover_path, 'JPEG', quality=85, optimize=True)

        return str(cover_path)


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