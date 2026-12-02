import pytest

from app.bbl import BBL, InvalidBBL


def test_parse_and_format_round_trip():
    bbl = BBL.parse("1008600001")
    assert (bbl.borough, bbl.block, bbl.lot) == (1, 860, 1)
    assert str(bbl) == "1008600001"
    assert bbl.borough_name == "Manhattan"
    assert bbl.borough_code == "MN"


def test_parse_handles_decimal_and_dashes():
    assert str(BBL.parse("3012340056.00000000")) == "3012340056"
    assert str(BBL.parse("3-01234-0056")) == "3012340056"
    assert str(BBL.parse(2000010001)) == "2000010001"


@pytest.mark.parametrize("bad", ["", "123", "6008600001", "1000000001", "abcdefghij"])
def test_rejects_invalid(bad):
    with pytest.raises(InvalidBBL):
        BBL.parse(bad)
