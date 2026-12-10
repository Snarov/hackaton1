"""Синтетические фото: сцена из generator/assets/scenes, в ней люди из figures, вывеска, обработка «под камеру».

Сцена — SVG 1200×800 со слоями bg, mid, fg и местами для людей в JSON (см. assets/SCENE_BRIEF.md).
Люди заднего плана встают в места back, люди переднего плана — в места front, вывеска — в место sign.
Растеризует rsvg-convert, дальше Pillow: кадрирование, цвет, виньетка, лёгкое зерно, JPEG.
"""

import html
import io
import json
import random
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

from . import figures as F

SCENES_DIR = Path(__file__).resolve().parent / "assets" / "scenes"
SIZE = (900, 600)
FRONT_CUT = 430      # у человека переднего плана в кадр попадает от макушки до y=430 своих единиц
WAIST = 470


@lru_cache(maxsize=None)
def scene(name: str) -> tuple[str, dict]:
    return (SCENES_DIR / f"{name}.svg").read_text(), json.loads((SCENES_DIR / f"{name}.json").read_text())


def scene_names() -> list[str]:
    return sorted(p.stem for p in SCENES_DIR.glob("*.svg"))


def _recolor(svg: str, palette: dict, rng: random.Random) -> str:
    for cls, colors in palette.items():
        new = rng.choice(colors)
        svg = re.sub(r"(\." + re.escape(cls) + r"\s*\{[^}]*?fill:\s*)#[0-9a-fA-F]{3,6}", lambda m: m.group(1) + new, svg, count=1)
    return svg


def _layers(svg: str) -> tuple[str, str, str, str]:
    """(всё до слоя mid, слой mid, слой fg, хвост) — люди вставляются между ними."""
    i_mid, i_fg = svg.find('<g id="mid"'), svg.find('<g id="fg"')
    end = svg.rfind("</svg>")
    return svg[:i_mid], svg[i_mid:i_fg], svg[i_fg:end], svg[end:]


def _sign(sg: dict, text: str, rng: random.Random, style: tuple | None = None) -> str:
    x, y, w, h = sg["x"], sg["y"], sg["w"], sg["h"]
    bg, fg = style or rng.choice([("#1f3b4d", "#f4e9c8"), ("#f6f1e4", "#23313f"), ("#7a1f2b", "#f7e7c6"),
                                  ("#20372b", "#e9f0d8"), ("#111111", "#f2c14e"), ("#ffffff", "#0d4f8b")])
    size = min(h * 0.62, w * 0.92 / max(1, len(text) * 0.76))
    family = rng.choice(["DejaVu Sans", "Liberation Serif", "Liberation Sans", "DejaVu Serif"])
    return (f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h * .12:.1f}" fill="{bg}" '
            f'stroke="{F.dark(bg, .4)}" stroke-width="3"/>'
            f'<text x="{x:.1f}" y="{y + size * 0.36:.1f}" text-anchor="middle" font-family="{family}" font-weight="bold" '
            f'font-size="{size:.1f}" fill="{fg}" letter-spacing="1">{html.escape(text)}</text>')


def _place_back(people: list, slots: list, rng: random.Random, big_first: bool) -> str:
    out = []
    slots = sorted(slots, key=lambda s: -s["h"]) if big_first else rng.sample(slots, len(slots))
    chosen = list(zip(people, slots))
    chosen.sort(key=lambda ps: ps[1]["y"])        # дальние раньше ближних
    for (look, o), s in chosen:
        if s.get("pose") == "sit":
            k = s["h"] / WAIST
            body = F.person(look, o, rng, legs=False, hold=rng.choice([None, None, "чашка", "бокал"]))
        else:
            k = s["h"] / 1000
            body = F.person(look, o, rng, hold=rng.choice([None, None, None, "телефон", "чашка"]))
        x = s["x"] + rng.uniform(-8, 8)
        out.append(f'<g transform="translate({x:.1f},{s["y"] - s["h"]:.1f}) scale({k:.4f})">{body}</g>')
    return "".join(out)


def _place_front(people: list, slots: list, rng: random.Random) -> str:
    out = []
    if not people:
        return ""
    if len(people) == 1 and rng.random() < 0.6:
        slots = [{"x": rng.uniform(450, 750), "h": max(s["h"] for s in slots) * rng.uniform(1.0, 1.12)}]
    slots = sorted(rng.sample(slots, min(len(people), len(slots))), key=lambda s: s["x"])
    for (look, o, hold), s in zip(people, slots):
        k = s["h"] / FRONT_CUT * rng.uniform(0.94, 1.04)
        top = 800 - FRONT_CUT * k
        body = F.person(look, o, rng, hold=hold)
        out.append(f'<g transform="translate({s["x"] + rng.uniform(-20, 20):.1f},{top:.1f}) scale({k:.4f})">{body}</g>')
    return "".join(out)


def raster(svg: str, size: tuple[int, int]) -> Image.Image:
    r = subprocess.run(["rsvg-convert", "-w", str(size[0]), "-h", str(size[1])], input=svg.encode(), capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode()[:400])
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


def camera(img: Image.Image, rng: random.Random, quality: tuple[int, int] = (72, 86), crop: float = 0.1) -> bytes:
    """Обработка «под снимок»: кадр чуть сдвинут и приближен, свой баланс цвета, виньетка, зерно, JPEG."""
    W, H = img.size
    z = 1 + rng.uniform(0, crop)
    cw, ch = W / z, H / z
    x0, y0 = rng.uniform(0, W - cw), rng.uniform(0, H - ch)
    img = img.crop((round(x0), round(y0), round(x0 + cw), round(y0 + ch))).resize((W, H), Image.BICUBIC)
    if rng.random() < 0.3:
        img = img.rotate(rng.uniform(-1.5, 1.5), Image.BICUBIC, expand=False, fillcolor=(30, 30, 30))
        img = img.crop((8, 6, W - 8, H - 6)).resize((W, H), Image.BICUBIC)
    img = ImageEnhance.Color(img).enhance(rng.uniform(0.65, 1.15))
    img = ImageEnhance.Contrast(img).enhance(rng.uniform(0.9, 1.1))
    img = ImageEnhance.Brightness(img).enhance(rng.uniform(0.9, 1.08))
    tint = [rng.uniform(0.9, 1.1) for _ in range(3)]
    img = Image.merge("RGB", [ch_.point(lambda v, t=t: min(255, int(v * t))) for ch_, t in zip(img.split(), tint)])
    # виньетка
    k = rng.uniform(0.25, 0.45)
    mask = Image.radial_gradient("L").resize((W, H), Image.BILINEAR).point(lambda v: int(max(0, v - 110) / 145 * 255 * k))
    img = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), img, mask)
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.2, 0.6)))
    # зерно: шум на уменьшенной копии — мелкий и дешёвый для JPEG
    grain = Image.effect_noise((W // 2, H // 2), rng.uniform(6, 12)).resize((W, H), Image.BILINEAR)
    img = Image.blend(img, Image.merge("RGB", [grain] * 3), rng.uniform(0.02, 0.05))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=rng.randint(*quality), optimize=True)
    return buf.getvalue()


def photo(name: str, rng: random.Random, front=(), back=(), sign: str | None = None, sign_style=None,
          back_big_first: bool = False, blur_back: float | None = None, size=SIZE, cam: int | None = None) -> bytes:
    """Снимок сцены name. front — [(Look, одежда, предмет в руке)], back — [(Look, одежда)].
    Людей больше, чем мест, сцена не берёт: лишние не попадают в кадр.
    cam — своё зерно обработки: тот же кадр, но другой файл (копия, выложенная кем-то ещё)."""
    svg, meta = scene(name)
    svg = _recolor(svg, meta.get("palette", {}), rng)
    head, mid, fg, tail = _layers(svg)
    blur = rng.choice([0, 0, 0.8, 1.2]) if blur_back is None else blur_back
    defs = f'<defs><filter id="dof"><feGaussianBlur stdDeviation="{blur}"/></filter></defs>' if blur else ""
    back_svg = _place_back(list(back), meta.get("back", []), rng, back_big_first)
    if blur and back_svg:
        back_svg = f'<g filter="url(#dof)">{back_svg}</g>'
    front_svg = _place_front(list(front), meta.get("front", []), rng)
    sg = meta.get("sign")
    sign_svg = _sign(sg, sign, rng, sign_style) if sign and sg else ""
    out = head + defs + sign_svg + back_svg + mid + front_svg + fg + tail
    return camera(raster(out, size), random.Random(cam) if cam is not None else rng)


def scene_avatar(name: str, rng: random.Random, size: int = 320) -> bytes:
    """Аватар без лица: квадрат из сцены без людей."""
    svg, meta = scene(name)
    svg = _recolor(svg, meta.get("palette", {}), rng)
    img = raster(svg, (size * 3 // 2, size))
    x0 = int(rng.uniform(0, size // 2))
    return camera(img.crop((x0, 0, x0 + size, size)), rng, quality=(78, 88), crop=0.04)


def portrait(look: F.Look, o: dict, rng: random.Random, name: str | None = None, size: int = 320) -> bytes:
    """Аватар: голова и плечи крупно на размытом фоне сцены."""
    name = name or rng.choice(scene_names())
    svg, meta = scene(name)
    svg = _recolor(svg, meta.get("palette", {}), rng)
    body = svg[svg.find('<g id="bg"'):svg.rfind("</svg>")]
    style = re.search(r"<style>.*?</style>", svg, re.S)
    defs = re.search(r"<defs>.*?</defs>", svg, re.S)
    x0 = rng.uniform(0, 400)
    k = rng.uniform(1.9, 2.2)
    person = F.person(look, o, rng, smile=rng.random() < 0.7, tilt=rng.uniform(-3, 3))
    out = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800">'
           f'{defs.group(0) if defs else ""}{style.group(0) if style else ""}'
           f'<defs><filter id="bgblur"><feGaussianBlur stdDeviation="9"/></filter></defs>'
           f'<g filter="url(#bgblur)"><g transform="translate({-x0:.1f},0)">{body}</g></g>'
           f'<g transform="translate({400 + rng.uniform(-30, 30):.1f},{rng.uniform(70, 110):.1f}) scale({k:.3f})">{person}</g></svg>')
    return camera(raster(out, (size, size)), rng, quality=(78, 88), crop=0.04)
