"""Шаги для проверки кейса на маленьком мире (Т-1, Т-2, Т-7.3)."""

from behave import step

from generator.cases import (KINDS, Case, Prepared, chains, check_case, is_hard, method_answer,
                             naive_answer, strength)
from generator.world import Trace


def table_rows(table):
    """Таблица без заголовка: behave считает первую строку заголовком."""
    return [list(table.headings)] + [list(r) for r in table.rows]


@step("в конфигурационном файле {param} равно {value:d}")
@step("в конфигурационном файле {param} меняют на {value:d}")
def set_param(context, param, value):
    assert param in context.cfg, f"нет параметра «{param}» в config.toml"
    context.cfg[param] = value


@step("в мини-вебе есть следы:")
def add_traces(context):
    for r in context.table:
        form = r["вид"] if "вид" in r.headings and r["вид"] else "текст"
        context.world.add_trace(Trace(r["сайт"], r["страница"], r["что"], r["связь"], r["с чем"], form))


@step("в мире есть факт: «{subject}» — {relation} «{obj}»")
def add_fact(context, subject, relation, obj):
    context.world.facts.add((subject, relation, obj))


@step("страницы «{page}» на сайте «{site}» в мини-вебе нет")
def remove_page(context, page, site):
    context.world.remove_page(site, page)


@step("в мире есть персонаж «{name}», в транслитерации «{translit}»")
def add_person(context, name, translit):
    context.world.add_person(name, translit)


@step("кейс вида «{kind}»:")
def set_case(context, kind):
    fields = dict(table_rows(context.table))
    context.case = Case(KINDS[kind], fields["вопрос"], fields["ответ"])


@step("цепочка кейса проходит по страницам:")
def set_chain(context):
    context.case.chain = [(r["сайт"], r["страница"]) for r in context.table]


@step("в кейсе записан ответ «{answer}»")
def set_answer(context, answer):
    context.case.answer = answer


@step("кейс проходит проверку кейса")
def run_check(context):
    context.reasons = check_case(context.case, context.world, context.cfg)


@step("кейс принят")
def accepted(context):
    assert context.reasons == [], f"кейс отбракован: {context.reasons}"


@step("кейс отбракован с причиной «{reason}»")
def rejected(context, reason):
    assert reason in context.reasons, f"ждали «{reason}», получили {context.reasons}"


@step("следы «{a}» и «{b}» отнесены к одному персонажу")
def same_person(context, a, b):
    assert context.world.entity(a) == context.world.entity(b)


@step("сила доказательства ответа «{answer}» равна {n:d}")
def answer_strength(context, answer, n):
    case, w = context.case, context.world
    params = case.params or case.kind.parse_question(case.question)
    s = strength(chains(case.kind, params, Prepared(w).seen))
    assert s.get(w.visible(answer)) == n, f"сила: {s}"


@step("эталонный способ даёт ответ «{answer}»")
def method_gives(context, answer):
    got = method_answer(context.case, context.world)
    assert got == answer, f"эталонный способ дал {got!r}"


@step("наивный разбор даёт ответ «{answer}»")
def naive_gives(context, answer):
    got = naive_answer(context.case, context.world)
    assert got == answer, f"наивный разбор дал {got!r}"


@step("наивный разбор не даёт ответа")
def naive_none(context):
    got = naive_answer(context.case, context.world)
    assert got is None, f"наивный разбор дал {got!r}"


@step("кейс трудный")
def hard(context):
    assert is_hard(context.case, context.world)


@step("кейс не трудный")
def not_hard(context):
    assert not is_hard(context.case, context.world)
