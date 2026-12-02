#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mf.py 的离线测试：完全不联网，用注入的 fetch_fn / cli_fn / get_fn 造返回。

    python3 scripts/test_mf.py
"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import mf  # noqa: E402


SHARE_URL = "https://pan.quark.cn/s/d71b1d5c8bad"


def token_ok(title="测试片"):
    def fetch(url, payload, timeout=20):
        body = {
            "status": 200,
            "code": 0,
            "message": "ok",
            "data": {"stoken": "STOKEN", "share_type": 1, "title": title},
        }
        return 200, json.dumps(body, ensure_ascii=False)

    return fetch


def token_dead(code=41006, message="分享不存在", http=404):
    def fetch(url, payload, timeout=20):
        body = {"status": http, "code": code, "message": message}
        return http, json.dumps(body, ensure_ascii=False)

    return fetch


def share_info(**over):
    info = {
        "title": "测试片",
        "first_fid": "FIRSTFID",
        "size": 11638567,
        "file_num": 1,
        "partial_violation": False,
        "violation_cnt": 0,
        "all_file_num": 4,
        "file_only_num": 3,
        "status": 1,
        "audit_status": 4,
    }
    info.update(over)
    return info


def cli_with(info=None, files=None):
    """顶层返回 share_info；翻目录返回 files（None 表示 CLI 翻不动）。"""
    def cli(hash_, pdir_fid=None):
        if pdir_fid:
            if files is None:
                return None
            return {"code": 0, "msg": "成功", "data": {"files": files}}
        return {"code": 0, "msg": "成功", "data": {"share_info": info or share_info()}}

    return cli


def as_text(results):
    return mf.format_verify_table(results)


class VerifyLayerOne(unittest.TestCase):
    def test_alive_with_real_size(self):
        r = mf.verify_one(SHARE_URL, fetch_fn=token_ok(), cli_fn=cli_with())
        self.assertEqual(r["status"], "alive")
        self.assertEqual(r["hash"], "d71b1d5c8bad")
        self.assertEqual(r["size"], 11638567)
        self.assertEqual(r["size_human"], "11.1 MB")
        self.assertEqual(r["title"], "测试片")

    def test_token_only_returns_token_ok_without_cli(self):
        called = []
        r = mf.verify_one(
            SHARE_URL,
            fetch_fn=token_ok("测试片"),
            cli_fn=lambda *a: called.append(a),
            token_only=True,
        )
        self.assertEqual(r["status"], "token_ok")
        self.assertEqual(called, [])
        self.assertIn("--token-only", r["note"])

    def test_dead_41006_keeps_code(self):
        r = mf.verify_one("zzzzzzzzzzzz", fetch_fn=token_dead(), cli_fn=cli_with())
        self.assertEqual(r["status"], "dead")
        self.assertEqual(r["code"], 41006)
        self.assertIn("41006", as_text([r]))

    def test_network_error_is_unknown(self):
        def boom(url, payload, timeout=20):
            raise OSError("connection reset")

        r = mf.verify_one(SHARE_URL, fetch_fn=boom, cli_fn=cli_with())
        self.assertEqual(r["status"], "unknown")
        self.assertIn("connection reset", r["note"])

    def test_unrecognised_body_is_unknown(self):
        for fetch in (
            lambda url, payload, timeout=20: (200, "<html>not json</html>"),
            lambda url, payload, timeout=20: (200, json.dumps({"hello": "world"})),
            lambda url, payload, timeout=20: (200, json.dumps({"code": 0, "data": {}})),
            lambda url, payload, timeout=20: (429, json.dumps({"code": 13002, "message": "too many"})),
        ):
            r = mf.verify_one(SHARE_URL, fetch_fn=fetch, cli_fn=cli_with())
            self.assertEqual(r["status"], "unknown", r)
            self.assertNotEqual(r["status"], "alive")


class VerifyLayerTwo(unittest.TestCase):
    def test_partial_violation_list_fail_is_unknown(self):
        """遵守红线：有违规标记但翻目录失败时不能猜 half_dead，必须出 unknown。"""
        info = share_info(partial_violation=True, violation_cnt=2)
        r = mf.verify_one(SHARE_URL, fetch_fn=token_ok(), cli_fn=cli_with(info=info, files=None))
        self.assertEqual(r["status"], "unknown")
        self.assertIn("翻目录失败", r["note"])

    def test_only_subtitles_left_is_half_dead(self):
        info = share_info(partial_violation=True, violation_cnt=2)
        files = [
            {"filename": "Movie.2020.2160p.ass"},
            {"filename": "Movie.2020.2160p.srt"},
            {"filename": "poster.jpg"},
        ]
        r = mf.verify_one(SHARE_URL, fetch_fn=token_ok(), cli_fn=cli_with(info=info, files=files))
        self.assertEqual(r["status"], "half_dead")
        self.assertIn("仅剩字幕", r["note"])

    def test_video_still_present_is_alive(self):
        info = share_info(partial_violation=True, violation_cnt=1)
        files = [{"filename": "Movie.2020.2160p.mkv"}, {"filename": "Movie.ass"}]
        r = mf.verify_one(SHARE_URL, fetch_fn=token_ok(), cli_fn=cli_with(info=info, files=files))
        self.assertEqual(r["status"], "alive")
        self.assertIn("视频", r["note"])

    def test_counts_differ_alone_is_not_half_dead(self):
        """防回归：all_file_num=4 / file_only_num=3 但 violation_cnt=0，实测正常。"""
        info = share_info(all_file_num=4, file_only_num=3, violation_cnt=0, partial_violation=False)
        r = mf.verify_one(SHARE_URL, fetch_fn=token_ok(), cli_fn=cli_with(info=info))
        self.assertEqual(r["status"], "alive")
        self.assertNotEqual(r["status"], "half_dead")
        self.assertIn("数字不等", r["note"])

    def test_missing_fields_is_unknown(self):
        for info in (
            {k: v for k, v in share_info().items() if k != "size"},
            {k: v for k, v in share_info().items() if k != "partial_violation"},
        ):
            r = mf.verify_one(SHARE_URL, fetch_fn=token_ok(), cli_fn=cli_with(info=info))
            self.assertEqual(r["status"], "unknown", r)
            self.assertIn("缺少字段", r["note"])

    def test_cli_unavailable_is_unknown(self):
        r = mf.verify_one(SHARE_URL, fetch_fn=token_ok(), cli_fn=lambda h, pdir_fid=None: None)
        self.assertEqual(r["status"], "unknown")
        self.assertNotEqual(r["status"], "alive")
        self.assertIn("未判 alive", r["note"])


class Rank(unittest.TestCase):
    FIXTURE = [
        {"title": "Dune.2021.1080p.WEBRip.x264", "size": "3.2G"},
        {"title": "Dune.2021.2160p.UHD.BluRay.REMUX.HDR.HEVC.DTS-HD.MA", "size": "58.02G"},
        {"title": "Dune.2021.2160p.WEB-DL.DDP5.1.Atmos.DV.HDR.HEVC", "size": "17.5G"},
        {"title": "Dune.2021.HDTV.x264", "size": "1.4G"},
        {"title": "Dune.2021.2160p.UHD.BluRay.BDMV", "size": "90G"},
    ]

    def test_exact_order_and_unplayable(self):
        ranked, unplayable = mf.rank_items(self.FIXTURE)
        self.assertEqual(
            [e["tier"] for e in ranked],
            ["WEB-DL", "Remux", "WEBRip", "HDTV"],
        )
        self.assertEqual([e["rank"] for e in ranked], [1, 2, 3, 4])
        self.assertTrue(ranked[0]["dv"] and ranked[0]["atmos"])
        self.assertEqual(len(unplayable), 1)
        self.assertIn("BDMV", unplayable[0]["title"])
        self.assertFalse(any("BDMV" in e["title"] for e in ranked))
        # DV 流媒体压过 Remux 时应触发 DV 标签陷阱提醒
        warnings = mf.rank_warnings(ranked)
        self.assertEqual(len(warnings), 1)
        self.assertIn("DV 标签陷阱", warnings[0])

    def test_remux_with_chinese_bluray_disc_label_is_playable(self):
        """防回归：「4K蓝光原盘REMUX」本质是 Remux，不得误杀进不可直看。"""
        items = [
            {"title": "盗火线 4K蓝光原盘REMUX 国英双音 内封字幕", "size": "58G"},
            {"title": "盗火线 4K蓝光原盘", "size": "90G"},
        ]
        ranked, unplayable = mf.rank_items(items)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["tier"], "Remux")
        self.assertEqual(len(unplayable), 1)
        self.assertEqual(unplayable[0]["title"], "盗火线 4K蓝光原盘")

    def test_dolby_vision_beats_atmos_only(self):
        items = [
            {"title": "X.2160p.WEB-DL.DDP5.1.Atmos.HEVC", "size": "12G"},
            {"title": "X.2160p.WEB-DL.DDP5.1.Atmos.DV.HDR.HEVC", "size": "12G"},
        ]
        ranked, _ = mf.rank_items(items)
        self.assertTrue(ranked[0]["dv"])
        self.assertIn("DV", ranked[0]["title"])

    def test_atmos_beats_plain_webdl(self):
        items = [
            {"title": "X.2160p.WEB-DL.H264", "size": "12G"},
            {"title": "X.2160p.WEB-DL.DDP5.1.Atmos.HEVC", "size": "12G"},
        ]
        ranked, _ = mf.rank_items(items)
        self.assertTrue(ranked[0]["atmos"])
        self.assertFalse(ranked[1]["atmos"])
        self.assertIn("Atmos", ranked[0]["title"])

    def test_cross_resolution_no_inversion(self):
        items = [
            {"title": "X.2026.1080p.BluRay.x264-GRP", "size": "12G"},
            {"title": "X.2026.2160p.WEB-DL.H265-GRP", "size": "20G"},
        ]
        ranked, _ = mf.rank_items(items)
        self.assertEqual(ranked[0]["tier"], "WEB-DL")
        self.assertIn("2160p", ranked[0]["title"])

    def test_same_tier_higher_resolution_first(self):
        items = [
            {"title": "X.2026.1080p.BluRay.x264-GRP", "size": "40G"},
            {"title": "X.2026.2160p.BluRay.x264-GRP", "size": "20G"},
        ]
        ranked, _ = mf.rank_items(items)
        self.assertIn("2160p", ranked[0]["title"])

    def test_dolby_still_beats_resolution(self):
        items = [
            {"title": "X.2026.2160p.WEB-DL.H265-GRP", "size": "20G"},
            {"title": "X.2026.1080p.WEB-DL.DV.Atmos-GRP", "size": "8G"},
        ]
        ranked, _ = mf.rank_items(items)
        self.assertTrue(ranked[0]["dv"] and ranked[0]["atmos"])

    def test_unknown_resolution_below_720p(self):
        items = [
            {"title": "某某电影 高清版 国语中字", "size": "4G"},
            {"title": "Movie.2026.720p.WEBRip.x264", "size": "2G"},
        ]
        ranked, _ = mf.rank_items(items)
        self.assertIn("720p", ranked[0]["title"])
        self.assertEqual(ranked[1]["res"], "RES?")

    def test_parse_res_rank(self):
        self.assertEqual(mf.parse_res_rank("A.2160p.BluRay"), 0)
        self.assertEqual(mf.parse_res_rank("A.4K.WEB-DL"), 0)
        self.assertEqual(mf.parse_res_rank("A.1080p.WEBRip"), 1)
        self.assertEqual(mf.parse_res_rank("A.720p.HDTV"), 2)
        self.assertEqual(mf.parse_res_rank("A.高清版 国语中字"), mf.RES_UNKNOWN)
        self.assertGreater(mf.RES_UNKNOWN, 2)

    def test_unknown_quality_is_other_and_flagged(self):
        ranked, unplayable = mf.rank_items([{"title": "某某电影 高清版 国语中字", "size": "2G"}])
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["tier"], "其他")
        self.assertFalse(ranked[0]["quality_guess"])
        self.assertEqual(unplayable, [])

    def test_webdl_spellings(self):
        for title, tier in (
            ("A.2020.WEBDL.1080p", "WEB-DL"),
            ("A.2020.WEB.DL.1080p", "WEB-DL"),
            ("A.2020.WEB-RIP.1080p", "WEBRip"),
            ("A.2020.BluRay.1080p", "BluRay"),
            ("A.2020.remux.1080p", "Remux"),
        ):
            got, guess = mf.parse_tier(title)
            self.assertEqual(got, tier, title)
            self.assertTrue(guess)


class SubcheckTests(unittest.TestCase):
    def test_gb18030_conversion_and_mainland_beats_tw(self):
        srt_ml = (
            "1\n00:02:00,000 --> 00:02:03,000\n这是什么计划\n\n"
            "2\n00:05:00,000 --> 00:05:03,000\n源代码在这里\n\n"
            "3\n00:10:00,000 --> 00:10:03,000\n可以治愈\n"
        )
        srt_tw = (
            "1\n00:02:00,100 --> 00:02:03,100\n这是什麽计画\n\n"
            "2\n00:05:00,000 --> 00:05:03,000\n原始码在這裡\n\n"
            "3\n00:10:00,200 --> 00:10:03,200\n可以治癒\n"
        )
        with tempfile.TemporaryDirectory() as td:
            p1 = os.path.join(td, "a_tw.srt")
            p2 = os.path.join(td, "b_ml.srt")
            with open(p1, "wb") as fh:
                fh.write(srt_tw.encode("utf-8"))
            with open(p2, "wb") as fh:
                fh.write(srt_ml.encode("gb18030"))
            report = mf.run_subcheck([p1, p2], to_utf8_dir=os.path.join(td, "out"))
            self.assertEqual(report["recommended"], "b_ml.srt")
            self.assertEqual(report["files"][1]["encoding"], "gb18030")
            self.assertTrue(report["files"][1]["needs_utf8"])
            self.assertEqual(report["comparisons"][0]["verdict"], "same_cut")
            out_file = report["files"][1]["utf8_out"]
            self.assertTrue(os.path.isfile(out_file))
            self.assertIn("源代码", open(out_file, encoding="utf-8").read())

    def test_timeline_fixed_offset_and_drift(self):
        a = [120.0, 300.0, 600.0, 900.0, 1200.0]
        b_fixed = [x + 5.0 for x in a]
        b_drift = [120.0, 310.0, 630.0, 960.0, 1300.0]
        self.assertEqual(mf.compare_timelines(a, b_fixed)["verdict"], "fixed_offset")
        self.assertEqual(mf.compare_timelines(a, b_drift)["verdict"], "drift_or_diff_cut")


class SearchAndDoctorTests(unittest.TestCase):
    def test_pansou_forces_src_tg_and_limits(self):
        seen_payload = {}

        def fake_post(url, payload, timeout=90):
            seen_payload.update(payload)
            body = {
                "data": {
                    "merged_by_type": {
                        "quark": [
                            {"url": "https://pan.quark.cn/s/aaa111", "note": "资源1", "source": "tg:ch1"},
                            {"url": "https://pan.quark.cn/s/bbb222", "note": "资源2", "source": "tg:ch2"},
                        ]
                    }
                }
            }
            return 200, json.dumps(body, ensure_ascii=False)

        items = mf.search_pansou("测试", clouds=("quark",), limit=1, fetch_fn=fake_post)
        self.assertEqual(seen_payload["src"], "tg")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://pan.quark.cn/s/aaa111")

    def test_bt_extracts_magnet(self):
        def fake_get(url, timeout=15):
            if "search=" in url:
                return 200, '<a href="/torrent/12345/Dune-2021-2160p">Dune</a>'
            return 200, (
                "<h1>Dune.2021.2160p</h1>"
                "<span>Total Size:</span> 17.5 GB"
                '<a href="magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567">dl</a>'
            )

        items = mf.search_bt("Dune", limit=3, get_fn=fake_get)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["size"], "17.5 GB")
        self.assertTrue(items[0]["magnet"].startswith("magnet:?xt=urn:btih:"))

    def test_doctor_with_mock_net(self):
        rep = mf.run_doctor(check_net=True, net_fn=lambda url, timeout=8: (200, "ok"))
        self.assertTrue(any(c["name"] == "python3" and c["ok"] for c in rep["checks"]))
        self.assertEqual(len(rep["net"]), 5)
        self.assertTrue(all(n["ok"] for n in rep["net"]))


class Helpers(unittest.TestCase):
    def test_parse_hash_accepts_url_hash_and_pwd(self):
        self.assertEqual(mf.parse_hash("https://pan.quark.cn/s/abc123"), "abc123")
        self.assertEqual(mf.parse_hash("abc123"), "abc123")
        self.assertEqual(mf.parse_hash("https://pan.quark.cn/s/abc123?pwd=xyz"), "abc123")
        self.assertEqual(mf.parse_passcode("https://pan.quark.cn/s/abc123?pwd=xyz"), "xyz")
        self.assertIsNone(mf.parse_hash(""))

    def test_parse_size(self):
        self.assertEqual(mf.parse_size(11638567), 11638567)
        self.assertEqual(mf.parse_size("58.02G"), int(58.02 * 1024 ** 3))
        self.assertIsNone(mf.parse_size(None))


if __name__ == "__main__":
    suite = unittest.TestLoader().loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = result.testsRun - len(result.failures) - len(result.errors)
    if result.wasSuccessful():
        print("%d passed" % result.testsRun)
    else:
        print("%d passed, %d failed" % (passed, len(result.failures) + len(result.errors)))
    sys.exit(0 if result.wasSuccessful() else 1)
