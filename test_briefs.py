import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch
from google.genai.errors import APIError, ServerError

import reader_agent as reader


def response():
    return dict(background="背景与痛点。" * 25, core="机制与证据。" * 75,
                history="从关键词匹配发展到语义检索，后来出现混合检索。",
                example=dict(input="怎么退货", process="按语义匹配到退货条款", output="展示退货流程"),
                visuals=[],
                prerequisites="无特殊门槛，可直接阅读",
                contributions=["提出新架构。", "减少串行计算。"],
                institution="示例团队", fields=["大语言模型架构", "序列建模"],
                terms=[dict(name=name, meaning="通俗解释", role="具体作用") for name in
                       ("Attention", "Token", "Model", "Training", "Embedding")],
                limits="局限性分析。" * 30, implications="实践与验证。" * 30,
                decision="强烈建议精读", focus="重点看实验部分的消融结果。" * 8)


class TestBriefs(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "2026-12-29.json"
        self.path.write_bytes((reader.ROOT / "digests" / self.path.name).read_bytes())
        self.folder = self.path.with_name("2026-12-29_briefs")
        self.items = reader.load_digest(self.path)["items"]
        self.fetch = self.enterContext(patch.object(reader, "fetch", return_value=("url", ["第一页", "第二页"])))
        self.enterContext(patch.dict(os.environ, GEMINI_API_KEY="mock-secret", GEMINI_MODEL="mock-model",
                                     GEMINI_FALLBACK_MODEL=""))
        self.sleep = self.enterContext(patch("reader_agent.time.sleep"))
        self.enterContext(patch("reader_agent.random.uniform", return_value=0.4))
        client = self.enterContext(patch("google.genai.Client"))
        self.generate = client.return_value.__enter__.return_value.models.generate_content
        self.generate.return_value.text = json.dumps(response())
        self.output = self.enterContext(patch("sys.stdout", new_callable=io.StringIO))
        self.errors = self.enterContext(patch("sys.stderr", new_callable=io.StringIO))

    def cli(self, *args):
        with patch("sys.argv", ["reader_agent.py", "--digest", str(self.path), *args]):
            return reader.main()

    def test_all_six_and_index(self):
        self.assertEqual(self.cli("--deep-brief-all"), 0)
        self.assertEqual(self.generate.call_count, 6)
        self.assertEqual(self.fetch.call_count, 6)
        self.assertEqual(self.sleep.call_args_list, [call(1.5)] * 5)
        self.assertEqual(self.generate.call_args.kwargs["model"], "mock-model")
        self.assertIn("第二页", self.generate.call_args.kwargs["contents"])
        index = (self.folder / "INDEX.md").read_text(encoding="utf8")
        files = sorted(self.folder.glob("[0-9]*.md"))
        self.assertEqual(len(files), 6)
        self.assertEqual(index.count("强烈建议精读"), 6)
        for item, path in zip(self.items, files):
            self.assertNotIn(":", path.name)
            for value in (item["title"], item["source"], item["url"], item["pdf_url"] or "无",
                          f"({path.name})"):
                self.assertIn(value, index)
            body = path.read_text(encoding="utf8")
            self.assertIn(f"发表时间 / 机构：{item['published_date']} / 示例团队", body)
            self.assertIn("核心定位（细分领域）：大语言模型架构 / 序列建模", body)
            self.assertEqual(body.count("是什么："), 5)
            self.assertEqual(body.count("文中作用："), 5)
            self.assertEqual([s[3:] for s in body.splitlines() if s.startswith("## ")],
                             list(reader.BRIEF_HEADINGS))

    def test_failures_continue_and_redact_key(self):
        self.fetch.side_effect = [TimeoutError("抓取超时")] + [("url", ["正文"])] * 5
        self.generate.side_effect = [RuntimeError("请求失败 mock-secret")] + [self.generate.return_value] * 4
        self.assertEqual(self.cli("--deep-brief-all"), 1)
        files = sorted(self.folder.glob("[0-9]*.md"))
        self.assertEqual(len(files), 6)
        self.assertIn("抓取超时", files[0].read_text(encoding="utf8"))
        self.assertIn("请求失败 ***", files[1].read_text(encoding="utf8"))
        self.assertIn("强烈建议精读", files[-1].read_text(encoding="utf8"))
        self.assertEqual((self.folder / "INDEX.md").read_text(encoding="utf8").count("生成失败"), 2)

    def test_metadata_and_glossary_bounds(self):
        data = dict(response(), institution=None, published_date="1900-01-01", fields=["RAG"])
        data["terms"].extend(dict(name=n, meaning="解释", role="用途") for n in ("Query", "Key", "Value"))
        with patch.object(reader, "analyze", return_value=data):
            body, _ = reader.deep_brief(self.items[0])
            self.assertIn(f"{self.items[0]['published_date']} / 未标注", body)
            self.assertEqual(body.count("文中作用："), 8)
            data["fields"] = ["A", "B", "C"]
            with self.assertRaisesRegex(ValueError, "核心定位"):
                reader.deep_brief(self.items[0])
        for terms in (data["terms"][:4], data["terms"] + [{}], data["terms"][:4] + [dict(name="X", meaning="解释")]):
            with self.assertRaises(ValueError):
                reader.render_brief(dict(data, terms=terms))

    def test_filter_stays_offline(self):
        self.assertEqual(self.cli("--status", "deep_read"), 0)
        self.assertEqual(len(self.output.getvalue().splitlines()), 2)
        self.fetch.assert_not_called()
        self.generate.assert_not_called()
        self.assertFalse(self.folder.exists())

    def test_retry_then_success(self):
        self.generate.side_effect = [ServerError(503, {}), APIError(429, {}),
                                     APIError(500, {"message": "UNAVAILABLE"}), self.generate.return_value]
        body, _ = reader.deep_brief(self.items[0])
        self.assertIn("生成模型：mock-model", body)
        self.assertEqual(self.sleep.call_args_list, [call(2.4), call(4.4), call(8.4)])
        self.assertEqual(self.generate.call_count, 4)
        self.fetch.assert_called_once()

    def test_exhausted_then_continue(self):
        self.generate.side_effect = [ServerError(503, {})] * 4 + [self.generate.return_value] * 5
        self.assertEqual(self.cli("--deep-brief-all"), 1)
        self.assertEqual(self.generate.call_count, 9)
        files = sorted(self.folder.glob("[0-9]*.md"))
        self.assertIn("## 生成失败", files[0].read_text(encoding="utf8"))
        self.assertIn("强烈建议精读", files[-1].read_text(encoding="utf8"))

    def test_fallback_once_and_model_label(self):
        os.environ["GEMINI_FALLBACK_MODEL"] = "env-backup"
        self.generate.side_effect = [ServerError(503, {})] * 4 + [self.generate.return_value] * 6
        self.assertEqual(self.cli("--deep-brief-all", "--fallback-model", "backup"), 0)
        models = [c.kwargs["model"] for c in self.generate.call_args_list]
        self.assertEqual(models, ["mock-model"] * 4 + ["backup"] + ["mock-model"] * 5)
        first = next(self.folder.glob("01_*.md"))
        self.assertIn("生成模型：backup", first.read_text(encoding="utf8"))

    def test_rate_limit_and_bad_request_never_switch(self):
        for code, count in [(429, 4), (400, 1)]:
            self.generate.reset_mock()
            self.generate.side_effect = APIError(code, {})
            with self.assertRaises(APIError):
                reader.deep_brief(self.items[0], "backup")
            self.assertEqual(self.generate.call_count, count)

    def test_only_failed_and_missing_rebuild_index(self):
        self.assertEqual(self.cli("--deep-brief-all"), 0)
        files = sorted(self.folder.glob("[0-9]*.md"))
        files[0].write_text("## 生成失败", encoding="utf8")
        files[1].write_text("手动修改\n**可跳过**", encoding="utf8")
        files[3].unlink()
        self.sleep.reset_mock()
        self.fetch.reset_mock()
        self.generate.reset_mock()
        self.assertEqual(self.cli("--deep-brief-all", "--only-failed"), 0)
        self.assertEqual(self.fetch.call_args_list, [call(self.items[i]["url"]) for i in (0, 3)])
        self.assertEqual(self.generate.call_count, 2)
        self.sleep.assert_called_once_with(1.5)
        self.assertEqual(files[1].read_text(encoding="utf8"), "手动修改\n**可跳过**")
        index = self.folder / "INDEX.md"
        index.unlink()
        self.sleep.reset_mock()
        self.assertEqual(self.cli("--deep-brief-all", "--only-failed"), 0)
        self.sleep.assert_not_called()
        self.assertEqual(self.generate.call_count, 2)
        rebuilt = index.read_text(encoding="utf8")
        self.assertIn("精读建议：可跳过", rebuilt)
        self.assertEqual(rebuilt.count("强烈建议精读"), 5)

    def test_beginner_details_stay_in_seven_sections(self):
        body, _ = reader.render_brief(response())
        sections = body.split("## ")[1:]
        self.assertEqual(len(sections), 7)
        self.assertTrue(sections[0].strip().endswith("**历史脉络**：" + response()["history"]))
        self.assertIn("输入：怎么退货 → 中间处理：按语义匹配到退货条款 → 输出：展示退货流程", sections[2])
        self.assertTrue(sections[2].strip().endswith("**核心图表指引**：本文无关键图表"))
        self.assertIn("**前置知识门槛**：无特殊门槛，可直接阅读", sections[6])
        with self.assertRaises(ValueError):
            reader.render_brief(dict(response(), example={"input": "输入", "output": "输出"}))

    def test_visual_guide_at_end_of_third_section(self):
        guides = ["Figure 1（方法节）先看输入，箭头表示数据流向。", "Table 2（实验节）对比首尾两行。"]
        for count in (1, 2):
            body, _ = reader.render_brief(dict(response(), visuals=guides[:count]))
            sections = body.split("## ")[1:]
            self.assertEqual(len(sections), 7)
            self.assertTrue(sections[2].strip().endswith("**核心图表指引**：\n- " + "\n- ".join(guides[:count])))
        body, _ = reader.render_brief(dict(response(), visuals=guides + ["第三张"]))
        self.assertIn("\n- " + "\n- ".join(guides), body)
        self.assertNotIn("第三张", body)

    def test_string_and_empty_guides(self):
        body, _ = reader.render_brief(dict(response(), visuals="Figure 1"))
        self.assertIn("**核心图表指引**：\n- Figure 1", body)
        data = response()
        del data["visuals"]
        for item in (data, dict(data, visuals=None), dict(data, visuals=" "), dict(data, visuals=[None, ""])):
            self.assertIn("本文无关键图表", reader.render_brief(item)[0])

    def test_missing_body_retry(self):
        bad = response()
        del bad["core"]
        self.generate.side_effect = [Mock(text=json.dumps(bad)), self.generate.return_value]
        body, _ = reader.deep_brief(self.items[0])
        self.assertIn(response()["core"], body)
        self.assertIn("缺少正文：core", self.errors.getvalue())
        self.assertIn("字段摘要", self.errors.getvalue())
        self.assertEqual(self.generate.call_count, 2)
        self.assertEqual(self.generate.call_args.kwargs["config"].max_output_tokens, 16384)
        self.fetch.assert_called_once()

    def test_bad_nested_field_stops_after_two_retries(self):
        bad = response()
        bad["terms"][1]["role"] = ""
        self.generate.return_value.text = json.dumps(bad)
        with self.assertRaisesRegex(ValueError, r"terms\[1\]\.role"):
            reader.deep_brief(self.items[0])
        self.assertEqual(self.generate.call_count, 3)
        self.assertEqual(self.sleep.call_args_list, [call(2.4), call(4.4)])

    def test_repair_latex_without_another_model_call(self):
        formula = r"\underline{x} + \mathbf{q}"
        dirty = json.dumps(response()).replace('"core": "', '"core": "' + formula)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(dirty)
        self.assertTrue(json.loads(reader.repair_invalid_json_escapes(dirty))["core"].startswith(formula))
        self.generate.return_value.text = dirty
        body, _ = reader.deep_brief(self.items[2])
        self.assertIn(formula, body)
        self.generate.assert_called_once()
        self.sleep.assert_not_called()

    def test_repair_preserves_valid_escapes_and_pairs(self):
        valid = r'\"\\\/\b\f\n\r\t\u4E2d\\underline{x}'
        dirty = valid + r'\u12Z4\c\\\m\u12'
        repaired = reader.repair_invalid_json_escapes(dirty)
        self.assertEqual(repaired, valid + r'\\u12Z4\\c\\\\m\\u12')
        self.assertEqual(reader.repair_invalid_json_escapes(repaired), repaired)
        self.assertEqual(reader.repair_invalid_json_escapes("x\\"), "x\\\\")

    def test_truncated_json_diagnostics(self):
        broken = Mock(text='{"core":"mock-secret' + "文"*200 + "不应显示", candidates=[Mock(finish_reason="MAX_TOKENS")])
        self.generate.side_effect = [broken, self.generate.return_value]
        reader.deep_brief(self.items[0])
        log = self.errors.getvalue()
        self.assertIn("MAX_TOKENS", log)
        self.assertIn("前 200 字", log)
        self.assertNotIn("不应显示", log)
        self.assertNotIn("mock-secret", log)

    def test_invalid_expansion_keeps_valid_draft(self):
        short = dict(response(), core="有效初稿", background="背景", limits="局限", implications="启发")
        with patch.object(reader, "analyze", side_effect=[short] + [dict(short, core=None)] * 3):
            self.assertIn("有效初稿", reader.deep_brief(self.items[0])[0])

    def test_expand_once_and_validate(self):
        short = dict(response(), core="短", background="背景", limits="局限", implications="启发")
        with patch.object(reader, "analyze", side_effect=[short, response()]) as ai:
            body, _ = reader.deep_brief(self.items[0])
            self.assertEqual(ai.call_count, 2)
            self.assertIn(response()["core"], body)
        for invalid in (dict(terms=[]), dict(decision="未知"), dict(focus="")):
            with self.assertRaises(ValueError):
                reader.render_brief(dict(response(), **invalid))
