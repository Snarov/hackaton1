"""Виды кейсов, сила доказательства, проверка кейса, отбор кейсов и сборка задания."""

import hashlib
import random
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Iterable

from .world import Trace, World

# Шаблон вида кейса — тройки «что — связь — с чем».
# "?имя" — неизвестное, "{имя}" — берётся из вопроса, остальное — как есть.
Pattern = tuple[tuple[str, str, str], ...]
ANSWER = "?ответ"
# связи без направления: «A — супруг — B» значит и «B — супруг — A»
SYMMETRIC = {"супруг", "брат или сестра"}
PASSENGER, STATUS, CANCELLED = "пассажир рейса", "статус рейса", "отменён"


def plural(n: int, one: str, many: str) -> str:
    """«не хватает 21 кейса», «не хватает 18 кейсов»."""
    return f"{n} {one if n % 10 == 1 and n % 100 != 11 else many}"


@dataclass(frozen=True)
class Kind:
    name: str
    question: str
    pattern: Pattern

    def slots(self) -> list[str]:
        return re.findall(r"\{([^}]+)\}", self.question)

    def parse_question(self, question: str) -> dict[str, str]:
        """Значения пропусков вопроса по его заготовке."""
        parts = re.split(r"\{[^}]+\}", self.question)
        regex = "(.+?)".join(re.escape(p) for p in parts)
        m = re.fullmatch(regex, question)
        if not m:
            raise ValueError(f"вопрос не подходит под вид кейса «{self.name}»: {question}")
        return dict(zip(self.slots(), m.groups()))


KINDS: dict[str, Kind] = {
    k.name: k
    for k in [
        Kind(
            "сотрудник, рейс, город",
            "Кто из сотрудников организации «{организация}» летал в {город}?",
            (
                (ANSWER, "сотрудник организации", "{организация}"),
                (ANSWER, "пассажир рейса", "?рейс"),
                ("?рейс", "рейс в город", "{город}"),
            ),
        ),
        Kind(
            "ник, телефон, работа",
            "В какой организации работает человек, который подписывается ником «{ник}»?",
            (
                ("{ник}", "указал телефон", "?телефон"),
                ("?человек", "телефон", "?телефон"),
                ("?человек", "сотрудник организации", ANSWER),
            ),
        ),
        Kind(
            "машина, владелец, рейс",
            "В какой город летал владелец машины с номером {номер}?",
            (
                ("?владелец", "владелец машины", "{номер}"),
                ("?владелец", "пассажир рейса", "?рейс"),
                ("?рейс", "рейс в город", ANSWER),
            ),
        ),
        Kind(
            "питомец, хозяин, работа",
            "Где работает хозяин питомца по кличке «{питомец}», которого лечили в ветклинике «{клиника}»?",
            (
                ("{питомец}", "пациент клиники", "{клиника}"),
                ("?хозяин", "хозяин питомца", "{питомец}"),
                ("?хозяин", "сотрудник организации", ANSWER),
            ),
        ),
        Kind(
            "машина, владелец, супруг, работа",
            "Где работает супруг или супруга владельца машины с номером {номер}?",
            (
                ("?владелец", "владелец машины", "{номер}"),
                ("?владелец", "супруг", "?супруг"),
                ("?супруг", "сотрудник организации", ANSWER),
            ),
        ),
        Kind(
            "ник, телефон, мероприятие, город",
            "В каком городе проходило мероприятие, в котором участвовал человек с ником «{ник}»?",
            (
                ("{ник}", "указал телефон", "?телефон"),
                ("?человек", "телефон", "?телефон"),
                ("?человек", "участник мероприятия", "?мероприятие"),
                ("?мероприятие", "мероприятие в городе", ANSWER),
            ),
        ),
        Kind(
            "ник, телефон, супруг, работа",
            "Где работает супруг или супруга человека, который подписывается ником «{ник}»?",
            (
                ("{ник}", "указал телефон", "?телефон"),
                ("?человек", "телефон", "?телефон"),
                ("?человек", "супруг", "?супруг"),
                ("?супруг", "сотрудник организации", ANSWER),
            ),
        ),
        Kind(
            "питомец, хозяин, супруг, рейс",
            "В какой город летал супруг или супруга хозяина питомца по кличке «{питомец}», "
            "которого лечили в ветклинике «{клиника}»?",
            (
                ("{питомец}", "пациент клиники", "{клиника}"),
                ("?хозяин", "хозяин питомца", "{питомец}"),
                ("?хозяин", "супруг", "?супруг"),
                ("?супруг", "пассажир рейса", "?рейс"),
                ("?рейс", "рейс в город", ANSWER),
            ),
        ),
        Kind(
            "сотрудник, супруг, совместный рейс",
            "Кто из сотрудников организации «{организация}» летал в {город} вместе с супругом или супругой?",
            (
                (ANSWER, "сотрудник организации", "{организация}"),
                (ANSWER, "супруг", "?супруг"),
                (ANSWER, "пассажир рейса", "?рейс"),
                ("?супруг", "пассажир рейса", "?рейс"),
                ("?рейс", "рейс в город", "{город}"),
            ),
        ),
        Kind(
            "ник, телефон, супруг, рейс, город",
            "В какой город летал супруг или супруга человека, который подписывается ником «{ник}»?",
            (
                ("{ник}", "указал телефон", "?телефон"),
                ("?человек", "телефон", "?телефон"),
                ("?человек", "супруг", "?супруг"),
                ("?супруг", "пассажир рейса", "?рейс"),
                ("?рейс", "рейс в город", ANSWER),
            ),
        ),
        Kind(
            "машина, владелец, брат или сестра, рейс, город",
            "В какой город летал брат или сестра владельца машины с номером {номер}?",
            (
                ("?владелец", "владелец машины", "{номер}"),
                ("?владелец", "брат или сестра", "?родной"),
                ("?родной", "пассажир рейса", "?рейс"),
                ("?рейс", "рейс в город", ANSWER),
            ),
        ),
        Kind(
            "ник, телефон, брат или сестра, супруг, рейс, город",
            "В какой город летал супруг или супруга брата или сестры человека, "
            "который подписывается ником «{ник}»?",
            (
                ("{ник}", "указал телефон", "?телефон"),
                ("?человек", "телефон", "?телефон"),
                ("?человек", "брат или сестра", "?родной"),
                ("?родной", "супруг", "?супруг"),
                ("?супруг", "пассажир рейса", "?рейс"),
                ("?рейс", "рейс в город", ANSWER),
            ),
        ),
    ]
}


@dataclass
class Case:
    kind: Kind
    question: str
    answer: str
    chain: list[tuple[str, str]] = field(default_factory=list)
    # значения пропусков вопроса; у отобранных кейсов — кто на самом деле
    params: dict[str, str] | None = None
    # следы цепочки в порядке связывания (есть у отобранных кейсов)
    traces: list[Trace] = field(default_factory=list)
    # сила доказательства каждого ответа, который дают следы
    strength: dict[str, int] = field(default_factory=dict)
    # сколько разных ответов видно глазами участника (больше одного — есть ложные следы)
    seen_answers: int = 0
    # эталонный способ даёт верный ответ, а наивный разбор — нет
    hard: bool = False

    @property
    def contradicted(self) -> bool:
        return len(self.strength) > 1


class Index:
    """Следы, разложенные по связи и по известному концу. key — как читать написания."""

    def __init__(self, traces: Iterable[Trace], key: Callable[[str], str]):
        self.key = key
        self.by_rel: dict = defaultdict(list)
        self.by_subj: dict = defaultdict(list)
        self.by_obj: dict = defaultdict(list)
        for t in traces:
            self._add(t)
            if t.relation in SYMMETRIC:
                self._add(Trace(t.site, t.page, t.object, t.relation, t.subject, t.form))

    def _add(self, t: Trace) -> None:
        item = (t, self.key(t.subject), self.key(t.object))
        self.by_rel[t.relation].append(item)
        self.by_subj[(t.relation, item[1])].append(item)
        self.by_obj[(t.relation, item[2])].append(item)


def join(
    pattern: Pattern, index: Index, given: dict[str, str]
) -> list[tuple[dict[str, str], list[Trace]]]:
    """Все подстановки шаблона по следам и следы, на которых каждая держится.

    Пропуск без значения в given работает как неизвестное.
    """
    key = index.key

    def bound(term: str, b: dict[str, str]) -> str | None:
        if term.startswith("{") and term[1:-1] in given:
            return given[term[1:-1]]
        if term.startswith(("?", "{")):
            return b.get(term)
        return key(term)

    results: list[tuple[dict[str, str], list[Trace]]] = [({}, [])]
    for s, r, o in pattern:
        nxt = []
        for b, used in results:
            sv, ov = bound(s, b), bound(o, b)
            if sv is not None:
                pool = index.by_subj.get((r, sv), [])
            elif ov is not None:
                pool = index.by_obj.get((r, ov), [])
            else:
                pool = index.by_rel.get(r, [])
            for t, ts, to in pool:
                if (sv is not None and ts != sv) or (ov is not None and to != ov):
                    continue
                b2 = dict(b)
                if sv is None:
                    b2[s] = ts
                if ov is None:
                    if o == s and b2[s] != to:
                        continue
                    b2[o] = to
                nxt.append((b2, used + [t]))
        results = nxt
    return results


def chains(kind: Kind, params: dict[str, str], index: Index) -> dict[str, list[list[Trace]]]:
    """Цепочки следов, сгруппированные по ответу, к которому они ведут."""
    given = {k: index.key(v) for k, v in params.items()}
    out: dict[str, list[list[Trace]]] = defaultdict(list)
    for b, used in join(kind.pattern, index, given):
        out[b[ANSWER]].append(used)
    return out


def strength(by_answer: dict[str, list[list[Trace]]]) -> dict[str, int]:
    """Сила доказательства каждого ответа.

    Суммарная длина цепочек, ведущих к этому ответу, минус число цепочек,
    ведущих к другим ответам. Длина цепочки — число следов в ней.
    """
    total = sum(len(cs) for cs in by_answer.values())
    return {a: sum(len(c) for c in cs) - (total - len(cs)) for a, cs in by_answer.items()}


def solve(
    kind: Kind, params: dict[str, str], traces: Iterable[Trace], key: Callable[[str], str]
) -> set[str]:
    """Все ответы, которые следы дают на вопрос."""
    return set(chains(kind, params, Index(traces, key)))


def without_cancelled(traces: Iterable[Trace], key: Callable[[str], str]) -> list[Trace]:
    """Следы без поездок на отменённые рейсы: на табло у рейса в этот день статус «отменён»."""
    traces = list(traces)
    cancelled = {key(t.subject) for t in traces if t.relation == STATUS and t.object == CANCELLED}
    return [t for t in traces if not (t.relation == PASSENGER and key(t.object) in cancelled)]


def best(by_answer: dict[str, int]) -> str | None:
    """Ответ с наибольшим значением; при равенстве наверху ответа нет."""
    if not by_answer:
        return None
    top = max(by_answer.values())
    leaders = [a for a, v in by_answer.items() if v == top]
    return leaders[0] if len(leaders) == 1 else None


class Prepared:
    """Всё, что проверке кейса нужно от мира; строится один раз на мир."""

    def __init__(self, world: World):
        self.true = Index(without_cancelled(world.traces, world.visible), world.entity)
        # эталонный способ: текст и картинки, рейс с датой, без отменённых поездок
        self.seen = Index(without_cancelled(world.traces, world.visible), world.visible)
        # наивный разбор: только текст, рейс без даты, отмены не замечает
        self.naive = Index([t for t in world.traces if t.form == "текст"], world.undated)
        self.on_page: dict[tuple[str, str], list[Trace]] = defaultdict(list)
        for t in world.traces:
            self.on_page[t.address].append(t)
        self.rels = {a: {t.relation for t in ts} for a, ts in self.on_page.items()}


def check_case(
    case: Case, world: World, config: dict, prep: Prepared | None = None
) -> list[str]:
    """Причины отбраковки. Пустой список — кейс принят."""
    prep = prep or Prepared(world)
    reasons: list[str] = []
    params = case.params or case.kind.parse_question(case.question)

    # Сила доказательства — глазами участника: однофамильцы не различаются и входят
    # в неё как противоречие, рейс в другой день не входит, отменённые поездки отброшены.
    answer = world.visible(case.answer)
    s = strength(chains(case.kind, params, prep.seen))
    others = [v for a, v in s.items() if a != answer]
    margin = config.get("наименьший перевес силы доказательства", 1)
    if answer not in s or (others and s[answer] < max(others)):
        reasons.append("ответ не совпадает со следами")
    elif others and s[answer] == max(others):
        reasons.append("ответ не единственный")
    elif others and s[answer] - max(others) < margin:
        reasons.append(f"перевес силы доказательства меньше {margin}")

    # Цепочка проходится, если её страницы есть и по ним одним получается ответ.
    chain = set(case.chain)
    chain_traces = without_cancelled([t for t in world.traces if t.address in chain], world.visible)
    if not chain <= world.pages or answer not in solve(case.kind, params, chain_traces, world.visible):
        reasons.append("цепочка не проходится")

    # Простой поиск — глазами участника: страница сама даёт верный ответ.
    # Страница, которая ведёт к неверному ответу, — ложный след, она допустима.
    need = {r for _, r, _ in case.kind.pattern}
    for address, traces in prep.on_page.items():
        if need <= prep.rels[address] and answer in solve(case.kind, params, traces, world.visible):
            reasons.append("решается по одной странице")
            break

    n = config["наименьшее число сайтов в цепочке"]
    if len({site for site, _ in case.chain}) < n:
        reasons.append(f"в цепочке меньше {plural(n, 'сайта', 'сайтов')}")

    return reasons


def method_answer(case: Case, world: World, prep: Prepared | None = None) -> str | None:
    """Ответ эталонного способа: у кого больше сила доказательства глазами участника."""
    prep = prep or Prepared(world)
    params = case.params or case.kind.parse_question(case.question)
    return best(strength(chains(case.kind, params, prep.seen)))


def naive_answer(case: Case, world: World, prep: Prepared | None = None) -> str | None:
    """Ответ наивного разбора: к чему ведёт больше цепочек по тексту, рейс без даты."""
    prep = prep or Prepared(world)
    params = case.params or case.kind.parse_question(case.question)
    return best({a: len(cs) for a, cs in chains(case.kind, params, prep.naive).items()})


def is_hard(case: Case, world: World, prep: Prepared | None = None) -> bool:
    prep = prep or Prepared(world)
    answer = world.visible(case.answer)
    return method_answer(case, world, prep) == answer and naive_answer(case, world, prep) != answer


def _tiebreak(question: str, used: list[Trace]) -> str:
    return hashlib.sha1(repr((question, [t.address for t in used])).encode()).hexdigest()


def candidates(world: World, config: dict) -> list[tuple[Case, list[str]]]:
    """Все кейсы, которые можно построить по миру, с причинами отбраковки.

    Мир только читается. Для каждого вида кейса перебираются значения пропусков,
    при которых по фактам мира ответ ровно один и к нему ведёт хоть одна цепочка
    следов. Из цепочек берётся та, где больше сайтов; при равенстве —
    псевдослучайная, но всегда одна и та же.
    """
    prep = Prepared(world)
    facts = Index((Trace("", "", s, r, o) for s, r, o in sorted(world.facts)), lambda x: x)
    out = []
    for kind in KINDS.values():
        groups: dict[tuple, set[str]] = defaultdict(set)
        for b, _ in join(kind.pattern, facts, {}):
            groups[tuple((s, b["{" + s + "}"]) for s in kind.slots())].add(b[ANSWER])
        for params, answers in sorted(groups.items()):
            if len(answers) != 1:
                continue
            [answer] = answers
            p = dict(params)
            support = chains(kind, p, prep.true).get(answer)
            if not support:
                continue
            question = kind.question.format(**{s: world.visible(v) for s, v in p.items()})
            used = max(support, key=lambda u: (len({t.site for t in u}), _tiebreak(question, u)))
            chain = list(dict.fromkeys(t.address for t in used))
            case = Case(kind, question, answer, chain, p, used)
            case.strength = strength(chains(kind, p, prep.seen))
            case.seen_answers = len(case.strength)
            case.hard = is_hard(case, world, prep)
            out.append((case, check_case(case, world, config, prep)))
    return out


def select_cases(world: World, config: dict) -> list[Case]:
    """Отбор кейсов: те, что прошли проверку кейса."""
    return [case for case, reasons in candidates(world, config) if not reasons]


class TaskNotAssembled(Exception):
    pass


def assemble_task(passed: list[Case], config: dict, seed: int) -> list[Case]:
    """Задание из кейсов, прошедших проверку кейса и калибровку."""
    n = config["число кейсов"]
    if len(passed) < n:
        raise TaskNotAssembled(f"не хватает {plural(n - len(passed), 'кейса', 'кейсов')}")
    # Виды поровну: по кругу берём по кейсу каждого вида, пока не наберём.
    # Внутри вида первыми идут трудные кейсы, потом с противоречиями, потом с ложными следами.
    rng = random.Random(seed)
    by_kind: dict[str, list[Case]] = defaultdict(list)
    for c in passed:
        by_kind[c.kind.name].append(c)
    queues = [
        sorted(rng.sample(cs, len(cs)), key=lambda c: (c.hard, c.contradicted, c.seen_answers > 1))
        for _, cs in sorted(by_kind.items())
    ]
    task: list[Case] = []
    while len(task) < n:
        for q in queues:
            if q and len(task) < n:
                task.append(q.pop())
    return task
