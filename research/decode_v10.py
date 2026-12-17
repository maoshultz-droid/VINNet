"""Offline v1.0 research decoder and replay."""

import json
import sys
import joblib
from .chars_v10 import OUT, base, collapse, hidden, predict
from .decode_v09 import Decoder as Previous
from .catalog_build import GOLF


def generation(make, model, year):
    if (make, model) != ("VOLKSWAGEN", "GOLF") or type(year) != int:
        return None
    matches = [i for i, start, end, _ in GOLF if start <= year <= end]
    return f"Golf {matches[0]}" if len(matches) == 1 and year < 2012 else None


def combine(old, make, pair, policy):
    if old:
        return old
    if make and make[0] >= policy["make"]["cutoff"]:
        a = make[1][0]
        if pair and pair[0] >= policy["fallback"] and pair[1][0] == a:
            return pair[1]
        return a, None
    return None, None


class Decoder(Previous):
    def __init__(self):
        super().__init__()
        self.policy = json.loads((OUT / "combined.json").read_text())
        self.nets = load()

    def decode(self, prefix, year=None):
        result = super().decode(prefix)
        if result["make"] is None:
            key = (prefix[:8], prefix[9])
            make, pair = [
                predict(self.nets[name], [key]).get(key) for name in ("make", "pair")
            ]
            result["make"], result["model"] = combine(None, make, pair, self.policy)
        result["generation_hint"] = generation(result["make"], result["model"], year)
        return result


def load():
    return {name: joblib.load(OUT / (name + ".pkl")) for name in ("make", "pair")}


def replay():
    old = Previous()
    nets = load()
    policy = json.loads((OUT / "policy.json").read_text())
    report = {}
    for split in ("calibration", "test"):
        rows = list(base.read(split))
        truth = {name: collapse(rows, name == "make") for name in nets}
        keys = truth["pair"]
        outputs = {name: predict(net, keys) for name, net in nets.items()}
        prior = {}
        for f, c in keys:
            result = old.decode(f + "0" + c)
            if result["model"] is not None:
                prior[f, c] = (result["make"], result["model"])
        makes, pairs = outputs["make"], outputs["pair"]
        if split == "calibration":
            eligible = {
                k: v
                for k, v in pairs.items()
                if not hidden(k[0])
                and k not in prior
                and k in makes
                and makes[k][0] >= policy["make"]["cutoff"]
                and makes[k][1][0] == v[1][0]
            }
            policy["fallback"] = base.choose(keys, eligible, 0.98)
            (OUT / "combined.json").write_text(json.dumps(policy, indent=2))
            continue
        for name, t in truth.items():
            unseen = {k: v for k, v in t.items() if hidden(k[0])}
            w = outputs[name]
            cutoff = policy[name]["cutoff"]
            report[name] = dict(
                network=base.metrics(t, w, cutoff),
                held_families=base.metrics(
                    unseen, {k: v for k, v in w.items() if k in unseen}, cutoff
                ),
            )
        combined = {name: {} for name in nets}
        for k in keys:
            a, b = combine(prior.get(k), makes.get(k), pairs.get(k), policy)
            if a:
                combined["make"][k] = (1, (a, a))
            if b:
                combined["pair"][k] = (1, (a, b))
        for name, t in truth.items():
            report[name]["combined"] = base.metrics(t, combined[name], 0)
        report["policy"] = policy
    (OUT / "results.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "--replay":
        replay()
    else:
        print(
            json.dumps(
                Decoder().decode(
                    sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None
                ),
                ensure_ascii=False,
            )
        )
