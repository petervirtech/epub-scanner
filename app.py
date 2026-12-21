#!/usr/bin/env python3
"""
Flask webapplicatie voorEPUBcatalogus.
"""
import sqlite3
from pathlib import Path
from flask import Flask, render_template, request, send_from_directory, send_file, abort, Blueprint

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False

# database pad
DB_PATH = Path(__file__).resolve().parent / 'data' / 'library.db'

# Main blueprint voor de webpagina's
main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def index():
    """Hoofdpagina."""
    return render_template('index.html')


@main_bp.route('/book/<int:book_id>')
def book_detail(book_id):
    """Boekdetail."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # Haal boek op
    query = '''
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
    '''

    book = conn.execute(query, (book_id,)).fetchone()

    if not book:
        conn.close()
        abort(404)

    # Convert to dict
    book_dict = dict(book)
    conn.close()

    return render_template('book.html', book=book_dict)


@main_bp.route('/author/<int:author_id>')
def author(author_id):
    """Auteurspagina."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # Haal auteur信息op
    author_data = conn.execute('''
    SELECT a.id, a.author_name, a.author_sortname, a.author_lf_name,
           a.author_front_name, a.book_count, a.created_at
    FROM authors a
    WHERE a.id = ?
    ''', (author_id,)).fetchone()

    if not author_data:
        conn.close()
        abort(404)

    author_dict = dict(author_data)

    # Haal boeken van auteur op
    books = conn.execute('''
    SELECT b.id, b.title, b.sort_title, b.language_code,
           b.pub_year, b.publisher, b.genre,
           b.isbn, b.isbn13, b.cover_image, b.book_description,
           b.added_at, b.updated_at, b.last_modified, b.published,
           CASE WHEN b.publish_date IS NOT NULL THEN 1 ELSE 0 END as has_date,
           CASE WHEN b.author_name IS NOT NULL THEN 1 ELSE 0 END as has_author,
           CASE WHEN b.publisher_name IS NOT NULL THEN 1 ELSE 0 END as has_publisher,
           CASE WHEN b.language_code IS NOT NULL THEN 1 ELSE 0 END as has_language,
           CASE WHEN b.author_lf_name IS NOT NULL THEN 1 ELSE 0 END as has_author_lf,
           CASE WHEN b.author_sortname IS NOT NULL THEN 1 ELSE 0 END as has_author_sort,
           CASE WHEN b.author_front_name IS NOT NULL THEN 1 ELSE 0 END as has_author_front,
           CASE WHEN b.cover_image IS NOT NULL THEN 1 ELSE 0 END as has_cover,
           CASE WHEN b.description IS NOT NULL THEN 1 ELSE 0 END as has_description,
           CASE WHEN b.tags IS NOT NULL THEN 1 ELSE 0 END as has_tags,
           CASE WHEN b.file_size IS NOT NULL THEN 1 ELSE 0 END as has_file,
           CASE WHEN b.file_mtime IS NOT NULL THEN 1 ELSE 0 END as has_mtime,
           s.series_name, s.series_id
    FROM books b
    LEFT INTO series s ON b.series = s.series_name
    WHERE b.author_name = ?
    ORDER BY b.pub_year DESC, b.title
    ''', (author_dict['author_name'],)).fetchall()

    author_dict['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('author.html', author=author_dict)


@main_bp.route('/series/<int:series_id>')
def series(series_id):
    ""
    # Haal series信息op
    series_data = conn.execute('''
    SELECT s.id, s.series_name, s.series_sortname, s.book_count,
           s.author_name, s.created_at, s.updated_at
    FROM series s
    WHERE s.id = ?
    ''', (series_id,)).fetchone()

    if not series_data:
        conn.close()
        abort(404)

    series_dict = dict(series_data)

    # Boeken in series
    books = conn.execute('''
    SELECT b.id, b.title, b.series, b.language_code,
           b.pub_year, b.pub_place, b.isbn,
           b.publisher, b.author_name, b.cover_image,
           b.book_file, b.book_id, b.added_at, b.mtime
    FROM books b
    WHERE b.series = ?
    ORDER BY b.pub_year, b.title
    ''', (series_dict['series_name'],)).fetchall()

    series_dict['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('series.html', series=series_dict)


@main_bp.route('/tag/<int:tag_id>')
def tag(tag_id):
    """
    # Haal tag信息op
    tag_data = conn.execute('''
    SELECT t.id, t.tag_name, t.tag_color, t.book_count, t.created_at
    FROM tags t
    WHERE t.id = ?
    ''', (tag_id,)).fetchone()

    if not tag_data:
        conn.close()
        abort(404)

    tag_dict = dict(tag_data)

    # Boeken met deze tag
    books = conn.execute('''
    SELECT b.id, b.title, b.language_code,
           b.pub_year, b.publisher, b.publisher_place,
           b.isbn, b.isbn13, b.cover_image,
           b.file_path, b.file_size, b.file_mtime,
           b.added_at, b.last_modified, b.updated_at,
           GROUP_CONCAT(DISTINCT a.author_name) as authors,
           GROUP_CONCAT(DISTINCT a.sort_name) as author_names
    FROM books b
    LEFT INTO authors a ON b.author_name = a.author_name
    LEFT INTO series s ON b.series = s.series_name
    WHERE b.genre = ?
    ORDER BY b.pub_year DESC
    ''', (tag_dict['tag_name'],)).fetchall()

    tag_dict['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('tag.html', tag=tag_dict)


@main_bp.route('/language/<string:lang_code>')
def language(lang_code):
    """Talen"""
    # Haal taalinfo op
    lang_data = conn.execute('''
    SELECT l.id, l.lang_code, l.lang_name, l.book_count, l.created_at
    FROM languages l
    WHERE l.lang_code = ?
    ''', (lang_code,)).fetchone()

    if not lang_data:
        conn.close()
        abort(404)

    lang_dict = dict(lang_data)

    # Boeken in deze taal
    books = conn.execute('''
    SELECT b.id, b.title, b.language_code,
           b.pub_year, b.publisher, b.isbn,
           b.cover_image, b.file_path, b.file_size,
           b.added_at, b.last_modified, b.updated_at,
           GROUP_CONCAT(DISTINCT a.author_name) as authors,
           GROUP_CONCAT(DISTINCT a.sort_name) as author_names
    FROM books b
    LEFT INTO authors a ON b.author_name = a.author_name
    LEFT INTO series s ON b.series = s.series_name
    WHERE b.language_code = ?
    ORDER BY b.pub_year DESC
    ''', (lang_dict['lang_code'],)).fetchall()

    lang_dict['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('language.html', language=lang_dict)


@main_bp.route('/publisher/<int:publisher_id>')
def publisher(publisher_id):
    """Uitgevers"""
    # Haal uitgeverinfo op
    publisher_data = conn.execute('''
    SELECT p.id, p.publisher_name, p.publisher_sortname, p.book_count,
           p.book_size, p.book_language, p.created_at, p.updated_at
    FROM publishers p
    WHERE p.id = ?
    ''', (publisher_id,)).fetchone()

    if not publisher_data:
        conn.close()
        abort(404)

    pub_dict = dict(publisher_data)

    # Boeken van deze uitgever
    books = conn.execute('''
    SELECT b.id, b.title, b.language_code,
           b.pub_year, b.publisher, b.isbn,
           b.cover_image, b.file_path, b.file_size,
           b.added_at, b.last_modified, b.updated_at,
           GROUP_CONCAT(DISTINCT a.author_name) as authors,
           GROUP_CONCAT(DISTINCT a.sort_name) as author_names
    FROM books b
    LEFT INTO authors a ON b.author_name = a.author_name
    LEFT INTO series s ON b.series = s.series_name
    WHERE b.publisher = ?
    ORDER BY b.pub_year DESC
    ''', (pub_dict['publisher_name'],)).fetchall()

    pub_dict['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('publisher.html', publisher=pub_dict)


@main_bp.route('/search')
def search():
    """
    Query & filters: q, author, series, language, tag, sort, order, page.
    """
    query = request.args.get('q', '')
    author = request.args.get('author', '')
    series = request.args.get('series', '')
    language = request.args.get('language', '')
    tag = request.args.get('tag', '')
    sort = request.args.get('sort', 'title')
    order = request.args.get('order', 'asc')
    page = int(request.args.get('page', 1))
    per_page = 24

    # Bouw WHERE clause
    where_conditions = []
    where_params = []

    if query:
        where_conditions.append("(b.title LIKE ? OR b.description LIKE ?)")
        search_term = f"%{query}%"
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

    # Bouw WHERE clause string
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

    total = conn.execute(count_query, where_params).fetchone()[0]

    # Get books
    query = f"""
    SELECT b.id, b.title, b.sort_title, b.author_name, b.description,
           b.genre, b.publisher, b.language_code, b.pub_year, b.pub_place,
           b.isbn, b.isbn13, b.cover_image, b.file_path, b.file_size,
           b.added_at, b.updated_at, b.last_modified, b.published,
           s.series_name, s.series_id,
           l.lang_code, l.lang_name,
           p.publisher_name, p.publisher_sortname,
           GROUP_CONCAT(DISTINCT a.author_name) as authors,
           GROUP_CONCAT(DISTINCT a.sort_name) as author_names
    FROM books b
    LEFT INTO authors a ON b.author_name = a.author_name
    LEFT INTO series s ON b.series = s.series_name
    LEFT INTO languages l ON b.language_code = l.lang_code
    LEFT INTO tags t ON b.genre = t.tag_name
    {where_clause}
    GROUP BY b.id
    ORDER BY {sort_col} {direction}
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, (page - 1) * per_page]

    books = conn.execute(query, query_params).fetchall()

    # Bouw list van author-IDs voor author pages
    author_ids = []
    for book in books:
        author_ids.append(book['author_id'] if 'author_id' in book.keys() else 0)

    conn.close()

    return render_template('search.html',
                         query=query,
                         books=books,
                         total=total,
                         page=page,
                         per_page=per_page,
                         author=author,
                         series=series,
                         language=language,
                         tag=tag,
                         sort=sort,
                         order=order)


@main_bp.route('/authors')
def authors():
    """
    Query & pagination: q, page, per_page.
    """
    query = request.args.get('q', '')
    page = int(request.args.get('page', 1))
    per_page = 100

    # Bouw WHERE clause
    where_clause = ''
    where_params = []

    if query:
        where_clause = "WHERE a.author_name LIKE ?"
        search_term = f"%{query}%"
        where_params.append(search_term)

    # Get total count
    count_query = f"SELECT COUNT(*) FROM authors a {where_clause}"
    total = conn.execute(count_query, where_params).fetchone()[0]

    # Get authors
    query = f"""
    SELECT a.id, a.author_name, a.author_sortname, a.author_lf_name,
           a.author_front_name, a.book_count, a.created_at
    FROM authors a
    {where_clause}
    ORDER BY a.author_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, (page - 1) * per_page]

    authors_list = conn.execute(query, query_params).fetchall()

    # Convert to list van dictionaries
    authors_data = [dict(author) for author in authors_list]

    # Boeken per auteur ophalen
    for author_data in authors_data:
        books = conn.execute('''
        SELECT b.id, b.title, b.language_code,
               b.pub_year, b.publisher, b.isbn,
               b.cover_image, b.file_path, b.file_size,
               b.added_at, b.last_modified, b.updated_at,
               GROUP_CONCAT(DISTINCT a.author_name) as authors,
               GROUP_CONCAT(DISTINCT a.sort_name) as author_names
        FROM books b
        LEFT INTO authors a ON b.author_name = a.author_name
        WHERE b.author_name = ?
        ORDER BY b.pub_year DESC
        ''', (author_data['author_name'],)).fetchall()

        author_data['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('authors.html', authors=authors_data)


@main_bp.route('/series')
def series_list():
    """
    Query & pagination: q, page, per_page.
    """
    query = request.args.get('q', '')
    page = int(request.args.get('page', 1))
    per_page = 100

    # Bouw WHERE clause
    where_clause = ''
    where_params = []

    if query:
        where_clause = "WHERE s.series_name LIKE ? OR s.author_name LIKE ?"
        search_term = f"%{query}%"
        where_params.extend([search_term, search_term])

    # Get total count
    count_query = f"SELECT COUNT(*) FROM series s {where_clause}"
    total = conn.execute(count_query, where_params).fetchone()[0]

    # Get series
    query = f"""
    SELECT s.id, s.series_name, s.series_sortname, s.book_count,
           s.author_name, s.created_at, s.updated_at
    FROM series s
    {where_clause}
    ORDER BY s.series_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, (page - 1) * per_page]

    series_list = conn.execute(query, query_params).fetchall()

    # Boeken per series ophalen
    for series_data in series_list:
        books = conn.execute('''
        SELECT b.id, b.title, b.language_code,
               b.pub_year, b.publisher, b.isbn,
               b.cover_image, b.file_path, b.file_size,
               b.added_at, b.last_modified, b.updated_at,
               GROUP_CONCAT(DISTINCT a.author_name) as authors,
               GROUP_CONCAT(DISTINCT a.sort_name) as author_names
        FROM books b
        LEFT INTO authors a ON b.author_name = a.author_name
        WHERE b.series = ?
        ORDER BY b.pub_year, b.title
        ''', (series_data['series_name'],)).fetchall()

        series_data['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('series.html', series_list=series_list, query=query)


@main_bp.route('/tags')
def tags():
    """
    Query & pagination: q, page, per_page.
    """
    query = request.args.get('q', '')
    page = int(request.args.get('page', 1))
    per_page = 100

    # Bouw WHERE clause
    where_clause = ''
    where_params = []

    if query:
        where_clause = "WHERE t.tag_name LIKE ?"
        search_term = f"%{query}%"
        where_params.append(search_term)

    # Get total count
    count_query = f"SELECT COUNT(*) FROM tags t {where_clause}"
    total = conn.execute(count_query, where_params).fetchone()[0]

    # Get tags
    query = f"""
    SELECT t.id, t.tag_name, t.tag_color, t.book_count, t.created_at
    FROM tags t
    {where_clause}
    ORDER BY t.tag_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, (page - 1) * per_page]

    tags_list = conn.execute(query, query_params).fetchall()

    # Boeken per tag ophalen
    for tag_data in tags_list:
        books = conn.execute('''
        SELECT b.id, b.title, b.language_code,
               b.pub_year, b.publisher, b.isbn,
               b.cover_image, b.file_path, b.file_size,
               b.added_at, b.last_modified, b.updated_at,
               GROUP_CONCAT(DISTINCT a.author_name) as authors,
               GROUP_CONCAT(DISTINCT a.sort_name) as author_names
        FROM books b
        LEFT INTO authors a ON b.author_name = a.author_name
        WHERE b.genre = ?
        ORDER BY b.pub_year DESC
        ''', (tag_data['tag_name'],)).fetchall()

        tag_data['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('tags.html', tag_list=tags_list, query=query)


@main_bp.route('/languages')
def languages():
    """
    Query & pagination: q, page, per_page.
    """
    query = request.args.get('q', '')
    page = int(request.args.get('page', 1))
    per_page = 100

    # Bouw WHERE clause
    where_clause = ''
    where_params = []

    if query:
        where_clause = "WHERE l.lang_code LIKE ? OR l.lang_name LIKE ?"
        search_term = f"%{query}%"
        where_params.extend([search_term, search_term])

    # Get total count
    count_query = f"SELECT COUNT(*) FROM languages l {where_clause}"
    total = conn.execute(count_query, where_params).fetchone()[0]

    # Get languages
    query = f"""
    SELECT l.id, l.lang_code, l.lang_name, l.book_count, l.created_at
    FROM languages l
    {where_clause}
    ORDER BY l.lang_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, (page - 1) * per_page]

    langs_list = conn.execute(query, query_params).fetchall()

    # Boeken per taal ophalen
    for lang_data in langs_list:
        books = conn.execute('''
        SELECT b.id, b.title, b.language_code,
               b.pub_year, b.publisher, b.isbn,
               b.cover_image, b.file_path, b.file_size,
               b.added_at, b.last_modified, b.updated_at,
               GROUP_CONCAT(DISTINCT a.author_name) as authors,
               GROUP_CONCAT(DISTINCT a.sort_name) as author_names
        FROM books b
        LEFT INTO authors a ON b.author_name = a.author_name
        WHERE b.language_code = ?
        ORDER BY b.pub_year DESC
        ''', (lang_data['lang_code'],)).fetchall()

        lang_data['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('languages.html', language_list=langs_list, query=query)


@main_bp.route('/publishers')
def publishers():
    """
    Query & pagination: q, page, per_page.
    """
    query = request.args.get('q', '')
    page = int(request.args.get('page', 1))
    per_page = 100

    # Bouw WHERE clause
    where_clause = ''
    where_params = []

    if query:
        where_clause = "WHERE p.publisher_name LIKE ? OR p.any_element LIKE ?"
        search_term = f"%{query}%"
        where_params.extend([search_term, search_term])

    # Get total count
    count_query = f"SELECT COUNT(*) FROM publishers p {where_clause}"
    total = conn.execute(count_query, where_params).fetchone()[0]

    # Get publishers
    query = f"""
    SELECT p.id, p.publisher_name, p.publisher_sortname, p.book_count,
           p.book_size, p.book_language, p.created_at, p.updated_at
    FROM publishers p
    {where_clause}
    ORDER BY p.publisher_name
    LIMIT ? OFFSET ?
    """

    query_params = where_params + [per_page, (page - 1) * per_page]

    pubs_list = conn.execute(query, query_params).fetchall()

    # Boeken per publisher ophalen
    for pub_data in pubs_list:
        books = conn.execute('''
        SELECT b.id, b.title, b.language_code,
               b.pub_year, b.publisher, b.isbn,
               b.cover_image, b.file_path, b.file_size,
               b.added_at, b.last_modified, b.updated_at,
               GROUP_CONCAT(DISTINCT a.author_name) as authors,
               GROUP_CONCAT(DISTINCT a.sort_name) as author_names
        FROM books b
        LEFT INTO authors a ON b.author_name = a.author_name
        WHERE b.publisher = ?
        ORDER BY b.pub_year DESC
        ''', (pub_data['publisher_name'],)).fetchall()

        pub_data['books'] = [dict(book) for book in books]

    conn.close()

    return render_template('publishers.html', publisher_list=pubs_list, query=query)


@main_bp.route('/stats')
def stats():
    """
    Bulk statistics.
    """
    # Total quantities
    total_books = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
    total_authors = conn.execute("SELECT COUNT(*) FROM authors").fetchone()[0]
    total_series = conn.execute("SELECT COUNT(*) FROM series").fetchone()[0]
    total_languages = conn.execute("SELECT COUNT(*) FROM languages").fetchone()[0]
    total_publishers = conn.execute("SELECT COUNT(*) FROM publishers").fetchone()[0]
    total_tags = conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0]

    # Empty lines
    total_empty_text = conn.execute('''
        SELECT COUNT(*) FROM books
        WHERE language_code = '' OR language_code = 'unknown' OR language_code = 'pm'
        OR language_code = 'en' OR language_code = 'en-GB' OR language_code = 'en-US'
        OR language_code = 'nl' OR language_code = 'nl-NL' OR language_code = 'de'
        OR language_code = 'fr' OR language_code = 'it' OR language_code = 'es'
        OR language_code = 'pt' OR language_code = 'ru' OR language_code = 'zle'
    ''').fetchone()[0]

    # TODO: remove
    total_has_metadata = conn.execute('''
        SELECT COUNT(*) FROM books
        WHERE language_code != '' OR language_code IS NOT NULL OR language_code != 'unknown' OR language_code != 'pm'
        OR language_code != 'en' OR language_code != 'en-GB' OR language_code != 'en-US'
        OR language_code != 'nl' OR language_code != 'nl-NL' OR language_code != 'de'
        OR language_code != 'fr' OR language_code != 'it' OR language_code != 'es'
        OR language_code != 'pt' OR language_code != 'ru' OR language_code != 'zle'
    ''').fetchone()[0]

    # TODO: remove
    total_has_full_data = conn.execute('''
        SELECT COUNT(*) FROM books
        WHERE language_code != '' OR language_code IS NOT NULL OR language_code != 'unknown' OR language_code != 'pm'
        OR language_code != 'en' OR language_code != 'en-GB' OR language_code != 'en-US'
        OR language_code != 'nl' OR language_code != 'nl-NL' OR language_code != 'de'
        OR language_code != 'fr' OR language_code != 'it' OR language_code != 'es'
        OR language_code != 'pt' OR language_code != 'ru' OR language_code != 'zle'
    ''').fetchone()[0]

    # TODO: remove
    total_has_published_year = conn.execute('''
        SELECT COUNT(*) FROM books
        WHERE language_code != '' OR language_code IS NOT NULL OR language_code != 'unknown' OR language_code != 'pm'
        OR language_code != 'en' OR language_code != 'en-GB' OR language_code != 'en-US'
        OR language_code != 'nl' OR language_code != 'nl-NL' OR language_code != 'de'
        OR language_code != 'fr' OR language_code != 'it' OR language_code != 'es'
        OR language_code != 'pt' OR language_code != 'ru' OR language_code != 'zle'
    ''').fetchone()[0]

    # Lists for UI hints
    recent_books = conn.execute('''
        SELECT id, title, author_name, language_code, has_cover,
               file_size, file_mtime, added_at, last_modified, updated_at
        FROM books
        ORDER BY added_at DESC
        LIMIT 10
    ''').fetchall()

    return render_template('stats.html',
                         total_books=total_books,
                         total_authors=total_authors,
                         total_series=total_series,
                         total_languages=total_languages,
                         total_publishers=total_publishers,
                         total_tags=total_tags,
                         total_has_metadata=total_has_metadata,
                         total_has_full_data=total_has_full_data,
                         total_has_published_year=total_has_published_year,
                         recent_books=recent_books)


app.register_blueprint(main_bp)


# Cover ophalen
@app.route('/cover/<path:filename>')
def serve_cover(filename):
    """
    Serve cover images from the database.
    """
    return send_from_directory('covers', filename)


# API for metadata download
@app.route('/api/books')
def api_books():
    """
    API for downloading metadata in JSON or CSV.
    """
    # Get all books
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    books = conn.execute('''
    SELECT b.id, b.title, b.author_name, b.publisher, b.language_code,
           b.pub_year, b.isbn, b.isbn13, b.cover_image,
           b.file_path, b.file_size, b.file_mtime,
           b.added_at, b.last_modified, b.updated_at,
           GROUP_CONCAT(DISTINCT a.author_name) as authors,
           GROUP_CONCAT(DISTINCT a.sort_name) as author_names
    FROM books b
    LEFT INTO authors a ON b.author_name = a.author_name
    ORDER BY b.added_at DESC
    ''').fetchall()

    conn.close()

    # Convert to list van dictionaries
    books_list = [dict(book) for book in books]

    # API response
    from flask import jsonify
    return jsonify(books_list)


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=True)