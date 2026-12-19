"""Offline UA decoder. Load only trusted, locally fitted artifacts."""

import json
import re
import joblib
import duckdb
import numpy as np
from . import runtime_index
from .hybrid_v08 import base, OUT, generator
from .fields_v08 import field_model


class Decoder:
    def load_pairs(self):
        policy = json.loads((OUT / "policy.json").read_text())
        selected = policy["selected"]
        self.threshold = policy["models"][selected]["policy"]
        self.model = joblib.load(OUT / (selected + ".pkl"))
        self.generate = generator(joblib.load(OUT / "masks.pkl"))
        self.lookup = runtime_index.table("train", lambda: base.index(base.read("train")))
        self.reference = self.lookup

    def __init__(self):
        self.load_pairs()
        self.fields = {}
        technical = json.loads((OUT / "technical.json").read_text())
        with duckdb.connect() as db:
            for name in ("body", "fuel", "cc"):
                rows = db.execute(
                    f"SELECT family,p10,{name},n FROM '{OUT}/fields.parquet' WHERE period=0 ORDER BY ALL"
                ).fetchall()
                self.fields[name] = (field_model(rows), technical[name]["cutoff"])

    def decode(self, prefix):
        if not re.fullmatch("[A-HJ-NPR-Z0-9]{10}", prefix):
            raise ValueError("Expected uppercase VIN10")
        f, c = prefix[:8], prefix[9]
        result = dict(make=None, model=None, engine_code=None)
        options = list(self.generate(self.lookup, f, c, True))
        if options:
            labels, x = zip(*options)
            scores = self.model.predict_proba(
                np.asarray(x, dtype=np.float32), thread_count=1
            )[:, 1]
            i = int(scores.argmax())
            if float(scores[i]) >= self.threshold[str(f not in self.reference)]:
                result["make"], result["model"] = labels[i]
        for name, (table, threshold) in self.fields.items():
            match = table.get(f + c, table.get(f))
            result[name] = match[1][0] if match and match[0] >= threshold else None
        return result


if __name__ == "__main__":
    import sys

    print(json.dumps(Decoder().decode(sys.argv[1]), ensure_ascii=False))
