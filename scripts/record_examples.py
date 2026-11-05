"""Run the real agent on a few example questions and save every event it streams.

The interface replays these saved cases instead of calling the model, so the demo's
example questions cost no tokens and always show the agent's real work.

Usage (from backend/): python ../scripts/record_examples.py
Already-recorded examples are skipped; delete an entry from the file to re-record it.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.agent.investigate import investigate_stream  # noqa: E402
from app.agent.llm import ChatLLM, DailyLimitReached  # noqa: E402

OUT = ROOT / "backend" / "app" / "examples.json"

EXAMPLES = [
    ("formula_1", "Which driver has won the most races?"),
    ("california_schools", "Which county has the most schools?"),
    ("student_club", "Which event had the most people attend?"),
    ("financial", "In which district did the female client born on 1976-01-29 open her account?"),
    ("toxicology", "How many molecules are carcinogenic?"),
    ("card_games", "Which artist illustrated the most cards?"),
    # Can't be answered from the data: shows the agent closing a case as unsolved
    ("superhero", "What is Batman's favourite food?"),
]


def main() -> None:
    saved = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    done = {(e["db_id"], e["question"]) for e in saved}
    llm = ChatLLM()
    for db_id, question in EXAMPLES:
        if (db_id, question) in done:
            continue
        print(f"{db_id}: {question}")
        events = None
        for attempt in range(6):
            try:
                events = list(investigate_stream(question, db_id, llm))
                break
            except (DailyLimitReached, RuntimeError) as err:
                # The evaluation may be sharing the same rate limit; wait and retry
                wait = min(getattr(err, "wait_s", 0) or 120, 1800)
                print(f"  waiting {wait / 60:.0f} min: {err}")
                time.sleep(wait)
        if events is None:
            print("  gave up on this one; run again later")
            continue
        saved.append({"id": len(saved) + 1, "db_id": db_id, "question": question, "events": events})
        OUT.write_text(json.dumps(saved, indent=1, default=str), encoding="utf-8")
        print(f"  -> {events[-1].get('status')}")
    print(f"{len(saved)} examples in {OUT}")


if __name__ == "__main__":
    main()
