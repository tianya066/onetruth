"""AI enrichment tests: the model may add findings, never remove or verify them."""

from __future__ import annotations

import unittest

from onetruth import review


class FakeLLM:
    def __init__(self, payload, available=True):
        self.payload = payload
        self._available = available

    def available(self):
        return self._available

    def chat_json(self, system, user, **kwargs):
        return self.payload


class EnrichTest(unittest.TestCase):
    def base(self):
        return review.review_requirement("系统应尽快完成，界面要友好。", "req.md")

    def test_without_model_reports_not_enabled(self):
        result = review.enrich_with_ai(self.base(), "text", None)
        self.assertIn("未启用", result.stats["ai"])

    def test_findings_are_marked_ai_and_needs_review(self):
        payload = {
            "findings": [{
                "severity": "high", "title": "缺少权限说明",
                "detail": "未说明谁能归档", "quote": "系统应尽快完成",
                "fix": "补充角色矩阵",
            }],
            "open_questions": ["归档后能否撤销？"],
        }
        result = review.enrich_with_ai(self.base(), "text", FakeLLM(payload))
        ai_findings = [f for f in result.findings if f.source == "ai"]
        self.assertEqual(len(ai_findings), 1)
        self.assertTrue(ai_findings[0].needs_review)

    def test_finding_without_quote_is_dropped(self):
        payload = {"findings": [{"severity": "high", "title": "无引用", "detail": "x", "quote": ""}]}
        result = review.enrich_with_ai(self.base(), "text", FakeLLM(payload))
        self.assertEqual([f for f in result.findings if f.source == "ai"], [])

    def test_rule_findings_are_not_removed(self):
        base = self.base()
        before = len([f for f in base.findings if f.source == "rule"])
        payload = {"findings": []}
        result = review.enrich_with_ai(base, "text", FakeLLM(payload))
        after = len([f for f in result.findings if f.source == "rule"])
        self.assertEqual(before, after)

    def test_bad_severity_is_clamped_to_medium(self):
        payload = {"findings": [{"severity": "catastrophic", "title": "x",
                                 "detail": "y", "quote": "系统"}]}
        result = review.enrich_with_ai(self.base(), "text", FakeLLM(payload))
        ai = [f for f in result.findings if f.source == "ai"]
        self.assertEqual(ai[0].severity, "medium")

    def test_invalid_payload_is_reported_not_crashed(self):
        result = review.enrich_with_ai(self.base(), "text", FakeLLM({"nope": 1}))
        self.assertIn("未返回有效结果", result.stats["ai"])

    def test_caps_at_ten_findings(self):
        payload = {"findings": [
            {"severity": "low", "title": f"t{i}", "detail": "d", "quote": "系统"}
            for i in range(20)
        ]}
        result = review.enrich_with_ai(self.base(), "text", FakeLLM(payload))
        self.assertLessEqual(len([f for f in result.findings if f.source == "ai"]), 10)


if __name__ == "__main__":
    unittest.main()
