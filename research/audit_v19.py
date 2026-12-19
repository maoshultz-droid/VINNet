"""Vehicle-weighted replay of the served UA make/model path."""

from collections import Counter, defaultdict
import json
from pathlib import Path


def replay():
    from .ranker_v07 import read
    from .service_v17 import Service

    truth = defaultdict(Counter)
    for f, c, make, model, n in read("test"):
        truth[f, c][make, model] += n
    service = Service()
    try:
        old = service.ua.previous
        for (f, c), counts in truth.items():
            result = service.ua.decode(f + "0" + c)
            answer = result["make"], result["model"]
            novel = f not in old.lookup
            route = old.refresh if novel else old
            candidates = set()
            if None in answer:
                candidates = {
                    label for label, _ in route.generate(route.lookup, f, c, True)
                }
            yield counts, answer, novel, candidates
    finally:
        service.close()


def summarize(rows):
    groups = defaultdict(Counter)
    total = Counter()
    for counts, answer, novel, candidates in rows:
        for (make, model), n in counts.items():
            line = Counter(vehicles=n)
            if None in answer:
                line["unanswered"] = n
                if not candidates:
                    line["no_candidates"] = n
                elif None in (make, model):
                    line["unknown_label"] = n
                elif (make, model) in candidates:
                    line["candidate_present"] = n
                else:
                    line["candidate_missing"] = n
                if novel:
                    line["unseen_unanswered"] = n
                if answer[0] is not None:
                    line["make_only"] = n
            else:
                line["answers"] = n
                if make is not None and model is not None:
                    line["evaluable"] = n
                    if answer == (make, model):
                        line["correct"] = n
                    else:
                        line["errors"] = n
                        line["wrong_make" if answer[0] != make else "wrong_model"] = n
            groups[make or "(unknown)"].update(line)
            total.update(line)

    def metrics(c):
        keys = "vehicles answers evaluable correct errors wrong_make wrong_model unanswered unseen_unanswered no_candidates unknown_label candidate_present candidate_missing make_only".split()
        return dict(
            {k: c[k] for k in keys},
            coverage=round(100 * c["answers"] / c["vehicles"], 3),
            precision=(
                round(100 * c["correct"] / c["evaluable"], 3)
                if c["evaluable"]
                else None
            ),
        )

    return dict(
        total=metrics(total),
        makes={
            m: metrics(groups[m])
            for m in sorted(groups, key=lambda m: (-groups[m]["unanswered"], m))
        },
    )


def save(rows):
    report = summarize(rows)
    print(report["total"], len(report["makes"]))
    Path("data/reports/audit19.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    save(replay())
