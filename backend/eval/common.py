import json
from pathlib import Path

from app.config import PROJECT_ROOT

QUESTIONS_FILE = PROJECT_ROOT / "data" / "bird" / "mini_dev_sqlite.json"
EVAL_DIR = Path(__file__).resolve().parent
SPLITS_FILE = EVAL_DIR / "splits.json"
RESULTS_DIR = PROJECT_ROOT / "reports" / "eval"


def load_questions(split: str) -> list[dict]:
    """Questions in one split ('dev' or 'test'), in question_id order."""
    ids = set(json.loads(SPLITS_FILE.read_text(encoding="utf-8"))[split])
    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    return sorted((q for q in questions if q["question_id"] in ids), key=lambda q: q["question_id"])


def test_lock(mode: str, model: str) -> Path:
    """Written when a mode finishes the test split; that mode can't be scored on it again."""
    return RESULTS_DIR / f"test_{mode}_{model.replace('/', '-')}.lock"
