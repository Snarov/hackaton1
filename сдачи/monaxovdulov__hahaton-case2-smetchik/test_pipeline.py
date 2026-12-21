import unittest

from tables import Cell, table_axes
from solve import assemble, schema, raised_suffix, unit_choice
import cv2
import numpy as np


def cells(*texts):
    return [Cell((0, 0, 1, 1), [True] if s else [], [(s, 1.)] if s else []) for s in texts]


def run_table(rows, alt=None):
    form = schema(rows)
    checks = {i: ((r[form.unit].text, 1.), (r[form.qty].text, 1.)) for i, r in enumerate(rows)}
    checks.update(alt or {})
    result, audit = [], []
    assemble(rows, 42, form, checks, result, audit)
    return result, audit


class Pipeline(unittest.TestCase):
    def test_powers(self):
        crop = np.full((24, 32), 255, np.uint8)
        crop[6:21, 4:18] = 0
        self.assertFalse(raised_suffix(crop))
        crop[2:9, 20:26] = 0
        self.assertTrue(raised_suffix(crop))
        self.assertEqual(unit_choice("м", "M3", [("м³", .9)]), "м3")
        self.assertEqual(unit_choice("м", "M3", [("м²", .9)]), "")
        self.assertEqual(unit_choice("м", "M3", []), "")

    def test_works(self):
        rows = [
            cells("№", "Наименование работ", "Ед.", "Кол-во"),
            cells("1", "Покраска", "", ""),
            cells("", "— стен", "шт./м²", "3/7,6"),
            cells("2", "Потребное количество", "", ""),
            cells("", "- краска", "кг", "8"),
            cells("3", "Доставка", "км", "0,47"),
        ]
        result, audit = run_table(rows)
        self.assertEqual([(r["name"], r["unit"], r["qty"]) for r in result],
                         [("Покраска стен", "шт", 3), ("Покраска стен", "м2", 7.6), ("Доставка", "км", .47)])
        self.assertTrue(all(r["page"] == 42 for r in result))
        self.assertEqual(audit[3]["status"], "consumables")

    def test_materials(self):
        rows = [
            cells("Поз.", "Наименование", "Тип, марка", "Ед.", "Количество"),
            cells("1", "2", "3", "4", "5"),
            cells("", "2.3 Краска", "М-1", "кг", "5"),
            cells("", "", "А", "", ""),
            cells("", "Провод 50 м", "П", "м", "0,5"),
        ]
        result, audit = run_table(rows, {4: (("м", 1.), ("05", 1.))})
        self.assertEqual(result, [dict(page=42, pos="2.3", name="Краска", mark="М-1 А", unit="кг", qty=5)])
        self.assertEqual(audit[-1]["status"], "review_quantity")

    def test_rotations(self):
        img = np.full((860, 1300), 255, np.uint8)
        for x in [50, 160, 870, 1050, 1250]:
            cv2.line(img, (x, 40), (x, 820), 0, 2)
        for y in range(40, 821, 60):
            cv2.line(img, (50, y), (1250, y), 0, 2)
        for k in range(4):
            im, v, h, xs, ys, turns = table_axes(np.rot90(img, k))
            self.assertEqual((k + turns) % 4, 0)
            self.assertEqual((len(xs), len(ys)), (5, 14))
