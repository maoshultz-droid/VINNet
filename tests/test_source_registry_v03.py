import copy
import unittest

from research.source_registry_v03 import summarize, validate


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.entry = {
            "source_id": "example", "name": "Test", "publisher": "Test",
            "jurisdiction": "ZZ", "url": "https://example.org/data",
            "identifier_type": "vin11", "evidence_state": "lead_only",
            "rights": {"research": "uncertain", "training": "uncertain", "redistribution": "uncertain"},
            "has_individual_full_vin": False, "schema_fields": [],
            "verification": {"method": "document review"},
            "novelty_priority": 3, "next_step": "verify schema",
        }

    def test_valid_and_summary(self):
        entries = validate({"schema_version": "0.3", "sources": [self.entry]})
        self.assertEqual(summarize(entries)["priority_order"], ["example"])
        self.assertEqual(summarize(entries)["training_rights_permitted_count"], 0)

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate({"schema_version": "0.3", "sources": [self.entry, self.entry]})

    def test_missing_rights(self):
        broken = copy.deepcopy(self.entry)
        del broken["rights"]["training"]
        with self.assertRaisesRegex(ValueError, "rights"):
            validate({"schema_version": "0.3", "sources": [broken]})

    def test_permitted_without_evidence(self):
        broken = copy.deepcopy(self.entry)
        broken["rights"]["training"] = "permitted"
        with self.assertRaisesRegex(ValueError, "rights evidence"):
            validate({"schema_version": "0.3", "sources": [broken]})

    def test_bad_identifier_type(self):
        broken = copy.deepcopy(self.entry)
        broken["identifier_type"] = "madeup"
        with self.assertRaisesRegex(ValueError, "type/state"):
            validate({"schema_version": "0.3", "sources": [broken]})


if __name__ == "__main__":
    unittest.main()
