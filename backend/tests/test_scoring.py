import sqlite3

import pytest

from app import db
from eval.run_eval import summarise
from eval.scoring import is_correct


@pytest.fixture(autouse=True)
def shop(tmp_path, monkeypatch):
    folder = tmp_path / "shop"
    folder.mkdir()
    conn = sqlite3.connect(folder / "shop.sqlite")
    conn.executescript(
        "CREATE TABLE t (a INTEGER, b TEXT); INSERT INTO t VALUES (1, 'x'), (2, 'y'), (3, 'y');"
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(db.settings, "databases_dir", tmp_path)


def test_same_rows_in_any_order_are_correct():
    assert is_correct("shop", "SELECT a FROM t ORDER BY a DESC", "SELECT a FROM t") == (True, None)


def test_different_rows_are_wrong():
    assert is_correct("shop", "SELECT a FROM t WHERE b = 'y'", "SELECT a FROM t")[0] is False


def test_broken_or_missing_query_is_wrong_with_reason():
    correct, error = is_correct("shop", "SELECT nope FROM t", "SELECT a FROM t")
    assert not correct and "no such column" in error
    assert is_correct("shop", None, "SELECT a FROM t") == (False, "no query")


def test_summary_counts_unsolved_separately():
    records = [
        {"difficulty": "simple", "status": "answered", "correct": True, "attempts": 1},
        {"difficulty": "simple", "status": "answered", "correct": False, "attempts": 2},
        {"difficulty": "challenging", "status": "unsolved", "correct": False, "attempts": 3},
    ]
    s = summarise(records)
    assert s["accuracy"] == 33.3
    assert s["accuracy_simple"] == 50.0
    assert s["unsolved_pct"] == 33.3
    assert s["accuracy_when_answered"] == 50.0
