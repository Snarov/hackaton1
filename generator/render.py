"""Сборка мини-веба в папку: HTML-страницы и картинки.

Адрес страницы в папке: <сайт>/<путь>/index.html, картинки — <сайт>/img/<хеш>.jpg.
Каждый след попадает на свою страницу текстом из заготовки или картинкой.
Кроме следов на странице только обыденный фон: фактов вне следов нет.
Имена файлов картинок и подписи к ним фактов не содержат.
"""

import hashlib
import html
import io
import os
import random
import shutil
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

from PIL import Image as PILImage

from . import compose, figures, images
from .render_story import BIG_SITES, STORY_KINDS, STORY_RELATIONS, StoryPages
from .templates import (BORING, CANCELLED_STATUS, GRADES, IMAGE_CAPTION, POSITIONS, STATUS,
                        THEME_LINES, TITLES, TRACE)
from .texts import check_template, date_text, fill
from .translit import translit
from .world import Trace, World

MARKER = ".miniweb"
TEXT, IMAGE = "текст", "картинка"
SLOTS = {
    "сотрудник организации": ("персонаж", "организация"), "пассажир рейса": ("персонаж", "рейс"),
    "рейс в город": ("рейс", "город"), "телефон": ("персонаж", "телефон"),
    "указал телефон": ("ник", "телефон"), "владелец машины": ("персонаж", "номер"),
    "хозяин питомца": ("персонаж", "питомец"), "пациент клиники": ("питомец", "клиника"),
    "супруг": ("персонаж", "супруг"), "участник мероприятия": ("персонаж", "мероприятие"),
    "мероприятие в городе": ("мероприятие", "город"), "член клуба": ("персонаж", "клуб"),
    "автор записи": ("персонаж", "сайт"), "брат или сестра": ("персонаж", "родной"),
    "живёт в городе": ("персонаж", "город"),
}
PALETTES = [("#fbfaf7", "#1d3557", "Georgia, serif"), ("#f4f7f4", "#2d6a4f", "Verdana, sans-serif"),
            ("#fff", "#6a040f", "Arial, sans-serif"), ("#f7f3ee", "#7f5539", "Georgia, serif"),
            ("#eef2f7", "#3a506b", "Tahoma, sans-serif"), ("#fffdf5", "#9c6644", "Trebuchet MS, sans-serif")]
LABELS = {
    "ru": {"pages": "Страницы", "links": "Ещё сайты", "home": "Главная", "name": "Имя", "position": "Должность",
           "phone": "Телефон", "flight": "Рейс", "to": "Направление", "time": "Время", "status": "Статус",
           "participant": "Участник", "event": "Мероприятие", "pet": "Кличка", "owner": "Владелец",
           "grade": "Оценка", "staff": "Сотрудники", "members": "Члены клуба", "results": "Итоги",
           "departures": "Вылеты", "photo": "фото", "contacts": "Контакты", "workplace": "Место работы",
           "town": "Город", "field": "Поле", "value": "Значение", "siblings": "Родные",
           "married": "Супруги", "and": "и"},
    "en": {"pages": "Pages", "links": "More sites", "home": "Home", "name": "Name", "position": "Position",
           "phone": "Phone", "flight": "Flight", "to": "Destination", "time": "Time", "status": "Status",
           "participant": "Participant", "event": "Event", "pet": "Name", "owner": "Owner",
           "grade": "Grade", "staff": "Staff", "members": "Members", "results": "Results",
           "departures": "Departures", "photo": "photo", "contacts": "Contacts", "workplace": "Workplace",
           "town": "Town", "field": "Field", "value": "Value", "siblings": "Siblings",
           "married": "Married", "and": "and"},
}


def shown(written: str) -> str:
    """Как написание видно на странице: без служебного номера после решётки."""
    return written.partition("#")[0]


def href(site: str, path: str) -> str:
    return f"/{site}/" if path == "/" else f"/{site}{path}/"


class Renderer:
    def __init__(self, world: World, out: Path, seed: int):
        self.w, self.out = world, out
        self.rng = random.Random(seed * 7919 + 1)
        self.on_page: dict[tuple[str, str], list[Trace]] = defaultdict(list)
        for t in world.traces:
            self.on_page[t.address].append(t)
        self.site_pages: dict[str, list[str]] = defaultdict(list)
        for site, path in sorted(world.pages):
            self.site_pages[site].append(path)
        self.images = 0
        ring = sorted(world.sites)
        random.Random(seed).shuffle(ring)
        self.next_site = {s: ring[(i + 1) % len(ring)] for i, s in enumerate(ring)}
        self.story = StoryPages(self)
        # фото людей рисуются после страниц, параллельно: (путь файла, задание)
        self.jobs: list[tuple[Path, tuple]] = []
        self.scheduled: set[Path] = set()
        key = set(world.story.get("ключевые", []))
        self.pool = sorted(p for p in world.faces if p not in key)
        authors = Counter((t.site, world.entity(t.subject)) for t in world.traces if t.relation == "автор записи")
        self.owner = {}
        for (site, who), n in authors.most_common():
            self.owner.setdefault(site, who)
        self.crew: dict[str, set] = defaultdict(set)     # сотрудники и члены клуба по сайту
        for t in world.traces:
            if t.relation in ("сотрудник организации", "член клуба") and world.entity(t.subject) in world.faces:
                self.crew[t.site].add(world.entity(t.subject))
        self.crew = {k: sorted(v) for k, v in self.crew.items()}

    # --- куски страницы ---

    def text(self, title: str, template: str, values: dict[str, str]) -> str:
        check_template(title, template)
        return fill(title, template, values)

    def values(self, t: Trace, lang: str) -> dict[str, str]:
        a, b = SLOTS[t.relation]
        v = {a: shown(t.subject), b: shown(t.object)}
        if t.relation == "пассажир рейса":
            v["дата"] = date_text(t.object.partition("#")[2], lang)
        if t.relation == "рейс в город" and "#" in t.subject:
            v["дата"] = date_text(t.subject.partition("#")[2], lang)
        return v

    def sentence(self, t: Trace, lang: str) -> str:
        key = t.relation
        if t.relation == "рейс в город" and "#" in t.subject:
            key = "рейс в город, с датой"
        tpl = self.rng.choice(TRACE[key][lang])
        return self.text(key, tpl, self.values(t, lang))

    def image(self, site: str, data: bytes, lang: str, ext: str = "jpg") -> str:
        name = hashlib.sha1(data).hexdigest()[:12] + "." + ext
        (self.out / site / "img").mkdir(parents=True, exist_ok=True)
        (self.out / site / "img" / name).write_bytes(data)
        self.images += 1
        w, h = PILImage.open(io.BytesIO(data)).size
        return f'<img src="/{site}/img/{name}" width="{w}" height="{h}" alt="{LABELS[lang]["photo"]}">'

    # --- фото людей ---

    def job(self, site: str, lang: str, job: tuple) -> str:
        name = hashlib.sha1(repr(job).encode()).hexdigest()[:12] + ".jpg"
        (self.out / site / "img").mkdir(parents=True, exist_ok=True)
        target = self.out / site / "img" / name
        if target not in self.scheduled:      # один и тот же снимок на двух страницах — один файл
            self.scheduled.add(target)
            self.jobs.append((target, job))
            self.images += 1
        w, h = compose.SIZE if job[0] == "photo" else (320, 320)
        return f'<img src="/{site}/img/{name}" width="{w}" height="{h}" alt="{LABELS[lang]["photo"]}">'

    def photo(self, site: str, lang: str, scene: str, front=(), back=(), sign: str | None = None,
              extras: float = 0.0, key: bool = False) -> str:
        """Снимок сцены: front и back — ид персонажей. extras — вероятность занять свободное место
        на заднем плане случайным прохожим. key — снимок-улика: задний план крупно и без размытия."""
        return self.job(site, lang, self.photo_job(scene, front, back, sign, extras, key))

    def photo_job(self, scene: str, front=(), back=(), sign: str | None = None, extras: float = 0.0, key: bool = False,
                  cam: int | None = None) -> tuple:
        """Задание на снимок. cam — своё зерно обработки «под камеру»: тот же кадр, другой файл (копия)."""
        rng, faces = self.rng, self.w.faces
        hold = [None, None, "чашка", "бокал", "телефон"]
        fr = tuple((faces[p], figures.outfit(faces[p], scene, rng), rng.choice(hold)) for p in front)
        bk = [(faces[p], figures.outfit(faces[p], scene, rng)) for p in back]
        slots = len(compose.scene(scene)[1].get("back", []))
        while len(bk) < slots and rng.random() < extras:
            p = rng.choice(self.pool)
            if p not in front and p not in back:
                bk.append((faces[p], figures.outfit(faces[p], scene, rng)))
        return ("photo", scene, rng.randrange(1 << 30), fr, tuple(bk), sign, key, cam)

    def scene_avatar(self, site: str, lang: str, scene: str) -> str:
        """Аватар без лица: кусок пейзажа, кафе, парка."""
        return self.job(site, lang, ("scene_avatar", scene, self.rng.randrange(1 << 30)))

    def portrait(self, site: str, lang: str, pid: str, scene: str | None = None) -> str:
        look = self.w.faces[pid]
        scene = scene or self.rng.choice(compose.scene_names())
        return self.job(site, lang, ("portrait", look, figures.outfit(look, scene, self.rng),
                                     self.rng.randrange(1 << 30), scene))

    def noise(self, site: str, path: str, kind: str, lang: str, traces: list[Trace]) -> list[str]:
        """Фото без улик: по всему мини-вебу, чтобы снимки не выдавали путь к ответу."""
        rng = self.rng
        if rng.random() >= NOISE_RATE.get(kind, 0.25):
            return []
        here = [p for p in dict.fromkeys(self.w.entity(x) for t in traces for x in (t.subject, t.object))
                if p in self.w.faces]
        if kind == "вакансии" and here:
            return [self.portrait(site, lang, here[0], rng.choice(["office", "meeting_room", "city_street"]))]
        if kind == "фотостудия" and rng.random() < 0.5:
            return [self.portrait(site, lang, rng.choice(self.pool))]
        scene = rng.choice(NOISE_SCENES.get(kind, NOISE_SCENES["личный блог"]))
        if kind in ("погода", "объявления") and rng.random() < 0.8:
            return [self.photo(site, lang, scene, sign=self.sign(site, kind, scene))]
        front: list[str] = []
        if kind == "личный блог" and site in self.owner and rng.random() < 0.7:
            front.append(self.owner[site])
        elif kind in ("сайт организации", "клуб") and self.crew.get(site):
            front += rng.sample(self.crew[site], min(len(self.crew[site]), rng.randint(1, 2)))
        elif kind in ("родословная", "конференция") and here:
            front += rng.sample(here, min(len(here), rng.randint(1, 2)))
        while len(front) < 2 and rng.random() < (0.5 if front else 0.6):
            front.append(rng.choice(self.pool))
        back = []
        if kind in ("сайт организации", "клуб") and self.crew.get(site):
            back = [p for p in rng.sample(self.crew[site], min(len(self.crew[site]), 3)) if p not in front]
        return [self.photo(site, lang, scene, front, back, self.sign(site, kind, scene), extras=0.6)]

    def sign(self, site: str, kind: str, scene: str) -> str | None:
        if not compose.scene(scene)[1].get("sign"):
            return None
        own = {"office", "meeting_room", "expo_hall", "conference_hall", "party_hall", "library", "vet_clinic",
               "car_garage", "dance_studio", "pet_show", "gym"}
        if scene in own and kind not in ("личный блог", "форум путешественников", "новости", "афиша"):
            return self.w.titles.get(site, site).upper()
        if scene.startswith("hotel_"):
            name = self.rng.choice(NOISE_HOTELS)
            return f"{name} · BREAKFAST" if scene == "hotel_restaurant" else name
        return self.rng.choice(SIGNS.get(scene, SIGNS["any"]))

    def latin(self, written: str) -> str:
        name = self.w.visible(written)
        return name if name.isascii() else translit(name)

    def table(self, head: list[str], rows: list[list[str]]) -> str:
        th = "".join(f"<th>{html.escape(h)}</th>" for h in head)
        trs = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in rows)
        return f"<table><tr>{th}</tr>{trs}</table>"

    def boring(self, kind: str, lang: str, n: int) -> list[str]:
        pool = BORING.get(kind, BORING["обыденный"])[lang]
        lines = self.rng.sample(pool, min(n, len(pool)))
        if kind in THEME_LINES:
            lines.insert(0, THEME_LINES[kind][lang])
        return [f"<p>{html.escape(x)}</p>" for x in lines]

    def when(self, lang: str) -> str:
        """Дата для афиши: украшение, фактом мира не является."""
        return date_text(f"2026-{self.rng.randint(1, 12):02d}-{self.rng.randint(1, 28):02d}", lang)

    # --- страницы по родам сайтов ---

    def blocks(self, site: str, path: str, kind: str, lang: str, traces: list[Trace]) -> tuple[str, list[str]]:
        if kind in STORY_KINDS or any(t.relation in STORY_RELATIONS for t in traces):
            return self.story.blocks(site, path, kind, lang, traces)
        L, rng = LABELS[lang], self.rng
        title = TITLES.get(kind, {}).get(lang) or self.w.titles.get(site, site)
        out: list[str] = []
        rest = list(traces)
        pictured = any(t.form == IMAGE for t in traces)

        def by_subject(ts: list[Trace]) -> dict[str, dict[str, str]]:
            people: dict[str, dict[str, str]] = {}
            for t in ts:
                people.setdefault(t.subject, {})[t.relation] = t.object
            return people

        if kind == "сайт организации" and path in ("/sotrudniki", "/team"):
            title = L["staff"]
            rows = [[shown(t.subject), rng.choice(POSITIONS[lang])] for t in rest if t.relation == "сотрудник организации"]
            out.append(f"<p>{html.escape(self.w.titles[site])}</p>" + self.table([L["name"], L["position"]], rows))
            rest = []
        elif kind == "сайт организации" and path in ("/kontakty", "/contacts"):
            title = L["contacts"]
            for who, rel in by_subject(rest).items():
                out.append(self.image(site, images.business_card(
                    shown(who), rng.choice(POSITIONS[lang]), shown(rel.get("сотрудник организации", "")),
                    shown(rel.get("телефон", "")), rng), lang))
            rest = []
        elif kind == "аэропорт" and path.startswith("/tablo/"):
            day = path.rsplit("/", 1)[1]
            title = f'{L["departures"]}: {date_text(day, lang)}'
            off = {t.subject for t in rest if t.relation == "статус рейса" and t.object == "отменён"}
            rows = [(shown(t.subject), shown(t.object), f"{rng.randint(5, 23):02d}:{rng.choice(['00', '15', '30', '45'])}",
                     CANCELLED_STATUS[lang] if t.subject in off else rng.choice(STATUS[lang]))
                    for t in rest if t.relation == "рейс в город"]
            if pictured:
                out.append(self.image(site, images.departure_board(title.upper(), rows, rng), lang))
            else:
                out.append(self.table([L["flight"], L["to"], L["time"], L["status"]], [list(r) for r in rows]))
            rest = []
        elif kind == "клуб" and path in ("/chleny", "/members"):
            title = L["members"]
            rows = [[shown(t.subject), shown(t.object)] for t in rest if t.relation == "телефон"]
            with_phone = {r[0] for r in rows}
            rows += [[n, "—"] for n in dict.fromkeys(shown(t.subject) for t in rest) if n not in with_phone]
            rng.shuffle(rows)
            if pictured:
                out.append(self.image(site, images.document(f'{L["members"]} · {self.w.titles[site]}',
                                                            [n if p == "—" else f"{n} — {p}" for n, p in rows], rng), lang))
            else:
                out.append(self.table([L["name"], L["phone"]], rows))
            rest = []
        elif path.startswith("/rezultaty/") or path.endswith("/itogi") and kind in ("клуб", "афиша"):
            title = L["results"]
            mine = [t for t in rest if t.relation == "участник мероприятия"]
            rows = [[shown(t.subject), shown(t.object)] for t in mine]
            if rows and any(t.form == IMAGE for t in mine):
                out.append(self.image(site, images.document(L["results"], [f"{a} — {b}" for a, b in rows], rng), lang))
            else:
                out.append(self.table([L["participant"], L["event"]], rows))
            rest = [t for t in rest if t.relation != "участник мероприятия"]
        elif kind == "выставка питомцев" and path.startswith("/itogi/"):
            rows = [[shown(t.object), shown(t.subject), rng.choice(GRADES[lang])] for t in rest]
            if pictured:
                out.append(self.image(site, images.document(title, [f"{a} — {b} — {c}" for a, b, c in rows], rng), lang))
            else:
                out.append(self.table([L["pet"], L["owner"], L["grade"]], rows))
            rest = []
        elif kind == "вакансии" and path.startswith("/rezume/"):
            for who, rel in by_subject(rest).items():
                card = [t for t in rest if t.subject == who and t.form == IMAGE]
                if card:
                    out.append(self.image(site, images.business_card(
                        shown(who), rng.choice(POSITIONS[lang]), shown(rel.get("сотрудник организации", "")),
                        shown(rel.get("телефон", "")), rng), lang))
                    out += [f"<p>{html.escape(self.sentence(t, lang))}</p>" for t in rest
                            if t.subject == who and t.relation == "живёт в городе"]
                else:
                    town = next((t.object for t in rest if t.subject == who and t.relation == "живёт в городе"), None)
                    rows = [[L["name"], shown(who)], [L["phone"], shown(rel.get("телефон", "—"))],
                            [L["workplace"], shown(rel.get("сотрудник организации", "—"))]]
                    if town:
                        rows.append([L["town"], shown(town)])
                    out.append(self.table([L["field"], L["value"]], rows))
            rest = []
        elif kind == "родословная" and path.startswith("/semia/"):
            if pictured:
                word = {"брат или сестра": L["siblings"], "супруг": L["married"]}
                rows = [f"{word[t.relation]}: {shown(t.subject)} {L['and']} {shown(t.object)}" for t in rest]
                out.append(self.image(site, images.document(title, rows, rng), lang))
            else:
                out += [f"<p>{html.escape(self.sentence(t, lang))}</p>" for t in rest]
            rest = []
        elif kind == "конференция" and path.startswith("/uchastniki/"):
            rows = []
            for who, rel in by_subject(rest).items():
                event, org = shown(rel.get("участник мероприятия", "")), shown(rel.get("сотрудник организации", ""))
                if any(t.subject == who and t.form == IMAGE for t in rest):
                    out.append(self.image(site, images.badge(event, shown(who), org, rng), lang))
                else:
                    rows.append([shown(who), org or "—", event])
            if rows:
                out.append(self.table([L["participant"], L["workplace"], L["event"]], rows))
            rest = []

        out = self.boring(kind, lang, rng.randint(1, 3)) + out
        for t in rest:
            out.append(self.trace_block(site, kind, lang, t))
        out += self.noise(site, path, kind, lang, traces)
        return title, out

    def trace_block(self, site: str, kind: str, lang: str, t: Trace) -> str:
        rng, rel = self.rng, t.relation
        if t.form == TEXT:
            return f"<p>{html.escape(self.sentence(t, lang))}</p>"
        caption = rng.choice(IMAGE_CAPTION[lang])
        person = shown(t.subject)
        if rel == "пассажир рейса":
            day = t.object.partition("#")[2]
            y, m, d = day.split("-")
            when = f"{int(d)} {['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'][int(m) - 1]} {y}"
            img = self.image(site, images.boarding_pass(self.latin(t.subject), shown(t.object), when, rng), lang)
            return f"<p>{html.escape(caption)}</p>{img}"
        if rel == "владелец машины":
            img = self.image(site, images.plate(shown(t.object), rng), lang)
            return f"<p>{html.escape(caption)} — {html.escape(person)}</p>{img}"
        if rel == "указал телефон":
            img = self.image(site, images.phone_image(shown(t.object), rng), lang, "png")
            ad = rng.choice(BORING["объявления"][lang])
            return f"<p>{html.escape(person)}: {html.escape(ad)}</p><p>{LABELS[lang]['phone']}: {img}</p>"
        if rel == "мероприятие в городе":
            img = self.image(site, images.poster(person, shown(t.object), self.when(lang), rng), lang)
            return f"<p>{html.escape(caption)}</p>{img}"
        return f"<p>{html.escape(self.sentence(t, lang))}</p>"

    # --- сборка ---

    def page(self, site: str, path: str) -> None:
        lang = self.w.langs.get((site, path), "ru")
        kind = self.w.sites[site]
        L = LABELS[lang]
        bg, accent, face = PALETTES[int(hashlib.sha1(site.encode()).hexdigest(), 16) % len(PALETTES)]
        site_title = self.w.titles.get(site, site)
        if path == "/":
            title = site_title
            custom = self.story.root(site, kind, lang, self.on_page[(site, path)])
            if custom is not None:
                body = custom
            else:
                body = self.boring(kind, lang, 2)
                body += [f"<p>{html.escape(self.sentence(t, lang))}</p>" for t in self.on_page[(site, path)]]
            links = "".join(f'<li><a href="{href(site, p)}">{html.escape(p)}</a></li>'
                            for p in self.site_pages[site] if p != "/" and kind not in BIG_SITES)
            if links:
                body.append(f"<h2>{L['pages']}</h2><ul>{links}</ul>")
            others = [self.next_site[site]] + self.rng.sample(sorted(self.w.sites), min(3, len(self.w.sites)))
            others = list(dict.fromkeys(others))
            body.append(f"<h2>{L['links']}</h2><ul>" + "".join(
                f'<li><a href="{href(o, "/")}">{html.escape(self.w.titles.get(o, o))}</a></li>'
                for o in others if o != site) + "</ul>")
        else:
            title, body = self.blocks(site, path, kind, lang, self.on_page[(site, path)])
        doc = f"""<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><title>{html.escape(title)} — {html.escape(site_title)}</title>
<style>body{{margin:0;background:{bg};color:#222;font-family:{face};line-height:1.5}}
header{{background:{accent};padding:14px 24px}}header a{{color:#fff;text-decoration:none;font-size:1.3em}}
main{{max-width:760px;margin:24px auto;padding:0 24px}}h1{{color:{accent}}}a{{color:{accent}}}
table{{border-collapse:collapse;margin:12px 0}}td,th{{border:1px solid #ccc;padding:4px 10px;text-align:left}}
img{{max-width:100%;display:block;margin:10px 0}}p img{{display:inline;vertical-align:middle;margin:0}}
footer{{color:#888;font-size:.8em;text-align:center;padding:24px}}</style></head>
<body><header><a href="{href(site, '/')}">{html.escape(site_title)}</a></header>
<main><h1>{html.escape(title)}</h1>
{chr(10).join(body)}
<p><a href="{href(site, '/')}">{L['home']}</a></p></main>
<footer>{html.escape(site)}</footer></body></html>
"""
        target = self.out / site / path.strip("/") / "index.html" if path != "/" else self.out / site / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(doc, encoding="utf-8")

    def index(self) -> None:
        """Служебный список сайтов для организаторов: участникам его не отдаём."""
        by_kind: dict[str, list[str]] = defaultdict(list)
        for s, k in sorted(self.w.sites.items()):
            by_kind[k].append(s)
        parts = [f"<h2>{html.escape(k)} ({len(v)})</h2><ul>" + "".join(
            f'<li><a href="{href(s, "/")}">{html.escape(self.w.titles.get(s, s))}</a> <small>{s}</small></li>' for s in v)
            + "</ul>" for k, v in sorted(by_kind.items(), key=lambda x: -len(x[1]))]
        (self.out / "index.html").write_text(
            f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><title>Мини-веб: все сайты</title>
<style>body{{font-family:sans-serif;max-width:900px;margin:24px auto}}small{{color:#888}}</style></head>
<body><h1>Мини-веб: все сайты</h1><p>Служебная страница организаторов. Сайтов: {len(self.w.sites)},
страниц: {len(self.w.pages)}.</p>{''.join(parts)}</body></html>""", encoding="utf-8")


def render(world: World, out: Path, seed: int) -> dict[str, int]:
    """Собрать мини-веб в папку out. Старая сборка в этой папке удаляется."""
    out = Path(out)
    if out.exists():
        if not (out / MARKER).exists():
            raise RuntimeError(f"{out} существует и это не сборка мини-веба — не трогаю")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / MARKER).write_text("сборка мини-веба\n")
    r = Renderer(world, out, seed)
    for site, path in sorted(world.pages):
        r.page(site, path)
    r.index()
    with Pool(os.cpu_count()) as pool:
        for _ in pool.imap_unordered(_run_job, r.jobs, chunksize=8):
            pass
    return {"сайтов": len(world.sites), "страниц": len(world.pages), "картинок": r.images, "фото людей": len(r.jobs)}


def _run_job(item: tuple[Path, tuple]) -> None:
    path, job = item
    if job[0] == "photo":
        _, scene, seed, front, back, sign, key, cam = job
        data = compose.photo(scene, random.Random(seed), front, back, sign=sign, back_big_first=key,
                             blur_back=0 if key else None, cam=cam)
    elif job[0] == "scene_avatar":
        _, scene, seed = job
        data = compose.scene_avatar(scene, random.Random(seed))
    else:
        _, look, outfit, seed, scene = job
        data = compose.portrait(look, outfit, random.Random(seed), scene)
    path.write_bytes(data)


# доля страниц с фото без улик, по роду сайта
NOISE_RATE = {"личный блог": 0.45, "ветклиника": 0.1, "новости": 0.3, "объявления": 0.1, "форум путешественников": 0.35,
              "клуб": 0.15, "афиша": 0.2, "вакансии": 0.4, "автосервис": 0.1, "сайт организации": 0.5, "фотостудия": 1.0,
              "родословная": 0.25, "конференция": 0.3, "выставка питомцев": 0.3, "аэропорт": 0.0}
CASUAL = ["park", "city_street", "street_cafe", "beach", "living_room", "kitchen", "garden", "bar_night", "mountain_trail",
          "lake_shore", "forest", "museum_gallery", "bike_path", "gym", "stadium_stands", "hotel_pool", "airport_gate"]
NOISE_SCENES = {
    "личный блог": CASUAL, "ветклиника": ["vet_clinic"], "автосервис": ["car_garage"],
    "новости": ["city_street", "park", "conference_hall", "train_platform", "street_cafe", "library", "stadium_stands"],
    "объявления": ["living_room", "kitchen", "garden", "car_garage"],
    "форум путешественников": ["beach", "mountain_trail", "airport_gate", "hotel_lobby", "hotel_pool", "hotel_restaurant",
                               "city_street", "street_cafe", "museum_gallery", "lake_shore"],
    "клуб": ["meeting_room", "park", "conference_hall", "bar_night", "living_room"],
    "афиша": ["party_hall", "conference_hall", "stadium_stands", "bar_night", "park", "museum_gallery", "dance_studio"],
    "сайт организации": ["office", "meeting_room", "party_hall", "expo_hall", "conference_hall"],
    "фотостудия": CASUAL, "родословная": ["living_room", "garden", "kitchen", "park"], "вакансии": ["office"],
    "конференция": ["conference_hall", "expo_hall"], "выставка питомцев": ["pet_show"], "вязание": ["living_room"],
    "доска почёта района": ["office", "conference_hall", "park"], "расписание электричек": ["train_platform"],
    "домашние заготовки": ["kitchen", "garden"], "школа танцев": ["dance_studio"], "грибные места": ["forest"],
    "настольные игры": ["living_room", "street_cafe", "bar_night"], "садоводство": ["garden"],
    "погода": ["park", "city_street", "lake_shore", "mountain_trail"], "рецепты": ["kitchen"],
    "велосипеды": ["bike_path", "park"], "рыбалка": ["lake_shore"], "краеведение": ["museum_gallery", "city_street"],
    "ремонт квартир": ["living_room", "kitchen"], "библиотека": ["library"], "аэропорт": ["airport_gate"],
}
# отели на фото без улик: ни одного из отелей сюжета
NOISE_HOTELS = ["HOTEL MAREVO", "GRAND LAZUR", "HOTEL SEVERNAYA", "PARK HOTEL OZERO", "HOTEL BRIZ", "VILLA SOLE",
                "HOTEL KOVCHEG", "HOTEL ALTAIR", "HOTEL MIRADOR", "PENSION EDELWEISS", "HOTEL CORAL BAY", "HOTEL NORD"]
SIGNS = {"street_cafe": ["КОФЕЙНЯ «ЗЁРНЫШКО»", "CAFÉ LUA", "ЧАЙНАЯ", "БЛИННАЯ", "PASTELARIA", "COFFEE & CO"],
         "city_street": ["ОПТИКА", "КНИГИ", "ЦВЕТЫ", "АПТЕКА", "ХЛЕБ", "ОБУВЬ", "SALON"],
         "train_platform": ["ОЗЁРНАЯ", "СОСНОВКА", "ЛИПОВЫЙ ЛОГ", "БЕРЁЗКИ", "ПЛАТФОРМА 47 КМ"],
         "beach": ["КВАС", "ICE CREAM", "SUCOS", "ПРОКАТ"], "bar_night": ["BAR", "PUB", "OPEN"],
         "stadium_stands": ["СПОРТ", "GOAL!", "ФИНАЛ"], "mountain_trail": ["ТРОПА 3", "VIEWPOINT"],
         "bike_path": ["12 KM", "ВЕЛО"], "any": ["ДОБРО ПОЖАЛОВАТЬ", "WELCOME", "OPEN", "2026"]}
