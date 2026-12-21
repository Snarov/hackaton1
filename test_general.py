"""Layout, safety of field recovery and line joining on documents unseen at runtime."""
import ctypes
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np
import pypdfium2 as pdf

from fields import pairs, unit_parts
from grid import pages
from layout import compatible, proportions, schema
from solve import recheck_quantity, unit_choice
from tables import Cell, clear_crossing_lines, make_crops
from test_pipeline import cells, run_table


class GeneralCases(unittest.TestCase):
    def test_permute(self):
        header = cells("Марка", "Кол-во", "Название материала", "Масса единицы", "Ед. изм.")
        data = cells("К-7", "2", "Решетка", "15", "шт.")
        result, _ = run_table([header, data])
        self.assertEqual(result, [dict(page=42, pos="", mark="К-7", name="Решетка", unit="шт", qty=2)])
        # An equally plausible quantity column must lead to abstention.
        self.assertIsNone(schema([cells("Состав работ", "Ед.", "Кол-во", "Кол-во"),
                                  cells("Монтаж", "шт", "7", "3")]))

    def test_context_only_with_matching_layout(self):
        header = cells("№", "Наименование работ", "Объем", "Единица измерения")
        next_row = cells("2", "Окраска", "5", "м2")
        form = schema([header, next_row])
        template = form, proportions(header)
        self.assertTrue(compatible(template, [10,20,30,40,50], [next_row]))
        self.assertFalse(compatible(template, [0,20,30,40,50], [next_row]))
        self.assertFalse(compatible(template, [0,1,2,3,4], [header]))
        self.assertFalse(compatible(template, [0,1,2,3,4], [cells("1","А","5","?")]))

    def test_scaled_units_and_empty_slots(self):
        self.assertEqual(pairs("100 точек","0,25"), [("100 точек",.25)])
        self.assertEqual(pairs("шт", "–/7"), [("шт", 7)])
        self.assertEqual(pairs("м³", "1,5/-"), [("м3", 1.5)])
        self.assertFalse(unit_parts("км.абракадабра"))
        self.assertFalse(unit_parts("100 неизвестных"))
        self.assertFalse(unit_choice("м","м",[("м3",.9),("м3",.9),("м",.9),("м",.9)]))
        self.assertFalse(unit_choice("м","м²",[("м3",.9),("м3",.9)], raised=True))

    def test_never_override_conflicting_quantities(self):
        def forbidden(_):
            raise AssertionError("must not run another OCR")
        cell = Cell((0,0,2,2), [True], [("4",.9)])
        other = ("9",.9)
        self.assertEqual(recheck_quantity(cell,other,forbidden,forbidden), other)
        self.assertEqual(cell.text, "4")

    def test_recover_punctuation_only_with_evidence(self):
        img = np.full((50,65),255,np.uint8)
        cell = Cell((0,0,65,50), [img], [("8",.9)])
        other = ("8.",.9)
        self.assertEqual(recheck_quantity(cell,other,None,lambda _: [("7",1.)]),other)
        self.assertFalse(cell.verification["confirmed"])
        self.assertEqual(recheck_quantity(cell,other,None,lambda _: [("8",.92)])[0],"8")
        self.assertTrue(cell.verification["confirmed"])

    def test_slash_must_be_visible(self):
        img = np.full((48,110),255,np.uint8)
        cv2.line(img,(9,23),(25,23),0,2)
        cv2.line(img,(73,12),(73,34),0,3)
        other = ("-/1", .91)
        cell = Cell((0,0,110,48), [img], [("-1",.7)])
        recheck_quantity(cell,other,None,None)
        self.assertEqual(cell.text,"-1")
        cv2.line(img,(35,34),(50,10),0,2)
        recheck_quantity(cell,other,lambda _: [("1",.98)],None)
        self.assertEqual(cell.text,"-/1")
        self.assertEqual(cell.verification["original"][0][0],"-1")

    def test_line_crossing_and_connected_text(self):
        img = np.full((50,120),255,np.uint8)
        img[:,10:14] = 0
        img[10:36,60:67] = 0
        clear_crossing_lines(img)
        self.assertTrue(np.all(img[:,10:14] == 255))
        self.assertTrue(np.all(img[10:36,60:67] == 0))
        img = np.full((90,540),255,np.uint8)
        img[8:35,19:230] = img[54:86,19:235] = 0
        img[8:86,80] = 0
        self.assertEqual(len(make_crops(img)),2)

    def test_material_continuation_boundaries(self):
        rows = [cells("Поз.", "Наименование", "Тип, марка", "Ед.", "Кол-во"),
                cells("1","Подвес для крепления,", "Н", "шт", "3"),
                cells("","из стали","А","",""),
                cells("2","Крышка","","шт","4"),
                cells("","Следующий раздел","","","")]
        for row, fraction in zip(rows[1:],(.92,.5,.3,.7)):
            row[1].fill = fraction
        output,trace = run_table(rows)
        self.assertEqual([r["name"] for r in output],["Подвес для крепления, из стали","Крышка"])
        self.assertEqual(output[0]["mark"], "Н А")
        self.assertEqual(trace[0]["continuations"][0]["row"],2)

    def test_suppressed_sections_and_total(self):
        result, _ = run_table([cells("Позиция","Название работ","Кол-во","Ед."),
                               cells("1","Наладка","5","шт"),
                               cells("","Итого","5","шт")])
        self.assertEqual(len(result),1)
        self.assertNotIn("mark",result[0])

    def test_digital_opt_in_and_invisible_text(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"digital.pdf"
            with pdf.PdfDocument.new() as doc:
                for mode in (0,3):
                    page = doc.new_page(260,100)
                    obj = pdf.raw.FPDFPageObj_NewTextObj(doc, b"Helvetica",17)
                    data = ("Visible text\0").encode("utf-16le")
                    chars = (ctypes.c_ushort*(len(data)//2)).from_buffer_copy(data)
                    self.assertTrue(pdf.raw.FPDFText_SetText(obj, chars))
                    pdf.raw.FPDFTextObj_SetTextRenderMode(obj,mode)
                    pdf.raw.FPDFPageObj_Transform(obj,1,0,0,1,12,58)
                    pdf.raw.FPDFPage_InsertObject(page,obj)
                    page.gen_content()
                    page.close()
                doc.save(path)
            for n,raster,lookup in pages(path,dpi=72,with_text=True):
                if n == 1:
                    self.assertEqual(lookup((4,10,138,58),0),"Visible text")
                    self.assertEqual(lookup((10,122,58,256),1),"Visible text")
                else:
                    self.assertIsNone(lookup)
