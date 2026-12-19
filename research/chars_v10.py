"""Position-specific character networks with a deterministic family holdout."""

import hashlib
import json
from collections import Counter, defaultdict
from itertools import chain
import joblib
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.neural_network import MLPClassifier
from . import ranker_v07 as base

OUT = base.ROOT.parent / "v10"
ABC = "0123456789ABCDEFGHJKLMNPRSTUVWXYZ"


def hidden(f):
    return hashlib.sha256(("v10/" + f).encode()).digest()[0] < 26


def encode(keys):
    cols = [i * len(ABC) + ABC.index(ch) for f, c in keys for i, ch in enumerate(f + c)]
    return csr_matrix(
        (np.ones(len(cols), dtype=np.float32), cols, np.arange(0, len(cols) + 1, 9)),
        shape=(len(keys), 9 * len(ABC)),
    )


def collapse(rows, make):
    counts = defaultdict(Counter)
    for f, c, a, b, n in rows:
        counts[f, c][(a, a) if make else (a, b)] += n
    return counts


def train(truth, limit):
    freq = Counter()
    for counts in truth.values():
        freq.update(counts)
    labels = [k for k, n in freq.most_common(limit)]
    ids = {k: i for i, k in enumerate(labels)}
    keys, y, w = [], [], []
    for key, counts in truth.items():
        for label, n in counts.items():
            keys.append(key)
            y.append(ids.get(label, len(labels)))
            w.append(n)
    net = MLPClassifier(
        (96, 64),
        max_iter=35,
        batch_size=1024,
        learning_rate_init=0.004,
        random_state=17,
    )
    net.fit(encode(keys), np.array(y), sample_weight=np.sqrt(w))
    return net, labels


def predict(bundle, keys):
    net, labels = bundle
    result = {}
    keys = list(keys)
    for i in range(0, len(keys), 2048):
        batch = keys[i : i + 2048]
        probs = net.predict_proba(encode(batch))
        for key, row in zip(batch, probs):
            j = int(row.argmax())
            idx = net.classes_[j]
            if idx < len(labels):
                result[key] = (float(row[j]), labels[idx])
    return result


def run():
    OUT.mkdir(exist_ok=True)
    rows = list(chain(base.read("train"), base.read("fit")))
    cal = list(base.read("calibration"))
    report = {}
    for name, limit in [("make", 100), ("pair", 300)]:
        make = name == "make"
        truth = collapse((r for r in rows if not hidden(r[0])), make)
        bundle = train(truth, limit)
        joblib.dump(bundle, OUT / (name + ".pkl"))
        valid = collapse((r for r in cal if not hidden(r[0])), make)
        winners = predict(bundle, valid)
        cutoff = base.choose(valid, winners, 0.98)
        report[name] = dict(
            cutoff=cutoff,
            epochs=int(bundle[0].n_iter_),
            calibration=base.metrics(valid, winners, cutoff),
        )
        print(name, report[name], flush=True)
    (OUT / "policy.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
