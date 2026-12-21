from smetchik.units import normalize_unit, parse_quantities, split_units


def test_common_ocr_units():
    assert normalize_unit("шm.") == "шт"
    assert normalize_unit("wm.") == "шт"
    assert normalize_unit("K2") == "кг"
    assert normalize_unit("M2$") == "м2"
    assert normalize_unit("$m^2f$") == "м2"
    assert normalize_unit("M3$") == "м3"


def test_double_units():
    assert split_units("wm./M2") == ["шт", "м2"]


def test_quantities():
    assert parse_quantities("8/2") == [8.0, 2.0]
    assert parse_quantities("-/2,4") == [2.4]
    assert parse_quantities("2,4/-") == [2.4]
    assert parse_quantities("О,З") == [0.3]
