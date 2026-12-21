# EPUB Scanner

Een krachtige EPUB metadata scanner en webcatalogus voor het beheren van grote
EPUB-collecties.

## Functionaliteit

- **Metadata extractie**: titel, auteur, ISBN, uitgever, publicatiejaar, taal,
  beschrijving, genres en series (uit de EPUB OPF en de bestandsnaam)
- **Cover extractie**: exporteert cover images uit EPUB-bestanden naar `covers/`
- **Database**: SQLite database met entiteitstabellen (auteurs, series, genres,
  talen, uitgevers) en link-tabellen
- **Webinterface**: catalogus met zoekfunctie, filters en paginering
- **Externe bronnen**: per boek links naar Google Books en Open Library, plus
  een "Zoek opnieuw"-knop om metadata (taal, auteur, uitgever, jaar, ISBN,
  genres, beschrijving, cover) te verbeteren vanuit die bronnen
- **Beheer**: boeken verwijderen uit de database én van de schijf (EPUB + cover)
- **API**: JSON API voor metadata download

## Installatie

```bash
# Clone repository
git clone <repo-url>
cd epub-scanner

# Maak virtual environment
python3 -m venv .venv
source .venv/bin/activate  # of op Windows: .venv\Scripts\activate

# Installeer dependencies
pip install -r requirements.txt
```

## Gebruik

### 1. Metadata scannen

Scan een folder met EPUB-bestanden:

```bash
python scan.py "pad/naar/jeboeken"
```

Dit scant alle EPUB-bestanden (recursief) in de opgegeven folder, extraheert
metadata en covers, en slaat dit op in `data/library.db`.

Handige opties:

```bash
python scan.py "pad/naar/jeboeken" --db data/library.db --covers covers
python scan.py "pad/naar/jeboeken" --keep-existing   # bestaande database behouden
```

### 2. Webcatalogus starten

Start de webcatalogus:

```bash
python app.py
```

Open daarna je browser en ga naar `http://localhost:8080`

## Projectstructuur

```
epub-scanner/
├── scanner/
│   ├── __init__.py
│   ├── epub.py          # EPUB metadata extraction (OPF parsing)
│   ├── cover.py         # Cover image extractie
│   ├── normalize.py     # Metadata normalisatie (taalcodes, auteurs, series)
│   ├── db.py            # Database operaties (schema, upserts, counts)
│   └── enrich.py        # Enrichment via Google Books en Open Library
├── templates/           # Flask templates
├── static/              # CSS, JS, afbeeldingen
├── data/                # Database (gegenereerd)
├── covers/              # Gegenereerde covers
├── app.py               # Flask webapplicatie
├── scan.py              # CLI scanner
├── config.py            # Configuratie
├── requirements.txt     # Dependencies
└── .gitignore
```

## API

De applicatie biedt een JSON API:

- `GET /api/books` - Alle boeken (metadata)
- `GET /api/authors` - Alle auteurs
- `GET /api/series` - Alle series
- `GET /api/languages` - Alle talen
- `GET /api/tags` - Alle genres
- `GET /api/publishers` - Alle uitgevers

## Features

### Zoeken en filters

- Zoek op titel of beschrijving
- Filter op auteur, series, taal, genre
- Sorteer op titel, auteur, jaar, toevoegdatum

### Paginering

- 24 boeken per pagina op de hoofdpagina en detailpagina's
- 100 entiteiten per pagina op de lijstpagina's

## Bescherming van privacy

- Geen cloud dependencies
- Alle data blijft lokaal
- EPUBs zelf worden niet megeleverd in git

## Licentie

Dit project is open source onder de MIT licentie.

## Contributie

Pull requests zijn welkom!

## Support

Voor vragen of problemen, maak een issue aan.

---

**EPUB Scanner** - Make your EPUB collection accessible
