"""Single-input aggregate smoke test for all operating points."""

import json
from .decode_v22 import Decoder, OUT, project
from .eval_v21 import grouped, base


def run():
    decoder = Decoder()
    rows = list(base.read("test"))
    truth = grouped(project(rows))
    trials = json.loads((OUT / "explore.json").read_text())
    primary = json.loads((OUT / "results.json").read_text())["test"]
    solo = Decoder(standalone=True)
    predictions = {}
    for f, c in truth:
        r = solo.decode(f + "0" + c)
        if r["registration_model"] is not None:
            raise ValueError("Unexpected exact label")
        if r["model_family"] is not None:
            predictions[f, c] = (1, (r["make"], r["model_family"]))
    if base.metrics(truth, predictions, 0) != primary["standalone"]:
        raise ValueError("Standalone mismatch")
    del solo
    answered = {}
    for name, threshold in sorted(
        {"primary": decoder.cutoff, **trials["cutoffs"]}.items(),
        key=lambda pair: -pair[1],
    ):
        decoder.cutoff = threshold
        for f, c in truth:
            if (f, c) in answered:
                continue
            result = decoder.decode(f + "0" + c)
            if result["model_family"] is not None:
                answered[f, c] = (1, (result["make"], result["model_family"]))
        expected = (
            primary["augmented"]
            if name == "primary"
            else trials["test"][name]["overall"]
        )
        if base.metrics(truth, answered, 0) != expected:
            raise ValueError("Mismatch at " + name)
        print(name, len(answered), flush=True)


if __name__ == "__main__":
    run()
