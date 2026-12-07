"""Demo SQLite database with one deliberate integrity defect.

Used by `ott db --demo` so the read-only assertions have something real to find.
"""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    amount NUMERIC NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE order_summary (
    user_id INTEGER PRIMARY KEY,
    order_count INTEGER NOT NULL,
    total_amount NUMERIC NOT NULL
);
"""

# DEFECT: user 3 has two identical emails (duplicate), and order 104 points at
# a user that does not exist (orphan). Both are caught by the demo assertions.
DATA = """
INSERT INTO users (id, email, status) VALUES
  (1, 'a@example.com', 'active'),
  (2, 'b@example.com', 'active'),
  (3, 'dup@example.com', 'active'),
  (4, 'dup@example.com', 'active');

INSERT INTO orders (id, user_id, amount, status) VALUES
  (101, 1, 100.00, 'paid'),
  (102, 1, 250.50, 'paid'),
  (103, 2, 80.00, 'paid'),
  (104, 999, 42.00, 'paid');

INSERT INTO order_summary (user_id, order_count, total_amount) VALUES
  (1, 2, 350.50),
  (2, 1, 80.00);
"""


def build(path: Path | str | None = None) -> Path:
    target = Path(path) if path else Path(tempfile.mkdtemp()) / "demo.db"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    conn = sqlite3.connect(target)
    try:
        conn.executescript(SCHEMA)
        conn.executescript(DATA)
        conn.commit()
    finally:
        conn.close()
    return target


DEMO_CASES = [
    {
        "id": "DB-DUP-01",
        "title": "用户邮箱应唯一",
        "source_point": "REQ-db-01",
        "checks": [
            {
                "sql": "SELECT email, COUNT(*) AS c FROM users GROUP BY email HAVING c > 1",
                "expect": {"row_count": 0},
            }
        ],
    },
    {
        "id": "DB-ORPHAN-02",
        "title": "订单必须指向存在的用户",
        "source_point": "REQ-db-02",
        "checks": [
            {
                "sql": (
                    "SELECT o.id FROM orders o "
                    "LEFT JOIN users u ON u.id = o.user_id WHERE u.id IS NULL"
                ),
                "expect": {"row_count": 0},
            }
        ],
    },
    {
        "id": "DB-SUM-03",
        "title": "汇总表与明细一致",
        "source_point": "REQ-db-03",
        "checks": [
            {
                "sql": (
                    "SELECT s.user_id, s.order_count, COUNT(o.id) AS real_count, "
                    "s.total_amount, COALESCE(SUM(o.amount), 0) AS real_total "
                    "FROM order_summary s LEFT JOIN orders o ON o.user_id = s.user_id "
                    "GROUP BY s.user_id"
                ),
                "expect": {"min_rows": 1},
                "note": "需要人工比对 real_* 与汇总列；本版只验证行数",
            }
        ],
    },
    {
        "id": "DB-READONLY-04",
        "title": "写语句必须被拒绝",
        "source_point": "REQ-db-04",
        "checks": [{"sql": "DELETE FROM users", "expect": {"row_count": 0}}],
        "expect_blocked": True,
    },
]
