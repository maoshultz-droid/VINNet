from research.technical_v24 import guarded_cc


def test_electric_guard():
    assert guarded_cc("ЕЛЕКТРО", 1600) is None
    assert guarded_cc("ЕЛЕКТРО АБО БЕНЗИН", 1600) == 1600
    assert guarded_cc("БЕНЗИН", 1600) == 1600
    assert guarded_cc(None, 1600) == 1600
    assert guarded_cc("БЕНЗИН", None) is None
