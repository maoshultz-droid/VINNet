"""Compare offline API against aggregate SQL results, no row logging."""

import json
from .learning import OUT, REPORT, connect
from .offline import Decoder


def replay():
    db = connect()
    cases = db.execute(f"""SELECT DISTINCT v, u.make,u.model
        FROM '{OUT}/buckets/bucket=*/*.parquet' b JOIN '{OUT}/unique*.parquet' u
        ON sha256(b.v)=u.key WHERE b.period='test' AND cohort='test'
        AND NOT class_conflict""").fetchall()
    curves = json.loads((REPORT / "R10-curves.json").read_text())
    tuned = json.loads((REPORT / "R10-threshold.json").read_text())
    for root, expected in [
        (OUT.parent, curves["v0.1"]["scores"][0]),
        (OUT / "model95", curves["4200463"]["scores"][0]),
        (OUT / "model98", tuned["test"][0]),
    ]:
        decoder = Decoder(root)
        answers = evaluated = correct = 0
        try:
            for vin, make, model in cases:
                fields = decoder.decode(vin, "UA")["fields"]
                pair = fields["make"]["value"], fields["model"]["value"]
                if None not in pair:
                    answers += 1
                    evaluated += int(None not in (make, model))
                    correct += int(pair == (make, model))
        finally:
            decoder.close()
        result = dict(
            n=len(cases), answers=answers, evaluated_answers=evaluated, correct=correct
        )
        print(root, result, flush=True)
        if not all(expected[k] == v for k, v in result.items()):
            raise ValueError("SQL and offline outputs disagree")


if __name__ == "__main__":
    replay()
