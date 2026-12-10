"""Шаги для сюжетного кейса (ОВ-13)."""

from collections import defaultdict
from itertools import combinations

from behave import step

from generator.story import check_story


@step("в конфигурационном файле {n:d} сайтов")
def sites_in_config(context, n):
    context.cfg = {**context.cfg, "число сайтов": n}


@step("проверяю сюжетный кейс")
def run_check(context):
    context.bad, context.seen = check_story(context.world)


@step("причин отбраковки нет")
def no_reasons(context):
    assert not context.bad, context.bad


@step("под маску второго гостя подходят хотя бы {n:d} имени")
def mask_names(context, n):
    assert context.seen["имён под маску на страницах"] >= n, context.seen["имён под маску на страницах"]


@step("от её отеля в её дни бегали хотя бы {n:d} человека")
def runners(context, n):
    assert len(context.seen["бегали от отеля в её дни"]) >= n, context.seen["бегали от отеля в её дни"]


@step("на заднем плане за завтраками в её дни хотя бы {n:d} человека")
def background(context, n):
    assert context.seen["людей на заднем плане за завтраками в её дни"] >= n


@step("любые два доказательства оставляют хотя бы двух спортсменов, а все три — одного")
def intersection(context):
    for k in ("маска и пробежка", "маска и завтрак", "пробежка и завтрак"):
        assert len(context.seen[k]) >= 2, (k, context.seen[k])
    assert len(context.seen["любовник: все три доказательства"]) == 1


@step("ответ — страница любовника в трекере, у его тёзки своя страница")
def answer_page(context):
    w = context.world
    site, page = eval(context.seen["любовник: все три доказательства"][0])
    assert f"{site}{page}" == w.story["страница ответа"]
    pages = {(t.site, t.page) for t in w.traces if t.relation == "аватар" and t.site == site
             or t.relation == "аватар" and w.entity(t.subject) == w.story["тёзка"]}
    lover = {(t.site, t.page) for t in w.traces if t.relation == "аватар" and w.entity(t.subject) == w.story["любовник"]}
    namesake = {(t.site, t.page) for t in w.traces if t.relation == "аватар" and w.entity(t.subject) == w.story["тёзка"]}
    assert lover and namesake and not lover & namesake and pages
    assert w.faces[w.story["любовник"]] != w.faces[w.story["тёзка"]]


@step("её профиль находится по снимку из зала корпоратива в тот же день, а аватар у неё не лицо")
def profile_by_party(context):
    w = context.world
    assert context.seen["жена: её снимок из зала в день корпоратива"] == [w.visible(w.story["жена"])]
    assert not [b for b in context.bad if "аватаре лицо" in b]


@step("код отеля есть только на картинке на странице контактов")
def code_on_image(context):
    w = context.world
    ts = [t for t in w.traces if t.relation == "код в системе бронирования" and w.visible(t.subject) == w.story["отель"]]
    assert ts and all(t.form == "картинка" and t.page == "/contacts" for t in ts), ts


@step("тема слива находится по коду и месяцу, а ссылка на полную выгрузку — только на картинке-образце")
def thread_and_link(context):
    w = context.world
    assert len(context.seen["тема слива: код и месяц в названии"]) == 1
    assert all(t.form == "картинка" for t in w.traces if t.relation == "ссылка на полную выгрузку")


@step("на полную выгрузку не ведёт ни одна ссылка")
def unlisted(context):
    w = context.world
    link = context.seen["ссылка на полную выгрузку"][0]
    site, _, path = link.partition("/")
    listed = [k for k, v in w.media.items() if isinstance(v, dict) and k.startswith(site)
              and any(isinstance(x, (list, tuple)) and "/" + path in map(str, x) for x in v.get("items", []))]
    assert not listed, listed
    from generator.render_story import BIG_SITES
    assert w.sites[site] in BIG_SITES      # главная таких сайтов не перечисляет страницы


@step("её лицо на аватаре только у фейка, и в его профиле «Муж:» — директор")
def fake_avatar(context):
    w = context.world
    fake = w.visible(w.story["фейк"])
    assert context.seen["аватары с её лицом"] == [fake], context.seen["аватары с её лицом"]
    assert context.seen["«Муж:» — директор"] == [fake], context.seen["«Муж:» — директор"]


@step("снимки фейка — те же кадры, что у неё, выложенные позже")
def fake_copies(context):
    assert not [b for b in context.bad if "не копии" in b], context.bad


@step("по названию её отеля на картах пробежек под маску подходит только бегун-приманка")
def cheap_runner(context):
    w = context.world
    cheap = context.seen["дешёвый путь: название отеля на карте и маска"]
    assert len(cheap) == 1, cheap
    decoy = {f"{t.site}{t.page}" for t in w.traces if t.relation == "аватар" and w.entity(t.subject) == w.story["бегун-приманка"]}
    assert cheap[0].split()[-1] in decoy, (cheap, decoy)


@step("на карте пробежки любовника старт подписан адресом отеля со страницы контактов")
def lover_label(context):
    w = context.world
    runs = [w.media[t.object] for t in w.traces if t.relation == "тренировка" and w.entity(t.subject) == w.story["любовник"]
            and w.media[t.object]["start"] == w.story["отель"]]
    assert runs and all(r["label"] == w.story["адрес отеля"] for r in runs), runs
    assert any(t.relation == "адрес отеля" and t.page == "/contacts" and w.visible(t.object) == w.story["адрес отеля"]
               for t in w.traces)


@step("по датам выгрузки к её номеру привязан только любовник")
def pinned(context):
    assert not [b for b in context.bad if "по датам" in b], context.bad


@step("в её выгрузке хотя бы {n:d} двухместных номера")
def doubles(context, n):
    assert context.seen["двухместных номеров в её выгрузке"] >= n, context.seen["двухместных номеров в её выгрузке"]


@step("у каждого персонажа есть внешность")
def all_have_looks(context):
    w = context.world
    missing = [p for p in w.persons if p not in w.faces]
    assert not missing, missing[:5]


@step("любые два персонажа, кроме фейков, различаются хотя бы тремя приметами")
def distinct(context):
    w = context.world
    by_look = defaultdict(list)
    for p, look in w.faces.items():
        by_look[look].append(p)
    shared = [ps for ps in by_look.values() if len(ps) > 1]
    assert all(len(ps) == 2 for ps in shared), shared[:3]
    looks = [lk.salient() for lk in by_look]
    close = sum(1 for a, b in combinations(looks, 2) if sum(x != y for x, y in zip(a, b)) < 3)
    assert close == 0, f"пар ближе трёх примет: {close}"
