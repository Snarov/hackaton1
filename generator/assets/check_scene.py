"""Проверка сцены: python3 generator/assets/check_scene.py ИМЯ [ВЫХОД.png]

Рисует сцену generator/assets/scenes/ИМЯ.svg с серыми силуэтами людей в местах из ИМЯ.json
и рамкой вывески — так видно, верно ли места стоят в перспективе и закрывает ли их слой mid.
Печатает ошибки формата, если они есть.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent / "scenes"


def silhouette(slot: dict, color: str) -> str:
    x, y, h = slot["x"], slot["y"], slot["h"]
    pose = slot.get("pose", "front")
    if pose == "stand":          # y — линия ступней, h — рост от макушки до ступней
        r = h * 0.075
        top = y - h
        return (f'<g fill="{color}" stroke="#000" stroke-width="2">'
                f'<circle cx="{x}" cy="{top + r}" r="{r}"/>'
                f'<path d="M{x - h * 0.13},{top + 2.3 * r} h{h * 0.26} l{-h * 0.02},{h * 0.42} h{-h * 0.22} z"/>'
                f'<rect x="{x - h * 0.1}" y="{top + 2.3 * r + h * 0.42}" width="{h * 0.2}" height="{h - 2.3 * r - h * 0.42}"/></g>')
    if pose == "sit":            # y — линия пояса (верх стола), h — от макушки до пояса
        r = h * 0.17
        top = y - h
        return (f'<g fill="{color}" stroke="#000" stroke-width="2">'
                f'<circle cx="{x}" cy="{top + r}" r="{r}"/>'
                f'<path d="M{x - h * 0.33},{y} q0,{-h * 0.5} {h * 0.33},{-h * 0.62} q{h * 0.33},{h * 0.12} {h * 0.33},{h * 0.62} z"/></g>')
    # front: снизу обрезан краем кадра, h — от макушки до нижнего края
    r = h * 0.15
    top = 800 - h
    return (f'<g fill="{color}" stroke="#000" stroke-width="3" opacity="0.85">'
            f'<circle cx="{x}" cy="{top + r}" r="{r}"/>'
            f'<path d="M{x - h * 0.36},800 q0,{-h * 0.5} {h * 0.36},{-h * 0.6} q{h * 0.36},{h * 0.1} {h * 0.36},{h * 0.6} z"/></g>')


def check(name: str) -> tuple[str, list[str]]:
    svg = (HERE / f"{name}.svg").read_text()
    meta = json.loads((HERE / f"{name}.json").read_text())
    errors = []
    if 'viewBox="0 0 1200 800"' not in svg:
        errors.append('нужен viewBox="0 0 1200 800"')
    pos = [svg.find(f'<g id="{g}"') for g in ("bg", "mid", "fg")]
    if min(pos) < 0 or pos != sorted(pos):
        errors.append('нужны группы <g id="bg">, <g id="mid">, <g id="fg"> верхнего уровня именно в этом порядке')
    for bad in ("<text", "<image", "<filter", "font-", "href=\"http", "<script"):
        if bad in svg:
            errors.append(f"запрещено: {bad}")
    classes = set(re.findall(r'class="([^"]+)"', svg))
    styled = set(re.findall(r"\.([a-z0-9_-]+)\s*\{", svg))
    for c in classes:
        for part in c.split():
            if part not in styled:
                errors.append(f"класс {part} без правила в <style>")
    for c in meta.get("palette", {}):
        if c not in styled:
            errors.append(f"palette: класса .{c} нет в <style>")
    for key in ("back", "front"):
        for s in meta.get(key, []):
            if not {"x", "y", "h"} <= set(s) and not (key == "front" and {"x", "h"} <= set(s)):
                errors.append(f"{key}: у места нет x/y/h: {s}")
    if min(pos) < 0:
        return svg, errors
    back = "".join(silhouette(s, "#9aa") for s in meta.get("back", []))
    front = "".join(silhouette({**s, "y": 800, "pose": "front"}, "#c99") for s in meta.get("front", []))
    sg = meta.get("sign")
    sign = (f'<rect x="{sg["x"] - sg["w"] / 2}" y="{sg["y"] - sg["h"] / 2}" width="{sg["w"]}" height="{sg["h"]}" '
            f'fill="none" stroke="#f0f" stroke-width="4" stroke-dasharray="12 6"/>') if sg else ""
    out = svg[:pos[1]] + back + svg[pos[1]:pos[2]] + front + svg[pos[2]:]
    out = out.replace("</svg>", sign + "</svg>")
    return out, errors


if __name__ == "__main__":
    name = sys.argv[1]
    target = sys.argv[2] if len(sys.argv) > 2 else f"/tmp/scene_{name}.png"
    svg, errors = check(name)
    for e in errors:
        print("ОШИБКА:", e)
    r = subprocess.run(["rsvg-convert", "-w", "900", "-h", "600", "-o", target], input=svg.encode(), capture_output=True)
    if r.returncode:
        print("ОШИБКА rsvg-convert:", r.stderr.decode()[:500])
    else:
        print("картинка:", target)
