"""Мир и мини-веб: факты, следы, страницы, написания имён."""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.toml"


def load_config(path: Path = CONFIG_PATH) -> dict[str, int]:
    """Числовые параметры среды из конфигурационного файла."""
    with open(path, "rb") as f:
        return tomllib.load(f)


@dataclass(frozen=True, order=True)
class Trace:
    """След: «что — связь — с чем» на странице сайта.

    Имена записаны так, как они написаны на странице. «Имя#2» — другой
    персонаж или объект с тем же написанием: однофамилец, тот же номер рейса
    в другой день. Участник видит часть до решётки, а у рейса — ещё и дату:
    «NV 418#2026-03-14». Рейс без даты («NV 418») — упоминание маршрута без дня.

    form — как след показан на странице: текстом или только на картинке.
    """

    site: str
    page: str
    subject: str
    relation: str
    object: str
    form: str = "текст"

    @property
    def address(self) -> tuple[str, str]:
        return (self.site, self.page)


@dataclass
class World:
    facts: set[tuple[str, str, str]] = field(default_factory=set)
    traces: list[Trace] = field(default_factory=list)
    pages: set[tuple[str, str]] = field(default_factory=set)
    # сайт -> тема сайта
    sites: dict[str, str] = field(default_factory=dict)
    # сайт -> название, которое видно в шапке
    titles: dict[str, str] = field(default_factory=dict)
    # страница -> язык страницы: "ru" или "en"
    langs: dict[tuple[str, str], str] = field(default_factory=dict)
    # персонажи: «Имя#номер»
    persons: list[str] = field(default_factory=list)
    # написание имени -> исходное написание
    spellings: dict[str, str] = field(default_factory=dict)
    # лица персонажей для снимков и аватаров: «Имя#номер» -> photos.Face
    faces: dict = field(default_factory=dict)
    # снимки, карты тренировок и сливы сюжетного кейса: объект следа -> описание
    media: dict = field(default_factory=dict)
    # сюжетный кейс (ОВ-13): вопрос, ответ и ключевые объекты
    story: dict = field(default_factory=dict)

    def add_page(self, site: str, page: str, lang: str | None = None) -> None:
        self.pages.add((site, page))
        if lang:
            self.langs[(site, page)] = lang

    def add_trace(self, trace: Trace) -> None:
        self.traces.append(trace)
        self.pages.add(trace.address)

    def remove_page(self, site: str, page: str) -> None:
        self.pages.discard((site, page))
        self.langs.pop((site, page), None)
        self.traces = [t for t in self.traces if t.address != (site, page)]

    def add_name(self, name: str, *other_spellings: str) -> None:
        for spelling in (name, *other_spellings):
            self.spellings[spelling] = name

    add_person = add_name

    def entity(self, spelling: str) -> str:
        """О ком след на самом деле."""
        name, sep, n = spelling.partition("#")
        return self.spellings.get(name, name) + sep + n

    def visible(self, spelling: str) -> str:
        """Что видит участник: однофамильцы не различаются, транслитерация сведена,
        у рейса видна дата."""
        name, _, n = self.entity(spelling).partition("#")
        return f"{name}#{n}" if DATED.fullmatch(n) else name

    def undated(self, spelling: str) -> str:
        """Как читает наивный разбор: и дату рейса не замечает."""
        return self.entity(spelling).partition("#")[0]


DATED = re.compile(r"\d{4}-\d\d-\d\d")
