import json

from research.profile import profile_dataset


def test_valid_and_invalid_vins(tmp_path):
    p = tmp_path / "tiny.csv"
    p.write_text(
        "VIN,make,trim\n"
        "1HGCM82633A004352,Honda,EX\n"
        "1HGCM82633A004352,Honda,EX\n"
        "ABCDEFG,Unknown,\n"
        "1HGCM82633A00435I,Honda,EX\n"
        ",,\n",
        encoding="utf-8",
    )
    report = profile_dataset(p)
    assert report["rows"] == 5
    assert report["vin_present"] == 4
    assert report["vin_valid_format"] == 2
    assert report["unique_valid_format_vins"] == 1
    assert report["duplicate_valid_format_rows"] == 1
    assert report["field_nonempty_counts"]["make"] == 4
    assert report["checks"]["check_digit_verified"] is False


def test_missing_vin_column(tmp_path):
    p = tmp_path / "catalog.csv"
    p.write_text("make,model\nBMW,X5\n", encoding="utf-8")
    report = profile_dataset(p)
    assert report["has_vin_column"] is False
    assert report["rows"] == 1
