"""UA-only stacking. Keep international review data outside all model inputs."""

from collections import Counter, defaultdict
import hashlib, json
import numpy as np
import torch
from catboost import CatBoostClassifier
from . import runtime_index
from . import transformer_v12 as tr
from .decode_v09 import Decoder
from .pairs_v14 import base, generate, index

OUT = base.ROOT.parent / "v15"


def fitting(family):
    return hashlib.sha256(("stack15/" + family).encode()).digest()[0] < 128


def region(f):
    for name, chars in [
        ("North America", "12345"),
        ("South America", "89"),
        ("Asia", "JKLMNPR"),
        ("Europe", "STUVWXYZ"),
        ("Africa", "ABCDEFGH"),
        ("Oceania", "67"),
    ]:
        if f[0] in chars:
            return name
    return "other"


def matrix(truth, outputs, lookup):
    features, pairs, hits, weights = [], [], [], []
    for k, counts in truth.items():
        votes = [w.get(k, (0, None)) for w in outputs]
        for label in sorted({v for _, v in votes if v}):
            x = [int(k[0] in lookup)]
            for p, v in votes:
                x.extend([p, int(v == label), p * int(v == label)])
            for key in (k[0], k[0] + k[1]):
                g = lookup.get(key)
                x.extend([g[0], g[2][label] / g[0]] if g else [0, 0])
            features.append(x)
            pairs.append((k, label))
            hits.append(counts[label])
            weights.append(counts.total())
    return (
        truth,
        pairs,
        np.asarray(features, dtype=np.float32),
        np.array(hits),
        np.array(weights),
    )


def breakdown(truth, winners):
    groups = defaultdict(Counter)
    for k, counts in truth.items():
        for label, n in counts.items():
            for key in ("region/" + region(k[0]), "make/" + str(label[0])):
                c = groups[key]
                c["total"] += n
                if k in winners:
                    c["answers"] += n
                    c["known"] += n * int(None not in label)
                    c["correct"] += n * int(winners[k][1] == label)
    return {
        k: dict(
            c,
            coverage=c["answers"] / c["total"],
            precision=c["correct"] / c["known"] if c["known"] else None,
        )
        for k, c in sorted(groups.items())
        if k.startswith("region/") or c["total"] >= 1000
    }


class Stack:
    def __init__(self, old=None):
        self.old = Decoder() if old is None else old
        self.table = runtime_index.table(
            "stack", lambda: index(list(base.read("train")) + list(base.read("fit")))
        )
        self.cat = CatBoostClassifier().load_model(str(OUT.parent / "v14" / "pair.cbm"))
        self.labels = [
            tuple(x) for x in json.loads((tr.OUT / "labels.json").read_text())
        ]
        self.net = tr.Network(len(self.labels) + 1)
        self.net.load_state_dict(
            torch.load(tr.OUT / "pair.pt", map_location="cpu", weights_only=True)
        )
        self.net.eval()

    def votes(self, rows):
        outputs = []
        for d in (self.old, self.old.refresh):
            truth, w = base.predict(
                d.model, base.examples(d.lookup, rows, True, d.generate)
            )
            outputs.append(w)
        outputs.append(
            base.predict(self.cat, base.examples(self.table, rows, True, generate))[1]
        )
        outputs.append(tr.predict(self.net, self.labels, truth))
        return truth, outputs

    def baseline(self, truth, outputs):
        result = {}
        for k in truth:
            novel = k[0] not in self.old.lookup
            d = self.old.refresh if novel else self.old
            v = outputs[int(novel)].get(k)
            if v and v[0] >= d.threshold[str(novel)]:
                result[k] = v
        return result


def run():
    OUT.mkdir(exist_ok=True)
    torch.set_num_threads(2)
    stack = Stack()
    truth, outputs = stack.votes(list(base.read("calibration")))

    def part(flag):
        return {k: v for k, v in truth.items() if fitting(k[0]) == flag}

    _, _, x, h, w = matrix(part(True), outputs, stack.old.lookup)
    model = CatBoostClassifier(
        loss_function="CrossEntropy",
        iterations=130,
        depth=4,
        learning_rate=0.065,
        random_seed=17,
        thread_count=4,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(x, h / w, sample_weight=w)
    model.save_model(str(OUT / "stack.cbm"))
    t, p = base.predict(model, matrix(part(False), outputs, stack.old.lookup))
    cutoff = base.choose(t, p, 0.976)
    report = dict(cutoff=cutoff, calibration=base.metrics(t, p, cutoff))
    (OUT / "policy.json").write_text(json.dumps(report))
    truth, outputs = stack.votes(list(base.read("test")))
    _, p = base.predict(
        CatBoostClassifier().load_model(str(OUT / "stack.cbm")),
        matrix(truth, outputs, stack.old.lookup),
    )
    for name, winners in [
        ("baseline", stack.baseline(truth, outputs)),
        ("ensemble", {k: v for k, v in p.items() if v[0] >= cutoff}),
    ]:
        report[name] = dict(
            overall=base.metrics(truth, winners, 0), groups=breakdown(truth, winners)
        )
        print(name, report[name]["overall"], flush=True)
    (OUT / "ensemble.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
