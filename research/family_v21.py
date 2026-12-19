"""Conservative UA registration families, independent of VIN masks."""

import re
from collections import Counter
from .rank_v20 import base, index, generate, CatBoostClassifier

OUT = base.ROOT.parent / "v21"
RULES = {
    "BMW": [
        (
            r"(X[1-7])(?: (?:XDRIVE|SDRIVE) ?[0-9]{2}[IDE]?| M[0-9]{2}[ID]?| [0-9]{2}[ID])?",
            r"\1",
        ),
        (r"([1-8])[0-9]{2}(?: ?(?:XI|XD|I|D|E|CI|LI|LD))?(?: XDRIVE)?", r"\1 SERIES"),
    ],
    "MERCEDES-BENZ": [
        (r"(SPRINTER|VITO|VIANO)(?: ?[0-9]{3}(?: ?(?:CDI|D|TD|BLUETEC))?)?", r"\1"),
        (
            r"(A|B|C|E|S|G|V|CLA|CLS|GLA|GLB|GLC|GLE|GLS|GL|ML|CLK|SL|SLK) ?[0-9]{3}(?: ?(?:CDI|D|E|CGI|KOMPRESSOR|BLUETEC))?(?: 4MATIC)?",
            r"\1-CLASS",
        ),
    ],
    "VOLKSWAGEN": [
        (
            r"(GOLF|PASSAT|POLO|TIGUAN|SHARAN|TOURAN|CADDY|JETTA|TOUAREG)(?: VARIANT| GTI| GTD| R| [0-9]\.[0-9] (?:TDI|TSI))",
            r"\1",
        ),
        (r"LT (?:28|31|32|35|40|45|46|50|55)", "LT"),
    ],
    "TOYOTA": [
        (r"RAV[ -]?4(?: HYBRID| PLUG-IN HYBRID)?", "RAV4"),
        (
            r"(CAMRY|HIGHLANDER|YARIS|YARIS CROSS|C-HR|COROLLA CROSS|COROLLA)(?: HYBRID)",
            r"\1",
        ),
        (r"(?:LAND CRUISER )?PRADO(?: 120| 150)?", "LAND CRUISER PRADO"),
        (r"LAND CRUISER (?:100|200|300)", "LAND CRUISER"),
    ],
    "ВАЗ": [
        (
            r"(21099|210[1-9]|211[0-5]|2121|217[0-2]|111[789])(?:[0-9]{0,2})(?:-[0-9]{2})?",
            r"\1",
        )
    ],
}


def family(make, model):
    if model is None:
        return make, None
    for pattern, replacement in RULES.get(make, ()):
        match = re.fullmatch(pattern, model)
        if match:
            return make, match.expand(replacement)
    return make, model


def project(rows):
    return [(f, c, *family(a, b), n) for f, c, a, b, n in rows]


def fit(OUT=OUT, family=family, project=project):
    OUT.mkdir(exist_ok=True)
    train = list(base.read("train"))
    labels = Counter()
    for _, _, a, b, n in train:
        labels[a, b] += n
    import json

    catalog = [(a, b, family(a, b)[1], n) for (a, b), n in sorted(labels.items())]
    (OUT / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False))
    lookup = index(project(train))
    _, _, x, h, w = base.examples(lookup, project(base.read("fit")), True, generate)
    model = CatBoostClassifier(
        loss_function="CrossEntropy",
        iterations=220,
        depth=6,
        random_seed=21,
        thread_count=2,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(x, h / w, sample_weight=w)
    model.save_model(str(OUT / "family.cbm"))


if __name__ == "__main__":
    fit()
