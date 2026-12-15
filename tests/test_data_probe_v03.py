import unittest

from research.data_probe_v03 import summarize_csv_prefix, fetch_bounded_prefix


class ProbeTests(unittest.TestCase):
    def test_bounded_prefix_counts_and_suppression(self):
        data = b"Make,Model,Count\nFord,Focus,2\nVW,Golf,[c]\nBroken"
        result = summarize_csv_prefix(data, ["Make", "Model", "Count", "VIN"], 10)
        self.assertEqual(result["sample_rows"], 2)
        self.assertEqual(result["nonempty_by_column"]["Count"], 1)
        self.assertEqual(result["suppressed_by_column"]["Count"], 1)
        self.assertEqual(result["expected_columns_missing"], ["VIN"])

    def test_no_header(self):
        with self.assertRaisesRegex(ValueError, "header"):
            summarize_csv_prefix(b"abc", [])

    def test_duplicate_columns(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            summarize_csv_prefix(b"Make,Make\nx,y\n", [])

    def test_invalid_utf8(self):
        with self.assertRaisesRegex(ValueError, "header"):
            summarize_csv_prefix(b"\xff,Name\na,b\n", [])

    def test_bad_row_width(self):
        with self.assertRaisesRegex(ValueError, "width"):
            summarize_csv_prefix(b"A,B\n1,2,3\n", [])

    def test_https_required(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            fetch_bounded_prefix("http://example.com", 2048)


if __name__ == "__main__":
    unittest.main()
