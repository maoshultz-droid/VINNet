"""Local UA family predictions with optional generation hints."""

import argparse
import json
import re
import sys
from . import decode_v21, eval_v21
from .api_v14 import generation, CATALOG
from .family_v22 import OUT, family, project


def hint(make, exact, name, year=None):
    if year is not None and (type(year) is not int or not 1886 <= year <= 2100):
        raise ValueError("Expected manufacture year")
    if make == "SKODA" and name == "OCTAVIA" and exact:
        marks = set(re.findall(r"\bA[578]\b", exact))
        if len(marks) == 1:
            return "Octavia " + marks.pop(), "predicted registration label"
    if make == "HYUNDAI" and exact == "SONATA LF":
        return "Sonata LF", "predicted registration label"
    if make == "VOLKSWAGEN" and year is not None:
        return generation(make, exact if exact in CATALOG else name, year, CATALOG)
    return None, None


class Decoder(decode_v21.Decoder):
    project_name = staticmethod(family)

    def __init__(self, pooled=None, standalone=False):
        if standalone and pooled is not None:
            raise ValueError("Choose one operating point")
        super().__init__(OUT, lambda: eval_v21.lookup(project))
        if standalone:
            self.standalone = True
            self.cutoff = json.loads((OUT / "policy.json").read_text())["standalone"]
        if pooled is not None:
            policy = json.loads((OUT / "explore.json").read_text())
            if (
                policy["model"]
                != json.loads((OUT / "policy.json").read_text())["model"]
            ):
                raise ValueError("Stale exploratory policy")
            self.cutoff = policy["cutoffs"][pooled]

    def decode(self, vin, year=None):
        r = super().decode(vin)
        r["generation_hint"], r["generation_source"] = hint(
            r["make"], r["registration_model"], r["model_family"], year
        )
        return r


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--standalone", action="store_true")
    group.add_argument("--pooled", choices=["0.977", "0.975"])
    args = parser.parse_args()
    decoder = Decoder(args.pooled, args.standalone)
    for line in sys.stdin:
        try:
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError
            print(
                json.dumps(
                    decoder.decode(item.get("vin"), item.get("year")),
                    ensure_ascii=False,
                )
            )
        except ValueError:
            print('{"error":"invalid input"}')
