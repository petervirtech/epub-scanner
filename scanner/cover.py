"""Cover extractie en verwerking van EPUB-bestanden."""
import io
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _pick_cover_member(zf, cover_href):
    """Kies het zip-lid voor de cover: cover_href, anders heuristiek."""
    names = zf.namelist()
    if cover_href and cover_href in names:
        return cover_href
    image_files = [n for n in names if n.lower().endswith((".jpg", ".jpeg", ".png", ".gif"))]
    if not image_files:
        return None
    for img in image_files:
        if "cover" in img.lower():
            return img
    return image_files[0]


def extract_cover(epub_path, output_dir, cover_href=None, max_width=1200):
    """
    Extract de cover van een EPUB naar output_dir.
    Geeft het pad (str) naar de opgeslagen cover terug, of None bij een fout.
    Bestaande covers worden niet opnieuw geëxtraheerd.
    """
    epub_path = Path(epub_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{epub_path.stem}_cover.jpg"

    if output_path.exists():
        return str(output_path)

    try:
        with zipfile.ZipFile(epub_path) as zf:
            cover_member = _pick_cover_member(zf, cover_href)
            if not cover_member:
                return None

            img = Image.open(io.BytesIO(zf.read(cover_member)))

            if img.mode != "RGB":
                img = img.convert("RGB")

            if img.width > max_width:
                ratio = max_width / img.width
                img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)

            img.save(output_path, "JPEG", quality=85, optimize=True)
            return str(output_path)
    except Exception as e:
        print(f"Fout bij extractie van cover van {epub_path}: {e}")
        return None


def generate_placeholder(author, title, output_dir, width=1200, height=300):
    """
    Genereer een placeholder cover met de auteur en titel.
    Geeft het pad naar de placeholder terug.
    """
    PRIMARY = "#4A90E2"
    SECONDARY = "#E0E0E0"

    img = Image.new("RGB", (width, height), color=PRIMARY)
    draw = ImageDraw.Draw(img)

    # eenvoudige gradient
    for i in range(height):
        alpha = i / height
        r = int(74 * (1 - alpha) + 224 * alpha)
        g = int(144 * (1 - alpha) + 224 * alpha)
        b = int(226 * (1 - alpha) + 224 * alpha)
        draw.line([(0, i), (width, i)], fill=(r, g, b))

    try:
        font_large = ImageFont.truetype("/System/Library/Fonts/Helvetica.dfont", 60)
        font_small = ImageFont.truetype("/System/Library/Fonts/Helvetica.dfont", 40)
    except Exception:
        font_large = ImageFont.load_default()
        font_small = ImageFont.load_default()

    if author:
        draw.text((50, 50), author, fill=SECONDARY, font=font_small)

    bbox = draw.textbbox((0, 0), title, font=font_large)
    title_x = (width - (bbox[2] - bbox[0])) // 2
    draw.text((title_x, height // 2), title, fill=SECONDARY, font=font_large)

    output_path = Path(output_dir) / f"{author}_{title}_placeholder.jpg"
    img.save(output_path, "JPEG", quality=85)
    return output_path
