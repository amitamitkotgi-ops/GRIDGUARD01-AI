"""Compare paired observations in a commissioning CSV."""
import csv
import json
import math
import statistics
import sys
from collections import defaultdict


def compare(rows):
    groups = defaultdict(list)
    for row in rows:
        ref, observed = float(row["reference"]), float(row["measured"])
        if not all(map(math.isfinite, (ref, observed))):
            raise ValueError("Missing or nonfinite measurement")
        error = abs(observed-ref)
        groups[row["sensor"]].append(dict(reference=ref, measured=observed,
            absolute_error=error, percent_error=100*error/abs(ref) if ref else None))
    return {name:dict(pairs=pairs, mae=statistics.mean(p["absolute_error"] for p in pairs),
                      maximum=max(p["absolute_error"] for p in pairs))
            for name,pairs in groups.items()}


if __name__ == "__main__":
    with open(sys.argv[1], newline="", encoding="utf-8-sig") as data:
        print(json.dumps(compare(csv.DictReader(data)), indent=2))
