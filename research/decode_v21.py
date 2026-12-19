"""Opt-in local UA make, family and registration label. No trim inference."""

import json
import sys
import numpy as np
from .api_v11 import prefix_of
from .decode_v10 import Decoder as Existing
from .eval_v21 import lookup
from .family_v21 import OUT, base, generate, family, CatBoostClassifier


class Decoder:
    standalone = False
    project_name = staticmethod(family)

    def __init__(self, OUT=OUT, lookup=lookup):
        policy = json.loads((OUT / "policy.json").read_text())
        path = OUT / "family.cbm"
        if base.sha(path) != policy["model"]:
            raise ValueError("Incompatible family model and thresholds")
        self.cutoff = policy["extra"]
        self.model = CatBoostClassifier().load_model(str(path))
        self.existing = Existing()
        self.table = lookup()

    def decode(self, vin):
        p = prefix_of(vin)
        old = (
            {"make": None, "model": None}
            if self.standalone
            else self.existing.decode(p)
        )
        make, exact = old["make"], old["model"]
        _, name = self.project_name(make, exact)
        source = "registration_projection" if exact is not None else None
        if exact is None:
            options = list(generate(self.table, p[:8], p[9]))
            if options:
                labels, x = zip(*options)
                scores = self.model.predict_proba(
                    np.asarray(x, dtype=np.float32), thread_count=1
                )[:, 1]
                i = int(scores.argmax())
                if scores[i] >= self.cutoff:
                    make, name = labels[i]
                    source = "family_ranker"
        return dict(
            market="UA",
            make=make,
            model_family=name,
            registration_model=exact,
            family_source=source,
            trim=None,
        )


if __name__ == "__main__":
    decoder = Decoder()
    for line in sys.stdin:
        try:
            print(json.dumps(decoder.decode(line.strip()), ensure_ascii=False))
        except ValueError:
            print('{"error":"invalid input"}')
