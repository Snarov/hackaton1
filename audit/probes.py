"""Counterfactual forms and hand-authored cells used only by the audit runner."""
from collections import Counter
from pathlib import Path
import json
import tempfile

from PIL import Image, ImageDraw, ImageFont

HEADER = ("№", "Наименование работ", "Ед.", "Количество")
ITEMS = (("1", "Монтаж опор", "шт.", "14"), ("2", "Доставка груза", "км", "15,7"))
WIDTHS = (110, 660, 190, 240)


def form(font, header=HEADER, items=ITEMS, widths=WIDTHS, nrows=10, offset=0,
         order=(0, 1, 2, 3), height=900):
    image = Image.new("RGB", (sum(widths) + 240, height), "white")
    pen = ImageDraw.Draw(image)
    for i in range(nrows):
        x, y = 40 + offset, 40 + i*80
        for j in order:
            pen.rectangle((x, y, x+widths[j], y+80), outline="black", width=2)
            if i <= len(items):
                text = (header, *items)[i][j]
                pen.text((x+14, y+20), text, fill="black", font=font)
            x += widths[j]
    return image


def check_synthetic(run, out, font, other_font):
    first, second = ImageFont.truetype(font, 27), ImageFont.truetype(other_font, 27)
    base = form(first)
    # Expected (name, unit, quantity) for each page is defined before invoking the solver.
    truth = (("Монтаж опор", "шт", 14), ("Доставка груза", "км", 15.7))
    cases = {}

    def add(label, page, expected=truth):
        cases[label] = page, expected

    add("baseline", base)
    add("blank", Image.new("RGB", base.size, "white"), ())
    add("quantity", form(first, items=(("1", "Монтаж опор", "шт.", "87"), ITEMS[1])),
        (("Монтаж опор", "шт", 87), truth[1]))
    add("number_in_name", form(first, items=(("1", "Монтаж опор 32 м", "шт.", "14"), ITEMS[1])),
        (("Монтаж опор 32 м", "шт", 14), truth[1]))
    add("shift_112px", form(first, offset=112))
    for angle in (90, 180, 270):
        add(f"rotate_{angle}", base.rotate(angle, expand=True))
    # A common padded canvas keeps the entire table visible at both angles.
    padded = Image.new("RGB", (base.width+240, base.height+240), "white")
    padded.paste(base, (120, 120))
    add("padded_baseline", padded)
    for angle in (3, 6):
        add(f"skew_{angle}", padded.rotate(angle, expand=False, fillcolor="white"))
    for scale in (.7, 1.3):
        add(f"scale_{scale}", base.resize(tuple(round(dim * scale) for dim in base.size)))
    add("other_font", form(second))
    add("six_rows", form(first, nrows=6))
    add("five_rows", form(first, nrows=5))
    add("larger_bottom_margin", form(first, height=2000))
    add("synonym", form(first, header=("№", "Название работ", "Ед.", "Количество")))
    add("qty_before_unit", form(first, order=(0, 1, 3, 2)))
    add("new_unit", form(first, items=(("1", "Монтаж опор", "компл.", "14"), ITEMS[1])),
        (("Монтаж опор", "компл", 14), truth[1]))
    add("unsupported_unit", form(first, items=(("1", "Монтаж опор", "пар", "14"), ITEMS[1])),
        (("Монтаж опор", "пар", 14), truth[1]))
    add("repeat", base)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp)
        pages = [p for p, _ in cases.values()]
        src = folder / "generated.pdf"
        pages[0].save(src, resolution=200, save_all=True, append_images=pages[1:])
        binary, logs = run(folder, "forms.pdf", src)
        actual = json.loads(binary)
        assert len(logs) == len(cases)
        report = {}
        for i, (label, (_, expected)) in enumerate(cases.items(), 1):
            wanted = Counter(("works", *row) for row in expected)
            got = Counter((kind, item["name"], item["unit"], item["qty"])
                          for kind, rows in actual.items() for item in rows if item["page"] == i)
            log = logs[i-1]
            statuses = Counter(row["status"] for row in log.get("rows", []))
            report[label] = {"exact": got == wanted, "kind": log["type"],
                             "matched": (wanted & got).total(), "extra": (got-wanted).total(),
                             "missing": (wanted-got).total(), "statuses": dict(statuses)}
        return report


def check_parser():
    from tables import Cell
    from solve import schema, assemble, unit_choice
    from fields import confirmed

    def parse(texts):
        rows = [[Cell((0, 0, 10, 10), [True] if t else [], [(t, 1.)] if t else [])
                 for t in row] for row in texts]
        form = schema(rows)
        if not form:
            return "unknown_grid"
        checks = {i: ((row[form.unit], 1.), (row[form.qty], 1.)) for i, row in enumerate(texts)}
        got, audit = [], []
        assemble(rows, 1, form, checks, got, audit)
        return [(r["name"], r["unit"], r["qty"]) for r in got]

    # Ideal recognition isolates interpretation from image and OCR errors.
    block = [HEADER, ("1", "Потребное количество", "", ""), ("", "- краска", "кг", "5")]
    after = ("Монтаж опор", "шт.", "14")
    return {
        "standard": parse([HEADER, *ITEMS]),
        "synonym": parse([("№", "Название работ", "Ед.", "Количество"), *ITEMS]),
        "reordered": parse([(n, t, q, u) for n, t, u, q in (HEADER, *ITEMS)]),
        "mark_after_unit": parse([("№", "Наименование", "Ед.", "Марка", "Количество"),
                                   ("1", "Песок", "кг", "Б", "9")]),
        "mark_before_unit": parse([("№", "Наименование", "Марка", "Ед.", "Количество"),
                                    ("1", "Песок", "Б", "кг", "9")]),
        "numbered_after_block": parse([*block, ("2", *after)]),
        "unnumbered_after_block": parse([*block, ("", *after)]),
        "ambiguous_header": parse([("№", "Наименование работ", "Ед.", "Количество", "Колонна"),
                                    (*ITEMS[0], "")]),
        "invalid_km_suffix": parse([HEADER, ("1", "Монтаж опор", "км.абракадабра", "14"), ITEMS[1]]),
        "one_supported_reading": unit_choice("шт", "?"),
        "same_model_votes": unit_choice("м", "м", [("м3", .9), ("м3", .9), ("м", .9), ("м", .9)]),
        "quantity_conflict_accepted": confirmed(["0,492", "492"]),
        "quantity_equal_accepted": confirmed(["0,492", "0.492"]),
    }
