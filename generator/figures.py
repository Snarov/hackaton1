"""Люди для синтетических фото: внешность персонажа и её рисунок в SVG (ОВ-13).

Внешность (Look) постоянна: кожа, причёска, цвет волос, очки, борода или серьги, приметы, головной убор.
Одежда меняется от снимка к снимку. Любые двое персонажей различаются хотя бы тремя заметными
приметами (assign_looks): распознавать лица участнику не нужно, человека узнают по приметам.

Человек рисуется в своей системе координат: макушка y=0, ступни y=1000, середина x=0, вид спереди.
"""

import random
from dataclasses import dataclass
from itertools import combinations

SKIN = ["#f3d7c6", "#ebc3a4", "#ddab87", "#c68d64", "#ad7650", "#86573a", "#5c3b29"]
SKIN_GROUP = [0, 0, 1, 1, 2, 2, 3]
HAIR = {"чёрные": "#1d1916", "тёмно-каштановые": "#3a281d", "каштановые": "#6a4a2f", "медные": "#8c3b20",
        "рыжие": "#c4622a", "русые": "#a9845a", "светлые": "#dcb768", "платиновые": "#eee5cc",
        "седые": "#a3a3a3", "белые": "#e8e8e8", "синие": "#2e6bd4", "розовые": "#e26aa6",
        "зелёные": "#3aa866", "фиолетовые": "#7b47b3"}
HAIR_GROUP = {"чёрные": "тёмные", "тёмно-каштановые": "тёмные", "каштановые": "каштановые", "медные": "рыжие",
              "рыжие": "рыжие", "русые": "русые", "светлые": "светлые", "платиновые": "светлые", "седые": "седые",
              "белые": "седые", "синие": "синие", "розовые": "розовые", "зелёные": "зелёные",
              "фиолетовые": "фиолетовые"}
NATURAL = ["чёрные", "тёмно-каштановые", "каштановые", "медные", "рыжие", "русые", "светлые", "платиновые"]
DYED = ["синие", "розовые", "зелёные", "фиолетовые"]
EYES = ["#5a3a22", "#3b2616", "#4f7fb8", "#5f8a58", "#7f8890", "#8a6a3a"]
STYLES_M = ["ёжик", "короткая", "чёлка набок", "кок", "лысый", "залысины", "кудри", "пучок", "длинные",
            "ирокез", "афро", "дреды"]
STYLES_F = ["длинные прямые", "длинные волнистые", "каре", "каре с чёлкой", "пикси", "пучок", "хвост", "косы",
            "афро", "кудри", "выбритый висок", "длинные с чёлкой"]
GLASSES = ["нет", "круглые", "прямоугольные", "кошачий глаз", "массивные"]
GLASS_COLORS = ["#1b1b1b", "#c9a24a", "#b8262f", "#7a4a26", "#2858b8", "#f2f2f2"]
BEARDS = ["нет", "щетина", "усы", "эспаньолка", "борода", "длинная борода", "шкиперская"]
EARRINGS = ["нет", "кольца", "длинные серьги", "красная помада"]
MARKS = ["нет", "веснушки", "родинка", "шрам", "родимое пятно", "тату на лице", "тату на шее", "кольцо в носу",
         "пирсинг брови"]
HATS = ["нет", "шапка", "кепка", "шляпа", "бандана", "повязка"]
HAT_COLORS = ["#b8322c", "#2b4c7e", "#d9a21b", "#2e6b3f", "#3a3a3a", "#e6e1d3", "#7d3f8c"]
SHAPES = ["овал", "круг", "квадрат", "вытянутое", "сердце"]
BUILDS = ["худое", "среднее", "плотное"]
AGES = ["молодой", "средний", "пожилой"]


@dataclass(frozen=True)
class Look:
    female: bool
    skin: int
    hairstyle: str
    hair: str
    eyes: int
    shape: str
    brows: int            # толщина бровей: 0 тонкие, 1 обычные, 2 густые
    glasses: str
    glasses_color: int
    extra: str            # у мужчин — борода, у женщин — серьги или помада
    mark: str
    hat: str
    hat_color: int
    build: str
    age: str
    nose: int             # 0 маленький, 1 средний, 2 крупный

    def salient(self) -> tuple:
        """Заметные приметы: по ним различаются люди на фото. Цвет оправы и головного убора — часть приметы."""
        hair = "нет" if self.hairstyle == "лысый" else HAIR_GROUP[self.hair]
        glasses = self.glasses if self.glasses == "нет" else (self.glasses, self.glasses_color)
        hat = self.hat if self.hat == "нет" else (self.hat, self.hat_color)
        return (self.female, SKIN_GROUP[self.skin], self.hairstyle, hair, glasses, self.extra, self.mark, hat)

    def describe(self) -> str:
        """Приметы словами — для отладки и проверки кейсов, участнику не показываются."""
        parts = ["женщина" if self.female else "мужчина", f"кожа {self.skin}", self.hairstyle,
                 f"волосы {self.hair}"]
        parts += [f"очки {self.glasses}"] if self.glasses != "нет" else []
        parts += [self.extra] if self.extra != "нет" else []
        parts += [self.mark] if self.mark != "нет" else []
        parts += [self.hat] if self.hat != "нет" else []
        return ", ".join(parts)


MIN_DIFF = 3
_N = 8


def random_look(rng: random.Random, female: bool, wild: float = 0.0) -> Look:
    """Случайная внешность. wild — доля «ярких» вариантов: чем больше, тем чаще очки, приметы, шапки."""
    age = rng.choices(AGES, [4, 5, 2])[0]
    style = rng.choice(STYLES_F if female else STYLES_M)
    if age == "пожилой" and rng.random() < 0.6:
        hair = rng.choice(["седые", "белые"])
    elif rng.random() < 0.08 + wild * 0.3:
        hair = rng.choice(DYED)
    else:
        hair = rng.choice(NATURAL)
    p = 0.35 + wild * 0.5
    glasses = rng.choice(GLASSES[1:]) if rng.random() < p else "нет"
    extra = rng.choice((EARRINGS if female else BEARDS)[1:]) if rng.random() < p + 0.15 else "нет"
    mark = rng.choice(MARKS[1:]) if rng.random() < p else "нет"
    hat = rng.choice(HATS[1:]) if rng.random() < 0.15 + wild * 0.5 else "нет"
    return Look(female, rng.randrange(len(SKIN)), style, hair, rng.randrange(len(EYES)), rng.choice(SHAPES),
                rng.randrange(3), glasses, rng.randrange(len(GLASS_COLORS)), extra, mark, hat,
                rng.randrange(len(HAT_COLORS)), rng.choice(BUILDS), age, rng.randrange(3))


class Distinct:
    """Набор внешностей, где любые две различаются хотя бы MIN_DIFF заметными приметами.
    Совпадение по _N - MIN_DIFF + 1 приметам ищется по индексу подмножеств примет."""

    def __init__(self):
        self.keys: set = set()
        self.subsets = list(combinations(range(_N), _N - MIN_DIFF + 1))

    def _keys(self, look: Look):
        s = look.salient()
        return [(i, tuple(s[j] for j in sub)) for i, sub in enumerate(self.subsets)]

    def fits(self, look: Look) -> bool:
        return not any(k in self.keys for k in self._keys(look))

    def add(self, look: Look) -> None:
        self.keys.update(self._keys(look))

    def draw(self, rng: random.Random, female: bool) -> Look:
        for attempt in range(400):
            look = random_look(rng, female, wild=min(1.0, attempt / 60))
            if self.fits(look):
                self.add(look)
                return look
        raise RuntimeError("не удалось подобрать отличную внешность")


def assign_looks(people: list[tuple[str, bool]], seed: int, fixed: dict | None = None) -> dict[str, Look]:
    """Внешность каждому персонажу: (ид, женщина ли) -> Look. fixed — заранее заданные внешности."""
    rng = random.Random(seed)
    d = Distinct()
    out = {}
    for pid, look in (fixed or {}).items():
        d.add(look)
        out[pid] = look
    for pid, female in people:
        if pid not in out:
            out[pid] = d.draw(rng, female)
    return out


# ---------------------------------------------------------------- рисунок

def _mix(c1: str, c2: str, k: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * k):02x}" for x, y in zip(a, b))


def dark(c: str, k: float = 0.3) -> str:
    return _mix(c, "#000000", k)


def light(c: str, k: float = 0.3) -> str:
    return _mix(c, "#ffffff", k)


FACE = {"овал": (56, 54, 40, 14, 150), "круг": (60, 60, 49, 22, 146), "квадрат": (58, 58, 54, 30, 148),
        "вытянутое": (52, 50, 40, 16, 158), "сердце": (60, 54, 35, 10, 150)}


def _head(look: Look) -> tuple:
    hw, cw, jw, ch, cy = FACE[look.shape]
    k = 0.95 if look.female else 1.0
    return hw * k, cw * k, jw * k, ch * k, cy


def head_path(look: Look) -> str:
    hw, cw, jw, ch, cy = _head(look)
    return (f"M0,0 C{hw * .56:.1f},0 {hw:.1f},20 {hw:.1f},60 C{hw:.1f},78 {cw:.1f},86 {cw:.1f},100 "
            f"C{cw:.1f},116 {jw + 6:.1f},124 {jw:.1f},130 C{jw - 10:.1f},{cy - 6} {ch + 6:.1f},{cy} 0,{cy} "
            f"C{-(ch + 6):.1f},{cy} {-(jw - 10):.1f},{cy - 6} {-jw:.1f},130 C{-(jw + 6):.1f},124 {-cw:.1f},116 "
            f"{-cw:.1f},100 C{-cw:.1f},86 {-hw:.1f},78 {-hw:.1f},60 C{-hw:.1f},20 {-hw * .56:.1f},0 0,0 Z")


def _shoulders(look: Look) -> float:
    base = 104 if look.female else 120
    return base + {"худое": -10, "среднее": 0, "плотное": 16}[look.build]


def _hair_parts(look: Look, rng: random.Random) -> tuple[str, str]:
    """(задние волосы — за головой, передние — поверх лба)."""
    hw, cw, jw, ch, cy = _head(look)
    c = HAIR[look.hair]
    d, l = dark(c, .35), light(c, .25)
    s = look.hairstyle
    back, front = [], []

    def strands(paths: list[str], color=d, w=2.2, op=.6):
        return "".join(f'<path d="{p}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" '
                       f'opacity="{op}"/>' for p in paths)

    def cap(top=-8, line=30, side=66, side_w=4):
        """Шапка волос по форме головы: от макушки до линии роста волос, виски до y=side."""
        return (f'<path d="M{-hw - side_w:.1f},{side} C{-hw - side_w - 2:.1f},10 {-30},{top} 0,{top} '
                f'C30,{top} {hw + side_w + 2:.1f},10 {hw + side_w:.1f},{side} L{hw - 3:.1f},{side - 4} '
                f'C{hw - 6:.1f},{line + 6} 28,{line} 0,{line + 2} C-28,{line} {-hw + 6:.1f},{line + 6} '
                f'{-hw + 3:.1f},{side - 4} Z" fill="{c}"/>')

    if s == "лысый":
        front.append(f'<ellipse cx="-14" cy="18" rx="22" ry="9" fill="#ffffff" opacity=".22"/>')
        return "", "".join(front)
    if s == "ёжик":
        front.append(cap(-4, 30, 64, 2).replace(f'fill="{c}"', f'fill="{c}" opacity=".9"'))
        front.append(strands([f"M{x},{2 + abs(x) * .1} l1,7" for x in range(-40, 44, 8)], d, 1.6, .5))
    elif s == "короткая":
        front.append(cap(-12, 34, 78, 5))
        front.append(f'<path d="M-40,30 l8,8 l6,-6 l8,9 l7,-8 l8,8 l8,-8 l7,7 l8,-7 l9,6 L40,24 Z" fill="{c}"/>')
        front.append(strands(["M-30,6 q14,-8 30,-6", "M4,2 q16,-2 28,8"], l, 2, .5))
    elif s == "чёлка набок":
        front.append(cap(-14, 32, 76, 5))
        front.append(f'<path d="M-22,-6 C10,-10 {hw},4 {hw + 4},48 C40,30 10,40 -18,30 C-30,24 -32,6 -22,-6 Z" fill="{c}"/>')
        front.append(strands(["M-20,0 C6,-2 30,10 44,34", "M-14,10 C10,10 28,20 38,40"], d, 2, .55))
        front.append(f'<path d="M-22,-6 L-24,24" stroke="{d}" stroke-width="2" opacity=".7"/>')
    elif s == "кок":
        front.append(cap(-10, 30, 70, 3))
        front.append(f'<path d="M-34,26 C-44,-10 -10,-44 22,-40 C44,-36 50,-8 40,22 C20,8 -10,10 -34,26 Z" fill="{c}"/>')
        front.append(strands(["M-26,14 C-24,-16 4,-34 28,-30", "M-12,16 C-6,-12 18,-26 36,-14"], l, 2.2, .5))
    elif s == "залысины":
        back.append(f'<path d="M{-hw - 4:.1f},90 C{-hw - 8:.1f},40 -30,18 0,18 C30,18 {hw + 8:.1f},40 {hw + 4:.1f},90 Z" fill="{c}"/>')
        front.append(f'<path d="M{-hw - 4:.1f},88 C{-hw - 6:.1f},50 {-hw + 4:.1f},34 {-hw + 18:.1f},30 C{-hw + 10:.1f},50 {-hw + 8:.1f},70 {-hw + 4:.1f},88 Z" fill="{c}"/>')
        front.append(f'<path d="M{hw + 4:.1f},88 C{hw + 6:.1f},50 {hw - 4:.1f},34 {hw - 18:.1f},30 C{hw - 10:.1f},50 {hw - 8:.1f},70 {hw - 4:.1f},88 Z" fill="{c}"/>')
        front.append(f'<ellipse cx="-10" cy="14" rx="20" ry="8" fill="#ffffff" opacity=".2"/>')
    elif s == "кудри" and not look.female:
        for i, x in enumerate(range(-60, 64, 12)):
            y = -6 + abs(x) * .55 + (i % 2) * 5
            front.append(f'<circle cx="{x * (hw / 56):.1f}" cy="{y:.1f}" r="13" fill="{c}"/>')
        for x in range(-40, 44, 14):
            front.append(f'<circle cx="{x}" cy="{-12 + abs(x) * .2:.1f}" r="13" fill="{c}"/>')
        front.append(strands([f"M{x - 5},{-8 + abs(x) * .4:.1f} a6,6 0 0 1 10,0" for x in range(-48, 52, 12)], d, 1.8, .6))
    elif s == "пучок":
        front.append(cap(-4, 30, 66, 3))
        front.append(f'<circle cx="0" cy="-22" r="20" fill="{c}"/><path d="M-14,-24 q14,-10 28,0" stroke="{d}" stroke-width="2" fill="none"/>')
        front.append(strands(["M-30,4 C-10,-2 10,-2 30,4", "M-40,20 C-20,8 20,8 40,20"], d, 1.8, .5))
    elif s == "длинные":
        back.append(f'<path d="M{-hw - 12:.1f},40 C{-hw - 16:.1f},120 {-hw - 18:.1f},190 {-hw - 6:.1f},236 L{hw + 6:.1f},236 '
                    f'C{hw + 18:.1f},190 {hw + 16:.1f},120 {hw + 12:.1f},40 Z" fill="{c}"/>')
        front.append(cap(-12, 26, 100, 8))
        front.append(f'<path d="M-4,-10 C-24,10 {-hw:.1f},30 {-hw - 8:.1f},110 L{-hw + 2:.1f},100 C{-hw + 6:.1f},50 -20,30 -4,-10 Z" fill="{c}"/>')
        front.append(f'<path d="M4,-10 C24,10 {hw:.1f},30 {hw + 8:.1f},110 L{hw - 2:.1f},100 C{hw - 6:.1f},50 20,30 4,-10 Z" fill="{c}"/>')
        front.append(strands([f"M{-hw - 4:.1f},60 C{-hw - 8:.1f},140 {-hw - 10:.1f},180 {-hw:.1f},230",
                              f"M{hw + 4:.1f},60 C{hw + 8:.1f},140 {hw + 10:.1f},180 {hw:.1f},230"], d, 2, .5))
    elif s == "ирокез":
        front.append(cap(4, 30, 64, 1).replace(f'fill="{c}"', f'fill="{d}" opacity=".35"'))
        front.append(f'<path d="M-14,34 L-18,-10 L-8,-40 L-2,-18 L4,-50 L10,-20 L18,-42 L16,-6 L14,34 Z" fill="{c}"/>')
        front.append(strands(["M-6,20 L-4,-30", "M6,20 L8,-36"], l, 1.8, .6))
    elif s == "афро":
        back.append(f'<circle cx="0" cy="44" r="{hw + 42:.1f}" fill="{c}"/>')
        front.append(f'<path d="M{-hw - 30:.1f},50 C{-hw - 30:.1f},-40 {hw + 30:.1f},-40 {hw + 30:.1f},50 '
                     f'C{hw:.1f},30 30,30 0,32 C-30,30 {-hw:.1f},30 {-hw - 30:.1f},50 Z" fill="{c}"/>')
        front.append(strands([f"M{rng.uniform(-80, 70):.0f},{rng.uniform(-30, 60):.0f} a5,5 0 1 1 8,4" for _ in range(22)], l, 1.6, .35))
    elif s == "дреды":
        back.append("".join(f'<rect x="{x - 6}" y="20" width="12" height="{200 + rng.randint(-20, 30)}" rx="6" fill="{c}"/>'
                            for x in range(-int(hw) - 18, int(hw) + 24, 12)))
        front.append(cap(-8, 28, 70, 6))
        front.append("".join(f'<rect x="{x - 6}" y="10" width="12" height="{70 + rng.randint(0, 30)}" rx="6" fill="{c}" '
                             f'stroke="{d}" stroke-width="1.2"/>' for x in (-int(hw) - 6, -int(hw) + 6, int(hw) - 6, int(hw) + 6)))
        front.append(strands([f"M{x},0 l0,26" for x in range(-36, 40, 12)], d, 1.6, .5))
    # --- женские ---
    elif s in ("длинные прямые", "длинные волнистые", "длинные с чёлкой"):
        wavy = s == "длинные волнистые"
        edge = (lambda x0, side: "".join(f" Q{x0 + side * (10 if i % 2 else -4)},{150 + i * 40 + 20} {x0},{150 + i * 40 + 40}"
                                          for i in range(4))) if wavy else (lambda x0, side: f" L{x0},310")
        back.append(f'<path d="M{-hw - 14:.1f},40 C{-hw - 22:.1f},90 {-hw - 24:.1f},120 {-hw - 22:.1f},150'
                    f'{edge(-hw - 22, -1)} L{hw + 22:.1f},310 L{hw + 22:.1f},150 C{hw + 24:.1f},120 {hw + 22:.1f},90 '
                    f'{hw + 14:.1f},40 Z" fill="{c}"/>')
        front.append(cap(-14, 24, 120, 10))
        if s == "длинные с чёлкой":
            front.append(f'<path d="M{-hw + 2:.1f},20 C-30,-6 30,-6 {hw - 2:.1f},20 L{hw - 4:.1f},54 L-{hw - 4:.1f},54 Z" fill="{c}"/>')
            front.append(strands([f"M{x},10 L{x + 2},52" for x in range(-40, 44, 10)], d, 1.5, .5))
        else:
            front.append(f'<path d="M-8,-12 C-30,6 {-hw - 2:.1f},30 {-hw - 10:.1f},140 L{-hw - 2:.1f},150 C{-hw + 8:.1f},60 -28,30 -8,-12 Z" fill="{c}"/>')
            front.append(f'<path d="M-8,-12 C20,4 {hw:.1f},26 {hw + 10:.1f},140 L{hw + 2:.1f},150 C{hw - 4:.1f},60 30,34 -8,-12 Z" fill="{c}"/>')
        front.append(strands([f"M{-hw - 14:.1f},90 C{-hw - 18:.1f},170 {-hw - 18:.1f},230 {-hw - 16:.1f},300",
                              f"M{hw + 14:.1f},90 C{hw + 18:.1f},170 {hw + 18:.1f},230 {hw + 16:.1f},300",
                              "M-6,-10 C-20,10 -36,30 -44,70", "M2,-10 C24,8 38,30 46,70"], d, 2, .5))
        front.append(strands(["M-20,0 C-34,20 -44,50 -48,100", "M16,0 C32,18 42,50 48,100"], l, 2, .45))
    elif s in ("каре", "каре с чёлкой"):
        back.append(f'<path d="M{-hw - 16:.1f},40 C{-hw - 22:.1f},90 {-hw - 20:.1f},130 {-hw - 18:.1f},160 '
                    f'L{hw + 18:.1f},160 C{hw + 20:.1f},130 {hw + 22:.1f},90 {hw + 16:.1f},40 Z" fill="{c}"/>')
        front.append(cap(-14, 26, 110, 12))
        if s == "каре с чёлкой":
            front.append(f'<path d="M{-hw + 2:.1f},22 C-30,-8 30,-8 {hw - 2:.1f},22 L{hw - 2:.1f},58 L{-hw + 2:.1f},58 Z" fill="{c}"/>')
            front.append(strands([f"M{x},12 L{x},56" for x in range(-42, 46, 9)], d, 1.4, .45))
        else:
            front.append(f'<path d="M-14,-12 C10,0 {hw:.1f},24 {hw + 16:.1f},158 L{hw + 4:.1f},158 C{hw - 4:.1f},70 20,34 -14,-12 Z" fill="{c}"/>')
            front.append(f'<path d="M-14,-12 C-30,10 {-hw - 2:.1f},30 {-hw - 16:.1f},158 L{-hw - 2:.1f},158 C{-hw + 6:.1f},70 -26,34 -14,-12 Z" fill="{c}"/>')
        front.append(f'<path d="M{-hw - 18:.1f},158 L{hw + 18:.1f},158" stroke="{d}" stroke-width="2.5" opacity=".5"/>')
        front.append(strands([f"M{-hw - 10:.1f},70 L{-hw - 12:.1f},150", f"M{hw + 10:.1f},70 L{hw + 12:.1f},150"], d, 2, .5))
    elif s == "пикси":
        front.append(cap(-12, 30, 74, 4))
        front.append(f'<path d="M-30,-6 C10,-14 {hw:.1f},0 {hw + 2:.1f},36 C30,26 0,46 -26,42 C-40,30 -44,6 -30,-6 Z" fill="{c}"/>')
        front.append(strands(["M-24,4 C0,-2 24,8 40,26", "M-26,20 C-4,16 16,26 30,36"], l, 1.8, .5))
    elif s == "хвост":
        back.append(f'<path d="M{hw - 10:.1f},50 C{hw + 40:.1f},80 {hw + 44:.1f},180 {hw + 20:.1f},250 '
                    f'C{hw + 10:.1f},200 {hw + 16:.1f},120 {hw - 16:.1f},80 Z" fill="{c}"/>')
        front.append(cap(-8, 26, 70, 3))
        front.append(strands(["M-34,10 C-10,-4 20,-2 40,30", "M-40,30 C-16,10 20,10 44,46"], l, 1.8, .45))
        front.append(f'<circle cx="{hw - 4:.1f}" cy="54" r="6" fill="{HAT_COLORS[look.hat_color]}"/>')
    elif s == "косы":
        front.append(cap(-8, 26, 80, 4))
        front.append(f'<path d="M0,-8 L0,26" stroke="{d}" stroke-width="2"/>')
        for side in (-1, 1):
            x0 = side * (hw + 4)
            for i in range(9):
                yy = 110 + i * 26
                front.append(f'<ellipse cx="{x0 + side * (6 + i * 1.5):.1f}" cy="{yy}" rx="14" ry="16" fill="{c}" '
                             f'stroke="{d}" stroke-width="1.6"/>')
            front.append(f'<path d="M{x0:.1f},60 L{x0 + side * 4:.1f},104" stroke="{c}" stroke-width="22"/>')
    elif s == "кудри":
        back.append("".join(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="22" fill="{c}"/>'
                            for x in range(-int(hw) - 30, int(hw) + 34, 18) for y in range(30, 250, 22)
                            if abs(x) > hw - 14 or y < 60))
        front.append(cap(-16, 30, 90, 10))
        front.append("".join(f'<circle cx="{x}" cy="{-10 + abs(x) * .35:.0f}" r="15" fill="{c}"/>' for x in range(-56, 60, 14)))
        front.append(strands([f"M{rng.uniform(-80, 70):.0f},{rng.uniform(-20, 220):.0f} a5,5 0 1 1 8,3" for _ in range(30)], d, 1.6, .5))
    elif s == "выбритый висок":
        front.append(cap(-2, 30, 70, 1).replace(f'fill="{c}"', f'fill="{d}" opacity=".4"'))
        back.append(f'<path d="M{hw - 6:.1f},40 C{hw + 20:.1f},90 {hw + 22:.1f},150 {hw + 18:.1f},200 L{hw:.1f},200 Z" fill="{c}"/>')
        front.append(f'<path d="M{-hw + 14:.1f},-4 C0,-20 {hw + 10:.1f},-4 {hw + 18:.1f},60 C{hw + 24:.1f},120 {hw + 20:.1f},170 '
                     f'{hw + 14:.1f},200 C{hw:.1f},150 {hw - 2:.1f},90 20,60 C0,48 -14,30 {-hw + 14:.1f},-4 Z" fill="{c}"/>')
        front.append(strands(["M-20,0 C20,-6 50,30 56,120", "M0,10 C30,10 46,50 50,150"], l, 1.8, .45))
    return "".join(back), "".join(front)


def _hat(look: Look) -> tuple[str, str]:
    """(задняя часть, передняя часть) головного убора."""
    if look.hat == "нет":
        return "", ""
    hw = _head(look)[0]
    c = HAT_COLORS[look.hat_color]
    d = dark(c, .3)
    if look.hat == "шапка":
        lines = "".join(f'<path d="M{x},-6 L{x},30" stroke="{d}" stroke-width="2" opacity=".5"/>' for x in range(-48, 52, 8))
        return "", (f'<path d="M{-hw - 6:.1f},44 C{-hw - 6:.1f},-30 {hw + 6:.1f},-30 {hw + 6:.1f},44 Z" fill="{c}"/>{lines}'
                    f'<rect x="{-hw - 8:.1f}" y="26" width="{2 * hw + 16:.1f}" height="22" rx="8" fill="{d}"/>'
                    f'<circle cx="0" cy="-26" r="14" fill="{light(c, .3)}"/>')
    if look.hat == "кепка":
        return "", (f'<path d="M{-hw - 4:.1f},40 C{-hw - 4:.1f},-24 {hw + 4:.1f},-24 {hw + 4:.1f},40 Z" fill="{c}"/>'
                    f'<path d="M{-hw + 4:.1f},40 C-20,30 20,30 {hw - 4:.1f},40 C{hw + 10:.1f},52 30,62 0,62 C-30,62 {-hw - 10:.1f},52 {-hw + 4:.1f},40 Z" fill="{d}"/>'
                    f'<path d="M0,-14 L0,36" stroke="{d}" stroke-width="2" opacity=".5"/><circle cx="0" cy="-16" r="4" fill="{d}"/>')
    if look.hat == "шляпа":
        return "", (f'<ellipse cx="0" cy="22" rx="{hw + 46:.1f}" ry="16" fill="{d}"/>'
                    f'<path d="M{-hw + 2:.1f},24 C{-hw:.1f},-40 {hw:.1f},-40 {hw - 2:.1f},24 Z" fill="{c}"/>'
                    f'<path d="M{-hw + 1:.1f},10 C-20,16 20,16 {hw - 1:.1f},10 L{hw - 2:.1f},22 C20,28 -20,28 {-hw + 2:.1f},22 Z" fill="#222"/>'
                    f'<path d="M-16,-28 Q0,-18 16,-28" stroke="{d}" stroke-width="3" fill="none"/>')
    if look.hat == "бандана":
        dots = "".join(f'<circle cx="{x}" cy="{y}" r="2.6" fill="#fff" opacity=".85"/>'
                       for x in range(-44, 48, 14) for y in (4, 18, 32) if abs(x) < 50 - (32 - y))
        return (f'<path d="M{hw:.1f},30 L{hw + 30:.1f},70 L{hw + 14:.1f},80 Z" fill="{c}"/>',
                f'<path d="M{-hw - 4:.1f},40 C{-hw - 4:.1f},-24 {hw + 4:.1f},-24 {hw + 4:.1f},40 C20,30 -20,30 {-hw - 4:.1f},40 Z" fill="{c}"/>'
                f'{dots}<circle cx="{hw + 2:.1f}" cy="34" r="8" fill="{d}"/>')
    # повязка
    return "", (f'<path d="M{-hw - 3:.1f},34 C-20,20 20,20 {hw + 3:.1f},34 L{hw + 2:.1f},50 C20,36 -20,36 {-hw - 2:.1f},50 Z" fill="{c}"/>')


def _glasses(look: Look) -> str:
    if look.glasses == "нет":
        return ""
    c = GLASS_COLORS[look.glasses_color]
    w = 5 if look.glasses == "массивные" else 2.8
    lens = 'fill="#cfe6f2" fill-opacity=".22"'
    hw = _head(look)[0]
    out = []
    for x in (-24, 24):
        if look.glasses == "круглые":
            out.append(f'<circle cx="{x}" cy="87" r="15" {lens} stroke="{c}" stroke-width="{w}"/>')
        elif look.glasses == "прямоугольные":
            out.append(f'<rect x="{x - 17}" y="77" width="34" height="21" rx="4" {lens} stroke="{c}" stroke-width="{w}"/>')
        elif look.glasses == "массивные":
            out.append(f'<rect x="{x - 19}" y="74" width="38" height="27" rx="6" {lens} stroke="{c}" stroke-width="{w}"/>')
        else:  # кошачий глаз
            s = 1 if x > 0 else -1
            out.append(f'<path d="M{x - s * 16},82 Q{x},74 {x + s * 20},72 Q{x + s * 18},96 {x},98 Q{x - s * 16},96 {x - s * 16},82 Z" '
                       f'{lens} stroke="{c}" stroke-width="{w + .6}"/>')
    out.append(f'<path d="M-8,84 Q0,79 8,84" fill="none" stroke="{c}" stroke-width="{w * .8}"/>')
    out.append(f'<path d="M{-41 if look.glasses != "массивные" else -43},82 L{-hw + 1:.1f},80 M{41 if look.glasses != "массивные" else 43},82 '
               f'L{hw - 1:.1f},80" stroke="{c}" stroke-width="{w * .8}"/>')
    out.append('<path d="M-32,80 l8,-3 M16,80 l8,-3" stroke="#fff" stroke-width="2" opacity=".55"/>')
    return "".join(out)


def _beard(look: Look) -> tuple[str, str]:
    """(борода под ртом, усы над ртом)."""
    if look.female or look.extra == "нет":
        return "", ""
    hw, cw, jw, ch, cy = _head(look)
    c = HAIR["тёмно-каштановые"] if look.hairstyle == "лысый" and look.hair not in ("седые", "белые") else HAIR[look.hair]
    if look.hair in DYED:
        c = HAIR["тёмно-каштановые"]
    d = dark(c, .3)
    mous = (f'<path d="M-20,129 C-14,118 -4,120 0,123 C4,120 14,118 20,129 C12,125 4,127 0,128 C-4,127 -12,125 -20,129 Z" '
            f'fill="{c}" stroke="{d}" stroke-width="1"/>')
    e = look.extra
    if e == "щетина":
        return (f'<path d="M{-cw:.1f},100 C{-cw:.1f},120 {-jw - 6:.1f},128 {-jw:.1f},132 C{-jw + 10:.1f},{cy - 4} {-ch - 6:.1f},{cy + 1} 0,{cy + 1} '
                f'C{ch + 6:.1f},{cy + 1} {jw - 10:.1f},{cy - 4} {jw:.1f},132 C{jw + 6:.1f},128 {cw:.1f},120 {cw:.1f},100 '
                f'C{cw - 10:.1f},116 24,118 0,120 C-24,118 {-cw + 10:.1f},116 {-cw:.1f},100 Z" fill="{c}" opacity=".32"/>', "")
    if e == "усы":
        return "", mous.replace("C-14,118", "C-16,114").replace("C14,118 20,129", "C16,114 22,131")
    if e == "эспаньолка":
        return (f'<path d="M-14,138 C-16,156 -8,166 0,168 C8,166 16,156 14,138 C8,146 -8,146 -14,138 Z" fill="{c}" stroke="{d}" stroke-width="1"/>', mous)
    if e == "шкиперская":
        return (f'<path d="M{-cw - 1:.1f},92 C{-cw - 2:.1f},130 -30,{cy + 14} 0,{cy + 16} C30,{cy + 14} {cw + 2:.1f},130 {cw + 1:.1f},92 '
                f'L{cw - 8:.1f},96 C{cw - 10:.1f},126 26,{cy + 2} 0,{cy + 3} C-26,{cy + 2} {-cw + 10:.1f},126 {-cw + 8:.1f},96 Z" fill="{c}"/>', "")
    long = e == "длинная борода"
    bottom = cy + (78 if long else 30)
    beard = (f'<path d="M{-cw - 2:.1f},88 C{-cw - 4:.1f},140 -36,{bottom - 6} 0,{bottom} C36,{bottom - 6} {cw + 4:.1f},140 {cw + 2:.1f},88 '
             f'L{cw - 6:.1f},92 C{cw - 8:.1f},112 26,118 0,120 C-26,118 {-cw + 8:.1f},112 {-cw + 6:.1f},92 Z" fill="{c}"/>')
    lines = "".join(f'<path d="M{x},{130 + abs(x) * .2:.0f} q{x * .05:.1f},{14 if not long else 40} {x * .1:.1f},{24 if not long else 70}" '
                    f'stroke="{d}" stroke-width="1.6" fill="none" opacity=".5"/>' for x in range(-36, 40, 9))
    return beard + lines, mous


def _face(look: Look, smile: bool, rng: random.Random) -> str:
    hw, cw, jw, ch, cy = _head(look)
    skin = SKIN[look.skin]
    sd = dark(skin, .22)
    out = [f'<path d="{head_path(look)}" fill="{skin}" stroke="{sd}" stroke-width="1.6"/>']
    # тень справа и под волосами
    out.append(f'<path d="M{hw * .5:.1f},8 C{hw:.1f},24 {cw + 1:.1f},80 {cw:.1f},100 C{cw:.1f},116 {jw + 6:.1f},124 {jw:.1f},130 '
               f'C{jw - 10:.1f},{cy - 6} {ch + 6:.1f},{cy} 0,{cy} C{jw * .6:.1f},{cy - 14} {cw * .8:.1f},110 {cw * .75:.1f},80 Z" '
               f'fill="#000" opacity=".07"/>')
    # глаза
    ec = EYES[look.eyes]
    lash = 3.2 if look.female else 2.2
    for x in (-24, 24):
        out.append(f'<path d="M{x - 13},87 Q{x},77 {x + 13},87 Q{x},95 {x - 13},87 Z" fill="#fbfbf8"/>')
        out.append(f'<circle cx="{x}" cy="87" r="5.6" fill="{ec}"/><circle cx="{x}" cy="87" r="2.6" fill="#111"/>'
                   f'<circle cx="{x + 2}" cy="85" r="1.4" fill="#fff"/>')
        out.append(f'<path d="M{x - 14},88 Q{x},75 {x + 14},86" fill="none" stroke="#2a1c14" stroke-width="{lash}" stroke-linecap="round"/>')
        if look.female:
            s = 1 if x > 0 else -1
            out.append(f'<path d="M{x + s * 13},{87 - (1 if s > 0 else -1)} l{s * 5},-4" stroke="#2a1c14" stroke-width="2" stroke-linecap="round"/>')
        out.append(f'<path d="M{x - 11},91 Q{x},96 {x + 11},90" fill="none" stroke="{sd}" stroke-width="1.2" opacity=".6"/>')
    # брови
    bc = dark(HAIR[look.hair], .2) if look.hairstyle != "лысый" else dark(skin, .6)
    if look.hair in ("платиновые", "белые", "седые"):
        bc = dark(HAIR[look.hair], .35)
    bw = [2.6, 4.2, 6.5][look.brows]
    for x in (-24, 24):
        s = 1 if x > 0 else -1
        out.append(f'<path d="M{x - s * 14},74 Q{x - s * 2},{64 - look.brows} {x + s * 15},70" fill="none" stroke="{bc}" '
                   f'stroke-width="{bw}" stroke-linecap="round"/>')
    # нос
    k = [0.85, 1.0, 1.25][look.nose]
    out.append(f'<path d="M4,92 Q{7 * k:.1f},106 {9 * k:.1f},{114 * (1 + (k - 1) * .05):.1f}" fill="none" stroke="{sd}" stroke-width="1.8" opacity=".7"/>')
    out.append(f'<path d="M{-10 * k:.1f},116 Q{-6 * k:.1f},{122 * k ** .05:.1f} -1,119 Q{6 * k:.1f},{122 * k ** .05:.1f} {10 * k:.1f},116" '
               f'fill="none" stroke="{dark(skin, .35)}" stroke-width="2" stroke-linecap="round"/>')
    out.append(f'<ellipse cx="0" cy="{112 * k ** .05:.1f}" rx="{5 * k:.1f}" ry="3" fill="#fff" opacity=".18"/>')
    # румянец, возраст
    out.append(f'<ellipse cx="-32" cy="110" rx="12" ry="7" fill="#e07a6a" opacity=".16"/>'
               f'<ellipse cx="32" cy="110" rx="12" ry="7" fill="#e07a6a" opacity=".16"/>')
    if look.age == "пожилой":
        out.append(f'<path d="M-28,40 Q0,34 28,40 M-22,48 Q0,43 22,48 M-14,118 Q-22,128 -20,140 M14,118 Q22,128 20,140 '
                   f'M-40,84 l-6,-3 M-40,90 l-7,1 M40,84 l6,-3 M40,90 l7,1" fill="none" stroke="{sd}" stroke-width="1.5" opacity=".7"/>')
    elif look.age == "средний":
        out.append(f'<path d="M-14,120 Q-20,128 -19,136 M14,120 Q20,128 19,136" fill="none" stroke="{sd}" stroke-width="1.3" opacity=".5"/>')
    # рот
    lip = dark(_mix(skin, "#c0505a", .45), .1)
    if look.female and look.extra == "красная помада":
        lip = "#c0182c"
    if smile:
        out.append(f'<path d="M-19,130 Q0,150 19,130 Q0,135 -19,130 Z" fill="#fff" stroke="{lip}" stroke-width="3" stroke-linejoin="round"/>'
                   f'<path d="M-19,130 Q0,150 19,130" fill="none" stroke="{dark(lip, .2)}" stroke-width="2"/>')
    else:
        out.append(f'<path d="M-16,132 Q-7,127 0,129 Q7,127 16,132 Q7,134 0,133.5 Q-7,134 -16,132 Z" fill="{lip}"/>'
                   f'<path d="M-15,133 Q0,143 15,133 Q0,136 -15,133 Z" fill="{light(lip, .15)}"/>'
                   f'<path d="M-16,132.5 Q0,135 16,132.5" stroke="{dark(lip, .35)}" stroke-width="1.3" fill="none"/>')
    return "".join(out)


def _mark(look: Look, rng: random.Random) -> tuple[str, str]:
    """(примета на лице, примета на шее)."""
    m = look.mark
    skin = SKIN[look.skin]
    if m == "веснушки":
        r = random.Random(hash(look.skin) + 7)
        return "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.6" fill="{dark(_mix(skin, "#b0602a", .5), .1)}" opacity=".7"/>'
                       for x, y in [(r.uniform(-42, 42), r.uniform(96, 116)) for _ in range(34)]), ""
    if m == "родинка":
        return '<circle cx="24" cy="117" r="3.2" fill="#3a2418"/>', ""
    if m == "шрам":
        return ('<path d="M-36,60 L-22,108" stroke="#f1c1b4" stroke-width="3.6" stroke-linecap="round"/>'
                '<path d="M-35,68 l6,-2 M-32,78 l6,-2 M-29,88 l6,-2 M-26,98 l6,-2" stroke="#b97f74" stroke-width="1.5"/>'), ""
    if m == "родимое пятно":
        return ('<path d="M18,96 C24,88 40,90 44,100 C48,112 40,126 30,124 C22,122 26,112 18,110 C12,106 14,100 18,96 Z" '
                'fill="#9e2f46" opacity=".5"/>'), ""
    if m == "тату на лице":
        return ('<path d="M33,100 l2.4,5 5.4,.6 -4,3.6 1.2,5.4 -5,-2.8 -5,2.8 1.2,-5.4 -4,-3.6 5.4,-.6 Z" fill="#1d2a48"/>'
                '<circle cx="-36" cy="104" r="1.8" fill="#1d2a48"/><circle cx="-36" cy="111" r="1.8" fill="#1d2a48"/>'), ""
    if m == "тату на шее":
        return "", ('<g fill="none" stroke="#1d2a48" stroke-width="2.4"><path d="M6,168 C14,156 28,160 26,172 C24,184 10,182 12,172 '
                    'C14,166 20,168 20,172"/><path d="M4,186 C10,178 22,180 26,190 M8,194 q6,-6 14,0"/></g>')
    if m == "кольцо в носу":
        return '<circle cx="9" cy="120" r="4.2" fill="none" stroke="#d8d8d8" stroke-width="2"/>', ""
    if m == "пирсинг брови":
        return ('<circle cx="38" cy="64" r="2.6" fill="#e0e0e0" stroke="#777" stroke-width=".8"/>'
                '<circle cx="40" cy="74" r="2.6" fill="#e0e0e0" stroke="#777" stroke-width=".8"/>'), ""
    return "", ""


def _ears(look: Look) -> str:
    hw, cw = _head(look)[:2]
    skin = SKIN[look.skin]
    out = []
    for s in (-1, 1):
        x = s * (cw + 4)
        out.append(f'<ellipse cx="{x:.1f}" cy="96" rx="9" ry="17" fill="{skin}" stroke="{dark(skin, .25)}" stroke-width="1.4"/>'
                   f'<path d="M{x - s * 2:.1f},86 q{s * 5},8 0,18" fill="none" stroke="{dark(skin, .3)}" stroke-width="1.4"/>')
        if look.female and look.extra == "кольца":
            out.append(f'<circle cx="{x:.1f}" cy="122" r="11" fill="none" stroke="#d7b34a" stroke-width="2.6"/>')
        elif look.female and look.extra == "длинные серьги":
            out.append(f'<path d="M{x:.1f},112 L{x:.1f},134" stroke="#d7b34a" stroke-width="2"/>'
                       f'<path d="M{x:.1f},134 l-6,10 6,12 6,-12 Z" fill="#2fa38a" stroke="#d7b34a" stroke-width="1.5"/>')
        elif look.female:
            out.append(f'<circle cx="{x:.1f}" cy="111" r="2.4" fill="#e9e9e9"/>')
    return "".join(out)


TOPS = ["футболка", "рубашка", "пиджак", "худи", "свитер", "майка", "спортивная", "блузка", "платье", "куртка"]
CLOTH = ["#2f4f7f", "#7f2f3a", "#2f6f4f", "#555a60", "#c9b13b", "#2a8f9a", "#e0e0dc", "#1e1e22", "#8a5a9c",
         "#d97a3a", "#4a6b2a", "#b8325a", "#6d8fb8", "#c4a57a", "#9a2d2d", "#f0d5c0"]


def outfit(look: Look, scene: str, rng: random.Random) -> dict:
    """Одежда на один снимок: зависит от сцены и случая."""
    formal = scene in ("office", "meeting_room", "conference_hall", "expo_hall", "party_hall")
    hot = scene in ("beach", "hotel_pool", "gym", "bike_path")
    if hot:
        top = rng.choice(["майка", "футболка", "спортивная"])
    elif formal:
        top = rng.choice(["пиджак", "рубашка", "блузка" if look.female else "пиджак", "платье" if look.female else "рубашка"])
    elif scene in ("mountain_trail", "forest", "lake_shore", "train_platform"):
        top = rng.choice(["куртка", "худи", "свитер"])
    elif scene == "stadium_stands":
        top = rng.choice(["спортивная", "футболка", "худи"])
    else:
        top = rng.choice(["футболка", "рубашка", "худи", "свитер", "куртка"] + (["блузка", "платье"] if look.female else []))
    if not look.female and top in ("блузка", "платье"):
        top = "рубашка"
    c1, c2 = rng.sample(CLOTH, 2)
    return {"top": top, "c1": c1, "c2": c2, "tie": not look.female and top == "пиджак" and rng.random() < 0.5,
            "print": rng.random() < 0.4, "bottom": rng.choice(["#2b3550", "#3a3a3a", "#5a4632", "#7a7a72", "#24324f"]),
            "skirt": look.female and rng.random() < 0.4}


def _body(look: Look, o: dict, hold: str | None, legs: bool = True) -> str:
    """Туловище, руки, ноги и одежда. Макушка 0, плечи ~200, пояс 470, ступни 1000."""
    sw = _shoulders(look)
    ww = sw * (0.72 if look.female else 0.8) + (14 if look.build == "плотное" else 0)
    hp = sw * (0.92 if look.female else 0.82) + (10 if look.build == "плотное" else 0)
    skin = SKIN[look.skin]
    sd = dark(skin, .22)
    c1, c2 = o["c1"], o["c2"]
    d1 = dark(c1, .25)
    top = o["top"]
    out = []
    nk = 19 if look.female else 24
    # ноги
    if not legs:
        pass
    elif o["skirt"] or top == "платье":
        skirt_c = c1 if top == "платье" else o["bottom"]
        out.append(f'<path d="M{-hp + 10:.1f},640 L{-hp + 30:.1f},960 L{-hp + 56:.1f},960 L-8,640 Z M8,640 L{hp - 56:.1f},960 '
                   f'L{hp - 30:.1f},960 L{hp - 10:.1f},640 Z" fill="{skin}" stroke="{sd}" stroke-width="1.5"/>')
        out.append(f'<path d="M{-ww:.1f},460 L{-hp - 26:.1f},700 Q0,724 {hp + 26:.1f},700 L{ww:.1f},460 Z" fill="{skirt_c}" '
                   f'stroke="{dark(skirt_c, .25)}" stroke-width="2"/>')
    else:
        b = o["bottom"]
        out.append(f'<path d="M{-hp:.1f},500 L{-hp + 14:.1f},970 L-14,970 L-6,560 L6,560 L14,970 L{hp - 14:.1f},970 L{hp:.1f},500 Z" '
                   f'fill="{b}" stroke="{dark(b, .3)}" stroke-width="2"/><path d="M0,520 L0,560" stroke="{dark(b, .3)}" stroke-width="2"/>')
    shoe = "#2a2320" if top != "спортивная" else "#f2f2f2"
    if legs:
        out.append(f'<ellipse cx="{-hp / 2 - 2:.1f}" cy="976" rx="34" ry="16" fill="{shoe}"/><ellipse cx="{hp / 2 + 2:.1f}" cy="976" rx="34" ry="16" fill="{shoe}"/>')
    # шея
    out.append(f'<path d="M{-nk},120 L{-nk},200 Q0,214 {nk},200 L{nk},120 Z" fill="{skin}" stroke="{sd}" stroke-width="1.5"/>'
               f'<path d="M{-nk},150 Q0,176 {nk},150 L{nk},166 Q0,190 {-nk},166 Z" fill="#000" opacity=".12"/>')
    # руки: цвет рукава
    sleeve = {"майка": None, "футболка": "short", "спортивная": "short", "платье": None if look.female else "short"}.get(top, "long")
    arm_c = c2 if top in ("пиджак",) else c1
    for s in (-1, 1):
        x0 = s * (sw - 14)
        hand_y = 540
        if hold and s == 1:
            arm = (f'M{x0 - 4:.1f},212 C{x0 + 26:.1f},220 {x0 + 30:.1f},300 {x0 + 22:.1f},372 L{x0 - 10:.1f},372 '
                   f'C{x0 - 6:.1f},300 {x0 - 18:.1f},250 {x0 - 24:.1f},230 Z')
            fore = f'M{x0 + 22:.1f},360 C{x0},380 {sw * .5:.1f},356 {sw * .3:.1f},336 L{sw * .26:.1f},312 C{sw * .5:.1f},330 {x0 - 12:.1f},340 {x0 - 10:.1f},360 Z'
            hx, hy = sw * .26, 322
        else:
            arm = (f'M{x0 - s * 4:.1f},212 C{x0 + s * 26:.1f},220 {x0 + s * 34:.1f},300 {x0 + s * 30:.1f},372 '
                   f'L{x0 + s * 30:.1f},{hand_y - 20} L{x0 - s * 2:.1f},{hand_y - 20} L{x0 - s * 4:.1f},372 '
                   f'C{x0 - s * 8:.1f},300 {x0 - s * 18:.1f},250 {x0 - s * 24:.1f},230 Z')
            fore = None
            hx, hy = x0 + s * 14, hand_y
        skin_arm = f'<path d="{arm}" fill="{skin}" stroke="{sd}" stroke-width="1.5"/>'
        if sleeve == "long":
            out.append(f'<path d="{arm}" fill="{arm_c}" stroke="{dark(arm_c, .25)}" stroke-width="2"/>')
        elif sleeve == "short":
            out.append(skin_arm)
            out.append(f'<path d="M{x0 - s * 4:.1f},212 C{x0 + s * 26:.1f},220 {x0 + s * 32:.1f},250 {x0 + s * 34:.1f},290 '
                       f'L{x0 - s * 10:.1f},296 C{x0 - s * 12:.1f},260 {x0 - s * 18:.1f},240 {x0 - s * 24:.1f},230 Z" fill="{c1}" '
                       f'stroke="{d1}" stroke-width="2"/>')
        else:
            out.append(skin_arm)
        if fore:
            out.append(f'<!--fore{s}-->')
        out.append(f'<!--hand{s}:{hx:.1f},{hy:.1f}-->')
    # туловище
    torso = (f'M{-nk - 4},192 C{-sw + 30:.1f},196 {-sw:.1f},206 {-sw + 4:.1f},250 L{-ww:.1f},470 L{-hp:.1f},520 '
             f'L{hp:.1f},520 L{ww:.1f},470 L{sw - 4:.1f},250 C{sw:.1f},206 {sw - 30:.1f},196 {nk + 4},192 Q0,214 {-nk - 4},192 Z')
    if top == "майка":
        out.append(f'<path d="{torso}" fill="{skin}" stroke="{sd}" stroke-width="1.5"/>')
        out.append(f'<path d="M{-sw + 40:.1f},210 L{-sw + 56:.1f},212 Q0,290 {sw - 56:.1f},212 L{sw - 40:.1f},210 L{sw - 28:.1f},300 '
                   f'L{ww:.1f},470 L{-ww:.1f},470 L{-sw + 28:.1f},300 Z" fill="{c1}" stroke="{d1}" stroke-width="2"/>')
    else:
        body_c = c2 if top == "пиджак" else c1
        out.append(f'<path d="{torso}" fill="{body_c}" stroke="{dark(body_c, .25)}" stroke-width="2"/>')
        out.append(f'<path d="M{sw - 30:.1f},230 C{sw - 20:.1f},320 {ww - 6:.1f},420 {ww - 4:.1f},468 L{ww * .6:.1f},468 '
                   f'C{ww * .7:.1f},380 {sw * .6:.1f},300 {sw * .55:.1f},230 Z" fill="#000" opacity=".08"/>')
    if top in ("футболка", "спортивная"):
        out.append(f'<path d="M{-nk - 4},194 Q0,236 {nk + 4},194" fill="{skin}" stroke="{d1}" stroke-width="5"/>')
        if top == "спортивная":
            out.append(f'<path d="M{-sw + 20:.1f},230 L{-sw + 40:.1f},470 L{-sw + 58:.1f},470 L{-sw + 38:.1f},226 Z M{sw - 20:.1f},230 '
                       f'L{sw - 40:.1f},470 L{sw - 58:.1f},470 L{sw - 38:.1f},226 Z" fill="{c2}"/>'
                       f'<path d="M{-nk - 4},194 L0,240 L{nk + 4},194" fill="none" stroke="{c2}" stroke-width="8"/>')
        elif o["print"]:
            out.append(f'<circle cx="0" cy="320" r="38" fill="{c2}" opacity=".9"/><path d="M-22,320 L0,290 L22,320 L0,350 Z" '
                       f'fill="{light(c2, .4)}"/>')
    elif top == "рубашка" or top == "блузка":
        out.append(f'<path d="M{-nk - 4},192 L0,240 L{nk + 4},192 Z" fill="{skin}"/>')
        out.append(f'<path d="M{-nk - 6},188 L-4,240 L-30,232 L{-nk - 14},196 Z M{nk + 6},188 L4,240 L30,232 L{nk + 14},196 Z" '
                   f'fill="{light(c1, .2)}" stroke="{d1}" stroke-width="1.8"/>')
        out.append(f'<path d="M0,240 L0,468" stroke="{d1}" stroke-width="2"/>' +
                   "".join(f'<circle cx="0" cy="{y}" r="3" fill="{light(c1, .5)}"/>' for y in range(270, 470, 40)))
        if top == "рубашка":
            out.append(f'<rect x="{sw * .3:.1f}" y="270" width="34" height="38" fill="none" stroke="{d1}" stroke-width="1.8"/>')
    elif top == "пиджак":
        shirt = "#f2f2ee" if c1 not in ("#e0e0dc", "#f0d5c0") else "#2f4f7f"
        out.append(f'<path d="M{-nk - 2},194 L0,330 L{nk + 2},194 Z" fill="{shirt}"/>')
        out.append(f'<path d="M{-nk - 4},192 L-6,240 L{nk + 4},192 L6,240 Z" fill="{shirt}" stroke="#bbb" stroke-width="1"/>')
        if o["tie"]:
            out.append(f'<path d="M-8,236 L8,236 L12,320 L0,340 L-12,320 Z" fill="{c1}" stroke="{d1}" stroke-width="1.5"/>')
        dc = dark(c2, .35)
        out.append(f'<path d="M{-nk - 6},190 L-4,340 L-30,300 L-52,236 L{-nk - 22},200 Z M{nk + 6},190 L4,340 L30,300 L52,236 '
                   f'L{nk + 22},200 Z" fill="{dark(c2, .12)}" stroke="{dc}" stroke-width="2"/>')
        out.append(f'<circle cx="0" cy="380" r="4" fill="{dc}"/><circle cx="0" cy="430" r="4" fill="{dc}"/>')
    elif top == "худи":
        out.append(f'<path d="M{-nk - 30},196 C{-nk - 40},150 {nk + 40},150 {nk + 30},196 C{nk + 10},216 {-nk - 10},216 {-nk - 30},196 Z" '
                   f'fill="{dark(c1, .15)}" stroke="{d1}" stroke-width="2"/>')
        out.append(f'<path d="M-12,214 L-14,290 M12,214 L14,290" stroke="{c2}" stroke-width="4" stroke-linecap="round"/>'
                   f'<path d="M{-ww * .6:.1f},400 L{ww * .6:.1f},400 L{ww * .7:.1f},466 L{-ww * .7:.1f},466 Z" fill="none" stroke="{d1}" stroke-width="2.4"/>')
    elif top == "свитер":
        out.append(f'<path d="M{-nk - 6},194 Q0,226 {nk + 6},194" fill="none" stroke="{dark(c1, .2)}" stroke-width="12"/>')
        out.append("".join(f'<path d="M{-ww + 6:.1f},{y} L{ww - 6:.1f},{y}" stroke="{c2}" stroke-width="7" opacity=".8"/>'
                           for y in (300, 318, 336)))
        out.append("".join(f'<path d="M{x},360 l0,90" stroke="{dark(c1, .2)}" stroke-width="2" opacity=".4"/>' for x in range(-60, 70, 14)))
    elif top == "платье":
        out.append(f'<path d="M{-nk - 8},194 L0,262 L{nk + 8},194 Q0,206 {-nk - 8},194 Z" fill="{skin}"/>')
        out.append(f'<path d="M{-ww:.1f},456 L{ww:.1f},456 L{ww:.1f},472 L{-ww:.1f},472 Z" fill="{c2}"/>')
    elif top == "куртка":
        out.append(f'<path d="M{-nk - 8},186 L{-nk - 8},214 L{nk + 8},214 L{nk + 8},186 Z" fill="{dark(c1, .15)}" stroke="{d1}" stroke-width="2"/>'
                   f'<path d="M0,214 L0,468" stroke="{dark(c1, .4)}" stroke-width="3"/>' +
                   "".join(f'<path d="M{-ww + 4:.1f},{y} L{ww - 4:.1f},{y}" stroke="{d1}" stroke-width="2" opacity=".6"/>' for y in range(270, 470, 50)))
    # предплечье и предмет поверх туловища
    out_s = "".join(out)
    if hold:
        x0 = sw - 14
        fc = skin if sleeve != "long" else arm_c
        hx, hy = sw * .3, 330
        fore = f'M{x0 + 8:.1f},366 Q{x0 - 10:.1f},380 {hx + 14:.1f},{hy + 6}'
        out_s += (f'<path d="{fore}" fill="none" stroke="{dark(fc, .25)}" stroke-width="38" stroke-linecap="round"/>'
                  f'<path d="{fore}" fill="none" stroke="{fc}" stroke-width="34" stroke-linecap="round"/>')
        out_s += _item(hold, hx, hy, skin)
    for s in (-1, 1):
        if hold and s == 1:
            continue
        x0 = s * (sw - 14)
        out_s += f'<ellipse cx="{x0 + s * 14:.1f}" cy="532" rx="16" ry="22" fill="{skin}" stroke="{sd}" stroke-width="1.5"/>'
    return out_s


def _item(kind: str, x: float, y: float, skin: str) -> str:
    if kind == "чашка":
        return (f'<rect x="{x - 22:.1f}" y="{y - 30:.1f}" width="40" height="44" rx="6" fill="#f4f1ea" stroke="#999" stroke-width="1.5"/>'
                f'<path d="M{x + 18:.1f},{y - 20:.1f} q14,2 0,22" fill="none" stroke="#999" stroke-width="4"/>'
                f'<ellipse cx="{x - 2:.1f}" cy="{y - 4:.1f}" rx="18" ry="14" fill="{skin}" stroke="{dark(skin, .25)}" stroke-width="1.5"/>')
    if kind == "бокал":
        return (f'<path d="M{x - 18:.1f},{y - 70:.1f} L{x + 18:.1f},{y - 70:.1f} Q{x + 18:.1f},{y - 30:.1f} {x:.1f},{y - 26:.1f} '
                f'Q{x - 18:.1f},{y - 30:.1f} {x - 18:.1f},{y - 70:.1f} Z" fill="#f2d68a" fill-opacity=".7" stroke="#bbb" stroke-width="1.5"/>'
                f'<path d="M{x:.1f},{y - 26:.1f} L{x:.1f},{y + 4:.1f}" stroke="#ccc" stroke-width="3"/>'
                f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="16" ry="14" fill="{skin}" stroke="{dark(skin, .25)}" stroke-width="1.5"/>')
    if kind == "телефон":
        return (f'<rect x="{x - 16:.1f}" y="{y - 46:.1f}" width="32" height="58" rx="5" fill="#1c1c1e"/>'
                f'<rect x="{x - 13:.1f}" y="{y - 42:.1f}" width="26" height="48" rx="3" fill="#3d6fa8" opacity=".8"/>'
                f'<ellipse cx="{x:.1f}" cy="{y + 6:.1f}" rx="18" ry="14" fill="{skin}" stroke="{dark(skin, .25)}" stroke-width="1.5"/>')
    return ""


def person(look: Look, o: dict, rng: random.Random, smile: bool | None = None, hold: str | None = None,
           tilt: float | None = None, legs: bool = True) -> str:
    """Человек целиком в своей системе координат (макушка 0, ступни 1000)."""
    smile = rng.random() < 0.6 if smile is None else smile
    tilt = rng.uniform(-4, 4) if tilt is None else tilt
    hair_back, hair_front = _hair_parts(look, rng)
    hat_back, hat_front = _hat(look)
    beard, mous = _beard(look)
    mark_face, mark_neck = _mark(look, rng)
    body = _body(look, o, hold, legs)
    rot = f'rotate({tilt:.1f} 0 150)'
    behind = f'<g transform="{rot}">{hat_back}{hair_back}</g>'
    head = (f'<g transform="{rot}">{_ears(look)}{_face(look, smile, rng)}{mark_face}'
            f'{beard}{mous}{hair_front}{_glasses(look)}{hat_front}</g>')
    neck = mark_neck if o["top"] not in ("худи", "куртка", "свитер") else ""
    return f'<g>{behind}{body}{neck}{head}{_locks(look, rng)}</g>'


def _locks(look: Look, rng: random.Random) -> str:
    """Длинные пряди поверх плеч: так длинные волосы не спутать с каре."""
    s = look.hairstyle
    if s not in ("длинные прямые", "длинные волнистые", "длинные с чёлкой", "длинные", "дреды") and not (s == "кудри" and look.female):
        return ""
    hw = _head(look)[0]
    c = HAIR[look.hair]
    d = dark(c, .35)
    out = []
    for k in (-1, 1):
        x1, x2 = k * (hw - 4), k * (hw + 18)
        if s == "кудри":
            out += [f'<circle cx="{k * (hw + 6 + (i % 2) * 8):.1f}" cy="{120 + i * 20}" r="15" fill="{c}" stroke="{d}" stroke-width="1"/>'
                    for i in range(7)]
        elif s == "дреды":
            out += [f'<rect x="{k * (hw + 2 + j * 11) - 6:.1f}" y="90" width="12" height="{170 + j * 20}" rx="6" fill="{c}" '
                    f'stroke="{d}" stroke-width="1.2"/>' for j in range(2)]
        else:
            end = 250 if s == "длинные" else 290
            wav = s == "длинные волнистые"
            mid = (f"Q{x2 + k * 10:.1f},{end - 60} {x2:.1f},{end - 30} Q{x2 - k * 8:.1f},{end - 10} {x2 - k * 4:.1f},{end}"
                   if wav else f"L{x2 + k * 4:.1f},{end}")
            out.append(f'<path d="M{x1:.1f},120 C{x2 - k * 2:.1f},150 {x2:.1f},170 {x2:.1f},200 {mid} '
                       f'L{x1 + k * 4:.1f},{end - 20} C{x1:.1f},220 {x1 - k * 4:.1f},180 {x1 - k * 6:.1f},150 Z" fill="{c}" '
                       f'stroke="{d}" stroke-width="1.2"/>')
            out.append(f'<path d="M{(x1 + x2) / 2:.1f},150 L{(x1 + x2) / 2 + k * 4:.1f},{end - 20}" stroke="{d}" '
                       f'stroke-width="1.8" opacity=".5"/>')
    return "".join(out)
