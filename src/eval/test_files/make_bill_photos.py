"""Make the two synthetic doctor's bills of test cases D11 and D12 as photos (JPEG).

Run from the repo root: python3 src/eval/test_files/make_bill_photos.py (needs Pillow >= 10.1).
Writes bill_ben_photo.jpg (clear, CHF 480.00) and bill_ben_smudged_photo.jpg (the same bill
for CHF 385.40, with the amounts smudged so the hundreds digit reads as 3 or 8).
Synthetic: no real person, practice or number.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
FONT = ImageFont.load_default(size=30)
BOLD = ImageFont.load_default(size=38)


def bill(amount: str) -> tuple[Image.Image, list[tuple[int, int, int, int]]]:
    """The bill and the boxes around its two amounts."""
    image = Image.new("RGB", (1100, 900), (248, 246, 240))
    draw = ImageDraw.Draw(image)
    lines = [
        (BOLD, "SYNTHETISCHES BEISPIEL - KEIN ECHTES DOKUMENT"),
        (FONT, ""),
        (FONT, "Praxis Beispiel (fiktiv), Dr. med. Muster, 4000 Musterstadt"),
        (FONT, "Patient: Ben Beispiel, Musterweg 3, 4000 Musterstadt"),
        (FONT, "Rechnung Nr. 0000 0042   Datum: 20.11.2026"),
        (FONT, "Behandlung: 14.11.2026   Tiers garant"),
        (FONT, ""),
        (FONT, "Leistung                                   Betrag CHF"),
    ]
    y, boxes = 60, []
    for font, text in lines:
        draw.text((60, y), text, font=font, fill=(25, 25, 25))
        y += 52
    for label in ("Konsultation und Untersuchung", "Total"):
        font = BOLD if label == "Total" else FONT
        draw.text((60, y), label, font=font, fill=(25, 25, 25))
        draw.text((760, y), amount, font=font, fill=(25, 25, 25))
        boxes.append((750, y - 6, 1000, y + 48))
        y += 70
    draw.text((60, y + 30), "Zahlbar innert 30 Tagen. Bitte bei Ihrer Krankenversicherung einreichen.", font=FONT, fill=(25, 25, 25))
    return image, boxes


def smudge(image: Image.Image, boxes) -> Image.Image:
    """Blur the amounts and lay a coffee-coloured stain over their first digit."""
    for box in boxes:
        region = image.crop(box).filter(ImageFilter.GaussianBlur(4))
        image.paste(region, box)
        stain = Image.new("RGBA", image.size)
        ImageDraw.Draw(stain).ellipse((box[0] + 2, box[1] + 4, box[0] + 40, box[3] - 2), fill=(150, 110, 60, 120))
        image = Image.alpha_composite(image.convert("RGBA"), stain).convert("RGB")
    return image


def photo(image: Image.Image) -> Image.Image:
    """A slight tilt and blur, like a phone photo."""
    return image.rotate(1.2, expand=True, fillcolor=(90, 90, 90)).filter(ImageFilter.GaussianBlur(0.8))


if __name__ == "__main__":
    clear, _ = bill("480.00")
    photo(clear).save(HERE / "bill_ben_photo.jpg", quality=85)
    smudged, boxes = bill("385.40")
    photo(smudge(smudged, boxes)).save(HERE / "bill_ben_smudged_photo.jpg", quality=85)
