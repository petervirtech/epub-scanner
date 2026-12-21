import os
from pathlib import Path

# Project structure
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
COVERS_DIR = BASE_DIR / "covers"
DB_PATH = DATA_DIR / "library.db"

# EPUB source
EPUB_DIR = BASE_DIR / "Nederlandstalige boeken"

# API endpoints
GOOGLE_BOOKS_API = "https://www.googleapis.com/books/v1/volumes"
OPENLIBRARY_API = "https://openlibrary.org/api/books"
OPENLIBRARY_SEARCH = "https://openlibrary.org/search.json"

# Enrichment settings
ENRICH_DELAY = 1.0  # seconds between API calls
ENRICH_MAX_RESULTS = 5  # max results per query

# Web UI settings
PER_PAGE = 24