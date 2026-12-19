"""Compare fixed public examples only. No customer identifiers."""

import json
from .us_compare import CACHE, PROBES, HOLDOUT, run, fetch

if __name__ == "__main__":
    descriptors = PROBES + HOLDOUT
    path = CACHE.with_name("v16-public.json")
    if not path.exists():
        fetch(descriptors, path)
    if [i for i, x in json.loads(path.read_text())] != list(range(len(descriptors))):
        raise ValueError("Incomplete public example set")
    run(path, descriptors, "data/v16-us")
