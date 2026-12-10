"""База связей и решатель.

  python tools/kb.py solve "ВОПРОС"          — разбор вопроса, ответы по силе доказательства,
                                              цепочки и какие картинки прочитать, чтобы проверить
  python tools/kb.py solve-many questions.txt — все вопросы разом; подробности в data/solve/N.txt
  python tools/kb.py about "ИМЯ ИЛИ ЗНАЧЕНИЕ" — всё, что известно о сущности
  python tools/kb.py images РОД [--near ИМЯ] [--site-like СЛОВО] [--who ИМЯ] [--from ДАТА] [--to ДАТА]
                                            — картинки этого рода (см. data/images.tsv); даты — ГГГГ-ММ-ДД
  python tools/kb.py mask "O***** B******"   — все имена, которые подходят под маску из слива
  python tools/kb.py sheet ФАЙЛ.txt [--scale 0.4]
                                            — склеить картинки из списка в листы для чтения
  python tools/kb.py add СВЯЗЬ ЧТО С_ЧЕМ [ДАТА] --image /сайт/img/файл.jpg
                                            — записать прочитанное с картинки
  python tools/kb.py undo                    — убрать последнюю запись add (опечатка)
  python tools/kb.py strips ФАЙЛ.txt         — полосы имён: строка с фамилией из каждого талона
  python tools/kb.py mark /сайт/img/файл.jpg ... или СПИСОК.txt
                                            — отметить прочитанные картинки

Связи: сотрудник, телефон, указал телефон, пассажир, рейс в город, отменён, владелец машины,
хозяин питомца, пациент клиники, супруг, брат или сестра, участник, мероприятие в городе,
живёт в городе. Рейс — «KB 568» и дата «2026-01-20».
"""

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (CYR, DATA, FACTS, IMAGE_FACTS, IMAGES, MIRROR, fetch_all, key, local, nominatives,  # noqa: E402
                    skeleton, translit)

PERSON_SIDES = {"сотрудник": "a", "телефон": "a", "пассажир": "a", "владелец машины": "a",
                "хозяин питомца": "a", "участник": "a", "живёт в городе": "a",
                "супруг": "ab", "брат или сестра": "ab"}
SYMMETRIC = {"супруг", "брат или сестра"}
ANSWER = "?ответ"
FLIGHT_RX = re.compile(r"[A-Z]{2} \d{3}")

# Вопросы задания: заготовка вопроса -> путь по связям. «?x» — неизвестное, «{x}» — из вопроса.
QUESTIONS = [
    (r"Кто из сотрудников организации «(?P<org>.+)» летал в (?P<city>.+) вместе с супругом или супругой\?",
     [(ANSWER, "сотрудник", "{org}"), (ANSWER, "супруг", "?s"), (ANSWER, "пассажир", "?f"),
      ("?s", "пассажир", "?f"), ("?f", "рейс в город", "{city}")]),
    (r"Кто из сотрудников организации «(?P<org>.+)» летал в (?P<city>.+)\?",
     [(ANSWER, "сотрудник", "{org}"), (ANSWER, "пассажир", "?f"), ("?f", "рейс в город", "{city}")]),
    (r"В какой организации работает человек, который подписывается ником «(?P<nick>.+)»\?",
     [("{nick}", "указал телефон", "?ph"), ("?p", "телефон", "?ph"), ("?p", "сотрудник", ANSWER)]),
    (r"В какой город летал владелец машины с номером (?P<plate>.+)\?",
     [("?p", "владелец машины", "{plate}"), ("?p", "пассажир", "?f"), ("?f", "рейс в город", ANSWER)]),
    (r"Где работает хозяин питомца по кличке «(?P<pet>.+)», которого лечили в ветклинике «(?P<clinic>.+)»\?",
     [("{pet}", "пациент клиники", "{clinic}"), ("?p", "хозяин питомца", "{pet}"), ("?p", "сотрудник", ANSWER)]),
    (r"Где работает супруг или супруга владельца машины с номером (?P<plate>.+)\?",
     [("?p", "владелец машины", "{plate}"), ("?p", "супруг", "?s"), ("?s", "сотрудник", ANSWER)]),
    (r"В каком городе проходило мероприятие, в котором участвовал человек с ником «(?P<nick>.+)»\?",
     [("{nick}", "указал телефон", "?ph"), ("?p", "телефон", "?ph"), ("?p", "участник", "?e"),
      ("?e", "мероприятие в городе", ANSWER)]),
    (r"Где работает супруг или супруга человека, который подписывается ником «(?P<nick>.+)»\?",
     [("{nick}", "указал телефон", "?ph"), ("?p", "телефон", "?ph"), ("?p", "супруг", "?s"),
      ("?s", "сотрудник", ANSWER)]),
    (r"В какой город летал супруг или супруга хозяина питомца по кличке «(?P<pet>.+)», "
     r"которого лечили в ветклинике «(?P<clinic>.+)»\?",
     [("{pet}", "пациент клиники", "{clinic}"), ("?p", "хозяин питомца", "{pet}"), ("?p", "супруг", "?s"),
      ("?s", "пассажир", "?f"), ("?f", "рейс в город", ANSWER)]),
    (r"В какой город летал супруг или супруга брата или сестры человека, который подписывается ником «(?P<nick>.+)»\?",
     [("{nick}", "указал телефон", "?ph"), ("?p", "телефон", "?ph"), ("?p", "брат или сестра", "?b"),
      ("?b", "супруг", "?s"), ("?s", "пассажир", "?f"), ("?f", "рейс в город", ANSWER)]),
    (r"В какой город летал супруг или супруга человека, который подписывается ником «(?P<nick>.+)»\?",
     [("{nick}", "указал телефон", "?ph"), ("?p", "телефон", "?ph"), ("?p", "супруг", "?s"),
      ("?s", "пассажир", "?f"), ("?f", "рейс в город", ANSWER)]),
    (r"В какой город летал брат или сестра владельца машины с номером (?P<plate>.+)\?",
     [("?p", "владелец машины", "{plate}"), ("?p", "брат или сестра", "?b"), ("?b", "пассажир", "?f"),
      ("?f", "рейс в город", ANSWER)]),
]

# какие картинки могут добавить связь
IMAGE_FOR = {"пассажир": ["посадочный талон"], "владелец машины": ["машина с номером"],
             "телефон": ["список членов клуба", "визитка"], "указал телефон": ["телефон"],
             "сотрудник": ["визитка", "бейдж"], "супруг": ["семейное древо"], "брат или сестра": ["семейное древо"],
             "рейс в город": ["табло"], "участник": ["итоги мероприятия", "бейдж"],
             "мероприятие в городе": ["афиша"], "хозяин питомца": ["итоги выставки питомцев"]}


_cache: dict = {}


def read_tsv(path: Path) -> list[list[str]]:
    if path == IMAGES and path in _cache:
        return _cache[path]
    rows = _read_tsv(path)
    if path == IMAGES:
        _cache[path] = rows
    return rows


def _read_tsv(path: Path) -> list[list[str]]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [r for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)][1:]


class KB:
    def __init__(self) -> None:
        rows = read_tsv(FACTS)
        rows += [r[:7] + ["картинка"] for r in read_tsv(IMAGE_FACTS)]
        # (у строк из картинок восьмое поле — «картинка», сама картинка — в image_facts.tsv)
        self.rows = rows
        # --- люди: падежи, транслит, английские имена кириллицей ---
        spell = Counter()
        from_table = set()
        for r in rows:
            for side in PERSON_SIDES.get(r[0], ""):
                v = r[1] if side == "a" else r[2]
                if " " in v:
                    spell[v] += 1
                    if r[7] in ("таблица", "картинка"):
                        from_table.add(v)
        self.person_key: dict[str, str] = {}
        for v in spell:
            best = v
            if CYR.search(v) and v not in from_table:
                cands = [c for c in nominatives(v) if c in spell and c != v]
                if cands:
                    best = max(cands, key=lambda c: (c in from_table, spell[c]))
            self.person_key[v] = key(best)
        cyr_keys = {k for v, k in self.person_key.items() if CYR.search(v)}
        lat_keys = {k for v, k in self.person_key.items() if not CYR.search(v)}
        # Англичанина пишут латиницей «Grace Carrow», кириллицей — «Грейс Кэрроу»: транслит не совпадёт,
        # сводим по звуку. Сводим только сирот (у кириллицы нет своей латиницы и наоборот), только
        # однозначные пары и только если латинское имя не похоже на транслит русского имени и фамилии:
        # иначе Viktoriia Rusuk слилась бы с Виктором Русуком.
        first = {k.split()[0] for k in cyr_keys}
        last = {k.split()[-1] for k in cyr_keys}
        latin_only = {k for k in lat_keys - cyr_keys if not (k.split()[0] in first and k.split()[-1] in last)}
        by_skel, lat_skel = defaultdict(set), defaultdict(set)
        for k in cyr_keys - lat_keys:
            by_skel[skeleton(k)].add(k)
        for k in latin_only:
            lat_skel[skeleton(k)].add(k)
        alias = {}
        for sk, lats in lat_skel.items():
            if len(lats) == 1 and len(by_skel.get(sk, ())) == 1:
                alias[next(iter(by_skel[sk]))] = next(iter(lats))
        self.person_key = {v: alias.get(k, k) for v, k in self.person_key.items()}
        self.display = defaultdict(Counter)
        for v, k in self.person_key.items():
            self.display[k][v] += spell[v]
        self.names = defaultdict(Counter)
        for r in rows:
            self.names[key(r[1])][r[5] if r[0] in ("рейс в город", "отменён", "пассажир") else r[1]] += 1
            self.names[key(r[2])][r[2]] += 1
        # --- хозяева блогов: о ком больше всего страниц сайта ---
        pages_of = defaultdict(lambda: defaultdict(set))
        for r in rows:
            for side in PERSON_SIDES.get(r[0], ""):
                v = r[1] if side == "a" else r[2]
                if v in self.person_key:
                    pages_of[r[4].split("/")[0]][self.person_key[v]].add(r[4])
        self.owner = {}
        # завсегдатаи сайта — двое, о ком больше всего его страниц: безымянные талоны
        # на сайте чаще всего их (проверено чтением), хотя бывают и чужие
        self.regulars = {site: [p for p, _ in sorted(people.items(), key=lambda x: -len(x[1]))[:2]]
                         for site, people in pages_of.items()}
        for site, people in pages_of.items():
            best, pg = max(people.items(), key=lambda x: len(x[1]))
            sur = translit(self.show_raw(best).split()[-1]).lower() if " " in self.show_raw(best) else ""
            if len(pg) >= 2 and sur and site.startswith(sur + "-"):
                self.owner[site] = best
        # --- связи ---
        self.cancelled = {key(r[1]) for r in rows if r[0] == "отменён"}
        self.by_s = defaultdict(list)
        self.by_o = defaultdict(list)
        self.skipped = []  # поездки на отменённые рейсы: в цепочки не идут, about их показывает
        for r in rows:
            rel, a, b = r[0], self.k(r[0], r[1], "a"), self.k(r[0], r[2], "b")
            if rel == "пассажир" and b in self.cancelled:
                self.skipped.append((a, b, r))
                continue
            for s, o in ((a, b), (b, a)) if rel in SYMMETRIC else ((a, b),):
                item = (s, o, r)
                self.by_s[(rel, s)].append(item)
                self.by_o[(rel, o)].append(item)

    def show_raw(self, k: str) -> str:
        return self.display[k].most_common(1)[0][0] if k in self.display else k

    def k(self, rel: str, v: str, side: str) -> str:
        if side in PERSON_SIDES.get(rel, "") and v in self.person_key:
            return self.person_key[v]
        return key(v)

    def entity(self, v: str) -> str:
        if v in self.person_key:
            return self.person_key[v]
        for c in nominatives(v):
            if c in self.person_key:
                return self.person_key[c]
        return key(v)

    def show(self, k: str) -> str:
        if k in self.display:
            return self.display[k].most_common(1)[0][0]
        if k in self.names:
            return self.names[k].most_common(1)[0][0]
        return k

    def join(self, pattern, given):
        """Все цепочки по пути. Возвращает (полные цепочки, тупики): тупик — подстановка,
        которую не удалось продолжить, и номер шага, на котором она оборвалась."""
        results = [({}, [])]
        dead = []
        for step, (s, r, o) in enumerate(pattern):
            nxt = []
            for b, used in results:
                before = len(nxt)
                sv = given.get(s[1:-1]) if s.startswith("{") else b.get(s)
                ov = given.get(o[1:-1]) if o.startswith("{") else b.get(o)
                pool = self.by_s.get((r, sv), []) if sv else self.by_o.get((r, ov), []) if ov else []
                for ts, to, row in pool:
                    if (sv and ts != sv) or (ov and to != ov):
                        continue
                    b2 = dict(b)
                    b2.setdefault(s, ts)
                    b2.setdefault(o, to)
                    nxt.append((b2, used + [row]))
                if len(nxt) == before:
                    dead.append((step, b, used))
            results = nxt
        return results, dead


def strength(by_answer):
    total = sum(len(c) for c in by_answer.values())
    return {a: sum(len(ch) for ch in cs) - (total - len(cs)) for a, cs in by_answer.items()}


def solve(question: str, kb: "KB | None" = None) -> None:
    kb = kb or KB()
    for rx, pattern in QUESTIONS:
        m = re.fullmatch(rx, question.strip())
        if m:
            break
    else:
        print("Вопрос не узнан: допишите заготовку в QUESTIONS")
        return
    given = {name: kb.entity(v) for name, v in m.groupdict().items()}
    print("Путь:", " → ".join(f"{s} —{r}— {o}" for s, r, o in pattern))
    print("Из вопроса:", given)
    full, dead = kb.join(pattern, given)
    by_answer = defaultdict(list)
    for b, used in full:
        by_answer[b[ANSWER]].append(used)
    st = strength(by_answer)
    print("\nОтветы по силе доказательства (сумма длин цепочек к ответу минус число цепочек к другим):")
    if not st:
        print("  ни одной полной цепочки")
    for a, v in sorted(st.items(), key=lambda x: -x[1]):
        print(f"  {kb.show(a)}: сила {v}, цепочек {len(by_answer[a])}")
    for a, _ in sorted(st.items(), key=lambda x: -x[1])[:3]:
        print(f"\nЦепочки к «{kb.show(a)}»:")
        for used in by_answer[a][:4]:
            print("   " + "  |  ".join(fmt(r) for r in used))
    done = read_images()
    # Тупики: цепочка дошла до человека, но дальше по тексту ничего нет. Продолжение
    # может быть на картинке — её надо прочитать и записать командой add.
    gaps = defaultdict(set)
    lost = []  # люди, у которых не хватает только талона, а рядом с ними талонов нет
    for step, b, used in dead:
        s_, r_, o_ = pattern[step]
        who = b.get(s_) if b.get(s_) in kb.display else b.get(o_) if b.get(o_) in kb.display else None
        if who is None and r_ in ("рейс в город", "мероприятие в городе") and b.get(s_):
            who = b.get(s_)
        gaps[(step, r_, who)].add(tuple(fmt(r) for r in used))
    if gaps:
        print("\nТупики — цепочки, которые обрываются; продолжение может быть на картинке:")
        for (step, r_, who), chains in sorted(gaps.items(), key=lambda x: (x[0][0], str(x[0][2]))):
            if who is None:
                counts = Counter(row[2] for row in read_tsv(IMAGES) if row[2] in IMAGE_FOR.get(r_, []))
                print(f"  шаг {step + 1} «{r_}»: известного человека нет; просмотрите все картинки родов "
                      + ", ".join(f"«{c}» ({n} шт.)" for c, n in sorted(counts.items(), key=lambda x: x[1]))
                      + ", начиная с самого малочисленного: kb.py images РОД > data/list.txt; kb.py sheet data/list.txt")
                continue
            if r_ == "рейс в город":
                imgs = board_images(who, kb)
            elif r_ == "мероприятие в городе":
                imgs = poster_images(kb, who)
            else:
                imgs = near_images(kb, who, IMAGE_FOR.get(r_, []))
            imgs = [x for x in imgs if x[1] not in done]
            if r_ == "пассажир" and not imgs:
                lost.append(who)
            print(f"  шаг {step + 1} «{r_}» у «{kb.show(who)}» (цепочек до него: {len(chains)}): "
                  + (", ".join(x[1] for x in imgs[:8]) or "картинок рядом нет"))
    # картинки рядом с тем, что дано в вопросе (ник, номер): там бывает телефон или номер картинкой
    for v in m.groupdict().values():
        imgs = [r for r in read_tsv(IMAGES) if v in r[4] and r[1] not in done]
        if imgs:
            print(f"\nКартинки рядом с «{v}»: " + ", ".join(f"{x[1]} ({x[2]})" for x in imgs[:8]))
    # итоги мероприятия лежат под страницей мероприятия: там бывает афиша картинкой
    parents = {r[4].rsplit("/itogi", 1)[0] for _, used in full for r in used if r[4].endswith("/itogi")}
    posters = [r for r in read_tsv(IMAGES) if r[2] == "афиша" and r[0] in parents and r[1] not in done]
    if posters:
        print("\nАфиши на страницах мероприятий из цепочек (название и город на картинке): "
              + ", ".join(x[1] for x in posters[:8]))
    # люди из цепочек двух ведущих ответов — первыми: их талоны и номера решают, кто впереди
    order = [a for a, _ in sorted(st.items(), key=lambda x: -x[1])]
    bindings = defaultdict(list)
    for b, _ in full:
        bindings[b[ANSWER]].append(b)
    people = list(dict.fromkeys(v for a in order for b in bindings[a] for v in b.values() if v in kb.display))
    useful = [c for _, r, _ in pattern for c in IMAGE_FOR.get(r, [])
              if c in ("посадочный талон", "машина с номером", "визитка")]
    extra = [(p, [x for x in near_images(kb, p, useful) if x[1] not in done]) for p in people] if useful else []
    extra = [(p, i) for p, i in extra if i]
    if extra:
        print("\nКартинки у людей из полных цепочек, сначала у ведущих ответов (могут добавить цепочки):")
        for p, imgs in extra[:15]:
            print(f"  {kb.show(p)}: " + ", ".join(f"{x[1]} ({x[2]})" for x in imgs[:6]))
    # Перевес мал: недостающие звенья ищутся сплошным чтением, по шагам пути. Сканы без имён
    # в тексте (итоги выставок, семейные древа, списки клубов) рядом с человеком не найти — их
    # немного, их читают целиком листами. Талон без подписи лежит где угодно, чаще на форуме:
    # из каждого талона вырезается строка с фамилией, и все талоны умещаются на 20 листов.
    # Ранние шаги — первыми: прочитанные сканы добавляют новые тупики для талонов.
    ranked = sorted(st.values(), reverse=True)
    small = len(ranked) > 1 and ranked[0] - ranked[1] < max(4, ranked[0] // 3)
    if len(ranked) > 1 and ranked[0] == ranked[1]:
        print("\nНичья: значит, найдены не все следы. Не выбирайте ответ сами — найдите недостающие звенья ниже.")
    if small or (not ranked and lost):
        scans = ("итоги выставки питомцев", "семейное древо", "список членов клуба")
        counts = Counter(row[2] for row in read_tsv(IMAGES) if row[1] not in done and row[2] in scans)
        actions = []
        for _, r, _ in pattern:
            for c in IMAGE_FOR.get(r, []):
                f = f"data/{c.split()[0]}.txt"
                if c in scans and counts[c] and all(c not in a for a in actions):
                    actions.append(f"сканы «{c}» ({counts[c]} шт.) целиком: kb.py images \"{c}\" > {f}; "
                                   f"kb.py sheet {f}; прочитав все листы, kb.py mark {f}")
            if r == "пассажир" and lost and not any("полосы" in a for a in actions):
                names = ", ".join(sorted({latin_name(kb, w) for w in lost}))
                actions.append("полосы имён всех талонов: kb.py images \"посадочный талон\" > data/talony.txt; "
                               "kb.py strips data/talony.txt — ищите фамилии из тупиков «пассажир»: " + names
                               + ". Номер полосы = номер строки в data/talony.txt; найденный талон прочитайте "
                               "целиком и запишите add, затем снова solve (появятся новые фамилии — ищите их на тех же листах)")
        if actions:
            print("\nПеревес мал: найдите недостающие звенья сплошным чтением, по шагам пути. После каждого "
                  "пункта снова запустите solve и остановитесь, когда лидер оторвётся:")
            for n, a in enumerate(actions, 1):
                print(f"  {n}. {a}")


def latin_name(kb: KB, person_key: str) -> str:
    """Как имя написано на талоне: «ФАМИЛИЯ/ИМЯ» латиницей."""
    latin = [v for v, _ in kb.display[person_key].most_common() if not CYR.search(v)]
    first, _, last = (latin[0] if latin else translit(kb.show(person_key))).partition(" ")
    return f"{last.upper()}/{first.upper()}"


def read_images() -> set[str]:
    """Картинки, которые уже прочитаны: записаны командой add или отмечены командой mark."""
    done = {r[7] for r in read_tsv(IMAGE_FACTS) if len(r) > 7}
    marks = DATA / "read_images.txt"
    if marks.exists():
        done |= set(marks.read_text().split())
    return done


def board_images(flight_key: str, kb: "KB | None" = None):
    """Табло картинкой на день рейса: «kb 568|2026-01-20» -> фото табло за 2026-01-20.
    Номер рейса всегда вылетает из одного аэропорта: если он есть на табло других дней,
    нужны только табло этого аэропорта."""
    number, _, day = flight_key.partition("|")
    boards = [r for r in read_tsv(IMAGES) if day and r[2] == "табло" and r[0].endswith("/tablo/" + day)]
    if kb is None:
        return boards
    home = {r[4].split("/")[0] for r in kb.rows if r[0] == "рейс в город" and key(r[1]).startswith(number + "|")
            and "/tablo/" in r[4]}
    return [r for r in boards if r[0].split("/")[0] in home] if home else boards


def poster_images(kb: KB, event_key: str):
    """Афиша картинкой: итоги мероприятия лежат под страницей самого мероприятия."""
    pages = {r[4] for r in kb.rows if r[0] == "участник" and key(r[2]) == event_key}
    parents = {p.rsplit("/itogi", 1)[0] for p in pages if p.endswith("/itogi")}
    return [r for r in read_tsv(IMAGES) if r[2] == "афиша" and r[0] in parents]


def fmt(r) -> str:
    return f"{r[4]}: {r[5]} —{r[0]}— {r[6]}{' ' + r[3] if r[3] else ''} [{r[7]}]"


def near_images(kb: KB, person_key: str, classes=None):
    """Картинки, которые могут быть о человеке, от верных к догадкам:
    1) он назван в подписи к картинке; 2) это его блог — хозяин блога тот, о ком больше всего
    страниц сайта, адрес блога начинается с его фамилии латиницей; 3) талон без имени на сайте,
    где он один из двух завсегдатаев; 4) он упомянут в абзаце перед картинкой.
    Блогов с одной фамилией бывает несколько, талоны бывают чужие: имя на картинке сверяйте."""
    ranked = []
    for row in read_tsv(IMAGES):
        page, src, cls, cap, who = row[:5]
        if classes and cls not in classes:
            continue
        site = page.split("/")[0]
        mine = any(kb.entity(w.strip()) == person_key for w in who.split(";") if w.strip())
        anon = cls in ("посадочный талон", "машина с номером")
        if mine and " — " in cap:
            ranked.append((0, row))
        elif anon and kb.owner.get(site) == person_key:
            ranked.append((1, row))
        elif cls == "посадочный талон" and " — " not in cap and person_key in kb.regulars.get(site, ()):
            ranked.append((2, row))
        elif mine:
            ranked.append((3, row))
    return [row for _, row in sorted(ranked, key=lambda x: x[0])]


def suggest(kb: KB, step, partial) -> None:
    s, r, o = step
    classes = IMAGE_FOR.get(r, [])
    print(f"Связь «{r}» может быть только на картинках: {', '.join(classes) or '—'}.")
    people = {b.get(s) for b, _ in partial if b.get(s) in kb.display} | {b.get(o) for b, _ in partial if b.get(o) in kb.display}
    if people:
        for p in sorted(people)[:15]:
            imgs = near_images(kb, p, classes)
            print(f"  {kb.show(p)}: " + (", ".join(f"{x[1]}" for x in imgs[:8]) or "рядом картинок нет"))
    else:
        n = sum(1 for row in read_tsv(IMAGES) if row[2] in classes)
        print(f"  Известного человека на этом шаге нет: нужно просмотреть все картинки этих родов ({n} шт.):")
        print(f"  python tools/kb.py images \"{classes[0] if classes else ''}\" > data/list.txt && python tools/kb.py sheet data/list.txt")


def about(v: str) -> None:
    """Все связи сущности: исходящие (—связь→) и входящие (←связь—). Рейс без даты — все его даты."""
    kb = KB()
    k = kb.entity(v)
    keys = {k}
    if FLIGHT_RX.fullmatch(v.strip()):
        keys = {x for _, x in list(kb.by_s) + list(kb.by_o) if x.startswith(k + "|")}
    print("Ключ:", k, f"(дат: {len(keys)})" if len(keys) > 1 else "", "| написания:", dict(kb.display.get(k, {})))
    for (rel, s), items in sorted(kb.by_s.items()):
        if s in keys:
            for _, o, r in items:
                other = r[6] if kb.k(rel, r[1], "a") in keys else r[5]
                print(f"  {s.partition('|')[2]} —{rel}→ {other}  {r[3]}  [{r[4]}, {r[7]}]")
    for (rel, o), items in sorted(kb.by_o.items()):
        if o in keys and rel not in SYMMETRIC:
            for s, _, r in items:
                print(f"  {o.partition('|')[2]} ←{rel}— {r[5]}  {r[3]}  [{r[4]}, {r[7]}]")
    for a, b, r in kb.skipped:
        if a in keys or b in keys:
            print(f"  {r[5]} —пассажир→ {r[6]} {r[3]}  РЕЙС ОТМЕНЁН, в цепочки не идёт  [{r[4]}, {r[7]}]")


def images(cls: str, near: str | None, site_like: str | None, who_like: str | None = None,
           date_from: str | None = None, date_to: str | None = None) -> None:
    kb = KB() if near else None
    rows = near_images(kb, kb.entity(near), [cls] if cls else None) if near else read_tsv(IMAGES)
    for r in rows:
        page, src, c, cap, who = r[:5]
        day = r[5] if len(r) > 5 else ""
        if cls and c != cls:
            continue
        if site_like and site_like not in page:
            continue
        if who_like and key(who_like) not in key(who):
            continue
        if (date_from or date_to) and not (day and (date_from or "") <= day <= (date_to or "9999")):
            continue
        print(f"{src}\t{page}\t{c}\t{cap}\t{who}\t{day}")


def mask_names(pattern: str) -> None:
    """Имена под маску из слива: первая буква и звёздочки по числу букв, например «O***** B******».
    Сравнивается латинское написание; русские имена — в транслите, как в регистрации отеля."""
    import re as _re
    words = pattern.split()
    rx = _re.compile(r"\s+".join(_re.escape(w[0]) + r"[a-z]{%d}" % (len(w) - 1) for w in words) + r"$", _re.I)
    names: dict[str, set[str]] = {}
    for r in read_tsv(FACTS):
        for v in (r[5], r[6]):
            if v and len(v.split()) == len(words):
                lat = v if v.isascii() else translit(v)
                if rx.match(lat):
                    names.setdefault(v, set()).add(r[4])
    for r in read_tsv(IMAGES):
        for v in r[4].split("; "):
            lat = v if v.isascii() else translit(v)
            if v and rx.match(lat):
                names.setdefault(v, set()).add(r[0])
    for v, pages in sorted(names.items()):
        print(f"{v}\t{len(pages)} стр.\t" + " ".join(sorted(pages)[:6]))
    if not names:
        print("Под маску никто не подходит.")


SHEET_SIDE = 1500  # больше Read всё равно уменьшит, и мелкий текст перестанет читаться


def name_band(im):
    """Строка «PASSENGER / ФАМИЛИЯ/ИМЯ» посадочного талона. Талон — светлая карточка с тёмной
    шапкой на тёмном фоне, чуть наклонная; имя — сразу под шапкой, в левых трёх пятых."""
    import numpy as np

    g = np.asarray(im.convert("L")) > 170
    rows = np.where(g.sum(1) > 0.3 * g.shape[1])[0]
    cols = np.where(g.sum(0) > 0.3 * g.shape[0])[0]
    if not len(rows) or not len(cols):
        return im
    top, h, left, w = rows[0], rows[-1] - rows[0], cols[0], cols[-1] - cols[0]
    return im.crop((left, top, left + int(0.62 * w), top + int(0.34 * h)))


def get_images(items: list[str]) -> None:
    """Скачать картинки и напечатать их пути в зеркале — их открывают инструментом Read."""
    srcs = []
    for it in items:
        if it.startswith("/"):
            srcs.append(it.split("\t")[0])
        else:
            srcs += [ln.split("\t")[0] for ln in Path(it).read_text().splitlines() if ln.strip()]
    fetch_all(srcs)
    for s_ in srcs:
        print(local(s_) if local(s_).exists() else f"не скачалось: {s_}")


def strips(listfile: str) -> None:
    """Полосы имён: из каждого талона вырезается строка с фамилией, на лист их входит около 200.
    Так ищут нужные фамилии сразу во всех талонах; найденный талон потом читают целиком."""
    sheet(listfile, scale=0.6, crop=name_band, label=(26, 16), sub="strips")


def sheet(listfile: str, per: int = 0, scale: float = 0.6, crop=None, label=(44, 30), sub: str = "") -> None:
    """Склеить картинки в листы с номерами: один Read вместо нескольких. Картинки уменьшаются
    до 0,6 и укладываются рядами в лист 1500×1500: сканов итогов и талонов входит около 20,
    текст читается. Номера машин крупные: --scale 0.4 кладёт их ещё плотнее."""
    from PIL import Image, ImageDraw

    srcs = [line.split("\t")[0] for line in Path(listfile).read_text().splitlines() if line.strip()]
    fetch_all(srcs)
    out = DATA / "sheets" / (Path(listfile).stem + (f"-{sub}" if sub else ""))
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("sheet-*.jpg"):
        old.unlink()

    def load(s):
        if not local(s).exists():   # не скачалась: серый квадрат, номера не сдвигаются
            return Image.new("RGB", (120, 80), "grey")
        im = Image.open(MIRROR / s.lstrip("/")).convert("RGB")
        if crop:
            im = crop(im)
        if scale != 1.0:
            im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))))
        if crop:  # полоса: номер — на белом поле слева, чтобы не закрывать фамилию
            pad = Image.new("RGB", (im.width + label[0] + 2, im.height), "white")
            pad.paste(im, (label[0] + 2, 0))
            im = pad
        return im

    def flush(group, n):
        rows, row, x, y, h = [], [], 0, 0, 0
        for num, s, im in group:
            if row and x + im.width > SHEET_SIDE:
                rows.append((y, row))
                y, x, h, row = y + h, 0, 0, []
            row.append((x, num, s, im))
            x, h = x + im.width, max(h, im.height)
        rows.append((y, row))
        width = max(x + im.width for _, r in rows for x, _, _, im in r)
        canvas = Image.new("RGB", (width, y + h), "white")
        d = ImageDraw.Draw(canvas)
        for ry, r in rows:
            for rx, num, _, im in r:
                canvas.paste(im, (rx, ry))
                ly = ry if crop else ry + im.height - label[1]   # у фото метка внизу: не закрывает голову
                d.rectangle([rx, ly, rx + label[0], ly + label[1]], fill="yellow")
                d.text((rx + 3, ly + 2), str(num), fill="black")
        name = out / f"sheet-{n:03d}.jpg"
        canvas.save(name, quality=88)
        if crop or len(srcs) > 60:  # картинок сотни: путь — строка с этим номером в списке
            print(f"{name}: {group[0][0]}–{group[-1][0]}")
        else:
            print(name, " ".join(f"{num}={s}" for num, s, _ in group))

    group, x, y, h, n = [], 0, 0, 0, 1
    for i, s in enumerate(srcs, 1):
        im = load(s)
        nx, ny, nh = (x, y, h) if x + im.width <= SHEET_SIDE or not group else (0, y + h, 0)
        if group and (ny + max(nh, im.height) > SHEET_SIDE or (per and len(group) >= per)):
            flush(group, n)
            group, nx, ny, nh, n = [], 0, 0, 0, n + 1
        group.append((i, s, im))
        x, y, h = nx + im.width, ny, max(nh, im.height)
    if group:
        flush(group, n)


def add(rel: str, a: str, b: str, date: str | None, image: str) -> None:
    page = next((r[0] for r in read_tsv(IMAGES) if r[1] == image), image)
    if rel in ("пассажир", "рейс в город", "отменён"):
        if not date:
            sys.exit("для рейса нужна дата: ГГГГ-ММ-ДД")
        flight = b if rel == "пассажир" else a
        f = f"{flight}|{date}"
        a, b = (a, f) if rel == "пассажир" else (f, b)
    # имя, которого нет в базе, решатель не сведёт ни с кем: предупредить и подсказать написание
    kb = KB()
    for side, v in (("a", a), ("b", b)):
        if side in PERSON_SIDES.get(rel, "") and " " in v and kb.entity(v) not in kb.display:
            sk = skeleton(key(v))
            alike = sorted({kb.show_raw(k) for k in kb.display if skeleton(k) == sk})[:5]
            print(f"Внимание: «{v}» в базе нет" + (f"; похожие: {', '.join(alike)} — проверьте написание "
                                                   "на картинке; при опечатке: kb.py undo и add заново" if alike else ""))
    new = not IMAGE_FACTS.exists()
    with open(IMAGE_FACTS, "a", encoding="utf-8") as f:
        if new:
            f.write("связь\tчто\tс чем\tдата\tстраница\tкак написано (что)\tкак написано (с чем)\tкартинка\n")
        f.write("\t".join([rel, a, b, date or "", page, a, b, image]) + "\n")
    print("Записано:", rel, a, b, date or "", page)


def undo() -> None:
    """Убрать последнюю запись add — например, с опечаткой в имени."""
    lines = IMAGE_FACTS.read_text(encoding="utf-8").splitlines(keepends=True) if IMAGE_FACTS.exists() else []
    if len(lines) < 2:
        sys.exit("записей нет")
    IMAGE_FACTS.write_text("".join(lines[:-1]), encoding="utf-8")
    print("Убрано:", lines[-1].strip())


def solve_many(path: str) -> None:
    """Все вопросы файла разом: база строится один раз. Полный вывод по каждому вопросу —
    в data/solve/N.txt, здесь — лидер, второй ответ и сколько картинок предложено."""
    import contextlib
    import io

    kb = KB()
    out = DATA / "solve"
    out.mkdir(parents=True, exist_ok=True)
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*(\d+)[.)]?\s+(.+)", line)
        if not m:
            continue
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            solve(m.group(2), kb)
        text = buf.getvalue()
        (out / f"{m.group(1)}.txt").write_text(text, encoding="utf-8")
        top = re.findall(r"^  (.+?): сила (-?\d+), цепочек (\d+)", text, re.M)[:2]
        n_img = len(set(re.findall(r"/[\w.-]+/img/\w+\.(?:jpg|png)", text)))
        print(f"{m.group(1)}\t" + (" | ".join(f"{a} {v}" for a, v, _ in top) or "нет цепочек")
              + f"\tкартинок предложено: {n_img}" + ("\tперевес мал" if "Перевес мал" in text else ""))


def mark(images: list[str]) -> None:
    """Отметить картинки прочитанными: пути или файлы-списки (как от kb.py images), например
    после того как прочитаны все листы рода."""
    paths = []
    for i in images:
        if i.endswith(".txt") and Path(i).exists():
            paths += [line.split("\t")[0] for line in Path(i).read_text().splitlines() if line.strip()]
        else:
            paths.append(i)
    images = paths
    with open(DATA / "read_images.txt", "a", encoding="utf-8") as f:
        for i in images:
            f.write(i + "\n")
    print("Отмечено прочитанными:", len(images))


def main() -> None:
    import signal

    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # вывод через head обрывается без трассировки
    if len(sys.argv) == 1:
        print(__doc__)
        return
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("solve").add_argument("question")
    sub.add_parser("solve-many").add_argument("file")
    sub.add_parser("about").add_argument("value")
    p = sub.add_parser("images")
    p.add_argument("cls", nargs="?", default="")
    p.add_argument("--near")
    p.add_argument("--site-like")
    p.add_argument("--who")
    p.add_argument("--from", dest="date_from")
    p.add_argument("--to", dest="date_to")
    sub.add_parser("mask").add_argument("pattern")
    p = sub.add_parser("sheet")
    p.add_argument("listfile")
    p.add_argument("--per", type=int, default=0, help="не больше стольких картинок на лист (0 — сколько влезет)")
    p.add_argument("--scale", type=float, default=0.6, help="масштаб картинок на листе; 0.4 для номеров машин")
    sub.add_parser("strips").add_argument("listfile")
    p = sub.add_parser("get", help="скачать картинки (адреса или файл со списком) и напечатать, где они лежат")
    p.add_argument("items", nargs="+")
    p = sub.add_parser("crop", help="вырезать область каждой картинки списка в листы: --box x0,y0,x1,y1 (доли или пиксели)")
    p.add_argument("listfile")
    p.add_argument("--box", required=True)
    p.add_argument("--scale", type=float, default=1.0)
    p = sub.add_parser("add")
    p.add_argument("rel")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("date", nargs="?")
    p.add_argument("--image", required=True)
    sub.add_parser("mark").add_argument("images", nargs="+")
    sub.add_parser("undo")
    a = ap.parse_args()
    if a.cmd == "solve":
        solve(a.question)
    elif a.cmd == "solve-many":
        solve_many(a.file)
    elif a.cmd == "about":
        about(a.value)
    elif a.cmd == "images":
        images(a.cls, a.near, a.site_like, a.who, a.date_from, a.date_to)
    elif a.cmd == "mask":
        mask_names(a.pattern)
    elif a.cmd == "sheet":
        sheet(a.listfile, a.per, a.scale)
    elif a.cmd == "strips":
        strips(a.listfile)
    elif a.cmd == "get":
        get_images(a.items)
    elif a.cmd == "crop":
        box = [float(v) for v in a.box.split(",")]
        px = any(v > 1 for v in box)    # больше 1 — пиксели, иначе доли ширины и высоты

        def cut(im, b=box):
            x0, y0, x1, y1 = b if px else (b[0] * im.width, b[1] * im.height, b[2] * im.width, b[3] * im.height)
            return im.crop((int(x0), int(y0), int(min(x1, im.width)), int(min(y1, im.height))))
        sheet(a.listfile, scale=a.scale, label=(26, 16), sub="crop", crop=cut)
    elif a.cmd == "add":
        add(a.rel, a.a, a.b, a.date, a.image)
    elif a.cmd == "mark":
        mark(a.images)
    elif a.cmd == "undo":
        undo()


if __name__ == "__main__":
    main()
