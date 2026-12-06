import io
import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app import db, main, uploads


@pytest.fixture(autouse=True)
def upload_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads.settings, "uploads_dir", tmp_path / "uploads")
    main._counts.clear()
    return tmp_path / "uploads"


def sqlite_bytes(tmp_path, script: str) -> bytes:
    path = tmp_path / "source.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(script)
    conn.commit()
    conn.close()
    return path.read_bytes()


def test_csv_becomes_a_typed_table():
    csv_text = "City,Population,Area km2,Note\nDelhi,32941000,1484.0,capital\nPune,7166000,331.26,\n"
    meta = uploads.create([("Indian Cities.csv", csv_text.encode())])
    assert meta["name"] == "Indian Cities"
    assert meta["tables"] == [{"table": "indian_cities", "columns": ["City", "Population", "Area km2", "Note"], "rows": 2}]
    types = {c["name"]: c["type"] for c in db.describe_schema(meta["id"])[0]["columns"]}
    assert types == {"City": "TEXT", "Population": "INTEGER", "Area km2": "REAL", "Note": "TEXT"}
    result = db.run_query(meta["id"], 'SELECT City FROM indian_cities WHERE Population > 10000000')
    assert result.rows == [["Delhi"]]
    # An empty cell is stored as NULL, not as an empty string
    assert db.run_query(meta["id"], "SELECT COUNT(*) FROM indian_cities WHERE Note IS NULL").rows == [[1]]


def test_semicolon_csv_and_messy_headers():
    text = "name;;name\nAsha;1;x\nRavi;2\n"
    meta = uploads.create([("2024 people.csv", text.encode("cp1252"))])
    table = meta["tables"][0]
    assert table["table"] == "t_2024_people"
    assert table["columns"] == ["name", "column_2", "name_2"]


def test_several_csv_files_become_one_database():
    meta = uploads.create([("orders.csv", b"id,total\n1,250\n"), ("customers.csv", b"id,name\n1,Asha\n")])
    assert sorted(t["table"] for t in meta["tables"]) == ["customers", "orders"]
    assert meta["name"] == "orders and 1 more"


def test_excel_sheets_become_tables():
    book = Workbook()
    book.active.title = "Sales"
    book.active.append(["Region", "Amount"])
    book.active.append(["North", 120.5])
    staff = book.create_sheet("Staff")
    staff.append(["Name"])
    staff.append(["Asha"])
    data = io.BytesIO()
    book.save(data)
    meta = uploads.create([("company.xlsx", data.getvalue())])
    assert [t["table"] for t in meta["tables"]] == ["sales", "staff"]
    assert db.run_query(meta["id"], "SELECT Amount FROM sales").rows == [[120.5]]


def test_sqlite_file_is_kept_as_it_is(tmp_path):
    data = sqlite_bytes(tmp_path, "CREATE TABLE pets (name TEXT); INSERT INTO pets VALUES ('Moti'), ('Bruno');")
    meta = uploads.create([("pets.db", data)])
    assert meta["tables"] == [{"table": "pets", "columns": ["name"], "rows": 2}]
    assert db.run_query(meta["id"], "SELECT COUNT(*) FROM pets").rows == [[2]]


def test_uploaded_database_is_still_read_only(tmp_path):
    meta = uploads.create([("pets.db", sqlite_bytes(tmp_path, "CREATE TABLE pets (name TEXT);"))])
    with pytest.raises(db.UnsafeQueryError):
        db.run_query(meta["id"], "DROP TABLE pets")


@pytest.mark.parametrize("files, message", [
    ([], "at least one file"),
    ([("notes.txt", b"hello")], "upload .sqlite"),
    ([("fake.db", b"not a database")], "not a SQLite database"),
    ([("empty.csv", b"only,a,header\n")], "at least one row"),
])
def test_rejects_unusable_files(files, message):
    with pytest.raises(uploads.UploadError, match=message):
        uploads.create(files)


def test_rejects_sqlite_without_tables(tmp_path):
    with pytest.raises(uploads.UploadError, match="no tables"):
        uploads.create([("empty.db", sqlite_bytes(tmp_path, "CREATE VIEW v AS SELECT 1;"))])


def test_rejects_too_many_tables(monkeypatch):
    monkeypatch.setattr(uploads.settings, "max_upload_tables", 1)
    with pytest.raises(uploads.UploadError, match="limit is 1"):
        uploads.create([("a.csv", b"x\n1\n"), ("b.csv", b"y\n2\n")])


def test_rejects_large_uploads(monkeypatch):
    monkeypatch.setattr(uploads.settings, "max_upload_mb", 0)
    with pytest.raises(uploads.UploadError, match="more than 0 MB"):
        uploads.create([("a.csv", b"x\n1\n")])


def test_failed_upload_leaves_nothing_behind(upload_folder):
    with pytest.raises(uploads.UploadError):
        uploads.create([("ok.csv", b"x\n1\n"), ("bad.txt", b"?")])
    assert list(upload_folder.iterdir()) == []


def test_uploads_expire(upload_folder):
    meta = uploads.create([("a.csv", b"x\n1\n")])
    meta_file = upload_folder / meta["id"] / "meta.json"
    old = json.loads(meta_file.read_text())
    old["created"] = time.time() - 2 * 3600
    meta_file.write_text(json.dumps(old))
    assert uploads.get(meta["id"]) is None
    assert not (upload_folder / meta["id"]).exists()


def test_ids_that_are_not_upload_ids_are_ignored():
    assert uploads.get("../secrets") is None
    assert uploads.get("u_123") is None
    uploads.delete("../../data")  # does nothing


def test_api_upload_schema_and_delete():
    client = TestClient(main.app)
    response = client.post("/api/uploads", files=[("files", ("scores.csv", b"team,points\nRed,3\nBlue,1\n", "text/csv"))])
    assert response.status_code == 200
    upload_id = response.json()["id"]
    assert uploads.is_upload_id(upload_id)

    schema = client.get(f"/api/databases/{upload_id}/schema")
    assert schema.status_code == 200
    assert schema.json()[0]["table"] == "scores"
    assert client.get(f"/api/uploads/{upload_id}").json()["name"] == "scores"

    assert client.delete(f"/api/uploads/{upload_id}").status_code == 200
    assert client.get(f"/api/uploads/{upload_id}").status_code == 404
    assert client.get(f"/api/databases/{upload_id}/schema").status_code == 404


def test_api_reports_bad_files_and_daily_limit(monkeypatch):
    client = TestClient(main.app)
    bad = client.post("/api/uploads", files=[("files", ("notes.txt", b"hi", "text/plain"))])
    assert bad.status_code == 400
    assert "upload .sqlite" in bad.json()["detail"]

    monkeypatch.setattr(main.settings, "uploads_per_visitor_per_day", 1)
    main._counts.clear()
    first = client.post("/api/uploads", files=[("files", ("a.csv", b"x\n1\n", "text/csv"))])
    second = client.post("/api/uploads", files=[("files", ("a.csv", b"x\n1\n", "text/csv"))])
    assert first.status_code == 200
    assert second.status_code == 429


def test_api_refuses_to_ask_about_unknown_upload():
    client = TestClient(main.app)
    response = client.post("/api/ask", json={"db_id": "u_" + "0" * 24, "question": "How many rows?"})
    assert response.status_code == 404


def test_tables_can_be_added_to_an_upload():
    meta = uploads.create([("orders.csv", b"id,total\n1,250\n")])
    created, expires = meta["created"], meta["expires"]
    more = uploads.add_tables(meta["id"], [("Orders.csv", b"id,city\n1,Pune\n"), ("products.csv", b"id,name\n1,Tea\n")])
    # A clashing name gets a number; the hour keeps running from the first upload
    assert [t["table"] for t in more["tables"]] == ["orders", "orders_2", "products"]
    assert (more["created"], more["expires"]) == (created, expires)
    assert db.run_query(meta["id"], "SELECT name FROM products").rows == [["Tea"]]
    assert uploads.get(meta["id"])["tables"] == more["tables"]


def test_adding_tables_respects_the_limits(tmp_path, monkeypatch):
    meta = uploads.create([("a.csv", b"x\n1\n")])
    with pytest.raises(uploads.UploadError, match="SQLite"):
        uploads.add_tables(meta["id"], [("b.sqlite", sqlite_bytes(tmp_path, "CREATE TABLE t (x);"))])
    monkeypatch.setattr(uploads.settings, "max_upload_tables", 2)
    with pytest.raises(uploads.UploadError, match="3 tables"):
        uploads.add_tables(meta["id"], [("b.csv", b"x\n1\n"), ("c.csv", b"x\n1\n")])
    with pytest.raises(LookupError):
        uploads.add_tables("u_" + "0" * 24, [("b.csv", b"x\n1\n")])


def test_api_adds_tables():
    client = TestClient(main.app)
    upload_id = client.post("/api/uploads", files=[("files", ("a.csv", b"x\n1\n", "text/csv"))]).json()["id"]
    response = client.post(f"/api/uploads/{upload_id}/tables", files=[("files", ("b.csv", b"y\n2\n", "text/csv"))])
    assert response.status_code == 200
    assert [t["table"] for t in response.json()["tables"]] == ["a", "b"]
    missing = client.post(f"/api/uploads/u_{'0' * 24}/tables", files=[("files", ("b.csv", b"y\n2\n", "text/csv"))])
    assert missing.status_code == 404


def test_api_only_deletes_uploads():
    from fastapi.testclient import TestClient

    from app import main

    with TestClient(main.app) as client:
        response = client.delete("/api/uploads/superhero")
        assert response.status_code == 404
        assert client.get("/api/health").headers["x-content-type-options"] == "nosniff"
