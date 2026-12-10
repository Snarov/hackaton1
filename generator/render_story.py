"""Страницы сюжетного кейса: соцсети, трекеры, теневые форумы, файлообменник, отели, футбольные клубы
и страницы «БагоКорпа». Тексты здесь свои, без заготовок: имена подставляются как есть.

Что показать на странице, заранее записал story.py в w.media[сайт + путь]: списки людей, архивы по
дням, записи профиля, темы раздела. Большие сайты — глубокие: на главной только ссылки на списки,
в профиле — пять свежих записей, остальное на страницах «раньше».
"""

import html
from collections import defaultdict

from . import photos
from .texts import date_text

BIG_SITES = {"соцсеть", "трекер тренировок", "теневой форум", "файлообменник"}
STORY_KINDS = BIG_SITES | {"отель", "футбольный клуб"}
STORY_RELATIONS = {"директор организации", "на снимке", "супруга на снимке", "коллега на снимке", "на заднем плане",
                   "аватар", "тренировка", "гость отеля", "игрок клуба", "отель в городе", "адрес отеля",
                   "замужем за", "код в системе бронирования", "ссылка на полную выгрузку"}
FRONT = ("на снимке", "супруга на снимке", "коллега на снимке")

# подписи к записям общие для всех видов: по подписи вид записи не узнать
CAPTIONS = {"ru": ["Наконец-то на месте!", "Доброе утро!", "Хороший день.", "Вот так.", "Без слов.", "Отличные выходные.",
                   "Скоро вернусь.", "Начинаем день.", "Наконец-то отпуск.", "Погода радует.", "Новые впечатления.",
                   "Кофе и планы.", "Просто хороший момент.", "Делюсь.", "Было здорово."],
            "en": ["Finally here!", "Good morning!", "Nice day.", "Like this.", "No words.", "Great weekend.",
                   "Back soon.", "Starting the day.", "Holidays at last.", "Lovely weather.", "New impressions.",
                   "Coffee and plans.", "Just a good moment.", "Sharing.", "That was fun."]}
STATUS = {"ru": ["Кто-нибудь знает хорошего мастера по ремонту стиральных машин?", "Третий день дождь, сижу дома.",
                 "Отличная книга, всем советую.", "Пробки сегодня просто ужас.", "Купили новый диван!",
                 "Ищу попутчиков на выходные.", "Соседи опять сверлят с утра.", "Отчёт сдан, можно выдохнуть.",
                 "Кот разбил вазу. Злиться невозможно.", "Теперь хожу в бассейн, посмотрим, надолго ли.",
                 "Кто идёт в субботу на концерт?", "Варенье из крыжовника готово.", "Поздравляю всех с праздником!",
                 "Опять без зонта.", "Наконец-то починили лифт.", "Посоветуйте сериал на вечер.",
                 "Новый рецепт пирога удался.", "Спасибо всем за поздравления!", "Работаю из дома, красота.",
                 "Снова дома после командировки.", "Снова учу английский.", "Где купить хорошие кроссовки?"],
          "en": ["Does anyone know a good plumber?", "Rain for the third day in a row.", "Finished a great book.",
                 "Traffic is terrible today.", "We bought a new sofa!", "Looking for company for the weekend.",
                 "The neighbours are drilling again.", "Report submitted, time to relax.", "The cat broke a vase.",
                 "Joined the swimming pool, let's see how long it lasts.", "Who's going to the concert on Saturday?",
                 "Made jam today.", "Happy holidays, everyone!", "Forgot my umbrella again.", "The lift works again!",
                 "Any series to recommend?", "New pie recipe worked out.", "Thanks everyone for the wishes!",
                 "Working from home today.", "Back from a business trip.", "Learning Spanish again.",
                 "Where to buy good running shoes?"]}
SPORT_RU = {"Morning run": "Утренняя пробежка", "Run": "Пробежка", "Evening run": "Вечерняя пробежка", "Ride": "Велозаезд"}
L = {"ru": {"people": "Люди", "days": "Архив по дням", "older": "Раньше", "next": "Дальше", "posts": "Записи",
            "city": "Город: ", "husband": "Муж: ", "wife": "Жена: ", "sections": "Разделы", "profile": "Профиль"},
     "en": {"people": "People", "days": "Archive by day", "older": "Older", "next": "Next", "posts": "Posts",
            "city": "City: ", "husband": "Husband: ", "wife": "Wife: ", "sections": "Sections", "profile": "Profile"}}


def _p(text: str) -> str:
    return f"<p>{html.escape(text)}</p>"


def _a(site: str, path: str, text: str) -> str:
    return f'<a href="/{site}{path}/">{html.escape(text)}</a>'


def _ul(site: str, items) -> str:
    return "<ul>" + "".join(f"<li>{_a(site, p, t)}</li>" for p, t in items) + "</ul>"


class StoryPages:
    def __init__(self, r):
        self.r, self.w = r, r.w
        self.shots: dict[str, tuple] = {}     # снимок -> задание: один кадр на всех страницах, где он есть

    def spec(self, site: str, path: str) -> dict:
        v = self.w.media.get(site + path)
        return v if isinstance(v, dict) else {}

    def person_shot(self, site: str, lang: str, traces, key: str, copy: bool = False) -> str:
        """Снимок по описанию сюжета: кто спереди, кто на заднем плане, вывеска. Копия — тот же кадр,
        но обработанный заново: другой файл."""
        info = self.w.media[key]
        if key not in self.shots:
            front = [self.w.entity(t.subject) for t in traces if t.object == key and t.relation in FRONT]
            back = [self.w.entity(t.subject) for t in traces if t.object == key and t.relation == "на заднем плане"]
            extras = 0.0 if info.get("extras") is False else 0.5
            self.shots[key] = self.r.photo_job(info["scene"], front, back, info.get("sign"), extras, bool(back))
        job = self.shots[key]
        if copy:
            job = job[:-1] + (self.r.rng.randrange(1 << 30),)
        return self.r.job(site, lang, job)

    def avatar(self, site: str, lang: str, t) -> str:
        info = self.w.media[t.object]
        if info.get("face", True):
            return self.r.portrait(site, lang, self.w.entity(t.subject), info.get("scene"))
        return self.r.scene_avatar(site, lang, info.get("scene") or "park")

    def root(self, site: str, kind: str, lang: str, traces) -> list[str] | None:
        """Главная сайта. У больших сайтов — только ссылки на списки: тысячи записей лежат глубже."""
        l_ = L[lang]
        if kind == "отель":
            t = next(t for t in traces if t.relation == "отель в городе")
            name = t.subject.partition('#')[0]
            return [_p(f"{name} is a comfortable hotel in {t.object.partition('#')[0]}."),
                    _p("Free Wi-Fi, breakfast included, 24-hour front desk."),
                    self.r.photo(site, lang, "hotel_lobby", sign=name.upper())]
        if kind == "соцсеть":
            return [_p("Делитесь новостями с друзьями и соседями." if lang == "ru" else "Share news with friends and neighbours."),
                    _ul(site, [("/lyudi", l_["people"]), ("/den", l_["days"])])]
        if kind == "трекер тренировок":
            return [_p("Log your runs and rides."), _ul(site, [("/athletes", "Athletes"), ("/days", "Activities by day")])]
        if kind == "теневой форум":
            return [_p("Только для своих. Правила читать обязательно."), _ul(site, [("/razdely", l_["sections"])])]
        if kind == "файлообменник":
            return [_p("Upload a file and share it by link. Files are not listed anywhere."),
                    _p("Links look like dropbin.example/f/xxxxxxx.")]
        return None

    def blocks(self, site: str, path: str, kind: str, lang: str, traces) -> tuple[str, list[str]]:
        w, r, rng = self.w, self.r, self.r.rng
        out: list[str] = []
        title = w.titles.get(site, site)
        rel = defaultdict(list)
        for t in traces:
            rel[t.relation].append(t)
        spec = self.spec(site, path)
        typ = spec.get("type")
        l_ = L[lang]

        def more(nxt, label=None) -> None:
            if nxt:
                out.append(f"<p>{_a(site, nxt, label or l_['next'])}</p>")

        if typ == "index":
            title = l_["people"] if kind == "соцсеть" else "Athletes"
            out.append(_ul(site, spec["items"]))
            more(spec.get("next"))
            return title, out
        if typ == "calendar":
            title = l_["days"] if kind == "соцсеть" else "Activities by day"
            out.append(_ul(site, [(f"{spec['base']}/{d}", date_text(d, lang)) for d in spec["days"]]))
            return title, out
        if typ == "day":
            title = date_text(spec["date"], lang)
            out.append(_ul(site, spec["items"]))
            more(spec.get("next"))
            return title, out
        if typ == "older":
            owner = next((t for t in r.on_page[(site, spec["owner"])] if t.relation == "аватар"), None)
            title = owner.subject.partition("#")[0] if owner else title
            out.append(_ul(site, [(p, self.item_title(site, p, lang)) for p in spec["posts"]]))
            more(spec.get("next"), l_["older"])
            out.append(f"<p>{_a(site, spec['owner'], l_['profile'])}</p>")
            return title, out

        if rel["директор организации"]:
            t = rel["директор организации"][0]
            title = "Руководство" if lang == "ru" else "Management"
            out.append(_p(f"Генеральный директор — {t.subject.partition('#')[0]}." if lang == "ru"
                          else f"Chief executive officer: {t.subject.partition('#')[0]}."))
            out += r.boring("сайт организации", lang, 2)
            return title, out

        shots = sorted({t.object for t in traces if t.relation in FRONT + ("на заднем плане",)})
        if kind == "сайт организации":
            title = "Новости" if lang == "ru" else "News"
            for key in shots:
                info = w.media[key]
                named = [t.subject.partition("#")[0] for t in rel["на снимке"] if t.object == key]
                who = named[0] if named else ""
                out.append(_p(date_text(info["date"], lang)))
                if info["caption"] == "корпоратив":
                    cap = f"Праздник в честь десятилетия компании. Генеральный директор {who} с супругой." if lang == "ru" \
                        else f"Our tenth anniversary party. CEO {who} with his wife."
                else:
                    cap = f"Генеральный директор {who} и руководитель отдела продаж на отраслевой выставке." if lang == "ru" \
                        else f"Our CEO {who} and the head of sales at the industry fair."
                out.append(_p(cap))
                out.append(self.person_shot(site, lang, traces, key))
            if not shots:
                out += r.boring("сайт организации", lang, 3)
            return title, out

        if kind == "соцсеть":
            me = next((t for t in rel["аватар"]), None)
            if me:  # профиль
                title = me.subject.partition("#")[0]
                out.append(self.avatar(site, lang, me))
                for t in rel["живёт в городе"]:
                    out.append(_p(l_["city"] + t.object.partition("#")[0]))
                female = w.faces[w.entity(me.subject)].female
                for t in rel["замужем за"]:
                    out.append(_p((l_["husband"] if female else l_["wife"]) + t.object.partition("#")[0] + " ❤"))
                if spec.get("posts"):
                    out.append(f"<h2>{l_['posts']}</h2>" + _ul(site, [(p, self.item_title(site, p, lang)) for p in spec["posts"]]))
                more(spec.get("older"), l_["older"])
                return title, out
            owner = spec.get("owner", path.rsplit("/", 1)[0])
            name = next((t.subject.partition("#")[0] for t in r.on_page[(site, owner)] if t.relation == "аватар"), "")
            title = name
            out.append(_p(date_text(spec.get("date", "2026-01-01"), lang)))
            what = spec.get("kind")
            out.append(_p(rng.choice(STATUS[lang] if what == "текст" else CAPTIONS[lang])))
            for t in rel["пассажир рейса"]:
                blk = r.trace_block(site, kind, lang, t)
                out.append(blk[blk.find("<img"):] if "<img" in blk else blk)
            if spec.get("shot"):
                out.append(self.person_shot(site, lang, traces, spec["shot"], copy=bool(spec.get("copy"))))
            if what == "пейзаж":
                out.append(r.photo(site, lang, spec["scene"], extras=0.3))
            out.append(f"<p>{_a(site, owner, name)}</p>")
            return title, out

        if kind == "трекер тренировок":
            me = next((t for t in rel["аватар"]), None)
            if me:
                title = me.subject.partition("#")[0]
                out.append(self.avatar(site, lang, me))
                for t in rel["живёт в городе"]:
                    out.append(_p("City: " + t.object.partition("#")[0]))
                for t in rel["игрок клуба"]:
                    out.append(_p(f"Footballer, {t.object.partition('#')[0]}"))
                if spec.get("acts"):
                    out.append("<h2>Activities</h2>" + _ul(site, [(p, self.item_title(site, p, lang)) for p in spec["acts"]]))
                more(spec.get("older"), "Older")
                return title, out
            t = rel["тренировка"][0]
            info = w.media[t.object]
            title = self.item_title(site, path, lang)
            out.append(_p(f"{t.subject.partition('#')[0]} · {info['km']} km · {date_text(info['date'], lang)}"))
            places = [(pl, rng.uniform(0.08, 0.7), rng.uniform(0.1, 0.9)) for pl in info["places"]]
            out.append(r.image(site, photos.route_map(f"{info['sport']} · {info['km']} km", places, 0, rng), lang))
            out.append(f"<p>{_a(site, info['athlete'], t.subject.partition('#')[0])}</p>")
            return title, out

        if kind == "теневой форум":
            if typ == "sections":
                title = l_["sections"]
                out.append(_ul(site, spec["items"]))
            elif typ == "section":
                title = spec["title"]
                out.append(_ul(site, [(p, f"{t_} · {date_text(d, lang)}") for p, t_, d in spec["items"]]))
                more(spec.get("next"))
            elif typ == "thread":
                title = spec["title"]
                out.append(_p(date_text(spec["date"], lang)))
                out.append(_p(rng.choice(["Образец выгрузки, имена прикрыл. Полная — по ссылке на картинке.",
                                          "Кусок для проверки. Остальное по ссылке, пока живая.",
                                          "Свежак. Полный файл по ссылке на скрине."])))
                s_ = w.media[spec["sample"]]
                out.append(r.image(site, photos.leak_screenshot(
                    f"export :: {s_['code']} :: 2026-{s_['month']:02d} :: sample", s_["head"], s_["rows"], rng,
                    s_["style"], footer=f"full: {s_['link']}"), lang))
            return title, out

        if kind == "файлообменник":
            info = w.media[spec["leak"]]
            title = spec["name"]
            rows = [r_[1:] if len(r_) == 5 else r_ for r_ in info["rows"]]
            out.append(_p(f"Uploaded anonymously · {len(rows)} rows"))
            out.append(r.image(site, photos.leak_screenshot(
                f"export :: {info['code']} :: 2026-{info['month']:02d}", info["head"], rows, rng, info["style"]), lang))
            return title, out

        if kind == "отель":
            if path == "/restaurant":
                title = "Restaurant"
                out.append(_p("Breakfast is served daily from 6:30 to 10:30."))
                out.append(r.photo(site, lang, "hotel_restaurant", sign=f"{w.titles[site].upper()} · BREAKFAST"))
            elif path == "/rooms":
                title = "Rooms"
                out += [_p(x) for x in rng.sample(["All rooms have air conditioning and a safe.",
                                                   "Twin and double rooms available.", "Late check-out on request.",
                                                   "Rooms on the upper floors have a city view."], 3)]
            elif path == "/contacts":
                title = "Contacts"
                for t in rel["адрес отеля"]:
                    out.append(_p(f"Address: {t.object.partition('#')[0]}"))
                out.append(_p(f"Phone: +{rng.randint(10, 99)} {rng.randint(10, 99)} {rng.randint(2000, 9999)}-{rng.randint(1000, 9999)}"))
                for t in rel["код в системе бронирования"]:
                    out.append(r.image(site, photos.booking_card(t.subject.partition("#")[0], t.object, rng), lang))
            return title, out

        if kind == "футбольный клуб":
            title = "Squad"
            rows = [[t.subject.partition("#")[0], rng.choice(photos_positions()), str(i)]
                    for i, t in enumerate(rel["игрок клуба"], 1)]
            out.append(r.table(["Name", "Position", "No."], rows))
            return title, out

        return title, r.boring(kind, lang, 2)

    def item_title(self, site: str, path: str, lang: str) -> str:
        """Как запись выглядит в списке: у записи соцсети — дата, у тренировки — вид, иногда место, и дата."""
        spec = self.spec(site, path)
        if spec.get("type") == "activity":
            sport = spec["sport"] if lang == "en" else SPORT_RU[spec["sport"]]
            where = f" — {spec['label']}" if spec.get("titled") else ""
            return f"{sport}{where}, {date_text(spec['date'], lang)}"
        return date_text(spec.get("date", "2026-01-01"), lang)


def photos_positions():
    from .story import POSITIONS
    return POSITIONS
