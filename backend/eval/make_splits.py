"""Split the 500 BIRD Mini-Dev questions into a dev set and a locked test set.

dev  (about 100): used every day to compare prompts and agent designs.
test (about 400): scored once at the end. eval/run_eval.py refuses to score it twice.

Both sets keep the same mix of databases and difficulty levels as the full 500.
Run once: python -m eval.make_splits
"""

import json
import random
from collections import defaultdict

from eval.common import QUESTIONS_FILE, SPLITS_FILE

DEV_SHARE = 0.2
SEED = 42


def main() -> None:
    if SPLITS_FILE.exists():
        raise SystemExit(f"{SPLITS_FILE} already exists; the split is fixed once made.")
    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))

    groups: dict[tuple[str, str], list[int]] = defaultdict(list)
    for q in questions:
        groups[(q["db_id"], q["difficulty"])].append(q["question_id"])

    rng = random.Random(SEED)
    dev, test = [], []
    for key in sorted(groups):
        ids = sorted(groups[key])
        rng.shuffle(ids)
        n_dev = round(len(ids) * DEV_SHARE)
        dev += ids[:n_dev]
        test += ids[n_dev:]

    SPLITS_FILE.write_text(
        json.dumps({"seed": SEED, "dev": sorted(dev), "test": sorted(test)}, indent=1),
        encoding="utf-8",
    )
    print(f"dev: {len(dev)} questions, test: {len(test)} questions -> {SPLITS_FILE}")


if __name__ == "__main__":
    main()
