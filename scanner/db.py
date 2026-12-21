"""Database operaties en queries."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config


def get_connection(db_path=None):
    """Get database connection."""
    if db_path is None:
        db_path = config.DB_PATH

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=None):
    """Initialiseer de database met schema."""
    if db_path is None:
        db_path = config.DB_PATH

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")

    conn.executescript("""
    -- Boeken tabel
    CREATE TABLE IF NOT EXISTS books (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        sort_title TEXT,
        subtitle TEXT,
        series TEXT,
        series_number REAL,
        genre TEXT,
        publisher TEXT,
        published_date TEXT,
        language_code TEXT,
        author_name TEXT,
        author_sortname TEXT,
        author_lf_name TEXT,
        author_front_name TEXT,
        pub_year INTEGER,
        publisher_place TEXT,
        isbn TEXT,

        description TEXT,
        cover_image TEXT,
        file_path TEXT,

        -- EPUB metadata
        epub_version TEXT,
        opf_metadata TEXT,

        -- Enrichment via externe bronnen
        enriched_source TEXT,
        enriched_url TEXT,
        enriched_at TEXT,

        -- Timestamps
        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_modified TIMESTAMP,

        -- Indexering
        file_size INTEGER,
        file_mtime REAL,

        UNIQUE(file_path)
    );

    -- Auteurs
    CREATE TABLE IF NOT EXISTS authors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        author_name TEXT UNIQUE NOT NULL,
        author_sortname TEXT,
        author_lf_name TEXT,
        author_front_name TEXT,

        book_count INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Series
    CREATE TABLE IF NOT EXISTS series (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        series_name TEXT UNIQUE NOT NULL,
        series_sortname TEXT,

        book_count INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Tags/genres
    CREATE TABLE IF NOT EXISTS tags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tag_name TEXT UNIQUE NOT NULL,
        tag_color TEXT DEFAULT '#4A90E2',

        book_count INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Talen
    CREATE TABLE IF NOT EXISTS languages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lang_code TEXT UNIQUE NOT NULL,
        lang_name TEXT,

        book_count INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Publishers
    CREATE TABLE IF NOT EXISTS publishers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        publisher_name TEXT UNIQUE NOT NULL,
        publisher_sortname TEXT,

        book_count INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Boeken-Auteuren link
    CREATE TABLE IF NOT EXISTS book_authors (
        book_id INTEGER NOT NULL,
        author_id INTEGER NOT NULL,

        PRIMARY KEY (book_id, author_id),
        FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE CASCADE,
        FOREIGN KEY (author_id) REFERENCES authors (id) ON DELETE CASCADE
    );

    -- Boeken-Series link
    CREATE TABLE IF NOT EXISTS book_series (
        book_id INTEGER NOT NULL,
        series_id INTEGER NOT NULL,

        PRIMARY KEY (book_id, series_id),
        FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE CASCADE,
        FOREIGN KEY (series_id) REFERENCES series (id) ON DELETE CASCADE
    );

    -- Boeken-Genres link
    CREATE TABLE IF NOT EXISTS book_tags (
        book_id INTEGER NOT NULL,
        tag_id INTEGER NOT NULL,

        PRIMARY KEY (book_id, tag_id),
        FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE CASCADE,
        FOREIGN KEY (tag_id) REFERENCES tags (id) ON DELETE CASCADE
    );

    -- Indexen voor performance
    CREATE INDEX IF NOT EXISTS idx_books_title ON books(title);
    CREATE INDEX IF NOT EXISTS idx_books_author ON books(author_name);
    CREATE INDEX IF NOT EXISTS idx_books_series ON books(series);
    CREATE INDEX IF NOT EXISTS idx_books_language ON books(language_code);
    CREATE INDEX IF NOT EXISTS idx_books_pub_year ON books(pub_year);
    CREATE INDEX IF NOT EXISTS idx_books_publisher ON books(publisher);
    CREATE INDEX IF NOT EXISTS idx_books_identifier ON books(isbn);
    CREATE INDEX IF NOT EXISTS idx_books_timestamp ON books(added_at);

    CREATE INDEX IF NOT EXISTS idx_authors_name ON authors(author_name);
    CREATE INDEX IF NOT EXISTS idx_authors_sortname ON authors(author_sortname);

    CREATE INDEX IF NOT EXISTS idx_series_name ON series(series_name);

    CREATE INDEX IF NOT EXISTS idx_tags_name ON tags(tag_name);

    CREATE INDEX IF NOT EXISTS idx_languages_code ON languages(lang_code);

    CREATE INDEX IF NOT EXISTS idx_publishers_name ON publishers(publisher_name);
    """)

    conn.commit()
    conn.close()


def migrate(db_path=None):
    """Voeg kolommen toe die later zijn toegevoegd (bestaande databases)."""
    if db_path is None:
        db_path = config.DB_PATH

    conn = sqlite3.connect(db_path)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(books)")}
    for column in ("enriched_source", "enriched_url", "enriched_at"):
        if column not in columns:
            conn.execute(f"ALTER TABLE books ADD COLUMN {column} TEXT")
    conn.commit()
    conn.close()


def upsert_book(conn, book_data):
    """
    Insert of update een boek op basis van file_path.
    Geeft (book_id, is_new) terug. Commit gebeurt door de aanroeper.
    """
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM books WHERE file_path = ?", (book_data["file_path"],))
    row = cursor.fetchone()

    values = (
        book_data.get("title", ""),
        book_data.get("sort_title", ""),
        book_data.get("subtitle", ""),
        book_data.get("series", ""),
        book_data.get("series_number", 0),
        book_data.get("genre", ""),
        book_data.get("publisher", ""),
        book_data.get("published_date", ""),
        book_data.get("language_code", ""),
        book_data.get("author_name", ""),
        book_data.get("author_sortname", ""),
        book_data.get("author_lf_name", ""),
        book_data.get("author_front_name", ""),
        book_data.get("pub_year", 0),
        book_data.get("publisher_place", ""),
        book_data.get("isbn", ""),
        book_data.get("description", ""),
        book_data.get("cover_image", ""),
        book_data.get("file_path", ""),
        book_data.get("epub_version", ""),
        book_data.get("opf_metadata", ""),
        book_data.get("file_size", 0),
        book_data.get("file_mtime", 0),
    )

    if row:
        cursor.execute("""
            UPDATE books
            SET title = ?, sort_title = ?, subtitle = ?, series = ?, series_number = ?,
                genre = ?, publisher = ?, published_date = ?, language_code = ?,
                author_name = ?, author_sortname = ?, author_lf_name = ?,
                author_front_name = ?, pub_year = ?, publisher_place = ?, isbn = ?,
                description = ?, cover_image = ?, file_path = ?,
                epub_version = ?, opf_metadata = ?,
                updated_at = CURRENT_TIMESTAMP, last_modified = ?,
                file_size = ?, file_mtime = ?
            WHERE id = ?
        """, values + (book_data.get("file_mtime", 0), row[0]))
        return row[0], False

    cursor.execute("""
        INSERT INTO books (
            title, sort_title, subtitle, series, series_number,
            genre, publisher, published_date, language_code,
            author_name, author_sortname, author_lf_name, author_front_name,
            pub_year, publisher_place, isbn,
            description, cover_image, file_path,
            epub_version, opf_metadata,
            file_size, file_mtime
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, values)
    return cursor.lastrowid, True


def ensure_author(conn, author_name, sortname="", lf_name="", front_name=""):
    """Insert auteur als die nog niet bestaat; geeft het author_id terug."""
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM authors WHERE author_name = ?", (author_name,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute(
        """
        INSERT INTO authors (author_name, author_sortname, author_lf_name,
                             author_front_name, book_count)
        VALUES (?, ?, ?, ?, 0)
        """,
        (author_name, sortname, lf_name, front_name),
    )
    return cursor.lastrowid


def ensure_series(conn, series_name):
    """Insert series als die nog niet bestaat; geeft het series_id terug."""
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM series WHERE series_name = ?", (series_name,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute(
        "INSERT INTO series (series_name, series_sortname, book_count) VALUES (?, ?, 0)",
        (series_name, series_name),
    )
    return cursor.lastrowid


def ensure_tag(conn, tag_name):
    """Insert tag als die nog niet bestaat; geeft het tag_id terug."""
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM tags WHERE tag_name = ?", (tag_name,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute(
        "INSERT INTO tags (tag_name, tag_color, book_count) VALUES (?, '#4A90E2', 0)",
        (tag_name,),
    )
    return cursor.lastrowid


def ensure_language(conn, lang_code, lang_name=None):
    """Insert taal als die nog niet bestaat; geeft het language_id terug."""
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM languages WHERE lang_code = ?", (lang_code,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute(
        "INSERT INTO languages (lang_code, lang_name, book_count) VALUES (?, ?, 0)",
        (lang_code, lang_name or lang_code),
    )
    return cursor.lastrowid


def ensure_publisher(conn, publisher_name):
    """Insert uitgever als die nog niet bestaat; geeft het publisher_id terug."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id FROM publishers WHERE publisher_name = ?", (publisher_name,)
    )
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute(
        """
        INSERT INTO publishers (publisher_name, publisher_sortname, book_count)
        VALUES (?, ?, 0)
        """,
        (publisher_name, publisher_name),
    )
    return cursor.lastrowid


def link_book_author(conn, book_id, author_id):
    """Link boek en auteur (idempotent)."""
    conn.execute(
        "INSERT OR IGNORE INTO book_authors (book_id, author_id) VALUES (?, ?)",
        (book_id, author_id),
    )


def link_book_series(conn, book_id, series_id):
    """Link boek en series (idempotent)."""
    conn.execute(
        "INSERT OR IGNORE INTO book_series (book_id, series_id) VALUES (?, ?)",
        (book_id, series_id),
    )


def link_book_tag(conn, book_id, tag_id):
    """Link boek en tag (idempotent)."""
    conn.execute(
        "INSERT OR IGNORE INTO book_tags (book_id, tag_id) VALUES (?, ?)",
        (book_id, tag_id),
    )


def recompute_counts(conn):
    """Herbereken book_count voor alle entiteitstabellen na een scan."""
    conn.execute(
        """
        UPDATE authors SET book_count = (
            SELECT COUNT(*) FROM book_authors WHERE book_authors.author_id = authors.id
        )
        """
    )
    conn.execute(
        """
        UPDATE series SET book_count = (
            SELECT COUNT(*) FROM book_series WHERE book_series.series_id = series.id
        )
        """
    )
    conn.execute(
        """
        UPDATE tags SET book_count = (
            SELECT COUNT(*) FROM book_tags WHERE book_tags.tag_id = tags.id
        )
        """
    )
    conn.execute(
        """
        UPDATE languages SET book_count = (
            SELECT COUNT(*) FROM books WHERE books.language_code = languages.lang_code
        )
        """
    )
    conn.execute(
        """
        UPDATE publishers SET book_count = (
            SELECT COUNT(*) FROM books WHERE books.publisher = publishers.publisher_name
        )
        """
    )
    conn.commit()
