"""Opt-in UA regional pair inference. Explicit US passenger mode is separate."""

import argparse
import json
import sys
from catboost import CatBoostClassifier
from .api_v11 import prefix_of
from .decode_v15 import Decoder as Previous
from .regional_v16 import Stack, OUT, route, accept, model_path


class Decoder(Previous):
    def __init__(self, by_make=False, hybrid=False, old=None):
        if hybrid and by_make:
            raise ValueError("Choose one policy")
        self.hybrid = hybrid
        self.stack = Stack(old=old)
        self.by_make = by_make
        self.policies = json.loads((OUT / "policy.json").read_text())
        if hybrid:
            limits = json.loads((OUT / "sweep.json").read_text())["0.98"]["thresholds"]
            for r in ("Europe", "Asia"):
                self.policies[r]["default"] = limits[r]
        self.models = {
            r: CatBoostClassifier().load_model(str(model_path(r)))
            for r in self.policies
        }

    def decode(self, vin):
        prefix = prefix_of(vin)
        r = route((prefix[:8], prefix[9]))
        policy = self.policies[r]
        result = dict(make=None, model=None, market="UA", region=r, experimental=True)
        if self.hybrid and r not in ("Europe", "Asia"):
            old = self.stack.old.decode(prefix)
            result.update(make=old["make"], model=old["model"])
            return result
        _, pairs, x = self.features(prefix)
        if pairs:
            scores = self.models[r].predict_proba(x, thread_count=1)[:, 1]
            i = int(scores.argmax())
            label = pairs[i][1]
            score = float(scores[i])
            passed = (
                accept(policy, (score, label))
                if self.by_make
                else score >= policy["default"]
            )
            if passed:
                result.update(make=label[0], model=label[1])
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--by-make", action="store_true")
    options.add_argument("--hybrid", action="store_true")
    args = parser.parse_args()
    decoder = Decoder(args.by_make, args.hybrid)
    for line in sys.stdin:
        try:
            result = decoder.decode(line.strip())
        except ValueError:
            result = {"error": "invalid input"}
        print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
