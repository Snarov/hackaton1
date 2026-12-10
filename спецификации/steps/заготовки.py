"""Шаги для заготовок текста (Т-5)."""

from behave import step

from generator.texts import TemplateError, check_template, fill


def _templates(context):
    if not hasattr(context, "templates"):
        context.templates, context.values = {}, {}
    return context.templates


@step("в мире есть персонажи «{a}», «{b}» и «{c}»")
def persons(context, a, b, c):
    for n in (a, b, c):
        context.world.add_name(n)


@step("в мире есть организация «{name}»")
def organization(context, name):
    context.world.add_name(name)


@step("заготовка текста «{title}»:")
def template(context, title):
    _templates(context)[title] = context.text


@step("факт для заготовки:")
def values(context):
    _templates(context)
    context.values = {r["пропуск"]: r["значение"] for r in context.table}


@step("генератор собирает страницу по заготовке «{title}»")
def build_page(context, title):
    context.page_text, context.error = None, None
    try:
        t = _templates(context)[title]
        check_template(title, t)
        context.page_text = fill(title, t, context.values)
    except TemplateError as e:
        context.error = str(e)


@step("генератор проверяет заготовку «{title}»")
def check(context, title):
    context.error = None
    try:
        check_template(title, _templates(context)[title])
    except TemplateError as e:
        context.error = str(e)


@step("текст страницы:")
def page_text(context):
    assert context.page_text == context.text.strip(), f"{context.page_text!r} / {context.error}"


@step("заготовка отклонена с причиной «{reason}»")
def rejected(context, reason):
    assert context.error and reason in context.error, context.error


@step("причина называет «{what}»")
def names_what(context, what):
    assert what in context.error, context.error


@step("страница не собрана")
def not_built(context):
    assert context.page_text is None


@step("ошибка называет заготовку «{title}» и пропуск «{slot}»")
def error_names(context, title, slot):
    assert f"«{title}»" in context.error and f"«{slot}»" in context.error, context.error
