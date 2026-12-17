"""Opt-in UA pair experiment. Default API remains research.api_v14."""

import json
import sys
import numpy as np
from catboost import CatBoostClassifier
from .ensemble_v15 import OUT, Stack, generate, matrix, tr
from .api_v11 import prefix_of
from collections import Counter


def single(table, model, options, key):
    candidates = list(options(table, *key, True))
    if not candidates:
        return {}
    labels, x = zip(*candidates)
    scores = model.predict_proba(np.asarray(x, dtype=np.float32), thread_count=1)[:, 1]
    i = int(scores.argmax())
    return {key: (float(scores[i]), labels[i])}


class Decoder:
    def __init__(self):
        self.stack = Stack()
        self.model = CatBoostClassifier().load_model(str(OUT / "stack.cbm"))
        self.cutoff = json.loads((OUT / "exploratory_policy.json").read_text())[
            "0.978"
        ]["cutoff"]

    def features(self, vin):
        p = prefix_of(vin)
        key = p[:8], p[9]
        s = self.stack
        outputs = [
            single(d.lookup, d.model, d.generate, key) for d in (s.old, s.old.refresh)
        ]
        outputs.append(single(s.table, s.cat, generate, key))
        outputs.append(tr.predict(s.net, s.labels, [key]))
        _, pairs, x, _, _ = matrix({key: Counter()}, outputs, s.old.lookup)
        return key, pairs, x

    def decode(self, vin):
        _, pairs, x = self.features(vin)
        answer = (None, None)
        if pairs:
            scores = self.model.predict_proba(x, thread_count=1)[:, 1]
            i = int(scores.argmax())
            if scores[i] >= self.cutoff:
                answer = pairs[i][1]
        return dict(make=answer[0], model=answer[1], experimental=True, market="UA")


if __name__ == "__main__":
    print(json.dumps(Decoder().decode(sys.argv[1]), ensure_ascii=False))
