#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v6.9.1 测试：马拉松评测修复（P1-0/P1-1 引文行解析形态门+P1-2 批内缓存键
题名维度+观察A DOI URL 优先+PV18 空壳假绿闸）。

全部 sealed（mock/tmpdir，零网络）。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(SK, "scripts"))
import verify_refs as vr  # noqa: E402
from _mocks import fresh_engine_state  # noqa: E402


def _mkdoc(lines):
    return "# t\n\n## 参考文献\n" + "\n".join(lines) + "\n"


class F71_ParseShapes(unittest.TestCase):
    def test_authorless_three_segment_title_first(self):
        # 马拉松 P1-1（r2_doc3 实锤）：「题名. 期刊, 年. DOI」无作者段——
        # 旧启发式取期刊段当题名（sim 0.20 假 invalid）
        refs = vr.parse_markdown_refs(_mkdoc([
            "1. Classification criteria for autoinflammatory recurrent fevers. "
            "Annals of the Rheumatic Diseases, 2019. 10.1136/annrheumdis-2019-215048"]))
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]["title"],
                         "Classification criteria for autoinflammatory recurrent fevers")
        self.assertEqual(refs[0]["doi"], "10.1136/annrheumdis-2019-215048")
        self.assertNotIn("Annals", refs[0]["title"])

    def test_author_first_multi_author_list(self):
        # 马拉松 P1-0（r18 实锤）：多作者 Vancouver 列表长串——作者段被当题名段
        refs = vr.parse_markdown_refs(_mkdoc([
            "1. Biagi JJ, Liao C-T, Smith AD. A real registered paper about "
            "protein folding mechanisms. Journal of Biology, 2020. "
            "10.1136/annrheumdis-2019-215048"]))
        self.assertEqual(len(refs), 1)
        self.assertIn("protein folding", refs[0]["title"])
        self.assertNotIn("Biagi", refs[0]["title"])

    def test_doi_url_form_priority(self):
        # 马拉松观察A（r19）：截断裸 token 在前+完整 doi.org URL 在后——URL 完整形态优先
        refs = vr.parse_markdown_refs(_mkdoc([
            "1. Some paper title about tumor markers here. "
            "10.1007/s10549-019 https://doi.org/10.1007/s10549-019-05404-8"]))
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]["doi"], "10.1007/s10549-019-05404-8",
                         "必须取 URL 内完整 DOI，不得取截断裸 token")


class F72_CacheKeyTitleDimension(unittest.TestCase):
    def setUp(self):
        fresh_engine_state(vr)

    def test_same_id_different_titles_different_keys(self):
        k1 = vr._cache_key({"doi": "10.1/x", "title": "Alpha"})
        k2 = vr._cache_key({"doi": "10.1/x", "title": "Beta"})
        self.assertNotEqual(k1, k2)
        self.assertEqual(vr._cache_key({"doi": "10.1/x", "title": " A b "}),
                         vr._cache_key({"doi": "10.1/x", "title": "a b"}),
                         "空白/大小写归一")
        # 非 DOI 分支同样带题名维度（串染病根不分标识符类型）
        self.assertEqual(len(vr._cache_key({"pmid": "123", "title": "T"})), 3)
        self.assertEqual(len(vr._cache_key({"arxiv": "2401.00001", "title": "T"})), 3)


class F73_BatchNoCrossContamination(unittest.TestCase):
    def test_same_doi_diff_titles_both_verified_in_batch(self):
        calls = {"n": 0}

        def fake(ref, idx, offline, timeout, medical=False):
            calls["n"] += 1
            good = "criteria" in str(ref.get("title") or "").lower()
            return {"index": idx, "title": str(ref.get("title") or "")[:48], "url": "",
                    "doi": str(ref.get("doi") or ""), "pmid": "", "arxiv": "",
                    "source": "", "year": None, "tier": "journal", "semantic": "",
                    "verdict": "verified" if good else "invalid",
                    "http_status": 200, "note": "", "needs_human_check": False,
                    "checks": {}}

        refs = [{"title": "Marine microbiome claims", "doi": "10.1000/same"},
                {"title": "Classification criteria for fevers", "doi": "10.1000/same"}]
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "refs.json")
            json.dump(refs, open(p, "w", encoding="utf-8"))
            out = os.path.join(td, "r.md")
            with unittest.mock.patch.object(vr, "verify_one", side_effect=fake):
                vr.main_with_args(["--refs", p, "--out", out,
                                   "--cache-path", os.path.join(td, "dc.sqlite3"),
                                   "--workers", "2", "--interval", "0"])
            doc = json.load(open(out.rsplit(".", 1)[0] + ".json", encoding="utf-8"))
        self.assertEqual(calls["n"], 2, "同 DOI 异题名各自验证")
        by = {r["index"]: r for r in doc["results"]}
        self.assertEqual(by[1]["verdict"], "invalid")
        self.assertEqual(by[2]["verdict"], "verified")


class F74_ShippedContentGate(unittest.TestCase):
    def test_runner_rejects_empty_shell(self):
        # PV18 假绿闸：0 用例文件（ast 可解析空壳）必须 FAIL——py3.10/3.11 上
        # unittest rc=0 不再是绿灯依据
        with tempfile.TemporaryDirectory() as td:
            sk = os.path.join(td, "sk")
            os.makedirs(os.path.join(sk, "tools"))
            os.makedirs(os.path.join(sk, "tests"))
            shutil.copy(os.path.join(SK, "tools", "run_tests.sh"),
                        os.path.join(sk, "tools", "run_tests.sh"))
            json.dump({"files": ["test_empty_shell.py"]},
                      open(os.path.join(sk, "tests", "shipped_manifest.json"), "w"))
            # 非空空壳（ast 可解析、0 个 def test_）——走 Ran≥1 内容闸分支；
            # 0 字节形态由打包器 size>0 闸负责
            with open(os.path.join(sk, "tests", "test_empty_shell.py"), "w") as f:
                f.write("import os\n")
            r = subprocess.run(["bash", os.path.join(sk, "tools", "run_tests.sh"),
                                "--shipped"], capture_output=True, text=True,
                               timeout=120, cwd=sk)
            self.assertEqual(r.returncode, 1, "空壳文件必须 FAIL")
            self.assertIn("0 个用例", r.stdout)

    def test_pkg_guard_zero_byte_source(self):
        src = open(os.path.expanduser("~/bin/pkg_dual_lang.sh"),
                   encoding="utf-8").read()
        self.assertIn("0 字节", src)
        self.assertIn("getsize", src)


class F75_RcContractDoc(unittest.TestCase):
    def test_faq_documents_rc_contract(self):
        faq = open(os.path.join(SK, "references", "faq.md"),
                   encoding="utf-8").read()
        self.assertIn("退出码契约", faq)
        self.assertIn("--strict", faq)


if __name__ == "__main__":
    unittest.main()
