"""v0.6 tests: prediction, log analysis, data factory, review, regression, skillopt."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from onetruth import data_factory, review, skillopt
from onetruth.insight import logs, predict


def run(state_pairs):
    """Build a fake run summary from [(case_id, verdict), ...]."""
    return {
        "run_id": "r",
        "results": [
            {"case_id": cid, "title": cid, "verdict": verdict}
            for cid, verdict in state_pairs
        ],
    }


class PredictTest(unittest.TestCase):
    def test_no_history_returns_empty(self):
        self.assertEqual(predict.predict([], []), [])

    def test_failing_case_outranks_stable_case(self):
        history = [
            run([("A", "FAIL"), ("B", "PASS")]),
            run([("A", "FAIL"), ("B", "PASS")]),
        ]
        items = {i.case_id: i for i in predict.predict(history, [])}
        self.assertGreater(items["A"].score, items["B"].score)
        self.assertEqual(items["B"].score, 0.0)

    def test_score_never_exceeds_100(self):
        history = [run([("A", "FAIL")]) for _ in range(10)]
        items = predict.predict(history, [{"id": "A", "write": True}])
        self.assertLessEqual(items[0].score, 100.0)

    def test_every_item_has_explainable_factors(self):
        history = [run([("A", "FAIL")])]
        items = predict.predict(history, [])
        self.assertTrue(items[0].factors)
        self.assertNotIn("历史稳定", items[0].factors)

    def test_stable_case_says_so(self):
        history = [run([("B", "PASS")]), run([("B", "PASS")])]
        items = predict.predict(history, [])
        self.assertIn("历史稳定", items[0].factors)

    def test_levels_are_bounded(self):
        history = [run([("A", "FAIL")])]
        item = predict.predict(history, [{"id": "A", "write": True}])[0]
        self.assertIn(item.level, ("high", "medium", "low", "none"))


class LogsTest(unittest.TestCase):
    def test_numbers_are_normalized(self):
        a = logs.normalize("2026-12-07 10:00:01 INFO loaded 42 records")
        b = logs.normalize("2026-12-07 10:00:09 INFO loaded 43 records")
        self.assertEqual(a, b)

    def test_ip_and_uuid_are_normalized(self):
        self.assertIn("<ip>", logs.normalize("connect 10.1.2.3:8080 failed"))
        self.assertIn("<uuid>", logs.normalize("id 123e4567-e89b-12d3-a456-426614174000"))

    def test_error_lines_are_flagged(self):
        clusters = logs.cluster_lines(["ERROR boom", "ERROR boom", "INFO ok"])
        errors = [c for c in clusters if c.is_error]
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].count, 2)

    def test_chinese_error_is_flagged(self):
        clusters = logs.cluster_lines(["操作失败：库存不足"])
        self.assertTrue(clusters[0].is_error)

    def test_new_template_detected(self):
        current = logs.cluster_lines(["INFO a", "INFO b", "INFO b"])
        baseline = logs.cluster_lines(["INFO a"])
        anomalies = logs.detect_anomalies(current, baseline)
        kinds = {a.kind for a in anomalies}
        self.assertIn("new-template", kinds)

    def test_spike_detected(self):
        current = logs.cluster_lines(["WARN slow"] * 9 + ["INFO x"])
        baseline = logs.cluster_lines(["WARN slow"])
        anomalies = logs.detect_anomalies(current, baseline)
        self.assertTrue(any(a.kind == "spike" for a in anomalies))

    def test_analyse_file_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            path.write_text("INFO start\nERROR boom\nERROR boom\n", encoding="utf-8")
            result = logs.analyse_file(path)
            self.assertEqual(result["lines"], 3)
            self.assertGreaterEqual(result["error_templates"], 1)
            self.assertTrue(result["anomalies"])


class DataFactoryTest(unittest.TestCase):
    SPECS = [
        data_factory.FieldSpec(name="email", type="email"),
        data_factory.FieldSpec(name="nick", type="string", min_length=1, max_length=10),
    ]

    def test_same_seed_is_reproducible(self):
        a = data_factory.generate(self.SPECS, count=3, seed=7)
        b = data_factory.generate(self.SPECS, count=3, seed=7)
        self.assertEqual(a["rows"], b["rows"])

    def test_different_seed_differs(self):
        a = data_factory.generate(self.SPECS, count=3, seed=7)
        b = data_factory.generate(self.SPECS, count=3, seed=8)
        self.assertNotEqual(a["rows"], b["rows"])

    def test_emails_use_reserved_domain(self):
        result = data_factory.generate(self.SPECS, count=5, seed=1)
        for row in result["rows"]:
            email = row["values"].get("email")
            if email:
                self.assertTrue(email.endswith(tuple("@" + d for d in data_factory.RESERVED_DOMAINS)))

    def test_phones_use_test_range(self):
        specs = [data_factory.FieldSpec(name="phone", type="phone")]
        result = data_factory.generate(specs, count=5, seed=2)
        for row in result["rows"]:
            self.assertTrue(row["values"]["phone"].startswith("1380000"))

    def test_boundary_rows_are_isolated(self):
        result = data_factory.generate(self.SPECS, count=1, seed=3)
        tags = [row["tag"] for row in result["rows"]]
        for expected in ("boundary-min", "boundary-max", "unicode", "whitespace"):
            self.assertIn(expected, tags)

    def test_every_row_needs_review(self):
        result = data_factory.generate(self.SPECS, count=2, seed=4)
        self.assertTrue(all(row["needs_review"] for row in result["rows"]))

    def test_notice_mentions_synthetic(self):
        result = data_factory.generate(self.SPECS, count=1, seed=5)
        self.assertIn("合成数据", result["notice"])


class ReviewTest(unittest.TestCase):
    def test_vague_wording_detected(self):
        result = review.review_requirement("系统应尽快完成，界面要友好流畅。")
        ids = {f.id for f in result.findings}
        self.assertIn("REQ-VAGUE-01", ids)

    def test_missing_error_path_detected(self):
        result = review.review_requirement("用户点击按钮后创建任务。")
        ids = {f.id for f in result.findings}
        self.assertIn("REQ-ERROR-03", ids)

    def test_complete_requirement_has_fewer_findings(self):
        text = (
            "创建任务失败时返回 400 与错误码。\n"
            "标题最大长度 100，超过则拒绝。\n"
            "待确认：空标题是否允许？"
        )
        result = review.review_requirement(text)
        high = [f for f in result.findings if f.severity == "high"]
        self.assertEqual(high, [])

    def test_secret_is_flagged_and_masked(self):
        result = review.review_code('token = "hunter2secret"')
        ids = {f.id for f in result.findings}
        self.assertIn("CODE-SECRET-01", ids)
        for finding in result.findings:
            self.assertNotIn("hunter2secret", finding.detail)

    def test_shell_true_flagged(self):
        result = review.review_code("os.system(cmd, shell=True)")
        ids = {f.id for f in result.findings}
        self.assertIn("CODE-SHELL-01", ids)

    def test_mutable_default_flagged(self):
        result = review.review_code("def f(items=[]):")
        ids = {f.id for f in result.findings}
        self.assertIn("CODE-MUTABLE-01", ids)

    def test_plan_missing_rollback_flagged(self):
        result = review.review_plan("测试环境执行接口回归。")
        ids = {f.id for f in result.findings}
        self.assertIn("PLAN-ROLLBACK-01", ids)


class RegressionTest(unittest.TestCase):
    CASES = [
        {"id": "C-ORDER", "title": "取消订单", "priority": "P1",
         "source_point": "REQ-1", "anchor": {"section": "order cancel"}},
        {"id": "C-USER", "title": "用户资料", "priority": "P1",
         "source_point": "REQ-2", "anchor": {"section": "user profile"}},
        {"id": "C-SMOKE", "title": "健康检查", "priority": "P0",
         "source_point": "REQ-3", "anchor": {"section": "health"}},
        {"id": "C-OTHER", "title": "报表导出", "priority": "P2",
         "source_point": "REQ-4", "anchor": {"section": "report"}},
    ]

    def test_direct_match_and_smoke_selected(self):
        from onetruth.regression import recommend

        plan = recommend(self.CASES, ["src/order/cancel.py"], history=[])
        ids = {s.case_id for s in plan.selected}
        self.assertIn("C-ORDER", ids)
        self.assertIn("C-SMOKE", ids)
        self.assertNotIn("C-OTHER", ids)

    def test_does_not_select_everything(self):
        from onetruth.regression import recommend

        plan = recommend(self.CASES, ["src/order/cancel.py"], history=[])
        self.assertLess(len(plan.selected), len(self.CASES))

    def test_skipped_are_reported_with_reason(self):
        from onetruth.regression import recommend

        plan = recommend(self.CASES, ["src/order/cancel.py"], history=[])
        self.assertTrue(plan.skipped)
        for item in plan.skipped:
            self.assertTrue(item["reason"])

    def test_no_change_yields_only_smoke(self):
        from onetruth.regression import recommend

        plan = recommend(self.CASES, [], history=[])
        ids = {s.case_id for s in plan.selected}
        self.assertEqual(ids, {"C-SMOKE"})


class FakeLLM:
    def __init__(self, candidate: str | None):
        self.candidate = candidate

    def available(self):
        return self.candidate is not None

    def chat_json(self, system, user, **kwargs):
        if self.candidate is None:
            return None
        return {"candidate": self.candidate}


class SkillOptTest(unittest.TestCase):
    def test_known_prompt_passes_rubric(self):
        report = skillopt.optimize("triage", llm=None, apply=False)
        self.assertTrue(report["before"]["passed"] >= 5)
        self.assertEqual(report["before"]["skipped"], 1)  # behavior case

    def test_all_pass_means_no_edit(self):
        report = skillopt.optimize("casegen", llm=None)
        self.assertFalse(report["accepted"])
        self.assertIn("无需优化", report["reason"])

    def test_worse_candidate_is_rejected(self):
        """A candidate that scores lower must never be accepted."""
        from unittest.mock import patch

        weak = "你是测试助手，请分析失败原因。"
        with patch.object(skillopt, "prompt_text", return_value=weak):
            report = skillopt.optimize(
                "triage",
                llm=FakeLLM("这是一个仍然很弱的提示词，缺少全部必要的校验字段与规则约束。"),
                apply=False,
            )
        self.assertFalse(report["accepted"])
        self.assertIn("未提升", report["reason"])

    def test_better_candidate_is_accepted(self):
        """A candidate that strictly improves the rubric score is accepted."""
        from unittest.mock import patch

        good = skillopt.prompt_text("triage")
        weak = "你是测试助手。"
        with patch.object(skillopt, "prompt_text", return_value=weak):
            report = skillopt.optimize("triage", llm=FakeLLM(good), apply=False)
        self.assertTrue(report["accepted"], report["reason"])
        self.assertGreater(report["after"]["ratio"], report["before"]["ratio"])

    def test_candidate_that_drops_hard_rules_is_rejected(self):
        """Even if the score ties, deleting 「禁止」 rules is refused."""
        from unittest.mock import patch

        current = "禁止输出 PASS / FAIL。evidence_refs 必须给。unknown 允许。"
        candidate = "请给 evidence_refs，允许 unknown。"  # drops the 禁止 rule
        with patch.object(skillopt, "prompt_text", return_value=current):
            report = skillopt.optimize("triage", llm=FakeLLM(candidate), apply=False)
        self.assertFalse(report["accepted"])

    def test_apply_writes_best_skill_only_when_accepted(self):
        report = skillopt.optimize("triage", llm=FakeLLM("x"), apply=True)
        self.assertFalse(report["accepted"])
        self.assertIsNone(report["artifact"])

    def test_unknown_prompt_is_reported(self):
        report = skillopt.optimize("nope", llm=None)
        self.assertFalse(report["ok"])


if __name__ == "__main__":
    unittest.main()
