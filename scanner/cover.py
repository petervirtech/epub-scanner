Cover extractie en verwerking van EPUB bestanden.""
import zipfile
import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import io


def extract_cover(epub_path, output_dir, max_width=1200):
    """
    Extract cover van EPUB.
    first image from mimetype, or image met "cover" in naam.
    Returns:_pad_ naar _verified.jpg, of None_als_error.
    """
    try:
        with zipfile.ZipFile(epub_path) as zipf:
            image_files = [f for f in zipf.namelist() if f.lower().endswith(('.jpg', '.jpeg', '.png', '.gif'))]

            if not image_files:
                return None

            # first image with 'cover' in identifier, or first in list
            cover_image = None
            for img in image_files:
                if 'cover' in img.lower():
                    cover_image = img
                    break

            if cover_image is None:
                cover_image = image_files[0]

            # export
            output_path = output_dir / f"{epub_path.stem}_verified.jpg"

            with zipf.open(cover_image) as img_file:
                img_data = img_file.read()

            img = Image.open(io.BytesIO(img_data))

            # convert to RGB
            if img.mode != 'RGB':
                img = img.convert('RGB')

            # resize
            if img.width > max_width:
                ratio = max_width / img.width
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

            # save
            img.save(output_path, 'JPEG', quality=85, optimize=True)

            return output_path

    except Exception as e:
        print(f"Fout bij extractie van cover van {epub_path}: {e}")
        return None


def generate_placeholder(author, title, output_dir, width=1200, height=300):
    """
    Genereer een placeholder cover met de auteur en titel.
    Uses a gradient background, with text overlay.
    Returns:_pad_ naar _placeholder.jpg.
    """
    # colors
    PRIMARY = "#4A90E2"
    SECONDARY = "#E0E0E0"

    img = Image.new('RGB', (width, height), color=PRIMARY)
    draw = ImageDraw.Draw(img)

    # simple gradient
    for i in range(height):
        alpha = i / height
        r = int(74 * (1 - alpha) + 224 * alpha)
        g = int(144 * (1 - alpha) + 224 * alpha)
        b = int(226 * (1 - alpha) + 224 * alpha)
        draw.line([(0, i), (width, i)], fill=(r, g, b))

    # probeer font te load, of default
    try:
        font_large = ImageFont.truetype("/System/Library/Fonts/Helvetica.dfont", 60)
        font_small = ImageFont.truetype("/System/Library/Fonts/Helvetica.dfont", 40)
    except:
        font_large = ImageFont.load_default()
        font_small = ImageFont.load_default()

    # tekst
    # teaser
    if author:
        draw.text((50, 50), author, fill=SECONDARY, font=font_small)

    # titel, center
    bbox = draw.textbbox((0, 0), title, font=font_large)
    title_width = bbox[2] - bbox[0]
    title_x = (width - title_width) // 2
    draw.text((title_x, height // 2), title, fill=SECONDARY, font=font_large)

    output_path = output_dir / f"{author}_{title}_placeholder.jpg"

    img.save(output_path, 'JPEG', quality=85)

    return output_path