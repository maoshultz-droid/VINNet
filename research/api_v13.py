"""UA year ranking, US passenger model year and regional rules."""

import json
import duckdb
from catboost import CatBoostClassifier
from . import runtime_index
from .api_v11 import prefix_of, main, best
from .api_v12 import Decoder as Previous
from .year_v13 import OUT, generate, records, index, us_year


def us_passenger_model_year(vin):
    """Caller must establish the US passenger-car context independently."""
    return us_year(prefix_of(vin))


class Decoder(Previous):
    load_legacy_year = False

    def __init__(self):
        super().__init__()
        policy = json.loads((OUT / "policy.json").read_text())
        self.year_precision = policy["calibration"]["precision"]
        with duckdb.connect() as db:
            table = runtime_index.table(
                "year", lambda: index(records(db, 0) + records(db, 1))
            )
        self.year_args = (
            table,
            CatBoostClassifier().load_model(str(OUT / "year.cbm")),
            policy["cutoff"],
        )

    def decode(self, vin, year=None):
        # Previous confidence covers the other fields. Do not reuse the old year bins.
        result = super().decode(vin, year)
        y = best(*self.year_args, prefix_of(vin), generate)
        result.update(
            version="1.3",
            manufacture_year=y,
            year_status="experimental" if y else "unknown",
        )
        result["confidence"]["manufacture_year"] = self.year_precision if y else None
        return result


if __name__ == "__main__":
    main(Decoder)
