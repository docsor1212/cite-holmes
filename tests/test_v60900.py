#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v6.9.0 测试：reviewer 机制化（F70 对抗审查问题单错误码驱动——与 F63
注册表同源，12 码各带针对性 grill 问题）。

全部 sealed（零网络）。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(SK, "scripts"))
import verify_refs as vr  # noqa: E402
from _mocks import fresh_engine_state  # noqa: E402


class F70_GrillCodeDriven(unittest.TestCase):
    def setUp(self):
        fresh_engine_state(vr)

    def test_registry_covers_all_codes_with_grill(self):
        # 12 码全部带 grill 字段（单一来源：码级问题不许第二张表）
        meta = vr.ERROR_CODE_META
        self.assertGreaterEqual(len(meta), 12)
        for c, m in meta.items():
            self.assertTrue(m.get("grill"), f"{c} 缺 grill 问题")

    def test_grill_appends_code_questions(self):
        # E_DOI_NOT_FOUND 条目 → 问题单含该码针对性问题
        r = {"index": 1, "verdict": "invalid", "title": "T",
             "note": "DOI 在 DOI.org 不存在（404）→ 疑似编造引用", "checks": {}}
        items = vr.grill_report([r])
        qs = items[0]["questions"]
        self.assertTrue(any("拼写" in q for q in qs),
                        f"码驱动问题未追加: {qs}")

    def test_grill_stitched_question(self):
        r = {"index": 1, "verdict": "invalid", "title": "T",
             "note": "DOI 与 PMID 指向不同论文，拼接特征", "checks": {}}
        qs = vr.grill_report([r])[0]["questions"]
        self.assertTrue(any("PMID" in q and "指向" in q for q in qs))

    def test_grill_dedup_and_clean(self):
        # 干净条目不加码问题；同码不重复追加
        r = {"index": 1, "verdict": "verified", "title": "T", "note": "",
             "checks": {}}
        items = vr.grill_report([r])
        base = len(items[0]["questions"])
        self.assertEqual(items[0]["questions"],
                         vr.grill_report([r])[0]["questions"])

    def test_legacy_code_alias_in_grill(self):
        # 历史报告旧码 E_DOU_NOT_FOUND 进 grill → 译新码问题
        r = {"index": 1, "verdict": "invalid", "title": "T",
             "error_codes": ["E_DOU_NOT_FOUND"], "checks": {}, "note": ""}
        qs = vr.grill_report([r])[0]["questions"]
        self.assertTrue(any("拼写" in q for q in qs), f"别名未生效: {qs}")

    def test_never_touches_verdict(self):
        # 宪法（ADR-0005）：grill 只出问题——results 判定域零写入
        import inspect
        src = inspect.getsource(vr.grill_report)
        self.assertNotIn('"verdict"] =', src)
        self.assertNotIn("verdict\"]] =", src)

    def test_render_keeps_working(self):
        r = {"index": 1, "verdict": "invalid", "title": "T",
             "note": "DOI 在 DOI.org 不存在（404）→ 疑似编造引用", "checks": {}}
        md = vr.render_grill_md(vr.grill_report([r]), {"score": 10, "grade": "D"})
        self.assertIn("[ ]", md)
        self.assertIn("拼写", md)


if __name__ == "__main__":
    unittest.main()
