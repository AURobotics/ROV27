import json
import sys
from collections import defaultdict
from pathlib import Path

import cv2

from grid_compare import compare


def main(folder="test_images"):
    folder = Path(folder)
    labels = json.loads((folder / "labels.json").read_text())
    ok = defaultdict(int)
    total = defaultdict(int)
    for key, truth in labels.items():
        level = truth["level"]
        total[level] += 1
        try:
            r = compare(cv2.imread(str(folder / f"{key}_old.png")), cv2.imread(str(folder / f"{key}_new.png")))
        except ValueError:
            print(key, "level", level, "grid not found")
            continue
        if r["turned_green"] == truth["turned_green"] and r["turned_white"] == truth["turned_white"]:
            ok[level] += 1
        else:
            print(key, "level", level, "expected", truth["turned_green"], truth["turned_white"], "got", r["turned_green"], r["turned_white"])
    for level in sorted(total):
        print(f"level {level}: {ok[level]}/{total[level]} correct")


if __name__ == "__main__":
    main(*sys.argv[1:2])
