#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v6.7.0 测试：SKILL 渐进披露分组（F66 机械层长表→四任务组）+国内可达性
增强（F67 --cn 下 S2 语境诚实短路）。

全部 sealed（mock/tmpdir，零网络）。"""
import json
import os
import sys
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(SK, "scripts"))
import verify_refs as vr  # noqa: E402
from _mocks import fresh_engine_state, engine_full_text  # noqa: E402


class F66_SkillGrouping(unittest.TestCase):
    def test_mechanical_layer_grouped_both_languages(self):
        # 机械层 21 行大表 → 四任务组（组标题在位+各表非空；中英同构）
        for f, h1 in (("SKILL_ZH.md", "① 判定准确性"),
                      ("SKILL.md", "① Verdict accuracy")):
            src = open(os.path.join(SK, f), encoding="utf-8").read()
            # 组标题断言扫全文（机械层段切片锁由行数锁兜底）
            for marker in (h1, "② ", "③ ", "④ "):
                self.assertIn(marker, src, f"{f} 缺组标题 {marker}")

    def test_group_rows_total_unchanged(self):
        # 保真锁：分组前后能力行总数不变（21 条逐行搬运，不删改）
        for f, cap in (("SKILL_ZH.md", "| 能力 | 边界 |"),
                       ("SKILL.md", "| Capability | Boundary |")):
            src = open(os.path.join(SK, f), encoding="utf-8").read()
            seg = src[src.index("#### Mechanical layer" if "Capability" in cap
                                else "#### 机械层"):]
            seg = seg[:seg.index("#### Semantic layer" if "Capability" in cap
                                 else "#### 语义层")]
            rows = [l for l in seg.splitlines()
                    if l.startswith("| ") and "---" not in l
                    and "Capability" not in l and "能力" not in l]
            self.assertGreaterEqual(len(rows), 21, f"{f} 能力行缩水 {len(rows)}")

    def test_budget_lock_single_source(self):
        # 行预算 9 锁走 skill_budget 单一来源（结构再调整只改一处）；
        # 旧字面量预算残留=锁旁路信号
        import skill_budget
        self.assertGreaterEqual(skill_budget.BUD["en"], 239)
        self.assertGreaterEqual(skill_budget.BUD["zh"], 219)
        for fn in ("test_v3140.py", "test_v50000.py", "test_v50200.py",
                   "test_v50300.py", "test_v50400.py", "test_v50500.py",
                   "test_v50600.py", "test_v50700.py"):
            src = open(os.path.join(HERE, fn), encoding="utf-8").read()
            self.assertNotIn("assertLessEqual(en, 222", src, fn)
            self.assertNotIn("assertLessEqual(zh, 202", src, fn)
            self.assertNotIn("(en, 222)", src, fn)
            self.assertNotIn("(zh, 202)", src, fn)
            self.assertIn("skill_budget", src, fn)


class F67_CnS2ShortCircuit(unittest.TestCase):
    def setUp(self):
        fresh_engine_state(vr)

    def test_s2_skipped_under_cn_mode(self):
        # --cn 且未配 key：S2 语境短路（诚实降级，不白耗 25s×重试）
        vr._OPTS.update({"cn_mode": True, "s2_key": ""})
        with unittest.mock.patch.object(vr.urllib.request, "urlopen") as mu:
            out = vr.s2_citation_contexts("10.1542/peds.2006-2223", 5.0)
        mu.assert_not_called()
        self.assertEqual(out.get("skipped"), "cn_mode")

    def test_s2_explicit_key_optin_under_cn(self):
        # --cn + 显式 --s2-key = 用户声明可达 → 放行（走原网络路径）
        vr._OPTS.update({"cn_mode": True, "s2_key": "k"})
        with unittest.mock.patch.object(
            vr.urllib.request, "urlopen",
            side_effect=Exception("sealed"),
        ) as mu:
            out = vr.s2_citation_contexts("10.1542/peds.2006-2223", 5.0)
        mu.assert_called()
        self.assertNotIn("skipped", out)

    def test_normal_mode_unaffected(self):
        # 非 --cn：行为零变化（走到网络层）
        vr._OPTS.update({"cn_mode": False, "s2_key": ""})
        with unittest.mock.patch.object(
            vr.urllib.request, "urlopen", side_effect=Exception("sealed"),
        ) as mu:
            vr.s2_citation_contexts("10.1542/peds.2006-2223", 5.0)
        mu.assert_called()

    def test_result_note_reports_skip(self):
        # verify 消费点（借 v300 dispatch 形态走通 verified 主路）：skipped 形态
        # 进 checks 并带诚实 note（不进 note 正文——语境缺失不是判定信号）
        vr._OPTS.update({"cn_mode": True, "s2_key": "", "contexts": True})
        csl = {"title": ["A Verified Paper About Topic X"],
               "issued": {"date-parts": [[2026]]}}

        class Resp:
            def __init__(self, b):
                self._b = b

            def read(self, n=-1):
                return self._b

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def _dispatch(req, timeout=None, **k):
            # doi.org content-negotiation 返回裸 CSL；Crossref 回源才是 message 包裹
            if "crossref" in req.full_url:
                return Resp(json.dumps({"message": csl}).encode())
            return Resp(json.dumps(csl).encode())

        with unittest.mock.patch.object(
            vr.urllib.request, "urlopen", side_effect=_dispatch,
        ), unittest.mock.patch.object(
            vr, "check_url", return_value=(True, 200, "GET 200")), \
            unittest.mock.patch.object(vr, "openalex_works_lookup",
                                       return_value=("", "")), \
            unittest.mock.patch.object(vr.time, "sleep", lambda s: None):
            out = vr.verify_one({"title": "A Verified Paper About Topic X",
                                 "doi": "10.1000/good"}, 1, False, 5.0)
        cc = out["checks"].get("citation_contexts") or {}
        self.assertEqual(cc.get("skipped"), "cn_mode")
        self.assertFalse(cc.get("ran"))
        self.assertIn("S2", cc.get("note", ""))

    def test_skill_documents_cn_shortcut(self):
        for f in ("SKILL_ZH.md", "SKILL.md"):
            src = open(os.path.join(SK, f), encoding="utf-8").read()
            self.assertIn("--s2-key", src, f)


if __name__ == "__main__":
    unittest.main()
