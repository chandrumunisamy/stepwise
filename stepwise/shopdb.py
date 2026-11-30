"""Builds the demo database for a *fictional* outdoor-gear shop, Pinecrest Outfitters.

The data is generated from a fixed random seed, so every run (and every eval answer
key) is reproducible.
"""
from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, city TEXT, joined TEXT);
CREATE TABLE products  (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL);
CREATE TABLE orders    (id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT, status TEXT);
CREATE TABLE order_items (order_id INTEGER, product_id INTEGER, qty INTEGER);
"""

FIRST = ["Asha", "Ben", "Chen", "Divya", "Elena", "Farid", "Grace", "Hiro", "Isla", "Jonas",
         "Kavya", "Liam", "Maya", "Nikhil", "Olga", "Pablo", "Quinn", "Ravi", "Sara", "Tomas"]
LAST = ["Iyer", "Brooks", "Wei", "Menon", "Rossi", "Haddad", "Kim", "Sato", "Novak", "Berg"]
CITIES = ["Denver", "Portland", "Austin", "Seattle", "Boise"]
PRODUCTS = [
    ("Ridgeline 2P Tent", "tents", 249.00), ("Summit 4P Tent", "tents", 389.00),
    ("Ultralight Bivy", "tents", 159.00), ("Alpine Down Bag -7C", "sleeping", 299.00),
    ("Trail Synthetic Bag", "sleeping", 129.00), ("Foam Sleeping Pad", "sleeping", 39.50),
    ("Inflatable Pad R4", "sleeping", 119.00), ("Daypack 22L", "packs", 89.00),
    ("Trekker 55L Pack", "packs", 219.00), ("Hydration Vest", "packs", 74.00),
    ("Titanium Pot 900ml", "cooking", 54.00), ("Canister Stove", "cooking", 64.00),
    ("Water Filter Squeeze", "cooking", 42.00), ("Headlamp 400", "electronics", 49.00),
    ("Solar Charger 21W", "electronics", 99.00), ("GPS Messenger", "electronics", 349.00),
    ("Rain Shell Jacket", "apparel", 179.00), ("Merino Base Layer", "apparel", 85.00),
    ("Trail Runners", "apparel", 139.00), ("Trekking Poles", "accessories", 69.00),
]


def build(path: str | Path, seed: int = 7) -> Path:
    path = Path(path)
    if path.exists():
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    names = rng.sample([f"{f} {l}" for f in FIRST for l in LAST], 40)
    for i, n in enumerate(names, start=1):
        joined = date(2024, 1, 1) + timedelta(days=rng.randrange(0, 700))
        con.execute("INSERT INTO customers VALUES (?,?,?,?)", (i, n, rng.choice(CITIES), joined.isoformat()))
    for i, (n, c, p) in enumerate(PRODUCTS, start=1):
        con.execute("INSERT INTO products VALUES (?,?,?,?)", (i, n, c, p))
    for oid in range(1001, 1301):
        d = date(2026, 1, 1) + timedelta(days=rng.randrange(0, 300))
        status = rng.choices(["delivered", "shipped", "returned", "cancelled"], [80, 8, 7, 5])[0]
        con.execute("INSERT INTO orders VALUES (?,?,?,?)", (oid, rng.randint(1, 40), d.isoformat(), status))
        for pid in rng.sample(range(1, len(PRODUCTS) + 1), rng.choice([1, 1, 2, 3])):
            con.execute("INSERT INTO order_items VALUES (?,?,?)", (oid, pid, rng.choice([1, 1, 1, 2])))
    con.commit()
    con.close()
    return path


if __name__ == "__main__":
    print(build("data/shop.sqlite"))
