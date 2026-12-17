"""Local generation and named variant hints. No auction data at inference."""

from .api_v12 import GENERATIONS, generation, main
from .api_v13 import Decoder as Previous


def intervals(variant, rows):
    return [
        (
            f"Golf {number} {variant}",
            start,
            end,
            f"golf-{number}-{variant.lower()}-{start}{end}-{article}",
        )
        for number, start, end, article in rows
    ]


CATALOG = {
    **GENERATIONS,
    "GOLF GTI": intervals(
        "GTI",
        [
            (1, 1976, 1983, 19498),
            (2, 1984, 1991, 19502),
            (3, 1991, 1997, 19505),
            (4, 1998, 2003, 19508),
            (5, 2004, 2008, 19511),
            (6, 2009, 2012, 19514),
            (7, 2013, 2019, 20031),
        ],
    ),
    "GOLF VARIANT": intervals(
        "Variant",
        [
            (3, 1993, 1999, 19519),
            (4, 1999, 2006, 19522),
            (5, 2007, 2009, 19525),
            (6, 2009, 2013, 19528),
            (7, 2013, 2020, 20041),
        ],
    ),
}


def variant(make, model):
    if make == "VOLKSWAGEN":
        return {"GOLF GTI": "GTI", "GOLF VARIANT": "Variant"}.get(model)


class Decoder(Previous):
    def decode(self, vin, year=None):
        result = super().decode(vin, year)
        make, model = result["make"], result["model"]
        result["version"] = "1.4"
        result["generation_hint"], result["generation_source"] = generation(
            make, model, year, CATALOG
        )
        result["variant_hint"] = variant(make, model)
        result["confidence"]["variant_hint"] = None
        return result


if __name__ == "__main__":
    main(Decoder)
