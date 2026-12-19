"""Offline year candidates. Production and US model year are distinct."""

import json

CODES = "ABCDEFGHJKLMNPRSTVWXY123456789"


def cycles(code, low=1980, high=2027):
    if len(code) != 1 or code not in CODES:
        return []
    return [y for y in range(1980 + CODES.index(code), high + 1, 30) if y >= low]


def us_year(descriptor):
    """US passenger car designation only. Not a global VIN rule."""
    if len(descriptor) < 10 or not descriptor[6].isalnum():
        return None
    low, high = (1980, 2009) if descriptor[6].isdigit() else (2010, 2027)
    years = cycles(descriptor[9], low, high)
    return years[0] if len(years) == 1 else None


def estimate(data, family, code, method="hybrid"):
    if method == "hybrid":
        record = data["modes"].get(family + code)
        if record:
            y, support, share = record
            return y, ("mode-high" if share >= 0.9 else "mode-medium"), support
    bounds = data["windows"].get(family)
    if not bounds:
        return None, "unknown", 0
    lo, hi, n = bounds
    options = cycles(code, lo - 1, min(2027, hi + 3))
    if len(options) != 1:
        return None, "ambiguous" if options else "outside", n
    if method != "window" and family[:3] not in data["compatible"]:
        return None, "unsupported", n
    return options[0], "cycle-proxy", n


class ProductionYear:
    def __init__(self, root):
        self.data = json.loads((root / "r13" / "year.json").read_text())

    def predict(self, vin):
        from .offline import field

        y, kind, n = estimate(self.data, vin[:8], vin[9])
        if y is None:
            return field()
        result = field(y, "UA-MVS MAKE_YEAR " + kind, support=n)
        result["confidence"] = self.data["confidence"].get(kind)
        return result
