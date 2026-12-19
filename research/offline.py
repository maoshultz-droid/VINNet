"""Standard library only. Local market-specific research decoder."""
import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path("data/processed")
FIELDS = ("make", "model", "body", "fuel")
WEIGHTS = (8,7,6,5,4,3,2,10,0,9,8,7,6,5,4,3,2)
VALUES = dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ", "12345678123457923456789"))


def checksum(v):
    total = sum(int(VALUES.get(c,c))*w for c,w in zip(v, WEIGHTS))
    return v[8] == "0123456789X"[total % 11]


def field(value=None, source=None, alternatives=(), support=None, share=None):
    return dict(value=value, status="unknown" if value is None else "candidate",
                source=source, confidence=None, alternatives=list(alternatives),
                support=support, train_share=share)


class Decoder:
    def __init__(self, root=ROOT, masks=None, production=None, us_passenger=None):
        self.us_passenger = us_passenger
        self.production = production
        self.masks = masks
        self.catalog = sqlite3.connect((root/"wmi.db").resolve().as_uri()+"?mode=ro",uri=True)
        self.rules_uri = (root/"rules.db").resolve().as_uri()+"?mode=ro"
        self.rules = None

    def close(self):
        if self.us_passenger is not None:
            self.us_passenger.close()
        self.catalog.close()
        if self.rules is not None:
            self.rules.close()

    def decode(self, vin, market=None):
        raw = vin.strip()
        v = raw.upper()
        valid = raw.isascii() and bool(re.fullmatch("[A-HJ-NPR-Z0-9]{17}",v))
        fields = {k:field() for k in (*FIELDS,"manufacturer","year","generation",
                  "engine_code","displacement_cc","power_kw","transmission","drive",
                  "trim","options","intended_market")}
        result = dict(valid_format=valid, authenticity="unknown", checksum="unknown",
                      fields=fields)
        if not valid:
            return result
        if market == "US":
            result["checksum"] = "pass" if checksum(v) else "fail"
        if "XXXX" in v or len(set(v)) < 4 or market not in ("US","UA",None):
            return result
        code = v[:3] if v[2] != "9" else v[:3]+v[11:14]
        rows = self.catalog.execute("SELECT manufacturer,make FROM wmi WHERE code=?",
                                    (code,)).fetchall()
        if rows:
            for name, col in zip(("manufacturer","make"),zip(*rows)):
                values = sorted(set(x for x in col if x))
                # Make links are not sufficient to identify a particular car.
                if name == "manufacturer" and len(values) == 1:
                    fields[name] = field(values[0],"vPIC 2026-12")
                else:
                    fields[name] = field(None,"vPIC 2026-12",values)
        if market == "US" and self.us_passenger is not None:
            from .years import us_year
            if self.us_passenger.checksum_exception(v):
                result["checksum"] = "vpic_exception"
            year = us_year(v)
            facts = self.us_passenger.decode(v, year, market)
            mapping = {"Make":"make", "Model":"model", "BodyClass":"body",
                       "DriveType":"drive","FuelTypePrimary":"fuel","Trim":"trim",
                       "Trim2":"trim2","Series":"series","Series2":"series2","Doors":"doors",
                       "EngineCylinders":"cylinders","DisplacementCC":"displacement_cc",
                       "TransmissionStyle":"transmission","TransmissionSpeeds":"speeds",
                       "EngineModel":"engine_model","EngineHP":"engine_hp"}
            fields["model_year"] = field(year,"US passenger year code") if facts else field()
            for key,name in mapping.items():
                if key in facts:
                    fields[name] = field(facts[key],"NHTSA vPIC 2026-12 public pattern")
        if market != "UA":
            return result
        if self.rules is None:
            self.rules = sqlite3.connect(self.rules_uri,uri=True)
        for mask in (v[:8],v[:3]):
            for name,payload in self.rules.execute(
                    "SELECT field,payload FROM rules WHERE mask=?",(mask,)):
                if fields[name]["value"] is None:
                    fields[name] = json.loads(payload)
        if self.production is not None:
            fields["manufacture_year"] = self.production.predict(v)
        if self.masks is not None:
            fields.update(self.masks.decode(v[:8]))
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--market", help="UA registration sample or US checksum")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--masks", choices=["adaptive", "strict"], help="Optional UA R12 rules in ROOT/r12")
    parser.add_argument("--production-year", action="store_true", help="Estimate UA registration MAKE_YEAR")
    parser.add_argument("--us-passenger", action="store_true", help="US passenger car rules only, requires --market US")
    args = parser.parse_args()
    masks = None
    if args.masks:
        from .mask_runtime import Masks
        masks = Masks(args.root / "r12", strict=args.masks == "strict")
    production = None
    if args.production_year:
        from .years import ProductionYear
        production = ProductionYear(args.root)
    us = None
    if args.us_passenger:
        if args.market != "US":
            parser.error("--us-passenger requires --market US")
        from .us_rules import USRules
        us = USRules(args.root / "us.db")
    decoder = Decoder(args.root, masks, production, us)
    try:
        for line in sys.stdin:
            print(json.dumps(decoder.decode(line,args.market),ensure_ascii=False),flush=True)
    finally:
        decoder.close()


if __name__ == "__main__":
    main()
