"Uitlees EPUB metadata uit content.opf."""
import zipfile
import re
import html
from pathlib import Path
from xml.etree import ElementTree as ET

# namespaces
NS = {
    "dc": "http://purl.org/dc/elements/1.1/",
    "opf": "http://www.idpf.org/2007/opf",
}


def read_epub(path):
    """
    Lees metadata uit EPUB.
    Geef terug: dict met title, creator, publisher, published, description,
    language, subjects, cover_path, identifier, file_path, file_size, file_mtime.
    """
    path = Path(path)
    result = {
        "title": "",
        "creator": "",
        "publisher": "",
        "published": "",
        "description": "",
        "language": "",
        "subjects": [],
        "identifier": "",
        "cover_path": None,
        "file_path": str(path),
        "file_size": path.stat().st_size if path.exists() else 0,
        "file_mtime": path.stat().st_mtime if path.exists() else 0,
    }

    try:
        with zipfile.ZipFile(path) as z:
            # vind content.opf
            opf_files = [n for n in z.namelist() if n.endswith(".opf")]
            if not opf_files:
                opf_files = [n for n in z.namelist() if "opf" in n.lower()]

            if not opf_files:
                return result

            opf_data = z.read(opf_files[0]).decode("utf-8", errors="replace")

            root = ET.fromstring(opf_data)

            # metadata
            metadata = root.find(".//dc:metadata", NS)
            if metadata is None:
                metadata = root.find(".//metadata", NS)

            if metadata is not None:
                # title
                title = metadata.find("dc:title", NS)
                if title is not None and title.text:
                    result["title"] = title.text.strip()

                # creator(s)
                creators = []
                for creator in metadata.findall("dc:creator", NS):
                    if creator.text:
                        creators.append(creator.text.strip())
                if creators:
                    result["creator"] = "; ".join(creators)

                # publisher
                publisher = metadata.find("dc:publisher", NS)
                if publisher is not None and publisher.text:
                    result["publisher"] = publisher.text.strip()

                # date
                date = metadata.find("dc:date", NS)
                if date is not None and date.text:
                    result["published"] = date.text.strip()

                # language
                lang = metadata.find("dc:language", NS)
                if lang is not None and lang.text:
                    result["language"] = lang.text.strip()

                # subjects/genres
                subjects = []
                for subj in metadata.findall("dc:subject", NS):
                    if subj.text:
                        # split op komma voor meerdere subjects
                        parts = [s.strip() for s in subj.text.split(",")]
                        subjects.extend([p for p in parts if p])
                result["subjects"] = subjects

                # description
                desc = metadata.find("dc:description", NS)
                if desc is not None and desc.text:
                    text = html.unescape(desc.text)
                    text = re.sub(r"<[^>]+>", "", text)
                    text = text.strip()
                    result["description"] = text

                # identifier
                ident = metadata.find("dc:identifier", NS)
                if ident is not None and ident.text:
                    result["identifier"] = ident.text.strip()

            # vind cover image
            cover_path = None
            for item in root.findall(".//{http://www.idpf.org/2007/opf}item", NS):
                media_type = item.get("type", "")
                href = item.get("href", "")
                if "image" in media_type and "cover" in href.lower():
                    cover_path = href
                    break

            if not cover_path:
                # probeer eerste image
                for item in root.findall(".//{http://www.idpf.org/2007/opf}item", NS):
                    media_type = item.get("type", "")
                    if "image" in media_type:
                        cover_path = item.get("href", "")
                        break

            result["cover_path"] = cover_path

    except Exception as e:
        print(f"Fout bij inlezen van {path}: {e}")

    return result


def get_cover_image(epub_path, output_dir):
    """
    Exporteer de cover uit het EPUB naar output_dir.
    Returns: pad naar het opgeslagen cover, of None.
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