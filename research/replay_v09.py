"""Exploratory routing after inspecting the repeated benchmark."""

import json
from collections import Counter, defaultdict
from .decode_v09 import Decoder
from .rolling_v09 import OUT, base, prev


def replay():
    decoder = Decoder()
    results = {}
    for split in ("calibration", "test"):
        truth = defaultdict(Counter)
        winners = {}
        for f, c, a, b, n in base.read(split):
            if (f, c) not in truth:
                result = decoder.decode(f + "0" + c)
                if result["make"] is not None:
                    winners[f, c] = (1, (result["make"], result["model"]))
            truth[f, c][a, b] += n
        results[split] = prev.score(
            truth, winners, decoder.lookup, {"True": 0, "False": 0}
        )
        del results[split]["available"]
    print(results)
    (OUT / "routed.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    replay()
