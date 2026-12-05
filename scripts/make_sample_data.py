"""Make a small, made-up shop dataset for trying "Use your own data".

    python scripts/make_sample_data.py

Writes to sample-data/:
  customers.csv, products.csv, orders.csv  upload all three together
  shop.xlsx                                the same tables as three sheets, one file
  questions.md                             questions to ask, with the correct answers

The data is random but seeded, so every run makes the same files and the answers in
questions.md stay right. The answers are worked out with SQL here, so they can be
compared with what the agent says.
"""

import csv
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

OUT = Path(__file__).resolve().parents[1] / "sample-data"

CITIES = ["Pune", "Mumbai", "Delhi", "Bengaluru", "Jaipur", "Kolkata"]
FIRST = ["Asha", "Ravi", "Meera", "Kabir", "Ishaan", "Priya", "Arjun", "Neha", "Vikram", "Sana",
         "Rohan", "Ananya", "Dev", "Kavya", "Farhan", "Tara", "Nikhil", "Zoya", "Aman", "Riya"]
LAST = ["Sharma", "Iyer", "Khan", "Patel", "Das", "Reddy", "Gupta", "Singh", "Mehta", "Nair"]
PRODUCTS = [
    ("Masala chai, 250 g", "Tea", 180), ("Darjeeling tea, 100 g", "Tea", 420), ("Green tea, 25 bags", "Tea", 250),
    ("Filter coffee, 500 g", "Coffee", 520), ("Cold brew pack", "Coffee", 390), ("Coffee mug", "Kitchen", 299),
    ("Steel tumbler set", "Kitchen", 649), ("Copper kettle", "Kitchen", 1899), ("Cardamom, 100 g", "Spices", 310),
    ("Saffron, 1 g", "Spices", 360), ("Turmeric, 200 g", "Spices", 95), ("Honey, 500 g", "Pantry", 340),
    ("Jaggery, 1 kg", "Pantry", 120), ("Almonds, 500 g", "Pantry", 610), ("Gift hamper", "Gifts", 2499),
]
STATUSES = ["delivered"] * 8 + ["cancelled", "returned"]


def build(seed: int = 7) -> dict[str, tuple[list[str], list[list]]]:
    rng = random.Random(seed)
    customers = []
    for i in range(1, 41):
        joined = date(2024, 1, 1) + timedelta(days=rng.randrange(365))
        customers.append([i, f"{rng.choice(FIRST)} {rng.choice(LAST)}", rng.choice(CITIES), joined.isoformat()])
    products = [[i, name, category, price] for i, (name, category, price) in enumerate(PRODUCTS, start=1)]
    orders = []
    for i in range(1, 251):
        customer = rng.choice(customers)
        product = rng.choice(products)
        day = max(date.fromisoformat(customer[3]), date(2025, 1, 1)) + timedelta(days=rng.randrange(300))
        orders.append([i, customer[0], product[0], rng.choice([1, 1, 1, 2, 2, 3]), day.isoformat(), rng.choice(STATUSES)])
    return {
        "customers": (["customer_id", "name", "city", "joined_on"], customers),
        "products": (["product_id", "product_name", "category", "price_inr"], products),
        "orders": (["order_id", "customer_id", "product_id", "quantity", "order_date", "status"], orders),
    }


def write_files(tables: dict) -> None:
    OUT.mkdir(exist_ok=True)
    book = Workbook()
    book.remove(book.active)
    for name, (header, rows) in tables.items():
        with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        sheet = book.create_sheet(name)
        sheet.append(header)
        for row in rows:
            sheet.append(row)
    book.save(OUT / "shop.xlsx")


QUESTIONS = [
    ("How many orders were delivered?",
     "SELECT COUNT(*) FROM orders WHERE status = 'delivered'"),
    ("Which city has the most customers?",
     "SELECT city, COUNT(*) AS customers FROM customers GROUP BY city ORDER BY customers DESC LIMIT 1"),
    ("What is the best-selling product by quantity, counting delivered orders only?",
     "SELECT p.product_name, SUM(o.quantity) AS units FROM orders o JOIN products p USING (product_id) "
     "WHERE o.status = 'delivered' GROUP BY p.product_id ORDER BY units DESC LIMIT 1"),
    ("What is the total revenue from delivered orders, in rupees?",
     "SELECT SUM(o.quantity * p.price_inr) FROM orders o JOIN products p USING (product_id) WHERE o.status = 'delivered'"),
    ("Which product category earned the most from delivered orders?",
     "SELECT p.category, SUM(o.quantity * p.price_inr) AS revenue FROM orders o JOIN products p USING (product_id) "
     "WHERE o.status = 'delivered' GROUP BY p.category ORDER BY revenue DESC LIMIT 1"),
    ("Which customer spent the most on delivered orders?",
     "SELECT c.name, SUM(o.quantity * p.price_inr) AS spent FROM orders o JOIN products p USING (product_id) "
     "JOIN customers c USING (customer_id) WHERE o.status = 'delivered' GROUP BY c.customer_id ORDER BY spent DESC LIMIT 1"),
    ("How many orders were returned in each month of 2025?",
     "SELECT substr(order_date, 1, 7) AS month, COUNT(*) FROM orders WHERE status = 'returned' "
     "GROUP BY month ORDER BY month"),
    ("Which customers have never placed an order?",
     "SELECT name FROM customers WHERE customer_id NOT IN (SELECT customer_id FROM orders) ORDER BY name"),
]


def write_answers(tables: dict) -> None:
    conn = sqlite3.connect(":memory:")
    for name, (header, rows) in tables.items():
        conn.execute(f"CREATE TABLE {name} ({', '.join(header)})")
        conn.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' * len(header))})", rows)
    lines = [
        "# Sample questions",
        "",
        "Upload `customers.csv`, `products.csv` and `orders.csv` together, or `shop.xlsx` on its own, then ask these.",
        "The correct answers below were worked out with the SQL shown, so you can check the agent against them.",
        "Everything in this data is made up.",
        "",
    ]
    for question, sql in QUESTIONS:
        rows = conn.execute(sql).fetchall()
        answer = "; ".join(", ".join(str(v) for v in row) for row in rows) or "(none)"
        lines += [f"**{question}**", "", f"Answer: {answer}", "", "```sql", sql, "```", ""]
    (OUT / "questions.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    data = build()
    write_files(data)
    write_answers(data)
    print(f"Wrote sample data to {OUT}")
