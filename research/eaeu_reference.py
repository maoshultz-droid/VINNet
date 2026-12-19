"""TR TS 018/2011 Appendix 7 §1.2. Explicit scope, no universal decoding."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SHA = "2982eff5c3acf27cfbacb0b33bc4a2e987d7f5c6f15a7fa755e8b06f246ee65b"
URL = "https://eec.eaeunion.org/upload/medialibrary/2a3/TR-TS-018_2011.pdf"
TABLE = Path(__file__).parent / "reports/data/eaeu-years.json"


def extract(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            digest.update(chunk)
    if digest.hexdigest() != SHA:
        raise ValueError("Review changed regulation before importing")
    page = subprocess.check_output(["pdftotext", "-layout", "-f", "290", "-l", "290",
                                    str(path), "-"]).decode()
    pairs = re.findall(r"\b(20[0-9]{2})\s+([A-Z1-9])\b", page)
    if sorted(int(y) for y, _ in pairs) != list(range(2001, 2041)):
        raise ValueError("Unexpected Table 1")
    return dict(url=URL, sha256=SHA, page=290, section="Appendix 7 §1.2.4 Table 1",
                year_codes=dict(sorted(pairs)))


def year_candidates(code, *, documented_role=None):
    """Only after confirming the applicable version, manufacturer and year role."""
    if documented_role not in ("model_year", "manufacture_year"):
        return []
    table = json.loads(TABLE.read_text())
    return [int(y) for y, c in table["year_codes"].items() if c == code]


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1])), indent=2))
