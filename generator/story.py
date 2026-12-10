"""Сюжетный кейс «Кто любовник жены директора „БагоКорпа“?» (ОВ-13).

Сюжет вписывается в уже собранный мир последним шагом и берёт свои случайные числа из своего
генератора, поэтому остальной мир и его кейсы не меняются.

Устройство — как с паролем (решение пользователя 10 декабря 2026 года): каждый следующий шаг
адресуется ключом, который виден на картинке или в дате предыдущего шага. Без ключа остаётся
перебирать большой стог. Сюжетные сайты большие и глубокие: три соцсети, два трекера, два
теневых форума и файлообменник; на главных только свежее, остальное — в архивах по дням и на
страницах «раньше».

Цепочка глазами участника:
1. директор — на сайте «БагоКорпа»; там же фото с корпоратива «директор с супругой» и его дата;
2. её профиль — в архиве соцсетей за день корпоратива: в тот вечер она выложила снимок из того же
   зала. Аватар у неё не лицо: перебором аватаров её не найти, найдётся только фейк;
3. поездка — талон в её записях, город — по табло на дату рейса; отель — по вывеске;
4. код отеля в системе бронирования — только на картинке на странице контактов отеля;
5. тема слива на теневом форуме названа этим кодом и месяцем. В теме — образец выгрузки, на нём
   ссылка на полную выгрузку на файлообменнике; на эту страницу не ведёт ни одна ссылка;
6. в полной выгрузке — её номер и маска второго гостя;
7. трекеры: архив по дням её поездки — кто стартовал от её отеля (на карте название или адрес);
8. соцсети: архив по дням её поездки — фото завтрака в её отеле, он на заднем плане.

Любые два доказательства из трёх (маска, пробежка, завтрак) оставляют двоих, все три — одного.
По датам выгрузки он привязан к её номеру: в день, когда он за завтраком, под маску в отеле
записан только её номер. Дешёвые пути ведут к ложным следам.
"""

import random
import re
import string
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .figures import HAIR_GROUP, SKIN_GROUP, Look, assign_looks, random_look
from .photos import mask
from .world import Trace, World

TEXT, IMAGE = "текст", "картинка"
DIRECTOR = "директор организации"
ON_PHOTO = "на снимке"
SPOUSE_ON_PHOTO = "супруга на снимке"
COLLEAGUE_ON_PHOTO = "коллега на снимке"
BACKGROUND = "на заднем плане"
AVATAR = "аватар"
TRAINED = "тренировка"
GUEST = "гость отеля"
PLAYER = "игрок клуба"
HOTEL_IN = "отель в городе"
EMPLOYEE, PASSENGER, HOME = "сотрудник организации", "пассажир рейса", "живёт в городе"
ADDRESS = "адрес отеля"
MARRIED = "замужем за"                  # строка «Муж:» или «Жена:» в профиле
CODE = "код в системе бронирования"     # только на картинке на сайте отеля
LINK = "ссылка на полную выгрузку"      # только на картинке-образце в теме форума

ORG = "БагоКорп"
ORG_EN = "BugoCorp"
CITY = "Сан-Паулу"
HOTELS = ["Hotel Tucano Dourado", "Hotel Jacaranda Plaza", "Pousada Ceu de Anil", "Hotel Ipe Roxo",
          "Hotel Aurora Paulista", "Hotel Bem-te-vi", "Hotel Sabia Palace", "Residencial Brisa Alta"]
# отели в других городах рейсов: их сливы — стог, в котором ищут нужную тему
OTHER_PER_CITY = 3
OTHER_CITIES = 11
HOTEL_KIND = ["Hotel", "Hotel", "Suites", "Inn", "Residence"]
HOTEL_A = ["Aurora", "Atlas", "Mirante", "Corvo", "Ventura", "Lumen", "Solar", "Marina", "Castelo", "Nordic", "Amber",
           "Cedar", "Harbor", "Linden", "Opal", "Quartz", "Riviera", "Sable", "Topaz", "Vela", "Orion", "Coral"]
HOTEL_B = ["Plaza", "Garden", "Central", "View", "Park", "Court", "House", "Palace", "Point", "Square"]
STREETS_OTHER = ["Harbour Street", "Old Mill Road", "Linden Avenue", "Station Square", "Market Lane", "Bridge Street",
                 "Garden Row", "Hill Road", "Castle Street", "Lake Drive"]
PLACES = ["Parque das Garcas", "Praca do Relogio Velho", "Mercado da Lapa Nova", "Estadio Vila Serena",
          "Lago do Ingazeiro", "Pista do Morro Verde", "Viaduto das Flores", "Ciclovia do Canal"]
# места пробежек в других городах: на картах подписаны так
GENERIC_PLACES = ["City Park", "Riverside Path", "Old Bridge", "Stadium Loop", "Lake Trail", "Hill Steps",
                  "Market Square", "Railway Bridge", "Botanical Garden", "North Embankment"]
STREETS = ["das Acacias", "do Bosque Alto", "dos Ipes", "Sete Lagoas Novas", "Morro do Sabia", "Jacaranda Velho",
           "das Bromelias", "Pedra Lisa"]
CLUBS = ["Atletico Vila Serena", "EC Morro Verde", "Clube Ipe Amarelo"]
POSITIONS = ["goalkeeper", "defender", "defender", "midfielder", "midfielder", "forward"]
PT_MALE = ["Rafael", "Thiago", "Bruno", "Diego", "Lucas", "Mateus", "Gustavo", "Felipe", "Rodrigo", "Caio",
           "Vinicius", "Leandro", "Marcelo", "Renato", "Otavio", "Joao", "Paulo", "Andre", "Fabio", "Danilo",
           "Ramiro", "Sergio", "Murilo", "Heitor", "Davi", "Igor", "Ruan", "Tales"]
PT_FEMALE = ["Ana", "Beatriz", "Camila", "Fernanda", "Juliana", "Larissa", "Mariana", "Renata", "Tatiane",
             "Leticia", "Gabriela", "Patricia", "Bianca", "Luana", "Priscila"]
PT_SURNAMES = ["Souza", "Sousa", "Serra", "Silva", "Sales", "Oliveira", "Pereira", "Almeida", "Carvalho",
               "Ribeiro", "Costa", "Rocha", "Moraes", "Teixeira", "Barbosa", "Cardoso", "Nogueira", "Pinheiro",
               "Mendes", "Freitas", "Machado", "Correia", "Batista", "Vieira", "Lacerda", "Peixoto", "Siqueira",
               "Bezerra", "Fontes", "Amaral", "Coutinho", "Brandao", "Sampaio", "Toledo", "Seixas", "Soares"]
SOCIALS = [("druzia-riadom", "Друзья рядом", "Friends nearby"), ("okoshko", "Окошко", "Okoshko"),
           ("krug-druzei", "Круг друзей", "Circle of friends")]
TRACKERS = [("stridelog", "StrideLog"), ("pacenotes", "PaceNotes")]
FORUMS = [("podval", "Подвал", "Basement"), ("chernyi-khod", "Чёрный ход", "Back door")]
DROPBIN = "dropbin"
# разделы форумов: в «Отелях» — выгрузки гостей, в остальных — выгрузки клиентов: тот же вид, другой стог
SECTIONS = [("oteli", "Отели"), ("magaziny", "Магазины"), ("fitnes", "Фитнес"), ("kliniki", "Клиники"),
            ("raznoe", "Разное")]
GUEST_HEAD = ("GUEST", "ROOM", "CHECK-IN", "CHECK-OUT")
JUNK_HEAD = {"magaziny": ("CUSTOMER", "CARD", "FIRST BUY", "LAST BUY"), "fitnes": ("MEMBER", "PASS", "SINCE", "UNTIL"),
             "kliniki": ("PATIENT", "FILE", "FIRST VISIT", "LAST VISIT"), "raznoe": ("NAME", "ID", "CREATED", "UPDATED")}
MONTHS_RU = ["январь", "февраль", "март", "апрель", "май", "июнь"]
# на снимках обычных записей бывают лобби и рестораны чужих отелей: вывеска отеля сама ничего не значит
NOISE_HOTEL_SIGNS = ["HOTEL MAREVO", "GRAND LAZUR", "HOTEL SEVERNAYA", "PARK HOTEL OZERO", "HOTEL BRIZ", "VILLA SOLE"]
# сайты сюжета входят в число сайтов мира
STORY_SITES = (len(HOTELS) + OTHER_PER_CITY * OTHER_CITIES + len(CLUBS) + len(SOCIALS) + len(TRACKERS) + len(FORUMS)
               + 2)
STORY_MIN_SITES = 1000
# обычные снимки в соцсетях: без отелей, чтобы не путать с сюжетом
CASUAL = ["park", "city_street", "street_cafe", "beach", "living_room", "kitchen", "garden", "bar_night",
          "mountain_trail", "lake_shore", "forest", "museum_gallery", "bike_path", "gym", "stadium_stands"]
POSTS_ON_PROFILE, OLDER_PER_PAGE, DAY_PER_PAGE, INDEX_PER_PAGE, THREADS_PER_PAGE = 5, 10, 20, 50, 25


@dataclass
class Who:
    id: str
    female: bool
    latin: str
    home: str = ""
    stays: list = field(default_factory=list)   # (отель, заезд, выезд, номер)
    net: str | None = None                      # соцсеть
    profile: str | None = None                  # путь профиля в соцсети
    trk: str | None = None                      # трекер
    athlete: str | None = None                  # путь профиля в трекере


def big(look: Look) -> tuple:
    """Крупные приметы: видны и у человека на заднем плане. Родинка и цвет оправы там не читаются."""
    hair = "нет" if look.hairstyle == "лысый" else HAIR_GROUP[look.hair]
    return (look.female, SKIN_GROUP[look.skin], look.hairstyle, hair, look.glasses, look.extra, look.hat)


def _apart(a: Look, b: Look) -> int:
    return sum(x != y for x, y in zip(a.salient(), b.salient()))


def plant_story(w: World, ctx) -> None:
    rng: random.Random = ctx.rng
    START, DAYS = ctx.START, ctx.DAYS
    END = START + timedelta(days=DAYS - 1)
    # рейсы, для которых есть табло на эту дату: город -> [(день, маршрут)]
    by_city: dict[str, list] = defaultdict(list)
    for town, d in sorted({(r[1], d) for p in ctx.people for r, d in p.trips + p.cancelled}):
        for r in ctx.routes:
            if r[1] == town and (r[0], d) not in ctx.cancelled_days:
                by_city[ctx.dest(r, d)].append((d, r))

    def options(to_city: str, lo: date, hi: date, avoid=()) -> list:
        return [(r, d) for d, r in by_city[to_city] if lo <= d <= hi and d not in avoid]

    others = [c for c in ctx.destinations if c != CITY]
    assert len(others) == OTHER_CITIES, others
    sp_first = [(r, d) for r, d in options(CITY, START + timedelta(days=40), START + timedelta(days=DAYS - 20))
                if any(options(c, START, d - timedelta(days=20)) for c in others)
                and options(CITY, START + timedelta(days=20), START + timedelta(days=DAYS - 20), avoid={d})]
    if not sp_first:   # в маленьком мире нет нужных рейсов в Сан-Паулу — сюжета нет
        return
    n = [0]
    used_names = set(w.spellings)
    sex = {p.id: p.female for p in ctx.people}

    def person(canon: str, female: bool, ru: str | None = None, en: str | None = None, home: str = "") -> Who:
        n[0] += 1
        ctx.name(canon, ru=ru, en=en)
        pid = f"{canon}#s{n[0]}"
        w.persons.append(pid)
        who = Who(pid, female, ctx.spell(pid, "en").partition("#")[0], home)
        sex[pid] = female
        if home:
            w.facts.add((pid, HOME, home))
        return who

    from .build import FEMALE, MALE, SURNAMES
    reserved: set = set()     # фамилии директора и жены: больше ни у кого из сюжета

    def ru_person(female: bool, home: str = "", reserve: bool = False) -> Who:
        """Имя из тех же списков, что у всего мира: по фамилии сюжетных героев не отличить."""
        while True:
            pair = rng.choice(SURNAMES)
            canon = f"{rng.choice(FEMALE if female else MALE)} {pair[1] if female else pair[0]}"
            if canon not in used_names and pair not in reserved:
                used_names.add(canon)
                if reserve:
                    reserved.add(pair)
                return person(canon, female, home=home or rng.choice(ctx.towns))

    def pt_person(female: bool, canon: str | None = None) -> Who:
        while canon is None:
            c = f"{rng.choice(PT_FEMALE if female else PT_MALE)} {rng.choice(PT_SURNAMES)}"
            if c not in used_names:
                canon = c
        used_names.add(canon)
        return person(canon, female, ru=canon, en=canon, home=CITY)

    registry: dict[str, Who] = {}

    def existing(p) -> Who:
        if p.id not in registry:
            registry[p.id] = Who(p.id, p.female, ctx.spell(p.id, "en").partition("#")[0], p.home)
        return registry[p.id]

    def add(site: str, path: str, subj: str, rel: str, obj: str, form: str = TEXT) -> None:
        lng = w.langs[(site, path)]
        w.add_trace(Trace(site, path, ctx.spell(subj, lng), rel, ctx.spell(obj, lng), form))

    media_n = [0]

    def medium(kind: str, **info) -> str:
        media_n[0] += 1
        key = f"{kind}#{media_n[0]}"
        w.media[key] = info
        return key

    def page(site: str, path: str, lng: str, **spec) -> str:
        """Завести страницу; spec — что на ней показать (списки, записи), его читает render_story."""
        ctx.page(site, path, lng)
        if spec:
            w.media[site + path] = spec
        return path

    def iso(d: date) -> str:
        return d.isoformat()

    def day() -> date:
        return START + timedelta(days=rng.randrange(DAYS))

    def name_of(x: Who, lng: str) -> str:
        return ctx.spell(x.id, lng).partition("#")[0]

    # --- отели: Сан-Паулу и другие города рейсов ---
    for x in PLACES + CLUBS + GENERIC_PLACES:
        ctx.name(x, ru=x, en=x)
    ctx.name(ORG, ru=ORG, en=ORG_EN)
    city_hotels: dict[str, list[str]] = {CITY: list(HOTELS)}
    taken_hotels = set(HOTELS)
    for c in others:
        city_hotels[c] = []
        while len(city_hotels[c]) < OTHER_PER_CITY:
            h = f"{rng.choice(HOTEL_KIND)} {rng.choice(HOTEL_A)} {rng.choice(HOTEL_B)}"
            if h not in taken_hotels:
                taken_hotels.add(h)
                city_hotels[c].append(h)
    codes: set[str] = set()

    def new_code() -> str:
        """Код объекта в системе бронирования или магазина: ничего не говорит ни о городе, ни о названии."""
        while (c := "".join(rng.choices(string.ascii_uppercase, k=2)) + f"{rng.randint(0, 9999):04d}") in codes:
            pass
        codes.add(c)
        return c

    addr, code_of, hotel_city = {}, {}, {}
    sp_streets = rng.sample(STREETS, len(HOTELS))
    for c, names in city_hotels.items():
        for i, h in enumerate(names):
            ctx.name(h, ru=h, en=h)
            site, lng = ctx.site_of("отель", ctx.slug(h), lng="en", title=(h, h))
            for pth in ("/rooms", "/restaurant", "/contacts"):
                ctx.page(site, pth, lng)
            add(site, "/", h, HOTEL_IN, c)
            w.facts.add((h, HOTEL_IN, c))
            street = f"Rua {sp_streets[i]}" if c == CITY else rng.choice(STREETS_OTHER)
            addr[h] = ctx.name(f"{street}, {rng.randint(12, 980)}")
            code_of[h] = new_code()
            hotel_city[h] = c
            # на карте пробежки старт у отеля подписан то названием, то адресом с этой страницы
            add(site, "/contacts", h, ADDRESS, addr[h])
            add(site, "/contacts", h, CODE, code_of[h], IMAGE)
            w.facts.add((h, ADDRESS, addr[h]))
            w.facts.add((h, CODE, code_of[h]))

    # --- местные жители: футболисты и бегуны ---
    locals_: list[Who] = []
    squads: dict[str, list[Who]] = {}
    for c in CLUBS:
        squads[c] = [pt_person(False) for _ in range(20)]
        locals_ += squads[c]
    locals_ += [pt_person(rng.random() < 0.35) for _ in range(220)]

    # --- сюжет: директор, жена, двойница, коллега, любовник и его тёзки ---
    boss = ru_person(False, reserve=True)
    wife = ru_person(True, reserve=True)
    twin = ru_person(True)
    colleague = ru_person(True)
    staff = [boss, colleague] + [ru_person(rng.random() < 0.5) for _ in range(8)]

    # любовник — в случайном клубе; маску его имени дают ещё несколько человек, они тоже играют в клубах
    club = rng.choice(CLUBS)
    while True:
        lover = squads[club][rng.randrange(1, 20)]
        alike = [f"{a} {b}" for a in PT_MALE for b in PT_SURNAMES
                 if mask(f"{a} {b}") == mask(lover.latin) and f"{a} {b}" != lover.latin]
        if len([c for c in alike if c not in used_names]) >= 3:
            break
    M = mask(lover.latin)
    namesake = person(lover.latin, False, ru=lover.latin, en=lover.latin, home=CITY)
    same_mask = [pt_person(False, canon=c) for c in rng.sample([c for c in alike if c not in used_names], 3)]
    # ложные следы под ту же маску: бегун от её отеля (не гость) и гость её отеля за завтраком
    run_decoy, guest_decoy = same_mask[0], same_mask[1]
    for x in [namesake] + same_mask:       # «футболист» в профиле не выделяет любовника
        squads[rng.choice(CLUBS)].append(x)
    locals_ += [namesake] + same_mask
    mate = next(p for p in squads[club] if p is not lover)
    twin_man = pt_person(False)
    locals_.append(twin_man)

    # --- поездки: талон, табло на эту дату уже есть ---

    def fly(who: Who, r, d: date) -> str:
        fl = ctx.flight(r, d)
        w.facts.add((who.id, PASSENGER, fl))
        w.facts.add((fl, "рейс в город", ctx.dest(r, d)))
        return fl

    r1, d1 = rng.choice(sp_first)
    wife_flight = fly(wife, r1, d1)
    other_city = rng.choice([c for c in others if options(c, START, d1 - timedelta(days=20))])
    r0, d0 = rng.choice(options(other_city, START, d1 - timedelta(days=20)))
    old_flight = fly(wife, r0, d0)
    r2, d2 = rng.choice(options(CITY, START + timedelta(days=20), START + timedelta(days=DAYS - 20), avoid={d1}))
    twin_flight = fly(twin, r2, d2)
    party_day = START + timedelta(days=rng.randint(10, max(11, (d1 - START).days - 10)))

    hotel = rng.choice(HOTELS)
    twin_hotel = rng.choice([h for h in HOTELS if h != hotel])

    # --- гости отелей: номера свободны в свои сроки, бывают двухместные ---
    guests: list[Who] = []
    by_id: dict[str, Who] = {}
    occ: dict[tuple[str, str], list] = defaultdict(list)

    def new_room(h: str, a: date, b: date) -> str:
        while True:
            rm = f"{rng.randint(2, 9)}{rng.randint(0, 2)}{rng.randint(1, 9)}"
            if all(b <= a2 or b2 <= a for a2, b2 in occ[(h, rm)]):
                occ[(h, rm)].append((a, b))
                return rm

    def settle(h: str, a: date, b: date, *who: Who) -> str:
        rm = new_room(h, a, b)
        for x in who:
            x.stays.append((h, a, b, rm))
            w.facts.add((x.id, GUEST, f"{h}#{iso(a)}#{iso(b)}#{rm}"))
            if x.id not in by_id:
                guests.append(x)
                by_id[x.id] = x
        return rm

    def free_for(x: Who, h: str) -> bool:
        """Кроме её номера и гостя-приманки, под маску любовника в её отеле никто не живёт."""
        return x.id not in by_id and not (h == hotel and mask(x.latin) == M)

    room = settle(hotel, d1, d1 + timedelta(days=5), wife, lover)
    settle(twin_hotel, d2, d2 + timedelta(days=4), twin, twin_man)
    for p in ctx.people:
        for r, d in p.trips:
            c = ctx.dest(r, d)
            if c in city_hotels and rng.random() < (0.6 if c == CITY else 0.3):
                g, h = existing(p), rng.choice(city_hotels[c])
                if free_for(g, h):
                    comp = None
                    if rng.random() < 0.25:   # вдвоём: с супругом или со спутником
                        cand = existing(p.spouse) if p.spouse and rng.random() < 0.6 else existing(rng.choice(ctx.people))
                        if cand is not g and free_for(cand, h):
                            comp = cand
                    settle(h, d, d + timedelta(days=rng.randint(2, 7)), g, *([comp] if comp else []))
                break

    def doubles(h: str, mth: int) -> int:
        cnt = Counter((rm, a, b) for g in guests for hh, a, b, rm in g.stays if hh == h and a.month == mth)
        return sum(1 for v in cnt.values() if v > 1)

    while doubles(hotel, d1.month) < 5:   # её номер и ещё хотя бы четыре двухместных в том же месяце
        a_ = date(d1.year, d1.month, rng.randint(1, 24))
        x, y = existing(rng.choice(ctx.people)), existing(rng.choice(ctx.people))
        if x is not y and free_for(x, hotel) and free_for(y, hotel):
            settle(hotel, a_, a_ + timedelta(days=rng.randint(2, 6)), x, y)

    # гость-приманка под ту же маску уезжает до того, как любовника видно за завтраком
    settle(hotel, d1 - timedelta(days=2), d1 + timedelta(days=2), guest_decoy)
    bday, run_day, key_day = d1 + timedelta(days=1), d1 + timedelta(days=3), d1 + timedelta(days=4)

    def staying(h: str, d: date) -> list[Who]:
        """Ночует в отеле с d на d+1: от отеля можно выйти на пробежку."""
        return [g for g in guests for (hh, a, b, _) in g.stays if hh == h and a <= d < b]

    def at_breakfast(h: str, d: date) -> list[Who]:
        """Завтракает утром d: ночевал накануне."""
        return [g for g in guests for (hh, a, b, _) in g.stays if hh == h and a < d <= b]

    def new_guest(h: str, a: date, b: date, male: bool | None = None) -> Who:
        while True:
            x = existing(rng.choice(ctx.people))
            if free_for(x, h) and (male is None or x.female != male):
                settle(h, a, b, x)
                return x

    # гость-мужчина: бегал от отеля и был за завтраком, но под маску не подходит
    both = [g for g in guests if g.id not in (wife.id, lover.id) and not g.female and mask(g.latin) != M
            and any(hh == hotel and a <= run_day and key_day <= b for hh, a, b, _ in g.stays)]
    run_guest = rng.choice(both) if both else new_guest(
        hotel, run_day - timedelta(days=rng.randint(1, 2)), key_day + timedelta(days=rng.randint(0, 1)), male=True)

    # --- сайт «БагоКорпа» ---
    site, lng = ctx.site_of("сайт организации", "bagokorp", lng="ru", title=(ORG, ORG_EN))
    org_site = site
    ctx.page(site, "/rukovodstvo", lng)
    ctx.page(site, "/sotrudniki", lng)
    add(site, "/rukovodstvo", boss.id, DIRECTOR, ORG)
    w.facts.add((boss.id, DIRECTOR, ORG))
    w.facts.add((boss.id, "супруг", wife.id))
    for s in staff:
        add(site, "/sotrudniki", s.id, EMPLOYEE, ORG)
        w.facts.add((s.id, EMPLOYEE, ORG))
    party_sign = f"{ORG.upper()} — 10 ЛЕТ!"
    party = medium("снимок", scene="party_hall", date=iso(party_day), caption="корпоратив", sign=party_sign)
    ctx.page(site, "/novosti/1", lng)
    add(site, "/novosti/1", boss.id, ON_PHOTO, party, IMAGE)
    add(site, "/novosti/1", wife.id, SPOUSE_ON_PHOTO, party, IMAGE)
    expo = medium("снимок", scene="expo_hall", date=iso(START + timedelta(days=rng.randint(20, 120))), caption="выставка",
                  sign=ORG.upper())
    ctx.page(site, "/novosti/2", lng)
    add(site, "/novosti/2", boss.id, ON_PHOTO, expo, IMAGE)
    add(site, "/novosti/2", colleague.id, COLLEAGUE_ON_PHOTO, expo, IMAGE)
    ctx.page(site, "/novosti/3", lng)

    # --- соцсети ---
    nets = [ctx.site_of("соцсеть", s_, lng="ru" if i < 2 else "en", title=(ru_, en_))[0]
            for i, (s_, ru_, en_) in enumerate(SOCIALS)]
    pool = [existing(p) for p in rng.sample(ctx.people, int(0.2 * len(ctx.people)))]
    members: list[Who] = [wife, twin, colleague] + [s for s in staff[2:] if rng.random() < 0.8] + pool
    members += [g for g in guests if rng.random() < 0.5] + [p for p in locals_ if rng.random() < 0.25]
    members = list({m.id: m for m in members}.values())
    member_ids = {m.id for m in members}
    for m in members:
        m.net = rng.choice(nets)
    posts: dict[str, list] = defaultdict(list)    # id -> [(дата, что, данные)]

    def post(who: Who, d: date, what: str, **data) -> None:
        posts[who.id].append((min(d, END), what, data))

    def join(x: Who) -> None:
        if x.id not in member_ids:
            members.append(x)
            member_ids.add(x.id)
            x.net = rng.choice(nets)

    def photo_post(who: Who, d: date, scene: str, with_=(), sign: str | None = None) -> str:
        k = medium("снимок", scene=scene, date=iso(min(d, END)), caption="фото", **({"sign": sign} if sign else {}))
        post(who, d, "фото", key=k, with_=list(with_))
        return k

    # жена: снимок с корпоратива в тот же вечер, обычные снимки, талоны, вывеска отеля
    wife_keys = [photo_post(wife, party_day, "party_hall", [boss], sign=party_sign)]
    wife_keys += [photo_post(wife, day(), rng.choice(CASUAL)) for _ in range(2)]
    post(wife, d1, "талон", flight=wife_flight)
    post(wife, d1 + timedelta(days=1), "вывеска", hotel=hotel)
    post(wife, d0, "талон", flight=old_flight)
    # в тот же вечер из зала корпоратива выкладывают и сотрудники: на снимке надо узнать её
    in_net = [s for s in staff[1:] if s.id in member_ids]
    for s in rng.sample(in_net, min(3, len(in_net))):
        photo_post(s, party_day, "party_hall", [rng.choice([x for x in staff if x is not s])], sign=party_sign)
    # фейк: её лицо на аватаре, её снимки (те же кадры, обработанные заново) позже, «Муж:» — директор; талонов нет
    fake = ru_person(True)
    join(fake)
    fake.net = rng.choice([x for x in nets if x != wife.net])
    for k_ in wife_keys:
        post(fake, date.fromisoformat(w.media[k_]["date"]) + timedelta(days=rng.randint(2, 20)), "копия", key=k_)
    # фейки-шум: чужие снимки под другими именами
    copies: dict[str, str] = {fake.id: wife.id}
    noise_fakes = []
    for victim in rng.sample([m for m in members if "#s" not in m.id and m.id not in by_id], 20):
        f_ = ru_person(victim.female)
        join(f_)
        copies[f_.id] = victim.id
        noise_fakes.append((f_, victim))
    # двойница: свой рейс, свой отель
    post(twin, d2, "талон", flight=twin_flight)
    post(twin, d2 + timedelta(days=1), "вывеска", hotel=twin_hotel)
    # талоны и вывески выкладывают многие, по одному и по нескольку
    people_by_id = {p.id: p for p in ctx.people}
    for m in members:
        p_ = people_by_id.get(m.id)
        if p_ is not None and p_.trips and rng.random() < 0.4:
            for r_, d_ in rng.sample(p_.trips, min(len(p_.trips), rng.choice([1, 1, 2, 3]))):
                post(m, d_, "талон", flight=ctx.flight(r_, d_))
    for g in guests:
        if g.id in member_ids and g.id not in (wife.id, lover.id, twin.id, twin_man.id) and rng.random() < 0.5:
            h_, a_, _, _ = g.stays[0]
            post(g, a_ + timedelta(days=rng.randint(0, 1)), "вывеска", hotel=h_)

    # завтраки: ключевой (он и гость-бегун на заднем плане) и завтрак гостя-приманки — в другой день
    skip = {wife.id, lover.id, run_guest.id, guest_decoy.id}

    def poster_at(d: date, avoid: set) -> Who:
        x = next((g for g in at_breakfast(hotel, d) if g.id not in avoid and g.id in member_ids), None)
        if x is None:
            x = new_guest(hotel, d - timedelta(days=2), d + timedelta(days=2))
        join(x)
        return x

    poster_ = poster_at(key_day, skip)
    crowd = [g for g in at_breakfast(hotel, key_day) if g.id not in skip | {poster_.id}]
    while len(crowd) < 2:
        crowd.append(new_guest(hotel, key_day - timedelta(days=rng.randint(1, 3)), key_day + timedelta(days=rng.randint(0, 2))))
    back_key = [lover, run_guest] + rng.sample(crowd, 2)
    rng.shuffle(back_key)
    post(poster_, key_day, "завтрак", hotel=hotel, back=back_key)
    poster_b = poster_at(bday, skip | {poster_.id})
    crowd_b = [g for g in at_breakfast(hotel, bday) if g.id not in skip | {poster_b.id}]
    back_b = [guest_decoy] + rng.sample(crowd_b, min(2, len(crowd_b)))
    rng.shuffle(back_b)
    post(poster_b, bday, "завтрак", hotel=hotel, back=back_b)
    for g in rng.sample(guests, min(len(guests), 160)):
        if g.id in (wife.id, lover.id) or not g.stays:
            continue
        for _ in range(rng.choice([1, 1, 1, 2])):
            h, a, b, _ = rng.choice(g.stays)
            d = a + timedelta(days=rng.randint(1, max(1, (b - a).days)))
            if h == hotel and (d - d1).days in (1, 4):
                continue   # в дни двух сюжетных завтраков в её отеле других снимков нет
            crowd_ = [x for x in at_breakfast(h, d) if x.id not in (g.id, lover.id, wife.id, guest_decoy.id)]
            join(g)
            post(g, d, "завтрак", hotel=h, back=rng.sample(crowd_, min(len(crowd_), rng.randint(0, 3))))

    # обычные записи: снимки (с друзьями, перепосты, чужие отели), пейзажи и короткие тексты
    for m in list(members):
        if m.id in copies:
            continue
        many = rng.random() < 0.05
        for _ in range(rng.randint(6, 9) if many else rng.choice([1, 1, 2, 2, 3, 4])):
            d = day()
            if rng.random() < 0.2:
                post(m, d, "пейзаж", scene=rng.choice(CASUAL))
                continue
            if rng.random() < 0.05:
                sc = rng.choice(["hotel_lobby", "hotel_restaurant", "hotel_pool"])
                photo_post(m, d, sc, sign=rng.choice(NOISE_HOTEL_SIGNS) + (" · BREAKFAST" if sc == "hotel_restaurant" else ""))
                continue
            mate_ = rng.choice(members)
            friend = [mate_] if rng.random() < 0.3 and mate_ is not m and mate_.id not in copies else []
            k = photo_post(m, d, rng.choice(CASUAL), friend)
            if friend and rng.random() < 0.3:        # друг выкладывает тот же снимок у себя
                post(mate_, d + timedelta(days=rng.randint(1, 15)), "фото", key=k, with_=[m])
        for _ in range(rng.randint(2, 10)):
            post(m, day(), "текст")
    # фейки копируют чужие снимки позже
    for f_, victim in noise_fakes:
        theirs = [(d, data["key"]) for d, what, data in posts[victim.id] if what == "фото"]
        if not theirs:
            d = day()
            theirs = [(d, photo_post(victim, d, rng.choice(CASUAL)))]
        for d, k in rng.sample(theirs, min(len(theirs), rng.randint(1, 3))):
            post(f_, d + timedelta(days=rng.randint(2, 20)), "копия", key=k)
        for _ in range(rng.randint(1, 4)):
            post(f_, day(), "текст")
    for _ in range(rng.randint(2, 6)):
        post(fake, day(), "текст")
    post(fake, day(), "пейзаж", scene=rng.choice(CASUAL))

    # профили, записи, архивы по дням и списки людей в каждой соцсети
    for s in nets:
        lg_site = w.langs[(s, "/")]
        ms = [m for m in members if m.net == s]
        rng.shuffle(ms)
        by_day: dict[date, list] = defaultdict(list)
        people_items = []
        for i, m in enumerate(ms, 1):
            m.profile = f"/id{1000 + i}"
            lg = "ru" if re.search("[А-Яа-яЁё]", m.id) and rng.random() < 0.85 else "en"
            nm = name_of(m, lg)
            ps = sorted(posts[m.id], key=lambda x: x[0])
            newest = [f"{m.profile}/{k}" for k in range(len(ps), 0, -1)]
            older = [newest[j:j + OLDER_PER_PAGE] for j in range(POSTS_ON_PROFILE, len(newest), OLDER_PER_PAGE)]
            page(s, m.profile, lg, type="profile", posts=newest[:POSTS_ON_PROFILE],
                 older=f"{m.profile}/page/2" if older else None)
            for j, chunk in enumerate(older, 2):
                page(s, f"{m.profile}/page/{j}", lg, type="older", owner=m.profile, posts=chunk,
                     next=f"{m.profile}/page/{j + 1}" if j - 1 < len(older) else None)
            face = m is fake or (m is not wife and rng.random() < 0.75)   # у четверти — не лицо: пейзаж, кафе, парк
            add(s, m.profile, m.id, AVATAR, medium("аватар", who=m.id, face=face, scene=rng.choice(CASUAL)), IMAGE)
            if m is fake:
                add(s, m.profile, m.id, MARRIED, boss.id)
            else:
                p_ = people_by_id.get(m.id)
                if p_ is not None and p_.spouse is not None and rng.random() < 0.25:
                    add(s, m.profile, m.id, MARRIED, p_.spouse.id)
            if m.home and rng.random() < 0.5:
                add(s, m.profile, m.id, HOME, m.home)
            for k, (d, what, data) in enumerate(ps, 1):
                pth = f"{m.profile}/{k}"
                spec = {"type": "post", "date": iso(d), "kind": what, "owner": m.profile}
                if what == "талон":
                    page(s, pth, lg, **spec)
                    add(s, pth, m.id, PASSENGER, data["flight"], IMAGE)
                elif what == "вывеска":
                    ph = medium("снимок", scene="hotel_lobby", date=iso(d), sign=data["hotel"].upper(),
                                place=data["hotel"], caption="вывеска")
                    page(s, pth, lg, **spec, shot=ph)
                    add(s, pth, m.id, ON_PHOTO, ph, IMAGE)
                elif what == "завтрак":
                    h = data["hotel"]
                    ph = medium("снимок", scene="hotel_restaurant", date=iso(d), sign=f"{h.upper()} · BREAKFAST",
                                place=h, caption="завтрак", extras=False)
                    page(s, pth, lg, **spec, shot=ph)
                    for b_ in data["back"]:
                        add(s, pth, b_.id, BACKGROUND, ph, IMAGE)
                elif what == "пейзаж":
                    page(s, pth, lg, **spec, scene=data["scene"])
                elif what == "текст":
                    page(s, pth, lg, **spec)
                else:   # «фото» и «копия»
                    k_ = data["key"]
                    page(s, pth, lg, **spec, shot=k_, copy=what == "копия")
                    for x in ([m] + data.get("with_", [])) if what == "фото" else [m]:
                        add(s, pth, x.id, ON_PHOTO, k_, IMAGE)
                by_day[d].append((pth, nm))
            people_items.append((m.profile, nm))
        for j in range(0, max(1, len(people_items)), INDEX_PER_PAGE):
            num = j // INDEX_PER_PAGE + 1
            nxt = f"/lyudi/page/{num + 1}" if j + INDEX_PER_PAGE < len(people_items) else None
            page(s, "/lyudi" if num == 1 else f"/lyudi/page/{num}", lg_site, type="index",
                 items=people_items[j:j + INDEX_PER_PAGE], next=nxt)
        days_sorted = sorted(by_day)
        page(s, "/den", lg_site, type="calendar", days=[iso(d) for d in days_sorted], base="/den")
        for d in days_sorted:
            items = by_day[d]
            rng.shuffle(items)
            for j in range(0, len(items), DAY_PER_PAGE):
                num = j // DAY_PER_PAGE + 1
                nxt = f"/den/{iso(d)}/page/{num + 1}" if j + DAY_PER_PAGE < len(items) else None
                page(s, f"/den/{iso(d)}" if num == 1 else f"/den/{iso(d)}/page/{num}", lg_site, type="day",
                     date=iso(d), items=items[j:j + DAY_PER_PAGE], next=nxt)

    # --- трекеры тренировок ---
    trks = [ctx.site_of("трекер тренировок", s_, lng="en", title=(t_, t_))[0] for s_, t_ in TRACKERS]
    athletes = [lover, namesake, mate, twin_man] + same_mask + [p for p in locals_ if rng.random() < 0.6]
    tourists = [g for g in guests if g.id not in (wife.id, twin.id, lover.id, twin_man.id) and g.home != CITY]
    athletes += rng.sample(tourists, min(len(tourists), 200))
    runners_list = [existing(p) for p in rng.sample(ctx.people, int(0.08 * len(ctx.people)))]
    world_runners = {x.id for x in runners_list}
    athletes += runners_list
    acts: dict[str, list] = defaultdict(list)    # (день, откуда старт, подпись старта на карте, место в заголовке)

    def act(who: Who, d: date, pl: str, label: str | None = None, titled: bool | None = None) -> None:
        if label is None:
            label = addr[pl] if pl in addr and rng.random() < 0.5 else pl
        acts[who.id].append((min(d, END), pl, label, rng.random() < 0.3 if titled is None else titled))

    # любовник: пробежка от её отеля в её дни; на карте старт подписан адресом, в заголовке места нет
    act(lover, run_day, hotel, addr[hotel], False)
    others_run = [g for g in staying(hotel, run_day) if g.id not in (wife.id, lover.id, run_guest.id, guest_decoy.id)
                  and mask(g.latin) != M]
    for g in [run_guest] + rng.sample(others_run, min(1, len(others_run))):
        athletes.append(g)
        act(g, run_day, hotel)
    # бегун-приманка под ту же маску: от её отеля — только в её дни, когда там живёт и гость-приманка;
    # на карте старт подписан названием отеля
    act(run_decoy, bday, hotel, hotel)
    # привычные старты у отелей: так бегают многие местные
    regulars = [a for a in athletes if a.home == CITY and mask(a.latin) != M and a.id not in (lover.id, twin_man.id)]
    for a in rng.sample(regulars, min(len(regulars), 16)):
        h = rng.choice(HOTELS)
        for _ in range(rng.randint(5, 8)):
            act(a, day(), h)
    # под ту же маску в её дни бегают многие — от других мест
    for x in (namesake, guest_decoy, same_mask[2]):
        act(x, d1 + timedelta(days=rng.randint(0, 4)), rng.choice(PLACES))
    for a in athletes:
        if a.id in world_runners:
            for _ in range(rng.randint(2, 6)):
                act(a, day(), rng.choice(GENERIC_PLACES))
            continue
        for _ in range(rng.randint(1, 3)):
            if a.stays and rng.random() < 0.5 and a.id != lover.id:
                h, s0, s1, _ = rng.choice(a.stays)
                if hotel_city[h] == CITY:
                    act(a, s0 + timedelta(days=rng.randrange(max(1, (s1 - s0).days))), h)
            else:
                act(a, day(), rng.choice(PLACES))
    # кроме него и бегуна-приманки никто с той же маской не стартовал от её отеля в её дни
    for a in athletes:
        if a.id not in (lover.id, run_decoy.id) and mask(a.latin) == M:
            acts[a.id] = [x for x in acts[a.id] if not (x[1] == hotel and d1 <= x[0] <= d1 + timedelta(days=5))]
    seen_ids: set = set()
    athletes = [a for a in athletes if not (a.id in seen_ids or seen_ids.add(a.id))]
    for a in athletes:
        a.trk = rng.choice(trks)
    for t_site in trks:
        mine = [a for a in athletes if a.trk == t_site]
        rng.shuffle(mine)    # номера страниц ничего не выдают
        all_acts = []
        for i, a in enumerate(mine, 1):
            a.athlete = f"/athlete/{500 + i}"
            all_acts += [(a, x) for x in acts[a.id]]
        rng.shuffle(all_acts)
        by_day = defaultdict(list)
        mine_acts: dict[str, list] = defaultdict(list)
        for n_, (a, (d, pl, label, titled)) in enumerate(all_acts, 1):
            pth = f"/activity/{7000 + n_ * 3}"
            nearby = HOTELS + PLACES if (pl in HOTELS or pl in PLACES) else GENERIC_PLACES
            near = [addr[x] if x in addr and rng.random() < 0.3 else x for x in rng.sample([x for x in nearby if x != pl], 5)]
            sport = rng.choice(["Morning run", "Run", "Evening run", "Ride"])
            m_ = medium("маршрут", date=iso(d), start=pl, label=label, titled=titled, places=[label] + near,
                        athlete=a.athlete, km=round(rng.uniform(3, 14), 1), sport=sport)
            page(t_site, pth, "en", type="activity", date=iso(d), sport=sport, label=label, titled=titled)
            add(t_site, pth, a.id, TRAINED, m_, IMAGE)
            mine_acts[a.id].append((d, pth))
            by_day[d].append((pth, name_of(a, "en")))
        index_items = []
        for a in mine:
            lst = [p for _, p in sorted(mine_acts[a.id], reverse=True)]
            older = [lst[j:j + OLDER_PER_PAGE] for j in range(POSTS_ON_PROFILE, len(lst), OLDER_PER_PAGE)]
            page(t_site, a.athlete, "en", type="athlete", acts=lst[:POSTS_ON_PROFILE],
                 older=f"{a.athlete}/page/2" if older else None)
            for j, chunk in enumerate(older, 2):
                page(t_site, f"{a.athlete}/page/{j}", "en", type="older", owner=a.athlete, posts=chunk,
                     next=f"{a.athlete}/page/{j + 1}" if j - 1 < len(older) else None)
            face = rng.random() < 0.85 or a in (lover, namesake, run_decoy, guest_decoy, run_guest)
            add(t_site, a.athlete, a.id, AVATAR, medium("аватар", who=a.id, face=face,
                                                          scene=rng.choice(["park", "bike_path", "gym", "beach"])), IMAGE)
            if a.home:
                add(t_site, a.athlete, a.id, HOME, a.home)
            for c, sq in squads.items():
                if a in sq:
                    add(t_site, a.athlete, a.id, PLAYER, c)
            index_items.append((a.athlete, name_of(a, "en")))
        for j in range(0, max(1, len(index_items)), INDEX_PER_PAGE):
            num = j // INDEX_PER_PAGE + 1
            nxt = f"/athletes/page/{num + 1}" if j + INDEX_PER_PAGE < len(index_items) else None
            page(t_site, "/athletes" if num == 1 else f"/athletes/page/{num}", "en", type="index",
                 items=index_items[j:j + INDEX_PER_PAGE], next=nxt)
        days_sorted = sorted(by_day)
        page(t_site, "/days", "en", type="calendar", days=[iso(d) for d in days_sorted], base="/day")
        for d in days_sorted:
            items = by_day[d]
            for j in range(0, len(items), DAY_PER_PAGE):
                num = j // DAY_PER_PAGE + 1
                nxt = f"/day/{iso(d)}/page/{num + 1}" if j + DAY_PER_PAGE < len(items) else None
                page(t_site, f"/day/{iso(d)}" if num == 1 else f"/day/{iso(d)}/page/{num}", "en", type="day",
                     date=iso(d), items=items[j:j + DAY_PER_PAGE], next=nxt)

    # --- футбольные клубы: составы ---
    for c in CLUBS:
        cs, lg = ctx.site_of("футбольный клуб", ctx.slug(c), lng="en", title=(c, c))
        ctx.page(cs, "/squad", lg)
        for p in squads[c]:
            add(cs, "/squad", p.id, PLAYER, c)
            w.facts.add((p.id, PLAYER, c))

    # --- теневые форумы и файлообменник: выгрузки гостей отелей и клиентов ---
    forums = [ctx.site_of("теневой форум", s_, lng="ru", title=(ru_, en_))[0] for s_, ru_, en_ in FORUMS]
    drop, _ = ctx.site_of("файлообменник", DROPBIN, lng="en", title=("Dropbin", "Dropbin"))
    threads = []
    for h in sorted(code_of):
        for mth in range(1, 7):
            rows = sorted([(g, a, b, rm) for g in guests for (hh, a, b, rm) in g.stays if hh == h and a.month == mth],
                          key=lambda x: (x[1], x[3]))
            if rows:
                threads.append({"section": "oteli", "code": code_of[h], "month": mth, "hotel": h, "rows": rows})
    world_names = [ctx.spell(p.id, "en").partition("#")[0] for p in rng.sample(ctx.people, min(len(ctx.people), 3000))]
    for _ in range(int(len(threads) * 1.2)):
        sec = rng.choice([s_ for s_, _ in SECTIONS if s_ != "oteli"])
        mth = rng.randint(1, 6)
        junk = []
        for _ in range(rng.randint(8, 30)):
            a = date(2026, mth, rng.randint(1, 28))
            junk.append((mask(rng.choice(world_names)), f"{rng.randint(1000, 99999)}", iso(a),
                         iso(a + timedelta(days=rng.randint(1, 300)))))
        threads.append({"section": sec, "code": new_code(), "month": mth, "junk": sorted(junk, key=lambda x: x[2])})
    link_codes: set[str] = set()
    for t in threads:
        t["forum"] = rng.choice(forums)
        mth = t["month"]
        t["posted"] = date(2026, mth, 1) + timedelta(days=rng.randint(31, 60))
        t["title"] = rng.choice([f"[{t['code']}] выгрузка {mth:02d}.2026", f"{t['code']} — {MONTHS_RU[mth - 1]} 2026",
                                 f"{t['code']} / {mth:02d}-2026 / свежак", f"База {t['code']}, {mth:02d}.2026"])
        while (lc := "".join(rng.choices(string.ascii_lowercase + string.digits, k=7))) in link_codes:
            pass
        link_codes.add(lc)
        t["link"] = lc
    for f_site in forums:
        mine = sorted([t for t in threads if t["forum"] == f_site], key=lambda t: t["posted"], reverse=True)
        nums = list(range(1, len(mine) + 1))
        rng.shuffle(nums)
        for t, num in zip(mine, nums):
            tp = f"/tema/{num}"
            t["path"] = tp
            dpath = f"/f/{t['link']}"
            if "junk" in t:
                head, shown = JUNK_HEAD[t["section"]], t["junk"]
                full = medium("слив", code=t["code"], month=t["month"], head=head, rows=shown, style=rng.randrange(3))
            else:
                head = GUEST_HEAD
                shown = [(mask(g.latin), rm, iso(a), iso(b)) for g, a, b, rm in t["rows"]]
                full = medium("слив", hotel=t["hotel"], code=t["code"], month=t["month"], head=head, style=rng.randrange(3),
                              rows=[(g.id, mask(g.latin), rm, iso(a), iso(b)) for g, a, b, rm in t["rows"]])
            # образец: несколько строк, но не её номер и не номер гостя-приманки; на картинке — ссылка на полную выгрузку
            pick = [r for r in shown if not (t.get("hotel") == hotel and r[1] in (room, guest_decoy.stays[0][3]))]
            sample = medium("образец", code=t["code"], month=t["month"], head=head, style=rng.randrange(3),
                            rows=rng.sample(pick, min(len(pick), rng.randint(4, 8))), link=f"{drop}{dpath}")
            page(f_site, tp, "ru", type="thread", title=t["title"], date=iso(t["posted"]), code=t["code"],
                 month=t["month"], sample=sample)
            add(f_site, tp, t["code"], LINK, f"{drop}{dpath}", IMAGE)
            page(drop, dpath, "en", type="drop", leak=full, name=f"export_{t['link']}.png")
            if "hotel" in t:
                for g, a, b, rm in t["rows"]:
                    add(drop, dpath, g.id, GUEST, full, IMAGE)
        page(f_site, "/razdely", "ru", type="sections", items=[(f"/razdel/{s_}", t_) for s_, t_ in SECTIONS])
        for s_, t_ in SECTIONS:
            sec = [t for t in mine if t["section"] == s_]
            for j in range(0, max(1, len(sec)), THREADS_PER_PAGE):
                num = j // THREADS_PER_PAGE + 1
                nxt = f"/razdel/{s_}/page/{num + 1}" if j + THREADS_PER_PAGE < len(sec) else None
                page(f_site, f"/razdel/{s_}" if num == 1 else f"/razdel/{s_}/page/{num}", "ru", type="section",
                     title=t_, items=[(t["path"], t["title"], iso(t["posted"])) for t in sec[j:j + THREADS_PER_PAGE]],
                     next=nxt)

    # внешность всем: ключевые — из зерна и с крупными приметами; остальные отличаются хотя бы тремя приметами;
    # у фейков — внешность того, чьи фото они выдают за свои
    def bold(female: bool, ok) -> Look:
        while not ok(lk := random_look(rng, female, 0.6)):
            pass
        return lk

    lover_look = bold(False, lambda lk: lk.hairstyle != "лысый" and lk.hat == "нет" and lk.extra != "нет")
    boss_look = bold(False, lambda lk: _apart(lk, lover_look) >= 4)
    wife_look = bold(True, lambda lk: lk.glasses != "нет" and lk.hairstyle != "лысый" and lk.hat == "нет"
                     and _apart(lk, lover_look) >= 3 and _apart(lk, boss_look) >= 3)
    looks = assign_looks([(pid, sex[pid]) for pid in w.persons if pid not in copies], rng.randrange(1 << 30),
                         fixed={wife.id: wife_look, lover.id: lover_look, boss.id: boss_look})
    for f_, victim in copies.items():
        looks[f_] = looks[victim]
    w.faces.update(looks)
    key_people = [boss, wife, twin, colleague, lover, namesake, mate, twin_man, poster_, poster_b, fake, run_guest] + same_mask

    w.story = {
        "вопрос": f"Кто любовник жены генерального директора компании «{ORG}»?",
        "ответ": lover.latin, "страница ответа": f"{lover.trk}{lover.athlete}", "любовник": lover.id,
        "жена": wife.id, "директор": boss.id, "двойница": twin.id, "отель": hotel, "номер": room,
        "заезд": iso(d1), "пробежка": iso(run_day), "завтрак": iso(key_day), "корпоратив": iso(party_day),
        "тёзка": namesake.id, "похожий": mate.id, "маска": M, "код отеля": code_of[hotel], "адрес отеля": addr[hotel],
        "профиль жены": f"{wife.net}{wife.profile}", "трекер": f"{lover.trk}{lover.athlete}",
        "фейк": fake.id, "профиль фейка": f"{fake.net}{fake.profile}",
        "бегун-приманка": run_decoy.id, "гость-приманка": guest_decoy.id, "бегун с завтрака": run_guest.id,
        "ключевые": list(dict.fromkeys(x.id for x in key_people)),
        "сайт фирмы": org_site,
    }


def check_story(w: World) -> tuple[list[str], dict]:
    """Проверка сюжетного кейса глазами участника. Каждый шаг однозначен по тому, что видно на страницах
    и картинках; ключ каждого шага ведёт к следующему; любые два доказательства из трёх оставляют
    двоих, все три — одного. Возвращает причины отбраковки и то, что нашлось на каждом шаге."""
    T, vis, ent = w.traces, w.visible, w.entity
    bad, seen = [], {}

    def one(name: str, values: set):
        seen[name] = sorted(map(str, values))[:12]
        if len(values) != 1:
            bad.append(f"{name}: {len(values)} вариантов")
            return None
        return next(iter(values))

    def post_date(t) -> str | None:
        spec = w.media.get(t.site + t.page)
        return spec["date"] if isinstance(spec, dict) and spec.get("type") == "post" else None

    boss = one("директор", {vis(t.subject) for t in T if t.relation == DIRECTOR and vis(t.object) == ORG})
    shots = {t.object for t in T if t.relation == ON_PHOTO and vis(t.subject) == boss and t.page.startswith("/novosti")}
    party = one("снимок с корпоратива", {k for k in shots if w.media[k].get("caption") == "корпоратив"})
    face = one("лицо супруги", {w.faces[ent(t.subject)] for t in T if t.relation == SPOUSE_ON_PHOTO and t.object == party})
    if not party or not face:
        return bad, seen
    pinfo = w.media[party]
    home = {(t.site, t.page): vis(t.subject) for t in T if t.relation == AVATAR}
    # её профиль: в архиве соцсетей за день корпоратива снимок из того же зала, на нём она
    hall = [t for t in T if t.relation == ON_PHOTO and post_date(t) == pinfo["date"]
            and w.media[t.object].get("scene") == pinfo["scene"] and w.media[t.object].get("sign") == pinfo.get("sign")]
    seen["записей из зала в день корпоратива"] = len({(t.site, t.page) for t in hall})
    owners = {home.get((t.site, t.page.rsplit("/", 1)[0])) for t in hall if w.faces.get(ent(t.subject)) == face}
    wife = one("жена: её снимок из зала в день корпоратива", owners)
    avatars = {vis(t.subject): w.media[t.object] for t in T if t.relation == AVATAR}
    if wife and avatars.get(wife, {}).get("face"):
        bad.append("у жены на аватаре лицо: перебор аватаров её находит")
    with_face = {vis(t.subject) for t in T if t.relation == AVATAR and w.media[t.object].get("face")
                 and w.faces.get(ent(t.subject)) == face}
    seen["аватары с её лицом"] = sorted(with_face)
    claims = {vis(t.subject) for t in T if t.relation == MARRIED and vis(t.object) == boss}
    seen["«Муж:» — директор"] = sorted(claims)
    if not claims or wife in claims:
        bad.append("дешёвый путь по имени директора не ведёт к фейку")
    # фейк опровергается видимым: его снимки — те же кадры, выложенные позже

    def dated_shots(who: str) -> dict:
        return {t.object: post_date(t) for t in T if t.relation == ON_PHOTO and vis(t.subject) == who and post_date(t)}

    hers = dated_shots(wife) if wife else {}
    for c in with_face - {wife}:
        mine = dated_shots(c)
        if not mine or any(k not in hers or hers[k] >= d for k, d in mine.items()):
            bad.append(f"снимки {c} не копии её снимков, выложенных раньше")
    dest = {vis(t.subject): vis(t.object) for t in T if t.relation == "рейс в город" and "#" in t.subject}
    flights = {vis(t.object) for t in T if t.relation == PASSENGER and vis(t.subject) == wife}
    sp = one("рейс в Сан-Паулу", {f for f in flights if dest.get(f) == CITY})
    d1 = date.fromisoformat(sp.partition("#")[2]) if sp else None
    her_photos = {t.object for t in T if t.relation == ON_PHOTO and vis(t.subject) == wife}
    hotel = one("отель по вывеске", {w.media[p]["place"] for p in her_photos
                                     if w.media[p].get("caption") == "вывеска" and d1
                                     and 0 <= (date.fromisoformat(w.media[p]["date"]) - d1).days <= 2})
    code = one("код отеля на картинке", {vis(t.object) for t in T if t.relation == CODE and vis(t.subject) == hotel})
    thread = one("тема слива: код и месяц в названии",
                 {k for k, v in w.media.items() if isinstance(v, dict) and v.get("type") == "thread" and code
                  and code in v["title"] and d1 and v["month"] == d1.month})
    link = one("ссылка на полную выгрузку", {vis(t.object) for t in T if t.relation == LINK and thread
                                             and t.site + t.page == thread})
    dump = w.media.get(link, {}).get("leak") if link else None
    rows = w.media[dump]["rows"] if dump else []
    # маска жены — по её имени латиницей, как в регистрации отеля
    wl = mask(_latin(w, wife)) if wife else ""
    room = one("номер жены в выгрузке", {(r[2], r[3], r[4]) for r in rows if r[1] == wl and d1 and r[3] == d1.isoformat()})
    m = one("маска второго гостя", {r[1] for r in rows if room and r[2] == room[0] and r[3] == room[1] and r[1] != wl})
    persons = set(w.persons)
    on_pages = {ent(x) for t in T for x in (t.subject, t.object)} & persons
    seen["имён под маску на страницах"] = len({vis(x) for x in on_pages if m and mask(_latin(w, vis(x))) == m})
    if m and seen["имён под маску на страницах"] < 3:
        bad.append("маска сама по себе однозначна")
    pairs = Counter((r[2], r[3], r[4]) for r in rows)
    seen["двухместных номеров в её выгрузке"] = sum(1 for v in pairs.values() if v > 1)
    if seen["двухместных номеров в её выгрузке"] < 4:
        bad.append("двухместных номеров в её выгрузке мало: номер находится перебором")
    stay = (date.fromisoformat(room[1]), date.fromisoformat(room[2])) if room else None

    def in_stay(d: str) -> bool:
        return bool(stay) and stay[0] <= date.fromisoformat(d) <= stay[1]

    trk = {t.site for t in T if t.relation == TRAINED}
    athletes = {(t.site, t.page): ent(t.subject) for t in T if t.relation == AVATAR and t.site in trk}
    name_of = {pg: vis(e) for pg, e in athletes.items()}
    addresses = {vis(t.object) for t in T if t.relation == ADDRESS and vis(t.subject) == hotel}
    runs = [(t.site, w.media[t.object]) for t in T if t.relation == TRAINED and hotel and in_stay(w.media[t.object]["date"])
            and w.media[t.object]["start"] == hotel]
    if any(r["label"] not in addresses | {hotel} for _, r in runs):
        bad.append("старт у отеля подписан ни названием, ни адресом")
    p_run = {(s, r["athlete"]) for s, r in runs}
    p_mask = {pg for pg in athletes if m and mask(_latin(w, name_of[pg])) == m}
    bshots = {t.object for t in T if t.relation == BACKGROUND and hotel and w.media[t.object].get("place") == hotel
              and in_stay(w.media[t.object]["date"])}
    # на заднем плане узнаются только крупные приметы
    seen_big = defaultdict(set)    # крупные приметы -> дни, когда такой человек был за завтраком
    for t in T:
        if t.relation == BACKGROUND and t.object in bshots:
            seen_big[big(w.faces[ent(t.subject)])].add(w.media[t.object]["date"])
    p_back = {pg for pg in athletes if athletes[pg] in w.faces and big(w.faces[athletes[pg]]) in seen_big}
    from . import compose
    for k in {t.object for t in T if t.relation == BACKGROUND}:
        n_back = sum(1 for t in T if t.relation == BACKGROUND and t.object == k)
        if k in bshots and n_back > len(compose.scene(w.media[k]["scene"])[1].get("back", [])):
            bad.append("на снимке завтрака людей больше, чем мест на заднем плане")
    seen["бегали от отеля в её дни"] = sorted(name_of[pg] for pg in p_run)
    seen["людей на заднем плане за завтраками в её дни"] = len(seen_big)
    seen["спортсменов под маску"] = len(p_mask)
    if len(p_run) < 2:
        bad.append("трекер сам по себе однозначен")
    if len(seen_big) < 2:
        bad.append("фото завтрака само по себе однозначно")
    for name, a, b in (("маска и пробежка", p_mask, p_run), ("маска и завтрак", p_mask, p_back),
                       ("пробежка и завтрак", p_run, p_back)):
        seen[name] = sorted(f"{name_of[pg]} {pg[0]}{pg[1]}" for pg in a & b)
        if len(a & b) < 2:
            bad.append(f"{name} уже однозначны")
    page = one("любовник: все три доказательства", p_mask & p_run & p_back)
    # привязка к её номеру по датам: в день, когда он за завтраком, под маску в отеле записан только её номер
    all_rows = {(r[1], r[2], r[3], r[4]) for v in w.media.values() if isinstance(v, dict) and v.get("hotel") == hotel
                and v.get("head") == GUEST_HEAD and "rows" in v for r in v["rows"]}

    def pinned(pg) -> bool:
        days = seen_big.get(big(w.faces[athletes[pg]]), set())
        return any({(r[1], r[2], r[3]) for r in all_rows if r[0] == m and r[2] < d <= r[3]} == {room} for d in days)

    if page and not pinned(page):
        bad.append("по датам любовник не привязан к её номеру")
    for pg in (p_mask & p_back) - {page}:
        if pinned(pg):
            bad.append(f"по датам к её номеру привязан и {name_of[pg]}")
    cheap = {(s, r["athlete"]) for s, r in runs if r["label"] == hotel} & p_mask
    seen["дешёвый путь: название отеля на карте и маска"] = sorted(f"{name_of[pg]} {pg[0]}{pg[1]}" for pg in cheap)
    if not cheap or page in cheap:
        bad.append("дешёвый путь не ведёт к ложному бегуну")
    players = {pg for pg in p_mask if any(t.relation == PLAYER and (t.site, t.page) == pg for t in T)}
    seen["футболистов под маску"] = len(players)
    if len(players) < 2:
        bad.append("под маску футболист только один")
    if page and f"{page[0]}{page[1]}" != w.story.get("страница ответа"):
        bad.append(f"цепочка ведёт к {page}, а ответ {w.story.get('страница ответа')}")
    return bad, seen


def _latin(w: World, name: str) -> str:
    return name if name.isascii() else __import__("generator.translit", fromlist=["translit"]).translit(name)
