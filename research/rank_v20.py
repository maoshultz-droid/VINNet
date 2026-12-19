"""Offline UA experiment. Compare exact labels, never rewrite test truth."""

from collections import Counter
from catboost import CatBoostClassifier
from . import ranker_v07 as base
from .year_v13 import index, keys
from .rolling_v09 import normalized

OUT = base.ROOT.parent / "v20"
FOCUS = ("VOLKSWAGEN", "MERCEDES-BENZ", "ВАЗ", "BMW", "TOYOTA")


def generate(lookup, f, c, use_year=True):
    groups = [lookup.get(k) for k in [*base.masks(f, c, True), *keys(f, c)]]
    candidates = set()
    aliases = []
    for i, g in enumerate(groups):
        folded = Counter()
        if g and i not in (7, 8, 9):
            for label, n in g[2].most_common(3 if i < 2 else 2):
                candidates.add(label)
            for label, n in g[2].items():
                folded[normalized(label)] += n
        aliases.append(folded)
    for label in sorted(candidates):
        x = [int(label[0] == make) for make in FOCUS]
        for g, folded in zip(groups, aliases):
            if not g:
                x.extend([0] * 6)
                continue
            n, mode, counts = g
            x.extend(
                [
                    n,
                    len(counts),
                    counts[label] / n,
                    counts[mode] / n,
                    int(label == mode),
                    folded[normalized(label)] / n,
                ]
            )
        yield label, x


def fit():
    OUT.mkdir(exist_ok=True)
    lookup = index(list(base.read("train")))
    _, _, x, h, w = base.examples(lookup, base.read("fit"), True, generate)
    model = CatBoostClassifier(
        loss_function="CrossEntropy",
        iterations=220,
        depth=6,
        random_seed=20,
        thread_count=2,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(x, h / w, sample_weight=w)
    model.save_model(str(OUT / "rank.cbm"))


if __name__ == "__main__":
    fit()
