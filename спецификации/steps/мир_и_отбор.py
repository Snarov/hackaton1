"""Шаги для мира из зерна и отбора кейсов (Т-3, НФ-1, Т-7.1, Т-7.2)."""

import re
from collections import defaultdict
from copy import deepcopy

from behave import step

from generator.build import build_world
from generator.cases import KINDS, Case, TaskNotAssembled, assemble_task, select_cases
from generator.world import load_config

CYRILLIC = re.compile(r"[А-Яа-яЁё]")


def pages_of(w):
    return sorted(w.pages), sorted(w.traces), sorted(w.langs.items()), sorted(w.sites.items())


def case_key(c):
    return (c.kind.name, c.question, c.answer, c.chain)


@step("в конфигурационном файле значения по умолчанию")
def default_config(context):
    context.cfg = load_config()


@step("мир собран из зерна {seed:d}")
@step("генератор собирает мир из зерна {seed:d}")
def build_one(context, seed):
    context.seed = seed
    context.world = build_world(seed, context.cfg)


@step("генератор собирает мир из зерна {seed:d} два раза")
def build_twice(context, seed):
    context.worlds = [build_world(seed, context.cfg) for _ in range(2)]


@step("генератор собирает один мир из зерна {a:d}, а другой из зерна {b:d}")
def build_two(context, a, b):
    context.worlds = [build_world(a, context.cfg), build_world(b, context.cfg)]


@step("в мини-вебе {n:d} сайтов")
def site_count(context, n):
    assert len(context.world.sites) == n, f"сайтов {len(context.world.sites)}"


@step("факты мира в обоих мирах совпадают")
def same_facts(context):
    a, b = context.worlds
    assert a.facts == b.facts


@step("страницы мини-веба в обоих мирах совпадают")
def same_pages(context):
    a, b = context.worlds
    assert pages_of(a) == pages_of(b)


@step("персонажи этих миров различаются")
def other_persons(context):
    a, b = context.worlds
    assert set(a.persons) != set(b.persons)


@step("факты этих миров различаются")
def other_facts(context):
    a, b = context.worlds
    assert a.facts != b.facts


@step("отбор кейсов запускают {n:d} раза")
def select_n(context, n):
    context.runs = [select_cases(context.world, context.cfg) for _ in range(n)]


@step("оба раза получены одни и те же кейсы")
def same_cases(context):
    first, *rest = [[case_key(c) for c in run] for run in context.runs]
    assert first, "отбор не дал ни одного кейса"
    assert all(r == first for r in rest)


@step("отбор кейсов закончен")
def select_done(context):
    w = context.world
    context.before = deepcopy(w.facts), pages_of(w)
    context.cases = select_cases(w, context.cfg)


@step("факты мира те же, что до отбора кейсов")
def facts_unchanged(context):
    assert context.world.facts == context.before[0]


@step("страницы мини-веба те же, что до отбора кейсов")
def pages_unchanged(context):
    assert pages_of(context.world) == context.before[1]


@step("у каждого кейса есть вопрос, ответ, вид кейса и цепочка")
def cases_complete(context):
    assert context.cases, "отбор не дал ни одного кейса"
    for c in context.cases:
        assert c.question and c.answer and c.kind.name in KINDS and c.chain, case_key(c)


@step("каждый след каждой цепочки указывает на существующую страницу мини-веба")
def chains_exist(context):
    for c in context.cases:
        missing = [p for p in c.chain if p not in context.world.pages]
        assert not missing, f"{c.question}: нет страниц {missing}"


@step("проверку кейса и калибровку прошли {n:d} кейсов")
def passed_n(context, n):
    kind = next(iter(KINDS.values()))
    context.passed = [Case(kind, f"вопрос {i}", f"ответ {i}") for i in range(n)]


@step("организаторы собирают задание")
def assemble(context):
    context.task, context.task_error = None, None
    try:
        context.task = assemble_task(context.passed, context.cfg, seed=0)
    except TaskNotAssembled as e:
        context.task_error = str(e)


@step("задание не собрано")
def not_assembled(context):
    assert context.task is None


@step("организаторы видят сообщение «{message}»")
def message(context, message):
    assert context.task_error == message, context.task_error


@step("в мини-вебе есть страницы на русском языке")
def has_ru(context):
    assert "ru" in context.world.langs.values()


@step("в мини-вебе есть страницы на английском языке")
def has_en(context):
    assert "en" in context.world.langs.values()


@step("в мини-вебе есть персонаж, имя которого на одной странице записано кириллицей, а на другой латиницей")
def two_scripts(context):
    w = context.world
    scripts = defaultdict(set)
    for t in w.traces:
        if w.entity(t.subject) in w.persons:
            scripts[w.entity(t.subject)].add(bool(CYRILLIC.search(t.subject)))
    assert any(s == {True, False} for s in scripts.values())


@step("проверку кейса и калибровку прошли кейсы:")
def passed_by_kind(context):
    context.passed = [
        Case(KINDS[r["вид кейса"]], f"{r['вид кейса']} {i}", f"ответ {i}")
        for r in context.table
        for i in range(int(r["сколько"]))
    ]


@step("в задании {n:d} {word} вида «{kind}»")
def task_has(context, n, word, kind):
    got = sum(c.kind.name == kind for c in context.task)
    assert got == n, f"в задании {got} кейсов вида «{kind}»"
