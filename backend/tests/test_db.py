import sqlite3

import pytest

from app import db


@pytest.fixture
def databases(tmp_path, monkeypatch):
    folder = tmp_path / "shop"
    folder.mkdir()
    conn = sqlite3.connect(folder / "shop.sqlite")
    conn.executescript(
        """
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), total REAL);
        INSERT INTO customers VALUES (1, 'Asha'), (2, 'Ravi');
        INSERT INTO orders VALUES (1, 1, 250.0), (2, 1, 100.0), (3, 2, 80.0);
        """
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(db.settings, "databases_dir", tmp_path)
    return tmp_path


def test_browses_a_table_page_by_page(databases):
    page = db.table_rows("shop", "ORDERS", offset=1, limit=1)
    assert page == {"table": "orders", "columns": ["id", "customer_id", "total"], "rows": [[2, 1, 100.0]],
                    "offset": 1, "total": 3}


def test_browsing_caps_the_page_size_and_rejects_unknown_tables(databases):
    assert len(db.table_rows("shop", "orders", limit=10_000)["rows"]) == 3
    with pytest.raises(KeyError):
        db.table_rows("shop", 'orders"; DROP TABLE orders; --')


def test_browsing_shortens_long_text(databases, monkeypatch):
    monkeypatch.setattr(db, "MAX_BROWSE_CELL_CHARS", 3)
    assert db.table_rows("shop", "customers")["rows"][0] == [1, "As…"]


def test_api_browses_rows(databases):
    from fastapi.testclient import TestClient

    from app import main

    client = TestClient(main.app)
    response = client.get("/api/databases/shop/tables/customers/rows", params={"limit": 1})
    assert response.status_code == 200
    assert response.json()["rows"] == [[1, "Asha"]]
    assert client.get("/api/databases/shop/tables/nope/rows").status_code == 404
    assert client.get("/api/databases/nope/tables/customers/rows").status_code == 404


def test_lists_databases(databases):
    assert db.list_databases() == ["shop"]


def test_runs_select(databases):
    result = db.run_query("shop", "SELECT name, SUM(total) FROM customers JOIN orders ON orders.customer_id = customers.id GROUP BY name ORDER BY name")
    assert result.columns == ["name", "SUM(total)"]
    assert result.rows == [["Asha", 350.0], ["Ravi", 80.0]]
    assert not result.truncated


def test_truncates_long_results(databases):
    result = db.run_query("shop", "SELECT * FROM orders", max_rows=2)
    assert len(result.rows) == 2
    assert result.truncated


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "UPDATE customers SET name = 'x'",
        "DROP TABLE orders",
        "SELECT 1; DELETE FROM orders",
        "ATTACH DATABASE 'other.db' AS other",
    ],
)
def test_rejects_anything_but_one_select(databases, sql):
    with pytest.raises(db.UnsafeQueryError):
        db.run_query("shop", sql)


def test_rejects_paths_outside_databases_folder(databases):
    with pytest.raises(FileNotFoundError):
        db.database_path("../shop")


def test_describes_schema(databases):
    schema = {t["table"]: t for t in db.describe_schema("shop")}
    assert [c["name"] for c in schema["orders"]["columns"]] == ["id", "customer_id", "total"]
    assert schema["orders"]["foreign_keys"][0]["references_table"] == "customers"
