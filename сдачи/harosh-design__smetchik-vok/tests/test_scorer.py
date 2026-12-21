from local_score import score


def row(page, name, unit, qty):
    return {"page": page, "name": name, "unit": unit, "qty": qty}


def test_rules_of_matching():
    gold = {"materials": [], "works": [row(5, "Прокладка кабеля в лотке", "км", 0.02),
                                       row(6, "Сварка волокон", "шт", 6)]}
    ans = {"materials": [], "works": [
        row(5, "в лотке прокладка КАБЕЛЯ", "км.", "0,02"),  # порядок слов, регистр, точка, запятая
        row(6, "Сварка волокон", "шт", 6),
        row(7, "Сварка волокон", "шт", 6),                  # другая страница — лишняя
    ]}
    r = score(ans, gold)
    assert r["works"]["recall"] == 1.0 and r["works"]["precision"] == round(2 / 3, 4)


def test_units_and_qty_must_match():
    gold = {"materials": [], "works": [row(1, "Разработка грунта", "м3", 1.5)]}
    assert score({"materials": [], "works": [row(1, "Разработка грунта", "м²", 1.5)]}, gold)["works"]["f1"] == 0
    assert score({"materials": [], "works": [row(1, "Разработка грунта", "м³", 1.5)]}, gold)["works"]["f1"] == 1
    assert score({"materials": [], "works": [row(1, "Разработка грунта", "м3", 1500)]}, gold)["works"]["f1"] == 0
