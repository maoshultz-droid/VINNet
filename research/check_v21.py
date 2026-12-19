"""Compare single-request replay totals against the batch audit."""

import json
from .decode_v21 import Decoder
from .eval_v21 import grouped
from .family_v21 import base, project, OUT


def check(Decoder=Decoder,project=project,OUT=OUT):
    decoder = Decoder()
    rows = list(base.read("test"))
    exact = grouped(rows)
    mapped = grouped(project(rows))
    expected = json.loads((OUT / "results.json").read_text())["test"]
    predictions = {"exact": {}, "augmented": {}}
    for f, c in exact:
        r = decoder.decode(f + "0" + c)
        for name, field in [
            ("exact", "registration_model"),
            ("augmented", "model_family"),
        ]:
            if r[field] is not None:
                predictions[name][f, c] = (1, (r["make"], r[field]))
    for name, t in [("exact", exact), ("augmented", mapped)]:
        if base.metrics(t, predictions[name], 0) != expected[name]:
            raise ValueError("Replay mismatch")
    print("Matched aggregate metrics for", len(exact), "keys")


if __name__ == "__main__":
    check()
