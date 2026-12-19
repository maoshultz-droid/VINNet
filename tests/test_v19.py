from research.audit_v19 import summarize


def test_vehicle_weights_and_denominators():
    rows = [
        (
            {("A", "X"): 5, ("B", "X"): 2, ("A", None): 1, ("A", "Y"): 3},
            ("A", "X"),
            False,
            set(),
        ),
        (
            {("A", "X"): 4, ("B", "Z"): 6, ("A", None): 2},
            ("A", None),
            True,
            {("A", "X")},
        ),
        ({("C", "Q"): 3}, (None, None), False, set()),
    ]
    report = summarize(rows)
    t = report["total"]
    assert t["vehicles"] == 26 and t["answers"] == 11
    assert t["evaluable"] == 10 and t["precision"] == 50
    assert t["wrong_make"] == 2 and t["wrong_model"] == 3
    assert t["candidate_present"] == 4 and t["candidate_missing"] == 6
    assert t["unknown_label"] == 2 and t["no_candidates"] == 3
    assert t["make_only"] == t["unseen_unanswered"] == 12
    assert report["makes"]["C"]["precision"] is None
    assert report["makes"]["B"]["errors"] == 2
