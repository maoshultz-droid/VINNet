from research.rank_v20 import generate, index


def test_alternate_labels_and_separator_support():
    rows = [
        ("ABCDEFGH", "1", "BMW", model, n)
        for model, n in [("X-5", 7), ("X5", 2), ("X3", 1)]
    ]
    choices = dict(generate(index(rows), "ABCDEFGH", "1"))
    assert set(choices) == {("BMW", "X-5"), ("BMW", "X5"), ("BMW", "X3")}
    assert choices["BMW", "X5"][7] == 0.2
    assert choices["BMW", "X5"][10] == 0.9
    assert all(len(x) == 95 for x in choices.values())


def test_wmi_alone_is_insufficient():
    lookup = index([("ABCDEFGH", "1", "BMW", "X5", 10)])
    assert not list(generate(lookup, "ABCZZZZZ", "1"))
    assert list(generate(lookup, "ABCZEFGH", "1"))[0][0] == ("BMW", "X5")


def test_bound_relaxes_last_block_and_respects_candidates():
    from collections import Counter
    from fractions import Fraction
    from research.ceiling_v20 import bound

    a, b = ("A", "X"), ("B", "Y")
    groups = [Counter({a: 8}), Counter({a: 5, b: 5}), Counter({(None, None): 2})]
    assert bound(groups, Fraction(3, 4))["max_answers"] == 18
    assert bound(groups, Fraction(3, 4), [{b}, {a}, set()])["max_answers"] == 0
