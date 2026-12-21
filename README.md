# EPUB Scanner

Een krachtigeEPUBmetadata scanner en webcatalogus voor het beheren van groteEPUBcollecties.

## Functionaliteit

- **Metadata extractie**: titel, auteur, ISBN, uitgever, publicatiejaar, taal, beschrijving, genres
- **Cover extractie**: exporteert cover images uitEPUBbestanden
- **Database**: SQLite database voor snelle zoekoperaties
- **Webinterface**: moderne, responsieve catalogus met zoekfunctie, filters en paginering
- **API**: JSON API voor metadata download

## Installatie

```bash
# Clone repository
git clone <repo-url>
cd epub-scanner

# Maak virtual environment
python3 -m venv .venv
source .venv/bin/activate  # of on Windows: .venv\Scripts\activate

# Installeer dependencies
pip install -r requirements.txt
```

## Gebruik

### 1. Metadata scannen

Scan een folder metEPUBbestanden:

```bash
python scan.py "pfad/zu/jeboeken"
```

Dit scant alleEPUBbestanden in de opgegeven folder, extraheert metadata en covers, en slaat dit op in de database.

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
│   ├── epub.py          # EPUB metadata extraction
│   ├── cover.py         # Cover image extractie
│   ├── normalize.py     # Metadata normalisatie
│   ├── db.py            # Database operaties
│   └── queries.py       # Zoek- en filter queries
├── templates/           # Flask templates
├── static/             # CSS, JS, afbeeldingen
├── data/               # Database ( gegenereerd)
├── covers/             # Gegenereerde covers
├── app.py              # Flask webapplicatie
├── scan.py             # CLI scanner
├── config.py           # Configuratie
├── requirements.txt    # Dependencies
└── .gitignore
```

## API

De applicatie biedt een JSON API:

- `GET /api/books` - Alle boeken (metadata)
- `GET /api/authors` - Alle auteurs
- `GET /api/series` - Alle series
- `GET /api/languages` - Alle talen
- `GET /api/tags` - Alle genres

## Features

### Zoeken en filters

- Zoek op titel of beschrijving
- Filter op auteur, series, taal, genre
- Sorteer op titel, auteur, jaar, toevoegdatum

### Paginering

- Rolsimplementeerd metinstellingen
- Overzichtelijke weergave van books

## Bescherming van privacy

- Geen cloud dependencies
- alle data blijft lokaal
- EPUBs zelf worden niet megeleverd in git

## Ondersteunde talen

De applicatie ondersteunt metadata in meerdere talen, inclusief:
- Nederlands
- Engels
- Duits
- Frans
- enzovoort

## Licentie

Dit project is open source onder de MIT licentie.

## Contributie

Pull requests zijn welkom!

## Support

Voor vragen of problemen, maak een issue aan.

---

**EPUB Scanner** - Make yourEPUBcollection accessible