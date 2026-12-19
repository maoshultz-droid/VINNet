import csv

import duckdb

from research.ua_refresh import COLUMNS, inputs, summarize


def test_inventory():
    assert {e["year"] for e in inputs()} == set(range(2021, 2027))
    assert not set(COLUMNS) & {"PERSON", "REG_ADDR_KOATUU", "N_REG_NEW", "DEP"}


def test_consensus_and_suppression(tmp_path):
    with duckdb.connect() as db:
        db.execute("""CREATE TABLE events AS SELECT i AS token, 'FAMILY' AS family,
            2024 AS yr, 'car' AS segment, 'MAKE' AS make, 'MODEL' AS model,
            'BODY' AS body, 'FUEL' AS fuel, 1600 AS cc, 2020 AS manufacture_year
            FROM range(22) t(i)""")
        db.execute("""INSERT INTO events SELECT * FROM events WHERE token=0;
            INSERT INTO events SELECT * REPLACE ('OTHER' AS model) FROM events WHERE token=1;
            INSERT INTO events SELECT * REPLACE (2025 AS yr,'LATE' AS model) FROM events;
            UPDATE events SET cc=1500 WHERE token=2 AND yr=2024""")
        output = tmp_path / "groups.csv"
        report = summarize(db, output)
    assert report["unique_vins"] == 22
    assert report["eligible"] == 21 and report["model_conflicts"] == 1
    rows = list(csv.DictReader(output.open()))
    assert len(rows) == 1 and rows[0]["vehicles"] == "20"
    assert set(rows[0]) == set("segment make model body fuel cc manufacture_year vehicles".split())


def test_hp_conversion_is_only_a_consistency_check():
    from research.vpic_consistency import compare
    assert compare(75, {100}) == "within_tolerance"
    assert compare(75, {150}) == "review"
    assert compare(75, set()) == "unmatched"
    assert compare(75, {100, 110}) == "ambiguous"
    assert compare(75, {0}) == "nonpositive"


def test_catalog_only_ua():
    from research.catalog_storage import approved, SOURCES
    assert not approved(SOURCES["ua_mvs"])
    assert approved(SOURCES["ua_mvs_groups"])
    assert not approved(dict(SOURCES["ua_mvs_groups"], has_individual_full_vin=True))


def test_manual_pin_before_parsing():
    import pytest
    from research.uaz_documents import inspect
    with pytest.raises(ValueError, match="revision"):
        inspect("manual-profi-2025", b"wrong document")


def test_eaeu_year_requires_documented_role():
    from research.eaeu_reference import year_candidates
    assert not year_candidates("T")
    assert not year_candidates("T", documented_role="registration_year")
    assert year_candidates("T", documented_role="model_year") == [2026]
    assert year_candidates("1", documented_role="manufacture_year") == [2001, 2031]
