"""真实 Postgres 集成测试。

默认跳过；设置 ONETRUTH_TEST_PG_DSN 后才执行，因为需要一个真实实例：

    set ONETRUTH_TEST_PG_DSN=postgres://postgres:ott@127.0.0.1:5432/onetruth_test
    python -m unittest tests.test_postgres_integration -v

CI 里由 postgres service 容器提供。
"""

from __future__ import annotations

import os
import unittest

from onetruth import server as team

DSN = os.environ.get("ONETRUTH_TEST_PG_DSN", "")


@unittest.skipUnless(DSN, "需要 ONETRUTH_TEST_PG_DSN 指向真实 Postgres")
class PostgresStoreIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = team.PostgresStore(DSN)
        cls.prefix = "ott-it-"

    def setUp(self):
        with self.store._connect() as conn:
            conn.execute("DELETE FROM ott_runs WHERE run_id LIKE %s", (self.prefix + "%",))

    def summary(self, run_id: str, total: int = 2, **over):
        data = {
            "run_id": run_id,
            "kind": "run",
            "finished_at": "2026-12-09T10:00:00+0800",
            "total": total,
            "counts": {"PASS": total},
            "pass_rate": "100.0%",
            "results": [],
        }
        data.update(over)
        return data

    def test_schema_created_and_kind(self):
        self.assertEqual(self.store.kind, "postgres")
        with self.store._connect() as conn:
            row = conn.execute(
                "SELECT to_regclass('public.ott_runs') IS NOT NULL"
            ).fetchone()
        self.assertTrue(row[0])

    def test_save_get_roundtrip(self):
        data = self.summary(self.prefix + "roundtrip")
        self.store.save(data)
        got = self.store.get(self.prefix + "roundtrip")
        self.assertIsNotNone(got)
        self.assertEqual(got["total"], 2)
        self.assertEqual(got["counts"], {"PASS": 2})

    def test_missing_run_returns_none(self):
        self.assertIsNone(self.store.get(self.prefix + "nope"))

    def test_list_returns_saved_run(self):
        self.store.save(self.summary(self.prefix + "listed"))
        ids = [r["run_id"] for r in self.store.list_runs()]
        self.assertIn(self.prefix + "listed", ids)

    def test_upsert_updates_every_column_not_just_summary(self):
        """重复上报同一 run_id 时，列表用的列也必须跟着更新。"""
        self.store.save(self.summary(self.prefix + "upsert", total=2, pass_rate="100.0%"))
        self.store.save(self.summary(self.prefix + "upsert", total=5, pass_rate="40.0%",
                                     counts={"PASS": 2, "FAIL": 3}))
        with self.store._connect() as conn:
            row = conn.execute(
                "SELECT total, pass_rate, counts FROM ott_runs WHERE run_id = %s",
                (self.prefix + "upsert",),
            ).fetchone()
        self.assertEqual(row[0], 5)
        self.assertEqual(row[1], "40.0%")
        self.assertEqual(row[2], {"PASS": 2, "FAIL": 3})

    def test_save_without_run_id_raises(self):
        with self.assertRaises(ValueError):
            self.store.save({"counts": {}})


if __name__ == "__main__":
    unittest.main()
