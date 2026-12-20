"""テスト (API を呼ばずに実行できる)。  python -m unittest discover tests"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from inquiry_assistant.analyzer import ClaudeAnalyzer, RuleBasedAnalyzer, analyze_all
from inquiry_assistant.cli import main
from inquiry_assistant.loader import load
from inquiry_assistant.models import Inquiry
from inquiry_assistant.report import sort_for_triage, write_csv, write_html

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"


def _inquiry(subject="件名", body="本文"):
    return Inquiry(id="1", received_at="2026-12-14 09:00", sender="a@example.com", subject=subject, body=body)


class FakeMessages:
    """Claude API の代わりに決まった応答を返す。"""

    def __init__(self, payload, stop_reason="end_turn"):
        self.payload = payload
        self.stop_reason = stop_reason
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text = json.dumps(self.payload, ensure_ascii=False) if isinstance(self.payload, dict) else self.payload
        return SimpleNamespace(stop_reason=self.stop_reason, content=[SimpleNamespace(type="text", text=text)])


def fake_client(payload, stop_reason="end_turn"):
    messages = FakeMessages(payload, stop_reason)
    return SimpleNamespace(messages=messages, beta=SimpleNamespace(messages=messages)), messages


VALID = {
    "category": "注文・配送", "urgency": "高", "sentiment": "普通", "summary": "未着の問い合わせ",
    "customer_name": "田中 美咲", "order_number": "A-10234", "needs_human": False,
    "needs_human_reason": "", "reply_draft": "田中様\nお問い合わせありがとうございます。",
}


class LoaderTest(unittest.TestCase):
    def test_csv(self):
        items = load(SAMPLES / "inquiries.csv")
        self.assertEqual(len(items), 8)
        self.assertIn("A-10234", items[0].body)

    def test_eml_dir(self):
        items = load(SAMPLES / "eml")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].subject, "のし対応について")
        self.assertEqual(items[0].received_at, "2026-12-14 16:20")

    def test_missing_column(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.csv"
            p.write_text("id,subject\n1,a\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load(p)


class RuleBasedTest(unittest.TestCase):
    def test_categories(self):
        a = RuleBasedAnalyzer()
        self.assertEqual(a.analyze(_inquiry("商品が壊れていました", "注文番号 A-1")).category, "不具合・クレーム")
        self.assertEqual(a.analyze(_inquiry("【ご提案】集客", "営業です")).reply_draft, "")
        self.assertEqual(a.analyze(_inquiry("質問", "注文番号: A-99 について")).order_number, "A-99")


class ClaudeAnalyzerTest(unittest.TestCase):
    def test_parses_structured_output(self):
        client, messages = fake_client(VALID)
        result = ClaudeAnalyzer("会社情報", client=client).analyze(_inquiry())
        self.assertEqual(result.order_number, "A-10234")
        self.assertIsNone(result.error)
        call = messages.calls[0]
        self.assertEqual(call["output_config"]["format"]["type"], "json_schema")
        self.assertIn("会社情報", call["system"][0]["text"])

    def test_refusal_goes_to_human(self):
        client, _ = fake_client(VALID, stop_reason="refusal")
        result = ClaudeAnalyzer("x", client=client).analyze(_inquiry())
        self.assertTrue(result.needs_human)
        self.assertIsNotNone(result.error)

    def test_broken_json_goes_to_human(self):
        client, _ = fake_client("not json")
        result = ClaudeAnalyzer("x", client=client).analyze(_inquiry())
        self.assertTrue(result.needs_human)

    def test_order_is_kept_in_parallel(self):
        items = [_inquiry(subject=str(i)) for i in range(10)]
        results = analyze_all(items, RuleBasedAnalyzer(), workers=4)
        self.assertEqual([r.inquiry.subject for r in results], [str(i) for i in range(10)])


class ReportTest(unittest.TestCase):
    def test_outputs(self):
        results = analyze_all(load(SAMPLES / "inquiries.csv"), RuleBasedAnalyzer())
        ordered = sort_for_triage(results)
        self.assertTrue(ordered[0].analysis.needs_human)
        with tempfile.TemporaryDirectory() as d:
            csv_text = write_csv(results, Path(d) / "r.csv").read_text(encoding="utf-8-sig")
            self.assertIn("A-10251", csv_text)
            html_text = write_html(results, Path(d) / "r.html").read_text(encoding="utf-8")
            self.assertIn("問い合わせ仕分けレポート", html_text)

    def test_html_escapes_input(self):
        results = analyze_all([_inquiry("<script>alert(1)</script>", "x")], RuleBasedAnalyzer())
        with tempfile.TemporaryDirectory() as d:
            html_text = write_html(results, Path(d) / "r.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>alert", html_text)


class CliTest(unittest.TestCase):
    def test_demo_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            code = main([str(SAMPLES / "inquiries.csv"), "--demo", "--out", d])
            self.assertEqual(code, 0)
            self.assertTrue((Path(d) / "report.html").exists())


if __name__ == "__main__":
    unittest.main()
