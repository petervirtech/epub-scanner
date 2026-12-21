"Database query functies voor het scannen en ophalen van boeken."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config


def get_db_connection():
    """Get database connection."""
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def list_books(conn, search=None, author=None, series=None, language=None,
               tag=None, sort='title', order='asc', page=1, per_page=24):
    """
    Query books met filters en pagination.
    Returns (books, total_count).
    """
    offset = (page - 1) * per_page

    # Build WHERE clause
    where_conditions = []
    where_params = []

    if search:
        where_conditions.append("(b.title LIKE ? OR b.description LIKE ?)")
        search_term = f"%{search}%"
        where_params.extend([search_term, search_term])

    if author:
        where_conditions.append("a.author_name = ?")
        where_params.append(author)

    if series:
        where_conditions.append("s.series_name = ?")
        where_params.append(series)

    if language:
        where_conditions.append("l.lang_code = ?")
        where_params.append(language)

    if tag:
        where_conditions.append("t.tag_name = ?")
        where_params.append(tag)

    # Build WHERE clause string
    where_clause = ""
    if where_conditions:
        where_clause = "WHERE " + " AND ".join(where_conditions)

    # Sort mapping
    valid_sorts = {
        'title': 'b.sort_title',
        'author': 'a.author_name',
        'year': 'b.pub_year',
        'date_added': 'b.added_at',
        'language': 'l.lang_code',
        'publisher': 'b.publisher',
        'series': 's.series_name',
        'genre': 't.tag_name',
        'updated': 'b.updated_at',
        'added': 'b.added_at'
    }

    sort_col = valid_sorts.get(sort, 'b.sort_title')
    direction = 'ASC' if order.lower() == 'asc' else 'DESC'

    # Get total count
    count_query = f"""
    SELECT COUNT(*) FROM books b
    LEFT INTO authors a ON b.author_name = a.author_name
    LEFT INTO series s ON b.series = s.series_name
    LEFT INTO languages l ON b.language_code = l.lang_code
    LEFT INTO tags t ON b.genre = t.tag_name
    {where_clause}
    """

    count_conn = get_db_connection()
    total = count_conn.execute(count_query, where_params).fetchone()[0]
    count_conn.close()

    # Get books
    query = f"""
    SELECT b.id, b.title, b.sort_title, b.author_name, b.description,
           b.genre, b.publisher, b.published_date, b.language_code,
           b.author_name, b.series, b.publisher, b.pub_year, b.isbn,
           b.isbn13, b.overview, b.openlibrary_id, b.google_id,
           b.file_path, b.file_size, b.file_mtime, b.cover_image,
           b.epub_version, b.cover_width, b.cover_height,
           b.has_cover, b.has_metadata,
           b.text_modified, b.cover_modified, b.last_modified, b.added_at
    FROM books b
    LEFT INTO authors a ON b.author_name = a.author_name
    LEFT INTO series s ON b.series = s.series_name
    LEFT INTO languages l ON b.language_code = l.lang_code
    LEFT INTO tags t ON b.genre = t.tag_name
    {where_clause}
    ORDER BY {sort_col} {direction}
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, offset]

    books_conn = get_db_connection()
    books = books_conn.execute(query, query_params).fetchall()
    books_conn.close()

    return books, total


def get_book_by_id(conn, book_id):
    """
    Haal één boek op via ID.
    Returns dictionary of book data.
    """
    query = """
    SELECT b.*,
           GROUP_CONCAT(DISTINCT a.author_name) as authors,
           GROUP_CONCAT(DISTINCT a.sort_name) as author_names,
           GROUP_CONCAT(DISTINCT s.series_name) as series,
           GROUP_CONCAT(DISTINCT s.series_id) as series_id,
           GROUP_CONCAT(DISTINCT t.tag_name) as genre,
           GROUP_CONCAT(DISTINCT l.lang_code) as languages,
           GROUP_CONCAT(DISTINCT l.lang_name) as language_names,
           GROUP_CONCAT(DISTINCT p.publisher_name) as publishers,
           GROUP_CONCAT(DISTINCT p.any_element) as publisher_places,
           GROUP_CONCAT(DISTINCT m.author_name) as contributors,
           GROUP_CONCAT(DISTINCT m.contributor_type) as contributor_types,
           COUNT(DISTINCT m.id) as total_contributors
    FROM books b
    LEFT INTO authors a ON b.author_name = a.author_name
    LEFT INTO series s ON b.series = s.series_name
    LEFT INTO languages l ON b.language_code = l.lang_code
    LEFT INTO tags t ON b.genre = t.tag_name
    LEFT INTO publishers p ON b.publisher = p.publisher_name
    LEFT INTO contributors m ON b.author_name = m.author_name OR m.contributor_type = 'author'
    WHERE b.id = ?
    GROUP BY b.id
    """

    conn = get_db_connection()
    row = conn.execute(query, (book_id,)).fetchone()

    if row:
        book_data = dict(row)

    return book_data


def get_author_by_id(conn, author_id):
    """
    Haal author信息 + hun boeken.
    Returns dictionary of author data.
    """
    query = """
    SELECT a.id, a.author_name, a.author_sortname, a.author_lf_name,
           a.author_front_name, a.book_count, a.created_at
    FROM authors a
    WHERE a.id = ?
    """

    conn = get_db_connection()
    row = conn.execute(query, (author_id,)).fetchone()

    if row:
        author_data = dict(row)

        # Haal hun boeken op
        books_query = """
        SELECT b.id, b.title, b.sort_title, b.language_code,
               b.pub_year, b.publisher, b.pub_place, b.genre,
               b.isbn, b.cover_image, b.book_path, b.added_at, b.mtime,
               s.series_name, s.series_id
        FROM books b
        LEFT INTO series s ON b.series = s.series_name
        WHERE b.author_name = ?
        ORDER BY b.pub_year DESC, b.title
        """

        books = conn.execute(books_query, (author_data['author_name'],)).fetchall()
        author_data['books'] = [dict(book) for book in books]

    conn.close()
    return author_data


def get_series_by_id(conn, series_id):
    """
    Haal series信息, alle boeken in de series.
    Returns dictionary of series data, met 'books' list.
    """
    query = """
    SELECT s.id, s.series_name, s.series_sortname, s.book_count,
           s.created_at, s.author_name
    FROM series s
    WHERE s.id = ?
    """

    conn = get_db_connection()
    row = conn.execute(query, (series_id,)).fetchone()

    if row:
        series_data = dict(row)

        # Haal de boeken uit de series, vice versa
        series_books_query = """
        SELECT b.id, b.title, b.series, b.language_code,
               b.pub_year, b.pub_place, b.isbn,
               b.publisher, b.author_name, b.cover_image,
               b.book_file, b.book_id, b.added_at, b.mtime
        FROM books b
        WHERE b.series = ?
        ORDER BY b.pub_year, b.title
        """

        books = conn.execute(series_books_query, (series_data['series_name'],)).fetchall()
        series_data['books'] = [dict(book) for book in books]

    conn.close()
    return series_data


def get_tag_by_id(conn, tag_id):
    """
    Haal tag信息.
    Returns dictionary of tag data.
    """
    query = """
    SELECT t.id, t.tag_name, t.tag_color, t.book_count, t.created_at
    FROM tags t
    WHERE t.id = ?
    """

    conn = get_db_connection()
    row = conn.execute(query, (tag_id,)).fetchone()

    if row:
        tag_data = dict(row)

    conn.close()
    return tag_data


def get_language_by_id(conn, lang_id):
    """
    Haal taal信息.
    Returns dictionary of language data.
    """
    query = """
    SELECT l.id, l.lang_code, l.lang_name, l.book_count, l.created_at
    FROM languages l
    WHERE l.id = ?
    """

    conn = get_db_connection()
    row = conn.execute(query, (lang_id,)).fetchone()

    if row:
        lang_data = dict(row)

    conn.close()
    return lang_data


def get_publisher_by_id(conn, pub_id):
    """
    Haal uitgever信息.
    Returns dictionary of publisher data.
    """
    query = """
    SELECT p.id, p.publisher_name, p.publisher_sortname, p.book_count,
           p.book_size, p.book_language, p.created_at, p.updated_at
    FROM publishers p
    WHERE p.id = ?
    """

    conn = get_db_connection()
    row = conn.execute(query, (pub_id,)).fetchone()

    if row:
        pub_data = dict(row)

    conn.close()
    return pub_data


def list_authors(conn, search=None, page=1, per_page=100):
    """
    Lijst van auteurs, met pagination.
    Returns tuple (authors, total).
    """
    offset = (page - 1) * per_page

    where_clause = ''
    where_params = []

    if search:
        where_clause = "WHERE a.author_name LIKE ?"
        search_term = f"%{search}%"
        where_params.append(search_term)

    # Get total count
    count_query = f"SELECT COUNT(*) FROM authors a {where_clause}"

    count_conn = get_db_connection()
    total = count_conn.execute(count_query, where_params).fetchone()[0]
    count_conn.close()

    # Get authors
    query = f"""
    SELECT a.id, a.author_name, a.author_sortname, a.author_lf_name,
           a.author_front_name, a.book_count, a.created_at
    FROM authors a
    {where_clause}
    ORDER BY a.author_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, offset]

    authors_conn = get_db_connection()
    authors = authors_conn.execute(query, query_params).fetchall()
    authors_conn.close()

    return authors, total


def list_series(conn, search=None, page=1, per_page=100):
    """
    Lijst van series, met pagination.
    Returns tuple (series, total).
    """
    offset = (page - 1) * per_page

    where_clause = ''
    where_params = []

    if search:
        where_clause = "WHERE s.series_name LIKE ?"
        search_term = f"%{search}%"
        where_params.append(search_term)

    # Get total count
    count_query = f"SELECT COUNT(*) FROM series s {where_clause}"

    count_conn = get_db_connection()
    total = count_conn.execute(count_query, where_params).fetchone()[0]
    count_conn.close()

    # Get series
    query = f"""
    SELECT s.id, s.series_name, s.series_sortname, s.book_count,
           s.author_name, s.created_at
    FROM series s
    {where_clause}
    ORDER BY s.series_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, offset]

    series_conn = get_db_connection()
    series = series_conn.execute(query, query_params).fetchall()
    series_conn.close()

    return series, total


def list_tags(conn, search=None, page=1, per_page=100):
    """
    Lijst van tags, met pagination.
    Returns tuple (tags, total).
    """
    offset = (page - 1) * per_page

    where_clause = ''
    where_params = []

    if search:
        where_clause = "WHERE t.tag_name LIKE ?"
        search_term = f"%{search}%"
        where_params.append(search_term)

    # Get total count
    count_query = f"SELECT COUNT(*) FROM tags t {where_clause}"

    count_conn = get_db_connection()
    total = count_conn.execute(count_query, where_params).fetchone()[0]
    count_conn.close()

    # Get tags
    query = f"""
    SELECT t.id, t.tag_name, t.tag_color, t.book_count, t.created_at
    FROM tags t
    {where_clause}
    ORDER BY t.tag_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, offset]

    tags_conn = get_db_connection()
    tags = tags_conn.execute(query, query_params).fetchall()
    tags_conn.close()

    return tags, total


def list_languages(conn, search=None, page=1, per_page=100):
    """
    Lijst van talen, met pagination.
    Returns tuple (languages, total).
    """
    offset = (page - 1) * per_page

    where_clause = ''
    where_params = []

    if search:
        where_clause = "WHERE l.lang_code LIKE ? OR l.lang_name LIKE ?"
        search_term = f"%{search}%"
        where_params.extend([search_term, search_term])

    # Get total count
    count_query = f"SELECT COUNT(*) FROM languages l {where_clause}"

    count_conn = get_db_connection()
    total = count_conn.execute(count_query, where_params).fetchone()[0]
    count_conn.close()

    # Get languages
    query = f"""
    SELECT l.id, l.lang_code, l.lang_name, l.book_count, l.created_at
    FROM languages l
    {where_clause}
    ORDER BY l.lang_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, offset]

    langs_conn = get_db_connection()
    languages = langs_conn.execute(query, query_params).fetchall()
    langs_conn.close()

    return languages, total


def list_publishers(conn, search=None, page=1, per_page=100):
    """
    Lijst van uitgevers, met pagination.
    Returns tuple (publishers, total).
    """
    offset = (page - 1) * per_page

    where_clause = ''
    where_params = []

    if search:
        where_clause = "WHERE p.publisher_name LIKE ? OR p.any_element LIKE ?"
        search_term = f"%{search}%"
        where_params.extend([search_term, search_term])

    # Get total count
    count_query = f"SELECT COUNT(*) FROM publishers p {where_clause}"

    count_conn = get_db_connection()
    total = count_conn.execute(count_query, where_params).fetchone()[0]
    count_conn.close()

    # Get publishers
    query = f"""
    SELECT p.id, p.publisher_name, p.publisher_sortname, p.book_count,
           p.book_size, p.book_language, p.created_at, p.updated_at
    FROM publishers p
    {where_clause}
    ORDER BY p.publisher_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, offset]

    pubs_conn = get_db_connection()
    publishers = pubs_conn.execute(query, query_params).fetchall()
    pubs_conn.close()

    return publishers, total


def get_book_file(conn, book_id):
    """
    Haal het bestandspad voor een boek.
    Returns tuple (file_path, file_size).
    """
    query = """
    SELECT file_path, file_size, file_mtime
    FROM books
    WHERE id = ?
    """

    conn = get_db_connection()
    row = conn.execute(query, (book_id,)).fetchone()

    if row:
        return row['file_path'], row['file_size']

    return None, None


def get_database_stats(conn):
    """
    Haal database statistics op.
    Returns dictionary met stats: total_books, total_authors, etc.
    """
    stats = {}

    # Count books
    stats['total_books'] = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]

    # Count authors
    stats['total_authors'] = conn.execute("SELECT COUNT(*) FROM authors").fetchone()[0]

    # Count series
    stats['total_series'] = conn.execute("SELECT COUNT(*) FROM series").fetchone()[0]

    # Count languages
    stats['languages'] = [
        {'code': row['lang_code'], 'name': row['lang_name'], 'count': row['book_count']}
        for row in conn.execute("SELECT lang_code, lang_name, book_count FROM languages ORDER BY lang_name").fetchall()
    ]

    # Count tags
    stats['genres'] = [
        {'name': row['tag_name'], 'count': row['book_count']}
        for row in conn.execute("SELECT tag_name, book_count FROM tags ORDER BY tag_name").fetchall()
    ]

    # Count publishers
    stats['publishers'] = [
        {'name': row['publisher_name'], 'count': row['book_count']}
        for row in conn.execute("SELECT publisher_name, book_count FROM publishers ORDER BY publisher_name").fetchall()
    ]

    # Empty lines
    stats['empty_lines'] = [
        {'count': row['no_language'], 'lang': 'Onbekend'}
        for row in conn.execute("""
            SELECT COUNT(*) as no_language FROM books
            WHERE language_code = '' OR language_code = 'unknown' OR language_code = 'pm'
            OR language_code = 'en' OR language_code = 'en-GB' OR language_code = 'en-US'
            OR language_code = 'nl' OR language_code = 'nl-NL' OR language_code = 'de'
            OR language_code = 'fr' OR language_code = 'it' OR language_code = 'es'
            OR language_code = 'pt' OR language_code = 'ru' OR language_code = 'zle'
        """).fetchall()
    ]

    return stats