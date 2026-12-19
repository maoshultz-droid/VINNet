"""Optimistic sample bound. Uses test labels only for diagnostics."""

import json
from collections import Counter, defaultdict
from fractions import Fraction
from .rank_v20 import OUT, base


def bound(groups, target=Fraction(97, 100), allowed=None):
    blocks = []
    total = 0
    for i, counts in enumerate(groups):
        known = [n for label, n in counts.items() if None not in label]
        size = counts.total()
        total += size
        hits = max(known, default=0)
        if allowed is not None:
            if not allowed[i]:
                continue
            hits = max(
                (counts[label] for label in allowed[i] if None not in label), default=0
            )
        surplus = hits - target * sum(known)
        blocks.append((surplus / size, size))
    slack = Fraction(0)
    answered = Fraction(0)
    for rate, size in sorted(blocks, reverse=True):
        if slack + rate * size < 0:
            answered += slack / (-rate)
            break
        slack += rate * size
        answered += size
    return dict(
        total=total, max_answers=int(answered), max_coverage=float(answered / total)
    )


def run():
    truth = defaultdict(Counter)
    for f, c, a, b, n in base.read("test"):
        truth[f, c][a, b] += n
    from .decode_v09 import Decoder
    from .rank_v20 import generate, index

    old = Decoder()
    lookup = index(list(base.read("train")) + list(base.read("fit")))
    before = []
    after = []
    for f, c in truth:
        route = old if f in old.lookup else old.refresh
        before.append({a for a, _ in route.generate(route.lookup, f, c, True)})
        after.append({a for a, _ in generate(lookup, f, c)})
    result = {
        name: bound(truth.values(), allowed=options)
        for name, options in [
            ("unrestricted", None),
            ("old", before),
            ("expanded", after),
        ]
    }
    print(result)
    (OUT / "bound.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    run()
