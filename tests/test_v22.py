import pytest
from research.family_v22 import family
from research.decode_v22 import hint


@pytest.mark.parametrize(
    "brand,raw,expected",
    [
        ("MERCEDES-BENZ", "GLK 220 CDI", "GLK-CLASS"),
        ("MERCEDES-BENZ", "AMG G 63", "G-CLASS"),
        ("MERCEDES-BENZ", "313 CDI", "313 CDI"),
        ("MERCEDES-BENZ", "EQE SUV 350", "EQE SUV"),
        ("MERCEDES-BENZ", "SPRINTER 906BB35", "SPRINTER"),
        ("SKODA", "OCTAVIA A5 COMBI", "OCTAVIA"),
        ("AUDI", "Q8 E-TRON", "Q8 E-TRON"),
        ("FORD", "TRANSIT CONNECT", "TRANSIT CONNECT"),
        ("OPEL", "ASTRA CARAVAN", "ASTRA"),
        ("TESLA", "MODEL S100D", "MODEL S"),
        ("HONDA", "CRV", "CR-V"),
        ("NISSAN", "ROGUE SPORT", "ROGUE SPORT"),
        ("KIA", "CEE'D", "CEED"),
        ("VOLKSWAGEN", "ID.4 CROZZ PRO", "ID.4"),
        ("OTHER", "OCTAVIA A5", "OCTAVIA A5"),
        ("SKODA", None, None),
    ],
)
def test_project(brand, raw, expected):
    assert family(brand, raw) == family(brand, expected) == (brand, expected)


def test_markers_and_ambiguity():
    assert hint("SKODA", "OCTAVIA A7 COMBI", "OCTAVIA")[0] == "Octavia A7"
    assert hint("SKODA", None, "OCTAVIA") == (None, None)
    assert hint("SKODA", "OCTAVIA A5 A7", "OCTAVIA") == (None, None)
    assert hint("HYUNDAI", "SONATA LF", "SONATA")[0] == "Sonata LF"
    assert hint("VOLKSWAGEN", None, "PASSAT", 2001)[0] == "Passat B5"
    assert hint("VOLKSWAGEN", None, "PASSAT", 2005) == (None, None)
    with pytest.raises(ValueError):
        hint("BMW", None, "X3", True)


def test_modes_exclusive():
    from research.decode_v22 import Decoder

    with pytest.raises(ValueError):
        Decoder("0.977", standalone=True)
