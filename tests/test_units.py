"""Графа единиц по вероятностям распознавателя и словарю единиц (без OCR), двойники в шапке."""
import numpy as np

from smetchik.classify import header_norm
from smetchik.ctc import Lattice
from smetchik.units import known_unit, read_unit

CHARS = ["blank"] + list("абвгдежзийклмнопрстуфхцчшщъыьэюя") + list("АБВГДЕЖЗИКЛМНОПРСТУХШ") \
    + list("abcdeghkmnoprtuwxyzABCEHKMOPTWXYZ") + list(" .,-/0123456789²³") + list("ΔΛΠλδπ")
IDX = {c: i for i, c in enumerate(CHARS)}


def lattice(text: str, alts: dict | None = None) -> Lattice:
    """Строка text, по кадру на символ и пустой кадр после каждого; alts: {позиция: {знак: p}}."""
    alts = alts or {}
    rows = []
    for i, ch in enumerate(text):
        for dist in ({ch: 1 - sum(alts.get(i, {}).values()), **alts.get(i, {})}, {"blank": 1.0}):
            row = np.full(len(CHARS), 1e-7)
            for c, p in dist.items():
                row[IDX[c]] = p
            rows.append(row / row.sum())
    return Lattice(np.array(rows, dtype=np.float32), CHARS)


def test_known_unit_is_kept_as_read():
    for text in ("шт.", "км.каб", "M3", "M²", "WT", "kм.mp", "шт./м²"):
        assert read_unit(lattice(text)) == text  # приведение написания — дело assemble


def test_italic_sht_read_as_latin_is_restored():
    # курсивное «шт» модель читает как «um», давая «w» заметную вероятность
    assert read_unit(lattice("um", alts={0: {"w": 0.35}})) == "шт"


def test_soft_sign_for_yery_in_long_unit():
    assert read_unit(lattice("км.ленть", alts={7: {"ы": 0.02}})) == "км.ленты"


def test_no_unit_without_support_from_model():
    # «шт» модель не видела вовсе — единица не придумывается
    assert read_unit(lattice("um")) == "um"
    assert read_unit(lattice("ленть")) == "ленть"


def test_ambiguous_units_are_not_guessed():
    # «кг» и «км» модель почти не различает — оставляем как прочитано
    assert read_unit(lattice("кz", alts={1: {"г": 0.3, "м": 0.29}})) == "кz"


def test_each_part_of_double_unit_is_read_separately():
    assert read_unit(lattice("um/м²", alts={0: {"w": 0.35}})) == "шт/м²"


def test_known_unit_covers_twins_confusions_and_index():
    assert known_unit("WT") and known_unit("км.ка6") and known_unit("Mр") and known_unit("м3")
    assert not known_unit("um") and not known_unit("км.ленть")


def test_header_twins_in_handwriting():
    assert header_norm("KOΛ-B0") == "кол во"  # греческая «Λ», цифра «0»
    assert header_norm("EΔ. uzm.") == "ед изм"  # прописная «Δ» — это «Д»; курсивные «u», «z»
    assert header_norm("Наименование работ") == "наименование работ"
