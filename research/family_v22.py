"""Registration name rules. Numeric-only Mercedes designations stay unresolved."""

import re
from . import family_v21 as prev

OUT = prev.OUT.parent / "v22"
RULES = {
    "MERCEDES-BENZ": [
        (
            r"(SPRINTER|VITO|VIANO|CITAN) (?:TOURER|[0-9]{3,4}(?: ?(?:CDI|NGT|TDI|D|TD|BLUETEC|4X4))?(?: 4X4)?|90[0-9][A-Z]{2}[0-9]{2})",
            r"\1",
        ),
        (
            r"(?:AMG |MAYBACH )?(GLK|GLE|GLS|GLC|GLA|GLB|GL|ML|CLS|CLA|CLK|SLK|SL|CL|[ABCESGRV]) ?[0-9]{2,3}(?: ?(?:AMG|CDI|T D|DE|TD|D|E|L|BLUETEC))?(?: 4 ?MATIC)?(?: COUPE)?",
            r"\1-CLASS",
        ),
        (r"([ABCESGV])-KLASSE", r"\1-CLASS"),
        (r"(EQ[ABCEVS](?: SUV)?) [0-9]{3}\+?(?: 4MATIC)?", r"\1"),
    ],
    "SKODA": [
        (r"OCTAVIA (?:COMBI )?(?:A[578]|TOUR|COMBI|SCOUT|RS)(?: COMBI| RS)?", "OCTAVIA")
    ],
    "AUDI": [
        (r"(A[1-8]|Q[23578]) (?:AVANT|QUATTRO|SPORTBACK|ALLROAD)", r"\1"),
        (r"E-TRON(?: SPORTBACK)? (?:50|55)", "E-TRON"),
    ],
    "OPEL": [
        (
            r"(ASTRA|INSIGNIA|OMEGA|KADETT|VECTRA) (?:CARAVAN|STATION WAGON|SPORTS TOURER|GTC)",
            r"\1",
        )
    ],
    "FORD": [(r"TRANSIT (?:250|300|330|350|460)", "TRANSIT"), (r"F[ -]?150", "F-150")],
    "RENAULT": [(r"KANGOO(?: EXPRESS)? Z\.E\.", "KANGOO"), (r"LOGAN VAN", "LOGAN")],
    "HYUNDAI": [
        (r"SONATA LF", "SONATA"),
        (r"SANTA FE 2\.2 D", "SANTA FE"),
        (r"ELANTRA SPORT", "ELANTRA"),
    ],
    "KIA": [(r"CEE'D", "CEED"), (r"(NIRO|RAY) EV", r"\1")],
    "MAZDA": [(r"(3|6) MPS", r"\1"), (r"CX ?(3|5|7|9|30)", r"CX-\1")],
    "NISSAN": [
        (r"X ?TRAIL", "X-TRAIL"),
        (r"QASHQAI ?\+2", "QASHQAI"),
        (r"NV (200|400)", r"NV\1"),
    ],
    "HONDA": [(r"(CR|HR) ?V", r"\1-V"), (r"ACCORD (?:COUPE|HYBRID SPORT)", "ACCORD")],
    "PEUGEOT": [
        (r"(206|207|307|308|508) (?:SW|CC|XR|X-LINE)", r"\1"),
        (r"PARTNER TEPEE", "PARTNER"),
    ],
    "TESLA": [
        (r"(?:MODEL )?([SX]) ?P?(?:60|70|75|85|90|100)D?", r"MODEL \1"),
        (r"MODEL ([3YSX]) (?:AWD|LONG RANGE|PERFORMANCE)", r"MODEL \1"),
    ],
    "VOLKSWAGEN": [
        (r"(ID\.[46]) (?:CROZZ(?: LITE)?(?: PRO)?|PRO)", r"\1"),
        (r"CRAFTER (?:30|35|50)", "CRAFTER"),
        (r"(GOLF|PASSAT) ALLTRACK", r"\1"),
    ],
}


def family(a, b):
    if b is not None:
        for pat, repl in RULES.get(a, ()):
            match = re.fullmatch(pat, b)
            if match:
                return a, match.expand(repl)
    return prev.family(a, b)


def project(rows):
    return [(f, c, *family(a, b), n) for f, c, a, b, n in rows]


if __name__ == "__main__":
    prev.fit(OUT, family, project)
