import unittest

from fields import pairs, confirmed


class Fields(unittest.TestCase):
    def test_split(self):
        self.assertEqual(pairs("шт./м²", "4/1"), [("шт", 4), ("м2", 1)])
        self.assertEqual(pairs("шт./м³", "– / 1,5"), [("м3", 1.5)])
        self.assertEqual(pairs("м/км", "7/0"), [("м", 7)])

    def test_scale(self):
        self.assertEqual(pairs("км.", "0,007"), [("км", .007)])
        self.assertTrue(confirmed(["0.007", "0,0070"]))

    def test_fail_closed(self):
        for unit, qty in [("м", "0"), ("м", "2/3"), ("м/км", "1"), ("", "3"),
                          ("м", "12 13"), ("шт", "1О"), ("км", "≈ 4"), ("кг", "-")]:
            self.assertFalse(pairs(unit, qty))
        for values in [["1,04", "104"], ["1", ""], ["?", "?"], ["1"]]:
            self.assertFalse(confirmed(values))
