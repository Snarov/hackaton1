import pytest

from smetchik.assemble import clean_name
from smetchik.lexicon import fix_confusions, fix_part, fix_word


@pytest.mark.parametrize("text, want", [
    # «в» прочитана как «б»
    ("Пробод медный", "Провод медный"),
    ("полиэтиленобая труба", "полиэтиленовая труба"),
    ("кабельных колодцеб", "кабельных колодцев"),
    ("с запорным устройстбом", "с запорным устройством"),
    ("оранжебого цбета", "оранжевого цвета"),
    # несколько подмен в одном слове
    ("круглого ббода", "круглого ввода"),
    # «б» прочитана как «д»
    ("для опознабательного столдика", "для опознавательного столбика"),
    # составное слово: первая часть в словаре только как «волоконный»
    ("Кабель болоконно-оптический", "Кабель волоконно-оптический"),
    ("на 4 болокна", "на 4 волокна"),
    # регистр сохраняется
    ("Типобой знак", "Типовой знак"),
    ("ПАССИБНЫЙ", "ПАССИБНЫЙ"),  # сокращения и слова прописью не трогаем
])
def test_fixes_letter_confusions(text, want):
    assert fix_confusions(text) == want


@pytest.mark.parametrize("text", [
    "Бокс оптический", "без брони", "Разработка грунта бульдозерами", "в трубе", "до 10 м",
    "кабель 2 каб", "диам.25мм", "Обратная засыпка", "Сплайс-кассета", "сигнально-информационная",
    # опечатка самого документа без признаков подмены — остаётся как в документе
    "полимерно-песчанного композита",
])
def test_leaves_known_and_unfixable_words(text):
    assert fix_confusions(text) == text


@pytest.mark.parametrize("text, want", [
    ("сечением бмм2", "сечением 6мм2"),
    ("сечением бмм", "сечением 6мм"),
    ("б,0 мм", "6,0 мм"),
    ("б0мм", "60мм"),
    ("бокс 6 мм", "бокс 6 мм"),
    ("б", "б"),
])
def test_six_before_unit(text, want):
    assert fix_confusions(text) == want


def test_unknown_word_without_known_variant_stays():
    assert fix_part("Герметезирующая") == "Герметезирующая"
    assert fix_word("абвгд-ебвжз") == "абвгд-ебвжз"


def test_ambiguous_variant_is_not_guessed(monkeypatch):
    import smetchik.lexicon as lx

    known = {"вад", "баб"}  # из «бад» одной заменой получаются оба — не выбираем
    monkeypatch.setattr(lx, "is_known", lambda w: w.lower() in known)
    assert lx.fix_part("бад") == "бад"


def test_fewest_swaps_wins(monkeypatch):
    import smetchik.lexicon as lx

    known = {"вбор", "ввор"}  # «ббор»: одна замена лучше двух
    monkeypatch.setattr(lx, "is_known", lambda w: w.lower() in known)
    assert lx.fix_part("ббор") == "вбор"


def test_clean_name_applies_dictionary():
    assert clean_name(" . Пробод медный сечением бмм2 . . .") == "Провод медный сечением 6мм2"


def test_extra_letter_with_swap_in_long_word():
    assert fix_confusions("из полибинилхлориданого пластика") == "из поливинилхлоридного пластика"
    assert fix_confusions("Полибинилхлориданого") == "Поливинилхлоридного"


def test_extra_letter_only_in_long_words(monkeypatch):
    import smetchik.lexicon as lx

    known = {"вол", "волна"}
    monkeypatch.setattr(lx, "is_known", lambda w: w.lower() in known)
    assert lx.fix_part("болх") == "болх"  # короткое слово: удаление не пробуем


def test_extra_letter_ambiguous_is_not_guessed(monkeypatch):
    import smetchik.lexicon as lx

    known = {"вабвгдежзик", "вабвгдежзиа"}  # «бабвгдежзика» → два слова одной ценой
    monkeypatch.setattr(lx, "is_known", lambda w: w.lower() in known)
    assert lx.fix_part("бабвгдежзика") == "бабвгдежзика"


def test_real_word_swapped_into_domain_word():
    # «труда»/«труды» — настоящие слова, но в наименовании это «труба»/«трубы»
    assert fix_confusions("Труда стальная электросварная") == "Труба стальная электросварная"
    assert fix_confusions("Труды напорные") == "Трубы напорные"
    assert fix_confusions("монтаж стальной труды") == "монтаж стальной трубы"
    assert fix_confusions("Затраты труда рабочих") == "Затраты труда рабочих"


def test_ze_read_for_e():
    assert fix_confusions("полизтиленовые") == "полиэтиленовые"
    assert fix_confusions("звено связь") == "звено связь"
