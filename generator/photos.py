"""Картинки сюжетного кейса, кроме фото людей: карты тренировок и скриншоты сливов.
Фото людей собирает compose.py из сцен и людей figures.py."""

import io
import random

from PIL import Image, ImageDraw, ImageFilter


def route_map(title: str, places: list[tuple[str, float, float]], start: int, rng: random.Random) -> bytes:
    """Карта тренировки: улицы, подписанные места, маршрут от места start. Подпись старта — только на карте."""
    from .images import font
    W, H = 640, 480
    img = Image.new("RGB", (W, H), (236, 233, 226))
    d = ImageDraw.Draw(img)
    d.polygon([(rng.uniform(380, 460), 60), (600, 90), (590, 260), (420, 230)], fill=(196, 224, 180))
    river = [(0, rng.uniform(330, 380))] + [(x, rng.uniform(320, 400)) for x in range(80, 720, 80)]
    d.line(river, fill=(160, 200, 230), width=18)
    for x in range(0, W, rng.randint(55, 75)):
        d.line([(x + rng.uniform(-10, 10), 46), (x + rng.uniform(-30, 30), H)], fill=(255, 255, 255), width=5)
    for y in range(60, H, rng.randint(50, 70)):
        d.line([(0, y + rng.uniform(-8, 8)), (W, y + rng.uniform(-20, 20))], fill=(255, 255, 255), width=5)
    pts = []
    sx, sy = places[start][1] * W, 50 + places[start][2] * (H - 70)
    x, y = sx, sy
    for _ in range(rng.randint(14, 22)):
        x = min(W - 20, max(20, x + rng.uniform(-60, 60)))
        y = min(H - 20, max(60, y + rng.uniform(-50, 50)))
        pts.append((x, y))
    d.line([(sx, sy)] + pts + [(sx + 4, sy + 3)], fill=(232, 80, 30), width=4, joint="curve")
    for i, (label, px, py) in enumerate(places):
        X, Y = px * W, 50 + py * (H - 70)
        d.ellipse([X - 6, Y - 6, X + 6, Y + 6], fill=(60, 60, 160))
        d.text((X + 9, Y - 8), label, font=font("sans", 13), fill=(40, 40, 60))
    d.ellipse([sx - 9, sy - 9, sx + 9, sy + 9], fill=(30, 170, 60), outline="white", width=2)
    d.rectangle([0, 0, W, 44], fill=(250, 90, 30))
    d.text((14, 22), title, font=font("bold", 18), fill="white", anchor="lm")
    return _jpeg(img, rng)


def _jpeg(img: Image.Image, rng: random.Random, noise: tuple = (4, 9)) -> bytes:
    """Лёгкий шум, размытие и JPEG: картинку не сравнить с другой побайтно и по шаблону."""
    W, H = img.size
    grain = Image.effect_noise((W, H), rng.uniform(*noise)).convert("RGB")
    img = Image.blend(img, grain, rng.uniform(0.03, 0.07)).filter(ImageFilter.GaussianBlur(rng.uniform(0.2, 0.6)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=rng.randint(68, 84))
    return buf.getvalue()


def mask(name: str) -> str:
    """«Rafael Souza» → «R***** S****»: первая буква и звёздочки по числу букв."""
    return " ".join(w[0] + "*" * (len(w) - 1) for w in name.split())


def leak_screenshot(title: str, head: tuple, rows: list, rng: random.Random, style: int = 0,
                    footer: str | None = None) -> bytes:
    """Скриншот выгрузки из базы: шапка с кодом и месяцем, таблица строк, внизу иногда ссылка.
    Три вида: тёмный терминал, светлая таблица и снимок экрана телефоном — по одному шаблону не прочитать."""
    from .images import font
    mono = style == 0
    f_head, f_row = (font("mono", 16), font("mono", 15)) if mono else (font("bold", 16), font("sans", 15))
    W = 780
    H = 96 + 26 * len(rows) + (40 if footer else 0)
    dark = style != 1
    bg, fg, hd, ttl = ((24, 26, 30), (210, 210, 210), (200, 200, 120), (120, 220, 120)) if dark else \
        ((252, 252, 250), (30, 30, 30), (40, 40, 90), (20, 70, 140))
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    d.text((16, 14), title, font=f_head, fill=ttl)
    cols = (16, 330, 450, 610)
    if not dark:
        d.rectangle([10, 42, W - 10, 66], fill=(225, 228, 235))
        for i in range(len(rows) + 1):
            d.line([(10, 68 + 26 * i), (W - 10, 68 + 26 * i)], fill=(205, 205, 205))
        for x in cols[1:]:
            d.line([(x - 8, 42), (x - 8, 68 + 26 * len(rows))], fill=(205, 205, 205))
    for x, h in zip(cols, head):
        d.text((x, 46), h, font=f_head if not mono else f_row, fill=hd)
    for i, row in enumerate(rows):
        for x, v in zip(cols, row):
            d.text((x, 72 + 26 * i), str(v), font=f_row, fill=fg)
    if footer:
        d.text((16, H - 32), footer, font=f_row, fill=ttl)
    if style == 2:   # снимок экрана телефоном: поворот, перспектива, муар, рамка стола
        img = img.rotate(rng.uniform(-4, 4), Image.BICUBIC, expand=True, fillcolor=(40, 36, 32))
        w0, h0 = img.size
        k = rng.uniform(0.02, 0.06)
        img = img.transform((w0, h0), Image.QUAD, (w0 * k, 0, 0, h0, w0, h0, w0 * (1 - k), 0), Image.BICUBIC,
                            fillcolor=(40, 36, 32))
        stripes = Image.new("L", img.size, 0)
        sd = ImageDraw.Draw(stripes)
        step = rng.randint(5, 8)
        for y in range(0, img.size[1], step):
            sd.line([(0, y), (img.size[0], y + rng.randint(-3, 3))], fill=70, width=1)
        img = Image.composite(Image.new("RGB", img.size, (0, 0, 0)), img, stripes.point(lambda v: int(v * 0.25)))
        return _jpeg(img.filter(ImageFilter.GaussianBlur(0.7)), rng, (8, 16))
    return _jpeg(img, rng, (2, 6))


def booking_card(hotel: str, code: str, rng: random.Random) -> bytes:
    """Карточка для партнёров на странице контактов отеля: код объекта в системе бронирования — только здесь."""
    from .images import font
    img = Image.new("RGB", (520, 200), (246, 243, 236))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 520, 40], fill=rng.choice([(36, 64, 96), (96, 40, 40), (30, 80, 60)]))
    d.text((16, 20), "For travel agents and partners", font=font("bold", 17), fill="white", anchor="lm")
    d.text((16, 62), hotel, font=font("bold", 20), fill=(30, 30, 30))
    d.text((16, 104), "Booking system property ID:", font=font("sans", 16), fill=(70, 70, 70))
    d.text((16, 132), code, font=font("mono", 30), fill=(20, 20, 20))
    d.text((300, 170), "Rates on request", font=font("sans", 13), fill=(120, 120, 120))
    return _jpeg(img, rng, (2, 5))
