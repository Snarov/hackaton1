"""Разобрать скачанный мини-веб в связи: python tools/extract.py

Пишет data/facts.tsv (что — связь — с чем — дата — страница) и data/images.tsv
(картинки с родом, подписью и тем, кто упомянут рядом). Картинки здесь не читаются:
их читает агент и записывает прочитанное командой kb.py add.

Связи узнаются по устройству страниц: таблицы — по заголовкам столбцов, абзацы —
по тому, какие сущности стоят рядом (человек и рейс с датой — поездка, ник и телефон —
объявление, два человека и «свадьба» — супруги и т. д.).
"""

import html
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (FACTS, FLIGHT, IMAGES, MIRROR, NICK, PERSON_EN, PERSON_RU, PHONE, PLATE,  # noqa: E402
                    iso_date, key)

BLOCK = re.compile(r"<table>.*?</table>|<p>.*?</p>|<img [^>]*>|<h2>.*?</h2>|<ul>.*?</ul>", re.S)
TAG = re.compile(r"<[^>]+>")
EVENT = re.compile(r"[А-ЯЁA-Z][а-яёa-z-]+(?: [а-яёa-z-]+)? «[^»]+»")
QUOTED = re.compile(r"«([^»]+)»")
SPOUSE_WORDS = ("поженились", "свадьб", "Семейная съёмка", "супруг", "Супруги", "married",
                "wedding", "Family photo", "Married")
SIBLING_WORDS = ("брат", "сестр", "brother", "sister", "Родные", "Siblings")
HOME_WORDS = ("житель", "жительница", "Живу в городе", "resident of", "I've lived in")
CANCELLED = ("отменён", "cancelled")


def text(s: str) -> str:
    return html.unescape(TAG.sub(" ", s)).strip()


def pages():
    for f in sorted(MIRROR.rglob("index.html")):
        rel = f.parent.relative_to(MIRROR).as_posix()
        site, _, path = rel.partition("/")
        doc = f.read_text("utf-8", "replace")
        if "<header>" in doc and "<main>" in doc:  # стартовая страница мини-веба — не сайт
            yield site, "/" + path, doc


def parse(doc: str) -> tuple[str, str, list[tuple[str, str]]]:
    site_title = text(re.search(r"<header>(.*?)</header>", doc, re.S).group(1))
    h1 = text(re.search(r"<h1>(.*?)</h1>", doc, re.S).group(1))
    main = re.search(r"<main>(.*)</main>", doc, re.S).group(1)
    blocks = []
    for m in BLOCK.finditer(main):
        b = m.group(0)
        if b.startswith("<table>"):
            blocks.append(("table", b))
        elif b.startswith("<img"):
            blocks.append(("img", img_src(b)))
        elif b.startswith("<p>") and "<img" in b:
            blocks.append(("p", text(b)))
            blocks.append(("img", img_src(b)))
        elif b.startswith("<p>"):
            blocks.append(("p", text(b)))
    return site_title, h1, blocks


def rows_of(table: str) -> tuple[list[str], list[list[str]]]:
    trs = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    head = [text(c) for c in re.findall(r"<th>(.*?)</th>", trs[0], re.S)]
    rows = [[text(c) for c in re.findall(r"<td>(.*?)</td>", tr, re.S)] for tr in trs[1:]]
    return head, rows


def main() -> None:
    # страница разбирается один раз: (сайт, путь, шапка, заголовок, блоки)
    all_pages = [(site, path, *parse(doc)) for site, path, doc in pages()]
    # --- словари по устройству сайтов ---
    orgs, clubs, clinics, cities, pets = set(), set(), set(), set(), set()
    before_image: Counter = Counter()
    all_p: Counter = Counter()
    for site, path, st, h1, blocks in all_pages:
        for (k1, b1), (k2, _) in zip(blocks, blocks[1:] + [("", "")]):
            if k1 == "p":
                all_p[b1.split(" — ")[0]] += 1
                if k2 == "img":
                    before_image[b1.split(" — ")[0]] += 1
        if path in ("/sotrudniki", "/team"):
            orgs.add(st)
        if path in ("/chleny", "/members"):
            clubs.add(st)
        m = re.match(r"(?:Ветклиника «(.+)»|Vet clinic (.+))$", st)
        if m:
            clinics.add(m.group(1) or m.group(2))
        if " · " in st:
            cities.add(st.split(" · ")[1])
        for kind, b in blocks:
            if kind == "table":
                head, rows = rows_of(b)
                if head[:2] in (["Рейс", "Направление"], ["Flight", "Destination"]):
                    cities.update(r[1] for r in rows)
                if head[:2] in (["Кличка", "Владелец"], ["Name", "Owner"]):
                    pets.update(r[0] for r in rows)
            if kind == "p":
                for m in re.finditer(r"(?:Пациент|Patient): ([А-ЯЁA-Z][а-яёa-z]+)\.", b):
                    pets.add(m.group(1))
    # подписи-заглушки перед картинками («Фото из поездки.»): сам след — на картинке
    generic = {c for c, n in before_image.items() if n >= 10 and len(c) < 40 and n >= 0.9 * all_p[c]}
    city_keys = {key(c) for c in cities}
    org_keys = {key(o): o for o in orgs}
    clinic_keys = {key(c): c for c in clinics}
    club_keys = {key(c) for c in clubs}
    # в кавычках бывают и организации («Коллеги из «Кронтрейд»»), и клиники — это не мероприятия
    not_events = set(org_keys) | set(clinic_keys) | {key(c.split("«")[-1].rstrip("»")) for c in clubs if "«" in c}

    facts: list[tuple] = []
    imgs: list[tuple] = []

    def add(rel, a, b, date, page, raw_a=None, raw_b=None, src="текст"):
        facts.append((rel, a, b, date or "", page, raw_a or a, raw_b or b, src))

    def persons_in(s: str) -> list[str]:
        spans = [m.span() for m in EVENT.finditer(s)]
        found = [m.group(0) for rx in (PERSON_RU, PERSON_EN) for m in rx.finditer(s)
                 if not any(a < m.end() and m.start() < b for a, b in spans)]
        out = []
        for p in found:
            k = key(p)
            if k in city_keys or k in org_keys or k in club_keys or any(k in key(e) for e in EVENT.findall(s)):
                continue
            if p.split()[0] in ("Среди", "Among", "Спасибо", "Thanks", "Reminder", "Coming", "Мероприятие", "Анонс"):
                continue
            out.append(p)
        return out

    org_names = set(orgs)
    pet_names = set(pets)
    city_rx = re.compile(r"(?<![\w-])(" + "|".join(sorted(map(re.escape, cities), key=len, reverse=True)) + r")(?![\w-])")
    clinic_rx = re.compile(r"(?<![\w-])(" + "|".join(sorted(map(re.escape, clinics), key=len, reverse=True))
                           + r")(?![\w-])") if clinics else None

    def orgs_in(s: str) -> list[str]:
        # названия организаций — одно слово: в кавычках по-русски или без них по-английски
        out = [q for q in QUOTED.findall(s) if key(q) in org_keys]
        out += [w for w in re.findall(r"[\w-]+", s) if w in org_names and w not in out]
        return out

    def city_in(s: str) -> list[str]:
        return list(dict.fromkeys(city_rx.findall(s)))

    for site, path, st, h1, blocks in all_pages:
        page = site + path
        board_day = iso_date(h1) if path.startswith("/tablo/") else None
        page_date = next((d for d in [iso_date(h1)] + [iso_date(x) for k, x in blocks if k == "p"] if d), "")
        caption = ""
        for i, (kind, b) in enumerate(blocks):
            if kind == "table":
                head, rows = rows_of(b)
                h = [x.lower() for x in head]
                if h == ["name", "position", "no."]:  # состав футбольного клуба
                    for r in rows:
                        add("игрок клуба", r[0], st, None, page, src="таблица")
                elif h[:2] in (["имя", "должность"], ["name", "position"]):
                    for r in rows:
                        add("сотрудник", r[0], st, None, page, src="таблица")
                elif h[:2] in (["имя", "телефон"], ["name", "phone"]):
                    for r in rows:
                        if PHONE.fullmatch(r[1]):
                            add("телефон", r[0], r[1], None, page, src="таблица")
                elif h[:2] in (["рейс", "направление"], ["flight", "destination"]):
                    for r in rows:
                        add("рейс в город", f"{r[0]}|{board_day}", r[1], board_day, page, raw_a=r[0], src="таблица")
                        if r[3].lower() in CANCELLED:
                            add("отменён", f"{r[0]}|{board_day}", "отменён", board_day, page, raw_a=r[0], src="таблица")
                elif h in (["участник", "мероприятие"], ["participant", "event"]):
                    for r in rows:
                        add("участник", r[0], r[1], None, page, src="таблица")
                elif h[:2] in (["кличка", "владелец"], ["name", "owner"]):
                    for r in rows:
                        add("хозяин питомца", r[1], r[0], None, page, src="таблица")
                elif h in (["поле", "значение"], ["field", "value"]):
                    d = {r[0].lower(): r[1] for r in rows}
                    who = d.get("имя") or d.get("name")
                    ph, org, town = (d.get("телефон") or d.get("phone"), d.get("место работы") or d.get("workplace"),
                                     d.get("город") or d.get("town"))
                    if who and ph and ph != "—":
                        add("телефон", who, ph, None, page, src="таблица")
                    if who and org and org != "—":
                        add("сотрудник", who, org, None, page, src="таблица")
                    if who and town:
                        add("живёт в городе", who, town, None, page, src="таблица")
                elif h in (["участник", "место работы", "мероприятие"], ["participant", "workplace", "event"]):
                    for r in rows:
                        add("участник", r[0], r[2], None, page, src="таблица")
                        if r[1] != "—":
                            add("сотрудник", r[0], r[1], None, page, src="таблица")
                continue
            if kind == "img":
                cls = image_class(site, path, b, caption, generic, h1)
                # подпись-заглушка с именем («Фото к посту. — ник») называет хозяина картинки;
                # без имени хозяин неизвестен, и предыдущий абзац — лишь слабая догадка
                prev = blocks[i - 1][1] if i and blocks[i - 1][0] == "p" else ""
                tail = prev.partition(" — ")[2].strip() if prev.split(" — ")[0] in generic else ""
                if cls != "телефон" and tail:
                    who = [tail]
                else:
                    near = " ".join(x for k, x in blocks[max(0, i - 2): i] if k == "p")
                    who = persons_in(near) + [m.group(1) for m in [NICK.match(near)] if m]
                if not who and person_title(h1):  # профиль и записи в соцсети, страница спортсмена
                    who = [h1]
                imgs.append((page, b, cls, caption, "; ".join(who), page_date))
                caption = ""
                continue
            # абзац
            s = b
            caption = s
            # страницы сюжетного кейса: руководство, профили, тренировки, отели
            m = re.match(r"(?:Генеральный директор — |Chief executive officer: )(.+?)\.$", s)
            if m:
                add("директор", m.group(1), st, None, page)
            m = re.match(r"(?:Город|City): (.+)$", s)
            if m and person_title(h1):
                add("живёт в городе", h1, m.group(1), None, page)
            m = re.match(r"(?:Footballer|Футболист), (.+)$", s)
            if m and person_title(h1):
                add("игрок клуба", h1, m.group(1), None, page)
            m = re.match(r"(.+?) · ([\d.]+) km · (.+)$", s)
            if m:
                add("тренировка", m.group(1), page, iso_date(m.group(3)), page)
            m = re.match(r"(.+?) is a comfortable hotel in (.+)\.$", s)
            if m:
                add("отель в городе", m.group(1), m.group(2), None, page)
            date = iso_date(s)
            phones, plates, flights = PHONE.findall(s), PLATE.findall(s), FLIGHT.findall(s)
            nick = NICK.match(s)
            people = persons_in(s)
            events = EVENT.findall(s)
            events = [e for e in events if key(QUOTED.search(e).group(1)) not in not_events
                      and key(e) not in club_keys and not e.startswith(("Ветклиника", "Vet clinic"))]
            os_ = orgs_in(s)
            cl = clinic_rx.findall(s) if clinic_rx else []
            ps = list(dict.fromkeys(w for w in re.findall(r"[\w-]+", s) if w in pet_names))
            cs = city_in(s)
            if nick and phones:
                add("указал телефон", nick.group(1), phones[0], None, page)
            if nick and plates:
                add("владелец машины", nick.group(1), plates[0], None, page)
            if nick and flights and date:
                add("пассажир", nick.group(1), f"{flights[0]}|{date}", date, page, raw_b=flights[0])
            if people:
                p0 = people[-1] if s.rstrip().split("—")[-1].strip() in people else people[0]
                if phones and not nick:
                    add("телефон", p0, phones[0], None, page)
                if plates and not nick:
                    add("владелец машины", p0, plates[0], None, page)
                if flights and date and not nick:
                    add("пассажир", p0, f"{flights[0]}|{date}", date, page, raw_b=flights[0])
                for o in os_:
                    add("сотрудник", p0, o, None, page)
                for pet in ps:
                    if pet not in p0:
                        add("хозяин питомца", p0, pet, None, page)
                for e in events:
                    add("участник", p0, e, None, page)
                if cs and any(wd in s for wd in HOME_WORDS):
                    add("живёт в городе", p0, cs[0], None, page)
                if len(people) >= 2:
                    a, b2 = people[0], people[1]
                    if any(wd in s for wd in SIBLING_WORDS):
                        add("брат или сестра", a, b2, None, page)
                    elif any(wd in s for wd in SPOUSE_WORDS):
                        add("супруг", a, b2, None, page)
            if flights and cs and not people and not nick:
                add("рейс в город", f"{flights[0]}|{date or ''}", cs[0], date, page, raw_a=flights[0])
            if events and cs and not people:
                add("мероприятие в городе", events[0], cs[0], None, page)
            if cl and ps and not people:
                add("пациент клиники", ps[0], cl[0], None, page)

    FACTS.parent.mkdir(parents=True, exist_ok=True)
    with open(FACTS, "w", encoding="utf-8") as f:
        f.write("связь\tчто\tс чем\tдата\tстраница\tкак написано (что)\tкак написано (с чем)\tоткуда\n")
        for row in facts:
            f.write("\t".join(row) + "\n")
    with open(IMAGES, "w", encoding="utf-8") as f:
        f.write("страница\tкартинка\tрод\tподпись\tкто рядом\tдата\n")
        for row in imgs:
            f.write("\t".join(x.replace("\t", " ").replace("\n", " ") for x in row) + "\n")
    print(f"Страниц {len(all_pages)}, связей {len(facts)}, картинок {len(imgs)}")
    print("Связи:", dict(Counter(r[0] for r in facts)))
    print("Картинки:", dict(Counter(r[2] for r in imgs)))


def person_title(h1: str) -> bool:
    """Заголовок страницы — имя человека: так устроены профили в соцсети и трекере."""
    return bool(re.fullmatch(r"[А-ЯЁA-Z][а-яёa-z]+ [А-ЯЁA-Z][а-яёa-z-]+", h1))


_sizes: dict = {}


def img_src(tag: str) -> str:
    """Адрес картинки; размер берётся из width и height в разметке — картинку качать не нужно."""
    src = re.search(r'src="([^"]+)"', tag).group(1)
    w, h = re.search(r'width="(\d+)"', tag), re.search(r'height="(\d+)"', tag)
    if w and h:
        _sizes[src] = (int(w.group(1)), int(h.group(1)))
    return src


def image_size(src: str) -> tuple[int, int]:
    if src not in _sizes:
        f = MIRROR / src.lstrip("/")
        if not f.exists():
            return (0, 0)
        from PIL import Image
        with Image.open(f) as im:
            _sizes[src] = im.size
    return _sizes[src]


def image_class(site: str, path: str, src: str, caption: str, generic: set[str], h1: str = "") -> str:
    """Род картинки по месту на странице: что на ней, видно по устройству сайта."""
    if re.fullmatch(r"/id\d+", path) or path.startswith("/athlete/"):
        return "аватар"
    if path.startswith("/activity/"):
        return "карта тренировки"
    if h1.startswith(("Слив", "Leak")):
        return "слив гостей"
    if src.endswith(".jpg") and image_size(src) in ((900, 600), (320, 320)):  # снимки 900×600, портреты 320×320
        return "фото людей"
    if src.endswith(".png"):
        return "телефон"
    if path.startswith("/tablo/"):
        return "табло"
    if path in ("/chleny", "/members"):
        return "список членов клуба"
    if path.startswith("/rezultaty/") or (path.endswith("/itogi") and path.startswith("/sobytie/")):
        return "итоги мероприятия"
    if path.startswith("/itogi/"):
        return "итоги выставки питомцев"
    if path.startswith("/semia/"):
        return "семейное древо"
    if path.startswith("/uchastniki/"):
        return "бейдж"
    if path in ("/kontakty", "/contacts") or path.startswith("/rezume/"):
        return "визитка"
    if path.startswith("/sobytie/"):
        return "афиша"
    if caption.split(" — ")[0] in generic:
        return "машина с номером" if " — " in caption else "посадочный талон"
    return "фото"


if __name__ == "__main__":
    main()
