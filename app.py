#!/usr/bin/env python3
"""Flask webapplicatie voor de EPUB catalogus."""
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from flask import (
    Flask,
    Blueprint,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

import config
from scanner import db as db_module
from scanner import enrich, normalize
from scanner.db import get_connection

app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False

# Bestaande database bijwerken met latere schema-uitbreidingen.
try:
    db_module.migrate()
except Exception as e:
    print(f"Migratie overgeslagen: {e}")

main_bp = Blueprint("main", __name__)
PER_PAGE = 24

BOOK_COLUMNS = """
    b.id, b.title, b.sort_title, b.author_name, b.description, b.genre,
    b.publisher, b.language_code, b.pub_year, b.isbn, b.cover_image,
    b.file_path, b.file_size, b.added_at, b.updated_at, b.last_modified,
    b.published_date, b.series, b.series_number, b.subtitle,
    b.author_sortname, b.author_lf_name, b.author_front_name,
    b.epub_version, b.opf_metadata
"""


def _page_params():
    """Lees en valideer paginering uit de querystring."""
    page = request.args.get("page", 1, type=int)
    return max(1, page)


def _total_pages(total, per_page=PER_PAGE):
    return max(1, (total + per_page - 1) // per_page)


@main_bp.route("/")
def index():
    """Hoofdpagina met book grid."""
    page = _page_params()
    conn = get_connection()
    total = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
    rows = conn.execute(
        """
        SELECT id, title, sort_title, author_name, pub_year, publisher, isbn,
               cover_image, description, genre, language_code
        FROM books
        ORDER BY sort_title
        LIMIT ? OFFSET ?
        """,
        (PER_PAGE, (page - 1) * PER_PAGE),
    ).fetchall()
    conn.close()
    return render_template(
        "index.html",
        books=[dict(r) for r in rows],
        page=page,
        total_pages=_total_pages(total),
        total_books=total,
    )


@main_bp.route("/book/<int:book_id>")
def book_detail(book_id):
    """Boekdetail."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
    if not row:
        conn.close()
        abort(404)
    book = dict(row)

    book["authors_list"] = [
        {"id": r["id"], "name": r["author_name"]}
        for r in conn.execute(
            """
            SELECT a.id, a.author_name FROM book_authors ba
            JOIN authors a ON a.id = ba.author_id
            WHERE ba.book_id = ?
            ORDER BY a.author_name
            """,
            (book_id,),
        ).fetchall()
    ]
    book["series_list"] = [
        {"id": r["id"], "name": r["series_name"]}
        for r in conn.execute(
            """
            SELECT s.id, s.series_name FROM book_series bs
            JOIN series s ON s.id = bs.series_id
            WHERE bs.book_id = ?
            """,
            (book_id,),
        ).fetchall()
    ]
    book["tags_list"] = [
        {"id": r["id"], "name": r["tag_name"]}
        for r in conn.execute(
            """
            SELECT t.id, t.tag_name FROM book_tags bt
            JOIN tags t ON t.id = bt.tag_id
            WHERE bt.book_id = ?
            ORDER BY t.tag_name
            """,
            (book_id,),
        ).fetchall()
    ]
    book["publishers_list"] = []
    if book.get("publisher"):
        book["publishers_list"] = [
            {"id": r["id"], "name": r["publisher_name"]}
            for r in conn.execute(
                "SELECT id, publisher_name FROM publishers WHERE publisher_name = ?",
                (book["publisher"],),
            ).fetchall()
        ]
    book["languages_list"] = []
    if book.get("language_code"):
        book["languages_list"] = [
            {"id": r["id"], "code": r["lang_code"], "name": r["lang_name"]}
            for r in conn.execute(
                "SELECT id, lang_code, lang_name FROM languages WHERE lang_code = ?",
                (book["language_code"],),
            ).fetchall()
        ]
    conn.close()

    # Links naar externe bronnen (Google Books / Open Library).
    if book.get("isbn"):
        google_url = f"https://books.google.com/books?vid=ISBN{book['isbn']}"
        ol_url = f"https://openlibrary.org/isbn/{book['isbn']}"
    else:
        q = quote(f"{book.get('title', '')} {book.get('author_name', '')}".strip())
        google_url = f"https://www.google.com/search?tbm=bks&q={q}"
        ol_url = f"https://openlibrary.org/search?q={q}"

    return render_template(
        "book.html", book=book, google_url=google_url, ol_url=ol_url
    )


@main_bp.route("/book/<int:book_id>/enrich")
def book_enrich(book_id):
    """Zoek externe bronnen (Google Books, Open Library) voor dit boek."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
    conn.close()
    if not row:
        abort(404)
    return jsonify({"candidates": enrich.search_all(dict(row))})


@main_bp.route("/book/<int:book_id>/enrich/apply", methods=["POST"])
def book_enrich_apply(book_id):
    """Pas de gekozen externe kandidaat toe op het boek."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
    if not row:
        conn.close()
        abort(404)
    book = dict(row)

    try:
        index = int(request.form.get("index", "0"))
    except ValueError:
        index = 0

    candidates = enrich.search_all(book)
    if not candidates or index < 0 or index >= len(candidates):
        conn.close()
        abort(400)
    cand = candidates[index]

    # Titel / subtitel / sort_title
    title = cand.get("title") or book.get("title", "")
    main_title, subtitle = normalize.split_title_substring(title)

    # Auteurs: alleen overschrijven als de kandidaat auteurs heeft.
    author_names = [normalize.format_author_name(a) for a in cand.get("authors") or []]
    if author_names:
        author_name = "; ".join(author_names)
        sortname, lf_name, front_name = normalize.parse_author_name(author_names[0])[1:]
    else:
        author_name = book.get("author_name", "")
        sortname = book.get("author_sortname", "")
        lf_name = book.get("author_lf_name", "")
        front_name = book.get("author_front_name", "")

    lang = cand.get("language") or book.get("language_code", "")
    publisher = cand.get("publisher") or book.get("publisher", "")
    pub_year = cand.get("pub_year") or book.get("pub_year", 0)
    published_date = str(pub_year) if pub_year else book.get("published_date", "")
    isbn = cand.get("isbn") or book.get("isbn", "")
    description = cand.get("description") or book.get("description", "")
    genres = cand.get("genres") or []

    # Cover downloaden als de kandidaat er een heeft.
    cover_image = book.get("cover_image", "")
    if cand.get("cover_url"):
        downloaded = enrich.download_cover(
            cand["cover_url"], config.COVERS_DIR / f"book_{book_id}_enriched.jpg"
        )
        if downloaded:
            cover_image = downloaded

    conn.execute(
        """
        UPDATE books
        SET title = ?, sort_title = ?, subtitle = ?, genre = ?, publisher = ?,
            published_date = ?, language_code = ?, author_name = ?,
            author_sortname = ?, author_lf_name = ?, author_front_name = ?,
            pub_year = ?, isbn = ?, description = ?, cover_image = ?,
            enriched_source = ?, enriched_url = ?, enriched_at = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (
            main_title,
            normalize.make_sort_title(main_title),
            subtitle,
            genres[0] if genres else book.get("genre", ""),
            publisher,
            published_date,
            lang,
            author_name,
            sortname,
            lf_name,
            front_name,
            pub_year,
            isbn,
            description,
            cover_image,
            cand.get("source", ""),
            cand.get("source_url", ""),
            datetime.now().isoformat(timespec="seconds"),
            book_id,
        ),
    )

    if author_names:
        conn.execute("DELETE FROM book_authors WHERE book_id = ?", (book_id,))
        for name in author_names:
            d, s, lf, front = normalize.parse_author_name(name)
            db_module.link_book_author(conn, book_id, db_module.ensure_author(conn, name, s, lf, front))

    if genres:
        conn.execute("DELETE FROM book_tags WHERE book_id = ?", (book_id,))
        for tag in genres:
            db_module.link_book_tag(conn, book_id, db_module.ensure_tag(conn, tag))

    if lang:
        db_module.ensure_language(conn, lang)
    if publisher:
        db_module.ensure_publisher(conn, publisher)

    conn.commit()
    db_module.recompute_counts(conn)
    conn.close()
    return redirect(url_for("main.book_detail", book_id=book_id))


@main_bp.route("/book/<int:book_id>/delete", methods=["POST"])
def book_delete(book_id):
    """Verwijder een boek uit de database én het EPUB- en coverbestand van de schijf."""
    conn = get_connection()
    row = conn.execute(
        "SELECT file_path, cover_image FROM books WHERE id = ?", (book_id,)
    ).fetchone()
    if not row:
        conn.close()
        abort(404)
    file_path, cover_image = row["file_path"], row["cover_image"]

    conn.execute("DELETE FROM book_authors WHERE book_id = ?", (book_id,))
    conn.execute("DELETE FROM book_series WHERE book_id = ?", (book_id,))
    conn.execute("DELETE FROM book_tags WHERE book_id = ?", (book_id,))
    conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
    conn.commit()
    db_module.recompute_counts(conn)
    conn.close()

    for path in (file_path, cover_image):
        if path:
            try:
                Path(path).unlink()
            except FileNotFoundError:
                pass
            except OSError as e:
                print(f"Kon bestand niet verwijderen ({path}): {e}")

    return redirect(url_for("main.index"))


@main_bp.route("/author/<int:author_id>")
def author(author_id):
    """Auteurspagina."""
    conn = get_connection()
    row = conn.execute(
        """
        SELECT id, author_name, author_sortname, author_lf_name,
               author_front_name, book_count, created_at
        FROM authors WHERE id = ?
        """,
        (author_id,),
    ).fetchone()
    if not row:
        conn.close()
        abort(404)
    author_data = dict(row)

    page = _page_params()
    total = conn.execute(
        """
        SELECT COUNT(*) FROM books b
        WHERE EXISTS (
            SELECT 1 FROM book_authors ba WHERE ba.book_id = b.id AND ba.author_id = ?
        )
        """,
        (author_id,),
    ).fetchone()[0]
    books = conn.execute(
        f"""
        SELECT {BOOK_COLUMNS}
        FROM books b
        WHERE EXISTS (
            SELECT 1 FROM book_authors ba WHERE ba.book_id = b.id AND ba.author_id = ?
        )
        ORDER BY b.pub_year DESC, b.title
        LIMIT ? OFFSET ?
        """,
        (author_id, PER_PAGE, (page - 1) * PER_PAGE),
    ).fetchall()
    author_data["books"] = [dict(b) for b in books]
    conn.close()
    return render_template(
        "author.html",
        author=author_data,
        page=page,
        total_pages=_total_pages(total),
        total=total,
    )


@main_bp.route("/series/<int:series_id>")
def series(series_id):
    """Series detail."""
    conn = get_connection()
    row = conn.execute(
        """
        SELECT id, series_name, series_sortname, book_count, created_at
        FROM series WHERE id = ?
        """,
        (series_id,),
    ).fetchone()
    if not row:
        conn.close()
        abort(404)
    series_data = dict(row)

    page = _page_params()
    total = conn.execute(
        """
        SELECT COUNT(*) FROM books b
        WHERE EXISTS (
            SELECT 1 FROM book_series bs WHERE bs.book_id = b.id AND bs.series_id = ?
        )
        """,
        (series_id,),
    ).fetchone()[0]
    books = conn.execute(
        f"""
        SELECT {BOOK_COLUMNS}
        FROM books b
        WHERE EXISTS (
            SELECT 1 FROM book_series bs WHERE bs.book_id = b.id AND bs.series_id = ?
        )
        ORDER BY b.series_number, b.pub_year, b.title
        LIMIT ? OFFSET ?
        """,
        (series_id, PER_PAGE, (page - 1) * PER_PAGE),
    ).fetchall()
    series_data["books"] = [dict(b) for b in books]
    conn.close()
    return render_template(
        "series.html",
        series=series_data,
        page=page,
        total_pages=_total_pages(total),
        total=total,
    )


@main_bp.route("/tag/<int:tag_id>")
def tag(tag_id):
    """Tag detail."""
    conn = get_connection()
    row = conn.execute(
        "SELECT id, tag_name, tag_color, book_count, created_at FROM tags WHERE id = ?",
        (tag_id,),
    ).fetchone()
    if not row:
        conn.close()
        abort(404)
    tag_data = dict(row)

    page = _page_params()
    total = conn.execute(
        """
        SELECT COUNT(*) FROM books b
        WHERE EXISTS (
            SELECT 1 FROM book_tags bt WHERE bt.book_id = b.id AND bt.tag_id = ?
        )
        """,
        (tag_id,),
    ).fetchone()[0]
    books = conn.execute(
        f"""
        SELECT {BOOK_COLUMNS}
        FROM books b
        WHERE EXISTS (
            SELECT 1 FROM book_tags bt WHERE bt.book_id = b.id AND bt.tag_id = ?
        )
        ORDER BY b.pub_year DESC, b.title
        LIMIT ? OFFSET ?
        """,
        (tag_id, PER_PAGE, (page - 1) * PER_PAGE),
    ).fetchall()
    tag_data["books"] = [dict(b) for b in books]
    conn.close()
    return render_template(
        "tag.html", tag=tag_data, page=page, total_pages=_total_pages(total), total=total
    )


@main_bp.route("/language/<string:lang_code>")
def language(lang_code):
    """Taal detail."""
    conn = get_connection()
    row = conn.execute(
        "SELECT id, lang_code, lang_name, book_count, created_at FROM languages WHERE lang_code = ?",
        (lang_code,),
    ).fetchone()
    if not row:
        conn.close()
        abort(404)
    lang_data = dict(row)

    page = _page_params()
    total = conn.execute(
        "SELECT COUNT(*) FROM books WHERE language_code = ?",
        (lang_data["lang_code"],),
    ).fetchone()[0]
    books = conn.execute(
        f"""
        SELECT {BOOK_COLUMNS}
        FROM books b
        WHERE b.language_code = ?
        ORDER BY b.pub_year DESC, b.title
        LIMIT ? OFFSET ?
        """,
        (lang_data["lang_code"], PER_PAGE, (page - 1) * PER_PAGE),
    ).fetchall()
    lang_data["books"] = [dict(b) for b in books]
    conn.close()
    return render_template(
        "language.html",
        language=lang_data,
        page=page,
        total_pages=_total_pages(total),
        total=total,
    )


@main_bp.route("/publisher/<int:publisher_id>")
def publisher(publisher_id):
    """Uitgever detail."""
    conn = get_connection()
    row = conn.execute(
        """
        SELECT id, publisher_name, publisher_sortname, book_count, created_at
        FROM publishers WHERE id = ?
        """,
        (publisher_id,),
    ).fetchone()
    if not row:
        conn.close()
        abort(404)
    pub_data = dict(row)

    page = _page_params()
    total = conn.execute(
        "SELECT COUNT(*) FROM books WHERE publisher = ?",
        (pub_data["publisher_name"],),
    ).fetchone()[0]
    books = conn.execute(
        f"""
        SELECT {BOOK_COLUMNS}
        FROM books b
        WHERE b.publisher = ?
        ORDER BY b.pub_year DESC, b.title
        LIMIT ? OFFSET ?
        """,
        (pub_data["publisher_name"], PER_PAGE, (page - 1) * PER_PAGE),
    ).fetchall()
    pub_data["books"] = [dict(b) for b in books]
    conn.close()
    return render_template(
        "publisher.html",
        publisher=pub_data,
        page=page,
        total_pages=_total_pages(total),
        total=total,
    )


@main_bp.route("/search")
def search():
    """
    Zoekpagina. Query & filters: q, author, series, language, tag, sort, order, page.
    """
    query = request.args.get("q", "")
    author = request.args.get("author", "")
    series = request.args.get("series", "")
    language = request.args.get("language", "")
    tag = request.args.get("tag", "")
    sort = request.args.get("sort", "title")
    order = request.args.get("order", "asc")
    page = _page_params()

    conn = get_connection()

    where_conditions = []
    where_params = []

    if query:
        where_conditions.append("(b.title LIKE ? OR b.description LIKE ?)")
        search_term = f"%{query}%"
        where_params.extend([search_term, search_term])

    if author:
        where_conditions.append(
            """
            EXISTS (
                SELECT 1 FROM book_authors ba
                JOIN authors a ON a.id = ba.author_id
                WHERE ba.book_id = b.id AND a.author_name = ?
            )
            """
        )
        where_params.append(author)

    if series:
        where_conditions.append(
            """
            EXISTS (
                SELECT 1 FROM book_series bs
                JOIN series s ON s.id = bs.series_id
                WHERE bs.book_id = b.id AND s.series_name = ?
            )
            """
        )
        where_params.append(series)

    if language:
        where_conditions.append("b.language_code = ?")
        where_params.append(language)

    if tag:
        where_conditions.append(
            """
            EXISTS (
                SELECT 1 FROM book_tags bt
                JOIN tags t ON t.id = bt.tag_id
                WHERE bt.book_id = b.id AND t.tag_name = ?
            )
            """
        )
        where_params.append(tag)

    where_clause = ""
    if where_conditions:
        where_clause = "WHERE " + " AND ".join(where_conditions)

    valid_sorts = {
        "title": "b.sort_title",
        "author": "b.author_name",
        "year": "b.pub_year",
        "date_added": "b.added_at",
        "language": "b.language_code",
        "publisher": "b.publisher",
        "series": "b.series",
        "genre": "b.genre",
        "updated": "b.updated_at",
        "added": "b.added_at",
    }
    sort_col = valid_sorts.get(sort, "b.sort_title")
    direction = "ASC" if order.lower() == "asc" else "DESC"

    total = conn.execute(
        f"SELECT COUNT(*) FROM books b {where_clause}", where_params
    ).fetchone()[0]

    rows = conn.execute(
        f"""
        SELECT {BOOK_COLUMNS}
        FROM books b
        {where_clause}
        ORDER BY {sort_col} {direction}
        LIMIT ? OFFSET ?
        """,
        where_params + [PER_PAGE, (page - 1) * PER_PAGE],
    ).fetchall()
    conn.close()

    return render_template(
        "search.html",
        query=query,
        books=[dict(r) for r in rows],
        total=total,
        page=page,
        per_page=PER_PAGE,
        total_pages=_total_pages(total),
        author=author,
        series=series,
        language=language,
        tag=tag,
        sort=sort,
        order=order,
    )


@main_bp.route("/authors")
def authors():
    """Lijst van auteurs, met zoek en paginering."""
    query = request.args.get("q", "")
    page = _page_params()
    conn = get_connection()

    where_clause, where_params = "", []
    if query:
        where_clause = "WHERE author_name LIKE ?"
        where_params.append(f"%{query}%")

    total = conn.execute(
        f"SELECT COUNT(*) FROM authors {where_clause}", where_params
    ).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT id, author_name, author_sortname, author_lf_name,
               author_front_name, book_count, created_at
        FROM authors {where_clause}
        ORDER BY author_name LIMIT ? OFFSET ?
        """,
        where_params + [100, (page - 1) * 100],
    ).fetchall()
    data = [dict(r) for r in rows]
    for item in data:
        item["books"] = [
            dict(b)
            for b in conn.execute(
                """
                SELECT b.id, b.title, b.cover_image FROM books b
                WHERE EXISTS (
                    SELECT 1 FROM book_authors ba WHERE ba.book_id = b.id AND ba.author_id = ?
                )
                ORDER BY b.pub_year DESC, b.title LIMIT 5
                """,
                (item["id"],),
            ).fetchall()
        ]
    conn.close()
    return render_template(
        "authors.html",
        authors=data,
        page=page,
        total_pages=_total_pages(total, 100),
        query=query,
    )


@main_bp.route("/series")
def series_list():
    """Lijst van series, met zoek en paginering."""
    query = request.args.get("q", "")
    page = _page_params()
    conn = get_connection()

    where_clause, where_params = "", []
    if query:
        where_clause = "WHERE series_name LIKE ?"
        where_params.append(f"%{query}%")

    total = conn.execute(
        f"SELECT COUNT(*) FROM series {where_clause}", where_params
    ).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT id, series_name, series_sortname, book_count, created_at
        FROM series {where_clause}
        ORDER BY series_name LIMIT ? OFFSET ?
        """,
        where_params + [100, (page - 1) * 100],
    ).fetchall()
    data = [dict(r) for r in rows]
    for item in data:
        item["books"] = [
            dict(b)
            for b in conn.execute(
                """
                SELECT b.id, b.title, b.cover_image FROM books b
                WHERE EXISTS (
                    SELECT 1 FROM book_series bs WHERE bs.book_id = b.id AND bs.series_id = ?
                )
                ORDER BY b.series_number, b.pub_year, b.title LIMIT 5
                """,
                (item["id"],),
            ).fetchall()
        ]
    conn.close()
    return render_template(
        "series_list.html",
        series_list=data,
        page=page,
        total_pages=_total_pages(total, 100),
        query=query,
    )


@main_bp.route("/tags")
def tags():
    """Lijst van tags/genres, met zoek en paginering."""
    query = request.args.get("q", "")
    page = _page_params()
    conn = get_connection()

    where_clause, where_params = "", []
    if query:
        where_clause = "WHERE tag_name LIKE ?"
        where_params.append(f"%{query}%")

    total = conn.execute(f"SELECT COUNT(*) FROM tags {where_clause}", where_params).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT id, tag_name, tag_color, book_count, created_at
        FROM tags {where_clause}
        ORDER BY tag_name LIMIT ? OFFSET ?
        """,
        where_params + [100, (page - 1) * 100],
    ).fetchall()
    data = [dict(r) for r in rows]
    for item in data:
        item["books"] = [
            dict(b)
            for b in conn.execute(
                """
                SELECT b.id, b.title, b.cover_image FROM books b
                WHERE EXISTS (
                    SELECT 1 FROM book_tags bt WHERE bt.book_id = b.id AND bt.tag_id = ?
                )
                ORDER BY b.pub_year DESC, b.title LIMIT 5
                """,
                (item["id"],),
            ).fetchall()
        ]
    conn.close()
    return render_template(
        "tags.html",
        tag_list=data,
        page=page,
        total_pages=_total_pages(total, 100),
        query=query,
    )


@main_bp.route("/languages")
def languages():
    """Lijst van talen, met zoek en paginering."""
    query = request.args.get("q", "")
    page = _page_params()
    conn = get_connection()

    where_clause, where_params = "", []
    if query:
        where_clause = "WHERE lang_code LIKE ? OR lang_name LIKE ?"
        where_params.extend([f"%{query}%", f"%{query}%"])

    total = conn.execute(
        f"SELECT COUNT(*) FROM languages {where_clause}", where_params
    ).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT id, lang_code, lang_name, book_count, created_at
        FROM languages {where_clause}
        ORDER BY lang_name LIMIT ? OFFSET ?
        """,
        where_params + [100, (page - 1) * 100],
    ).fetchall()
    data = [dict(r) for r in rows]
    for item in data:
        item["books"] = [
            dict(b)
            for b in conn.execute(
                """
                SELECT id, title, cover_image FROM books
                WHERE language_code = ?
                ORDER BY pub_year DESC, title LIMIT 5
                """,
                (item["lang_code"],),
            ).fetchall()
        ]
    conn.close()
    return render_template(
        "languages.html",
        language_list=data,
        page=page,
        total_pages=_total_pages(total, 100),
        query=query,
    )


@main_bp.route("/publishers")
def publishers():
    """Lijst van uitgevers, met zoek en paginering."""
    query = request.args.get("q", "")
    page = _page_params()
    conn = get_connection()

    where_clause, where_params = "", []
    if query:
        where_clause = "WHERE publisher_name LIKE ?"
        where_params.append(f"%{query}%")

    total = conn.execute(
        f"SELECT COUNT(*) FROM publishers {where_clause}", where_params
    ).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT id, publisher_name, publisher_sortname, book_count, created_at
        FROM publishers {where_clause}
        ORDER BY publisher_name LIMIT ? OFFSET ?
        """,
        where_params + [100, (page - 1) * 100],
    ).fetchall()
    data = [dict(r) for r in rows]
    for item in data:
        item["books"] = [
            dict(b)
            for b in conn.execute(
                """
                SELECT id, title, cover_image FROM books
                WHERE publisher = ?
                ORDER BY pub_year DESC, title LIMIT 5
                """,
                (item["publisher_name"],),
            ).fetchall()
        ]
    conn.close()
    return render_template(
        "publishers.html",
        publisher_list=data,
        page=page,
        total_pages=_total_pages(total, 100),
        query=query,
    )


@main_bp.route("/stats")
def stats():
    """Bulk statistics."""
    conn = get_connection()
    counts = {
        "total_books": conn.execute("SELECT COUNT(*) FROM books").fetchone()[0],
        "total_authors": conn.execute("SELECT COUNT(*) FROM authors").fetchone()[0],
        "total_series": conn.execute("SELECT COUNT(*) FROM series").fetchone()[0],
        "total_languages": conn.execute("SELECT COUNT(*) FROM languages").fetchone()[0],
        "total_publishers": conn.execute("SELECT COUNT(*) FROM publishers").fetchone()[0],
        "total_tags": conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0],
        "with_cover": conn.execute(
            "SELECT COUNT(*) FROM books WHERE cover_image != ''"
        ).fetchone()[0],
        "with_isbn": conn.execute("SELECT COUNT(*) FROM books WHERE isbn != ''").fetchone()[0],
        "with_year": conn.execute("SELECT COUNT(*) FROM books WHERE pub_year > 0").fetchone()[0],
        "with_description": conn.execute(
            "SELECT COUNT(*) FROM books WHERE description != ''"
        ).fetchone()[0],
    }
    recent_books = [
        dict(r)
        for r in conn.execute(
            """
            SELECT id, title, author_name, language_code, cover_image,
                   file_size, file_mtime, added_at, updated_at, last_modified,
                   pub_year, description
            FROM books
            ORDER BY added_at DESC
            LIMIT 10
            """
        ).fetchall()
    ]
    conn.close()
    return render_template("stats.html", **counts, recent_books=recent_books)


@main_bp.route("/api/books")
def api_books():
    """API voor metadata download (JSON)."""
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT id, title, sort_title, author_name, publisher, language_code,
               pub_year, isbn, cover_image, file_path, file_size, file_mtime,
               added_at, updated_at, last_modified, published_date,
               description, genre, series, series_number
        FROM books
        ORDER BY added_at DESC
        """
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@main_bp.route("/api/authors")
def api_authors():
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT id, author_name, author_sortname, author_lf_name,
               author_front_name, book_count, created_at
        FROM authors ORDER BY author_name
        """
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@main_bp.route("/api/series")
def api_series():
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, series_name, series_sortname, book_count, created_at FROM series ORDER BY series_name"
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@main_bp.route("/api/languages")
def api_languages():
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, lang_code, lang_name, book_count, created_at FROM languages ORDER BY lang_name"
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@main_bp.route("/api/tags")
def api_tags():
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, tag_name, tag_color, book_count, created_at FROM tags ORDER BY tag_name"
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@main_bp.route("/api/publishers")
def api_publishers():
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, publisher_name, publisher_sortname, book_count, created_at FROM publishers ORDER BY publisher_name"
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@main_bp.route("/cover/<path:filename>")
def serve_cover(filename):
    """Serve cover images uit de covers-map."""
    return send_from_directory(str(config.COVERS_DIR), filename)


app.register_blueprint(main_bp)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=True)
