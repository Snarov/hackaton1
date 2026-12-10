"""Картинки мини-веба. Часть следов видна только на них: посадочный талон, номер
машины на фото, скан списка, фото табло. Остальные картинки — обыденные «фото» без фактов.

Картинки рисуются программно, с наклоном, шумом и сжатием, как снимки телефоном.
"""

import io
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_DIRS = ["/usr/share/fonts/TTF", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu",
             "/usr/share/fonts/liberation", "/usr/share/fonts/truetype/liberation"]
FONT_FILES = {"sans": ["DejaVuSans.ttf", "LiberationSans-Regular.ttf"],
              "bold": ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"],
              "mono": ["DejaVuSansMono.ttf", "LiberationMono-Regular.ttf"]}
_fonts: dict = {}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _fonts:
        for d in FONT_DIRS:
            for f in FONT_FILES[kind]:
                if (Path(d) / f).exists():
                    _fonts[key] = ImageFont.truetype(str(Path(d) / f), size)
                    break
            if key in _fonts:
                break
        else:
            raise RuntimeError("нет шрифта с кириллицей: поставьте DejaVu или Liberation")
    return _fonts[key]


def _photo(img: Image.Image, rng: random.Random, background=(70, 66, 60), tilt: float = 4) -> bytes:
    """Сделать из картинки «снимок»: наклон, фон, шум, лёгкое размытие, JPEG."""
    img = img.rotate(rng.uniform(-tilt, tilt), expand=True, fillcolor=background, resample=Image.BICUBIC)
    pad = rng.randint(10, 30)
    canvas = Image.new("RGB", (img.width + 2 * pad, img.height + 2 * pad), background)
    canvas.paste(img, (pad, pad))
    noise = Image.effect_noise(canvas.size, rng.uniform(8, 20)).convert("RGB")
    canvas = Image.blend(canvas, noise, 0.06)
    canvas = canvas.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 0.8)))
    buf = io.BytesIO()
    canvas.save(buf, "JPEG", quality=rng.randint(55, 80))
    return buf.getvalue()


def boarding_pass(name_latin: str, flight: str, date: str, rng: random.Random) -> bytes:
    """Посадочный талон: фамилия/имя латиницей, рейс, дата. Куда — не видно."""
    first, _, last = name_latin.partition(" ")
    img = Image.new("RGB", (640, 260), (250, 250, 245))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 640, 46], fill=rng.choice([(20, 60, 120), (120, 20, 40), (20, 100, 70)]))
    d.text((18, 10), "BOARDING PASS", font=font("bold", 22), fill="white")
    rows = [("PASSENGER", f"{last.upper()}/{first.upper()}"), ("FLIGHT", flight), ("DATE", date),
            ("SEAT", f"{rng.randint(1, 32)}{rng.choice('ABCDEF')}"), ("GATE", f"{rng.choice('ABC')}{rng.randint(1, 12)}")]
    for i, (k, v) in enumerate(rows):
        x, y = (18, 62 + i * 38) if i < 3 else (420, 62 + (i - 3) * 38)
        d.text((x, y), k, font=font("sans", 12), fill=(110, 110, 110))
        d.text((x, y + 13), v, font=font("bold", 20), fill=(20, 20, 20))
    for x in range(420, 620, 4):
        d.line([x, 150, x, 150 + rng.randint(40, 90)], fill="black", width=rng.choice([1, 2]))
    return _photo(img, rng)


def plate(number: str, rng: random.Random) -> bytes:
    """Задняя часть машины с номером."""
    color = rng.choice([(150, 20, 20), (30, 40, 60), (200, 200, 200), (60, 90, 60), (20, 20, 20)])
    img = Image.new("RGB", (560, 300), color)
    d = ImageDraw.Draw(img)
    d.rectangle([60, 40, 500, 120], fill=tuple(min(255, c + 40) for c in color))
    d.rectangle([150, 170, 410, 230], fill="white", outline="black", width=4)
    d.text((280, 200), number, font=font("bold", 34), fill="black", anchor="mm")
    return _photo(img, rng, background=(40, 40, 40))


def phone_image(phone: str, rng: random.Random) -> bytes:
    """Телефон картинкой, как делают от сборщиков номеров."""
    img = Image.new("RGB", (300, 44), (255, 255, 255))
    ImageDraw.Draw(img).text((8, 10), phone, font=font("sans", 20), fill=(40, 40, 40))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def document(title: str, rows: list[str], rng: random.Random) -> bytes:
    """Скан или фото бумажного списка: члены клуба, протокол, диплом."""
    h = 90 + 30 * len(rows)
    img = Image.new("RGB", (620, h), (248, 246, 238))
    d = ImageDraw.Draw(img)
    d.text((24, 22), title, font=font("bold", 20), fill=(30, 30, 30))
    d.line([24, 56, 596, 56], fill=(90, 90, 90), width=1)
    for i, r in enumerate(rows):
        d.text((24, 70 + 30 * i), r, font=font("sans", 17), fill=(35, 35, 50))
    return _photo(img, rng, background=rng.choice([(70, 66, 60), (120, 100, 80), (200, 200, 205)]))


def departure_board(title: str, rows: list[tuple[str, str, str, str]], rng: random.Random) -> bytes:
    """Фото табло вылетов: рейс, направление, время, статус."""
    img = Image.new("RGB", (720, 70 + 34 * len(rows)), (12, 12, 16))
    d = ImageDraw.Draw(img)
    d.text((20, 18), title, font=font("bold", 20), fill=(255, 200, 40))
    for i, (num, city, time, status) in enumerate(rows):
        y = 60 + 34 * i
        for x, v in ((20, num), (150, city.upper()), (470, time), (560, status.upper())):
            d.text((x, y), v, font=font("mono", 18), fill=(255, 190, 30))
    return _photo(img, rng, background=(25, 25, 30), tilt=1.2)


def business_card(name: str, position: str, org: str, phone: str, rng: random.Random) -> bytes:
    """Визитка: имя, должность, организация, телефон."""
    paper = rng.choice([(252, 252, 250), (245, 240, 228), (236, 242, 248)])
    ink = rng.choice([(20, 40, 90), (30, 30, 30), (90, 30, 30), (20, 80, 60)])
    img = Image.new("RGB", (540, 300), paper)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 14, 300], fill=ink)
    d.text((40, 34), org, font=font("bold", 22), fill=ink)
    d.line([40, 72, 500, 72], fill=ink, width=1)
    d.text((40, 120), name, font=font("bold", 26), fill=(25, 25, 25))
    d.text((40, 160), position, font=font("sans", 18), fill=(90, 90, 90))
    d.text((40, 230), phone, font=font("sans", 20), fill=(25, 25, 25))
    return _photo(img, rng, background=rng.choice([(90, 70, 50), (200, 200, 205), (60, 60, 65)]))


def badge(event: str, name: str, org: str, rng: random.Random) -> bytes:
    """Бейдж участника на шнурке: мероприятие, имя, организация."""
    color = rng.choice([(200, 60, 40), (40, 90, 170), (30, 130, 90), (120, 60, 140)])
    img = Image.new("RGB", (420, 300), (250, 250, 250))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 420, 70], fill=color)
    d.text((210, 35), event, font=font("bold", 17), fill="white", anchor="mm")
    d.text((210, 150), name, font=font("bold", 26), fill=(20, 20, 20), anchor="mm")
    d.text((210, 200), org, font=font("sans", 20), fill=(70, 70, 70), anchor="mm")
    d.rectangle([0, 270, 420, 300], fill=color)
    return _photo(img, rng, background=(150, 150, 155), tilt=6)


def poster(event: str, city: str, when: str, rng: random.Random) -> bytes:
    """Афиша мероприятия на стене: название, город, когда."""
    bg = rng.choice([(250, 220, 90), (90, 160, 220), (240, 120, 90), (140, 200, 140)])
    img = Image.new("RGB", (460, 620), bg)
    d = ImageDraw.Draw(img)
    for _ in range(rng.randint(3, 6)):
        x, y, r = rng.randint(0, 460), rng.randint(250, 520), rng.randint(30, 90)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(min(255, c + 25) for c in bg))
    words, lines, line = event.split(), [], ""
    for wd in words:
        if len(line + " " + wd) > 18:
            lines.append(line)
            line = wd
        else:
            line = (line + " " + wd).strip()
    lines.append(line)
    for i, ln in enumerate(lines):
        d.text((230, 90 + 44 * i), ln, font=font("bold", 30), fill=(30, 30, 40), anchor="mm")
    d.text((230, 540), city.upper(), font=font("bold", 34), fill=(30, 30, 40), anchor="mm")
    d.text((230, 585), when, font=font("sans", 20), fill=(30, 30, 40), anchor="mm")
    return _photo(img, rng, background=rng.choice([(130, 120, 110), (90, 90, 95)]), tilt=3)


def ordinary(rng: random.Random) -> bytes:
    if rng.random() < 0.4:
        return _town(rng)
    return _landscape(rng)


def _town(rng: random.Random) -> bytes:
    """Обыденное «фото»: дома на фоне неба."""
    w, h = 560, 360
    sky = (rng.randint(150, 210), rng.randint(180, 220), rng.randint(210, 255))
    img = Image.new("RGB", (w, h), sky)
    d = ImageDraw.Draw(img)
    x = 0
    while x < w:
        bw, bh = rng.randint(50, 110), rng.randint(90, 260)
        c = rng.randint(90, 200)
        d.rectangle([x, h - bh, x + bw, h], fill=(c, c - 10, c - 20))
        for wy in range(h - bh + 15, h - 20, 28):
            for wx in range(x + 8, x + bw - 14, 22):
                if rng.random() < 0.7:
                    d.rectangle([wx, wy, wx + 10, wy + 14], fill=(240, 230, 170) if rng.random() < 0.3 else (60, 70, 90))
        x += bw + rng.randint(0, 8)
    return _photo(img, rng, background=(240, 240, 240))


def _landscape(rng: random.Random) -> bytes:
    """Обыденное «фото» без фактов: небо, холмы, солнце."""
    w, h = 560, 360
    top = (rng.randint(90, 200), rng.randint(140, 210), rng.randint(200, 255))
    img = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(img)
    for y in range(h):
        k = y / h
        d.line([0, y, w, y], fill=tuple(int(c * (1 - 0.4 * k)) for c in top))
    for _ in range(rng.randint(2, 4)):
        base = rng.randint(h // 2, h - 40)
        green = (rng.randint(30, 90), rng.randint(90, 160), rng.randint(30, 80))
        pts = [(x, base - int(rng.uniform(0, 60))) for x in range(0, w + 80, 80)]
        d.polygon([(0, h)] + pts + [(w, h)], fill=green)
    sx, sy = rng.randint(40, w - 40), rng.randint(30, 120)
    d.ellipse([sx - 25, sy - 25, sx + 25, sy + 25], fill=(255, 235, 150))
    return _photo(img, rng, background=(240, 240, 240))
