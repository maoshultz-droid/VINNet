"""Offline UA v0.9 pair decoder with unchanged v0.8 technical estimates."""

import json
import sys
from itertools import chain
import joblib
from . import runtime_index
from .decode_v08 import Decoder as Previous
from .rolling_v09 import OUT, base, features


class Refreshed(Previous):
    def __init__(self, fields):
        self.load_pairs()
        self.fields = fields

    def load_pairs(self):
        policy = json.loads((OUT / "policy.json").read_text())
        name = policy["selected"]
        self.threshold = policy["models"][name]["policy"]
        self.model = joblib.load(OUT / (name + ".pkl"))
        self.generate = features(joblib.load(OUT / "masks.pkl"))
        self.reference = {f for f, *_ in base.read("train")}
        self.lookup = runtime_index.table(
            "refresh", lambda: base.index(chain(base.read("train"), base.read("fit")))
        )


class Decoder(Previous):
    """Use the refresh only for families absent from the original lookup."""

    def __init__(self):
        super().__init__()
        self.refresh = Refreshed(self.fields)

    def decode(self, prefix):
        if prefix[:8] in self.lookup:
            return super().decode(prefix)
        return self.refresh.decode(prefix)


if __name__ == "__main__":
    print(json.dumps(Decoder().decode(sys.argv[1]), ensure_ascii=False))
