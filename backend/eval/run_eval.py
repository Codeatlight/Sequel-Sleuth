"""Score the agent's set-ups on BIRD Mini-Dev.

    python -m eval.run_eval --split dev --modes baseline,pipeline,agent
    python -m eval.run_eval --split dev --modes agent --limit 20
    python -m eval.run_eval --split test --modes baseline,pipeline,agent --final

Results are saved one question at a time, so a run stopped by Groq's daily limit
continues where it stopped when run again. Each mode can be scored on the test split
only once: when it finishes, a lock file is written for it and later runs refuse.
"""

import argparse
import json
import sys
import time
from collections import defaultdict
from app.agent.investigate import MODES, investigate
from app.agent.llm import ChatLLM, DailyLimitReached
from app.config import settings
from eval.common import RESULTS_DIR, load_questions, test_lock
from eval.scoring import is_correct

DIFFICULTIES = ("simple", "moderate", "challenging")


def results_path(split: str, mode: str, model: str, use_hint: bool):
    suffix = "" if use_hint else "_nohint"
    return RESULTS_DIR / f"{split}_{mode}_{model.replace('/', '-')}{suffix}.jsonl"


def load_done(path) -> dict[int, dict]:
    if not path.exists():
        return {}
    records = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    return {r["question_id"]: r for r in records}


def run_mode(mode: str, questions: list[dict], llm: ChatLLM, use_hint: bool, path,
             keep_going: bool = False) -> dict[int, dict]:
    done = load_done(path)
    todo = [q for q in questions if q["question_id"] not in done]
    print(f"\n{mode}: {len(done)} already scored, {len(todo)} to go")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as out:
        for i, q in enumerate(todo, 1):
            started = time.monotonic()
            hint = q["evidence"] if use_hint else None
            # Explanations aren't scored, so skip them
            while True:
                try:
                    state = investigate(q["question"], q["db_id"], llm, mode, hint=hint, explain=False)
                    break
                except DailyLimitReached as err:
                    if not keep_going:
                        raise
                    # Wait out the limit, then retry this question; finished turns come from the cache
                    wait = min(max(err.wait_s, 60), 3600)
                    print(f"  limit reached; waiting {wait / 60:.0f} min ({time.strftime('%H:%M')})", flush=True)
                    time.sleep(wait)
                except Exception as err:
                    # One broken question shouldn't stop the run; it is scored as unsolved
                    state = {"status": "unsolved", "steps": [{"kind": "crash", "error": str(err)[:300]}]}
                    break
            correct, error = is_correct(q["db_id"], state.get("sql"), q["SQL"])
            record = {
                "question_id": q["question_id"],
                "db_id": q["db_id"],
                "difficulty": q["difficulty"],
                "status": state.get("status"),
                "correct": correct,
                "attempts": state.get("attempts", 0),
                "tables": state.get("tables"),
                "tool_calls": state.get("calls_used"),
                "steps": state.get("steps", []),
                "sql": state.get("sql"),
                "gold_sql": q["SQL"],
                "error": error,
                "seconds": round(time.monotonic() - started, 2),
            }
            out.write(json.dumps(record) + "\n")
            out.flush()
            done[q["question_id"]] = record
            mark = "ok " if correct else ("?? " if record["status"] == "unsolved" else "x  ")
            print(f"  {mark}{i}/{len(todo)}  q{q['question_id']} {q['db_id']} ({q['difficulty']})")
    return done


def summarise(records: list[dict]) -> dict:
    def accuracy(rows):
        return round(100 * sum(r["correct"] for r in rows) / len(rows), 1) if rows else None

    by_difficulty = defaultdict(list)
    for r in records:
        by_difficulty[r["difficulty"]].append(r)
    answered = [r for r in records if r["status"] == "answered"]
    return {
        "questions": len(records),
        "accuracy": accuracy(records),
        **{f"accuracy_{d}": accuracy(by_difficulty[d]) for d in DIFFICULTIES},
        "unsolved_pct": round(100 * (len(records) - len(answered)) / len(records), 1) if records else None,
        # Of the questions it did answer, how often the answer was right
        "accuracy_when_answered": accuracy(answered),
        "avg_attempts": round(sum(r["attempts"] for r in records) / len(records), 2) if records else None,
    }


def print_table(summaries: dict[str, dict]) -> None:
    columns = ["accuracy", "accuracy_simple", "accuracy_moderate", "accuracy_challenging",
               "unsolved_pct", "accuracy_when_answered", "avg_attempts"]
    print("\nmode       n    " + "  ".join(c.replace("accuracy_", "")[:11].rjust(11) for c in columns))
    for mode, s in summaries.items():
        cells = "  ".join(str(s[c]).rjust(11) for c in columns)
        print(f"{mode:<9} {s['questions']:>4}  {cells}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--modes", default="baseline,pipeline,agent")
    parser.add_argument("--limit", type=int, help="score only the first N questions of the split")
    parser.add_argument("--model", default=settings.groq_model)
    parser.add_argument("--no-hint", action="store_true", help="hide BIRD's evidence hints from the agent")
    parser.add_argument("--final", action="store_true", help="required to score the test split")
    parser.add_argument("--keep-going", action="store_true",
                        help="wait out rate limits instead of stopping (leave the computer on)")
    args = parser.parse_args()

    modes = [m.strip() for m in args.modes.split(",")]
    if unknown := [m for m in modes if m not in MODES]:
        parser.error(f"unknown modes {unknown}; choose from {list(MODES)}")
    if args.split == "test":
        if not args.final:
            parser.error("the test split is scored once, at the end; pass --final to confirm")
        if locked := [m for m in modes if test_lock(m, args.model).exists()]:
            sys.exit(f"Already scored on the test split, results are final: {', '.join(locked)}")
        if args.limit:
            parser.error("--limit is not allowed on the test split")

    questions = load_questions(args.split)[: args.limit]
    llm = ChatLLM(model=args.model)
    summaries = {}
    try:
        for mode in modes:
            path = results_path(args.split, mode, args.model, not args.no_hint)
            done = run_mode(mode, questions, llm, not args.no_hint, path, keep_going=args.keep_going)
            wanted = {q["question_id"] for q in questions}
            summaries[mode] = summarise([r for qid, r in done.items() if qid in wanted])
    except DailyLimitReached as err:
        print(f"\nStopped: {err}. Progress is saved; run the same command later to continue.")
        sys.exit(2)
    finally:
        u = llm.usage
        print(f"\nGroq calls: {u.calls}, cached: {u.cache_hits}, tokens in/out: {u.input_tokens}/{u.output_tokens}")

    print_table(summaries)
    summary_file = RESULTS_DIR / (f"{args.split}_summary_{'-'.join(modes)}_{args.model.replace('/', '-')}"
                                  f"{'_nohint' if args.no_hint else ''}.json")
    summary_file.write_text(json.dumps({"model": args.model, "hints": not args.no_hint, "modes": summaries}, indent=2),
                            encoding="utf-8")
    print(f"Summary saved to {summary_file}")
    if args.split == "test":
        for mode in modes:
            test_lock(mode, args.model).write_text(
                json.dumps({"model": args.model, "mode": mode, "finished": time.ctime()}), encoding="utf-8")
        print(f"Locked on the test split: {', '.join(modes)}")


if __name__ == "__main__":
    main()
