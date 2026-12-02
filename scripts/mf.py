#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""movie-finder 的机械活：夸克验活 + 画质排序 + 环境自检 + 字幕比对 + PanSou/BT 检索。

只用 Python 标准库（urllib / json / argparse / re / subprocess / bisect / importlib）。

    python3 scripts/mf.py verify <链接或hash> [更多…] [--token-only] [--json]
    python3 scripts/mf.py rank [候选.json] [--json]           # 不给文件就读 stdin
    python3 scripts/mf.py doctor [--net] [--json]             # 检查本机依赖与可选站点连通性
    python3 scripts/mf.py subcheck <字幕1> [字幕2…] [--to-utf8 [目录]] [--json]
    python3 scripts/mf.py pansou <关键词> [--cloud quark] [--limit 15] [--json]
    python3 scripts/mf.py bt <关键词> [--limit 5] [--json]

环境变量：
    MF_QUARK_CLI   夸克官方 quark-drive.cjs 路径（默认 ~/.hermes/skills/quarkclouddrive/scripts/quark-drive.cjs）
    MF_PANSOU_URL  PanSou 实例根地址（默认 https://so.252035.xyz）

验活判定：alive / dead / half_dead / token_ok / unknown。
硬红线：拿不到 share_info 关键字段或翻目录失败时只输出 unknown 并写原因，绝不猜成 alive / half_dead / dead。
"""

import argparse
import bisect
import html as html_lib
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

TOKEN_URL = "https://drive-h.quark.cn/1/clouddrive/share/sharepage/token?pr=ucpro&fr=pc"
DEFAULT_QUARK_CLI = os.path.expanduser("~/.hermes/skills/quarkclouddrive/scripts/quark-drive.cjs")
QUARK_CLI = os.environ.get("MF_QUARK_CLI", DEFAULT_QUARK_CLI)
DEFAULT_PANSOU_URL = "https://so.252035.xyz"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

# 41006 分享不存在；41031 分享者已被封禁（这个人的所有分享都死了）
DEAD_CODES = {41006: "分享不存在", 41031: "分享者已被封禁"}

VIDEO_EXT = (".mkv", ".mp4", ".avi", ".ts", ".m2ts", ".mov", ".wmv", ".flv", ".rmvb")
SIDE_EXT = (".ass", ".srt", ".ssa", ".vtt", ".sup", ".jpg", ".jpeg", ".png", ".webp", ".nfo", ".txt")


# ---------------------------------------------------------------- 通用小工具

def parse_hash(target):
    """从链接或裸 hash 里取 pwd_id；取不到返回 None。"""
    t = (target or "").strip()
    if not t:
        return None
    m = re.search(r"/s/([0-9A-Za-z]+)", t)
    if m:
        return m.group(1)
    if re.fullmatch(r"[0-9A-Za-z]{4,}", t):
        return t
    return None


def parse_passcode(target):
    """链接带 ?pwd=xxxx 时取提取码，没有就返回空串。"""
    m = re.search(r"[?&]pwd=([0-9A-Za-z]+)", target or "")
    return m.group(1) if m else ""


def human_size(n):
    if n is None:
        return "-"
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "-"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0
    return "-"


def display_width(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def pad(s, width):
    s = str(s)
    return s + " " * max(0, width - display_width(s))


def cut(s, width):
    s = str(s)
    if display_width(s) <= width:
        return s
    out = ""
    for c in s:
        if display_width(out + c) > width - 1:
            break
        out += c
    return out + "…"


# ---------------------------------------------------------------- HTTP 工具

def _http_post_json(url, payload, timeout=20):
    """返回 (http_status, body_text)。网络异常向上抛，由调用方转 unknown / 错误。"""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": UA},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def _http_get_text(url, timeout=15):
    """返回 (http_status, body_text)。"""
    req = urllib.request.Request(url, headers={"User-Agent": UA}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


# ---------------------------------------------------------------- 第二层：官方 CLI

def _run_cli(args, timeout=60):
    """跑 quark-drive.cjs，返回 (payload, error)。"""
    cli_path = os.environ.get("MF_QUARK_CLI", QUARK_CLI)
    node = shutil.which("node")
    if not node:
        return None, "node 未安装"
    if not os.path.isfile(cli_path):
        return None, "找不到 quark-drive.cjs: %s（可用 MF_QUARK_CLI 指定路径或加 --token-only）" % cli_path
    session_id = "%d-%06d" % (int(time.time()), random.randint(0, 999999))
    cmd = [node, cli_path] + list(args) + [
        "--session-input", "验活",
        "--session-id", session_id,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "CLI 超时（%ss）" % timeout
    except OSError as exc:
        return None, "CLI 启动失败: %s" % exc
    raw = (proc.stdout or "").strip()
    if not raw:
        return None, "CLI 无输出: %s" % ((proc.stderr or "").strip()[:200] or "empty")
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        return None, "CLI 输出不是 JSON: %s" % raw[:200]
    try:
        return json.loads(raw[start:end + 1]), None
    except ValueError as exc:
        return None, "CLI 输出 JSON 解析失败: %s" % exc


def _cli_share_detail(hash_, pdir_fid=None):
    """官方 CLI 读分享信息；pdir_fid 给了就翻该目录。返回 (payload, error)。"""
    args = ["share-detail", "--url", "https://pan.quark.cn/s/%s" % hash_]
    if pdir_fid:
        args += ["--pdir-fid", str(pdir_fid), "--size", "50"]
    return _run_cli(args)


def _invoke_cli(cli_fn, hash_, pdir_fid=None):
    """调注入的 cli_fn，统一成 (payload, error) 二元组。"""
    out = cli_fn(hash_, pdir_fid)
    if isinstance(out, tuple) and len(out) == 2:
        return out
    return out, (None if out is not None else "CLI 不可用")


# ---------------------------------------------------------------- 验活

def _entry_name(entry):
    return entry.get("filename") or entry.get("file_name") or ""


def _entry_is_dir(entry):
    if entry.get("dir") is True:
        return True
    return str(entry.get("file_type", "")) == "0"


def _ext(name):
    name = name.lower()
    for ext in VIDEO_EXT + SIDE_EXT:
        if name.endswith(ext):
            return ext
    return os.path.splitext(name)[1].lower()


def _list_share_files(hash_, first_fid, cli_fn, depth=1):
    """翻分享目录，返回 (files, error)；files 里每项是 dict。"""
    payload, err = _invoke_cli(cli_fn, hash_, first_fid)
    if payload is None:
        return None, err or "CLI 不可用"
    if payload.get("code") not in (0, None):
        return None, "share-detail code=%s %s" % (payload.get("code"), payload.get("msg") or "")
    data = payload.get("data") or {}
    files = data.get("files")
    if files is None:
        files = data.get("list")
    if not isinstance(files, list):
        return None, "share-detail 没有返回文件列表"
    out = list(files)
    if depth > 0:
        dirs = [f for f in files if _entry_is_dir(f)][:5]
        for d in dirs:
            sub, _ = _list_share_files(hash_, d.get("fid"), cli_fn, depth - 1)
            if sub:
                out.extend(sub)
    return out, None


def verify_one(target, fetch_fn=None, cli_fn=None, token_only=False):
    """验一条分享，返回结构化 dict。"""
    fetch_fn = fetch_fn or _http_post_json
    cli_fn = cli_fn or _cli_share_detail

    result = {
        "target": target,
        "hash": None,
        "status": "unknown",
        "title": None,
        "size": None,
        "size_human": "-",
        "file_num": None,
        "all_file_num": None,
        "file_only_num": None,
        "partial_violation": None,
        "violation_cnt": None,
        "code": None,
        "message": None,
        "note": "",
    }

    hash_ = parse_hash(target)
    if not hash_:
        result["note"] = "无法从输入里解析出夸克 hash"
        return result
    result["hash"] = hash_

    # ---- 第一层：token（免登录） ----
    try:
        http_status, body_text = fetch_fn(
            TOKEN_URL, {"pwd_id": hash_, "passcode": parse_passcode(target)}
        )
    except Exception as exc:
        result["note"] = "token 接口请求失败：%s" % exc
        return result

    try:
        body = json.loads(body_text)
    except (TypeError, ValueError):
        result["note"] = "token 接口返回不是 JSON（HTTP %s）" % http_status
        return result
    if not isinstance(body, dict):
        result["note"] = "token 接口返回结构不认识（HTTP %s）" % http_status
        return result

    code = body.get("code")
    data = body.get("data")
    has_stoken = isinstance(data, dict) and bool(data.get("stoken"))

    if code in DEAD_CODES:
        result.update(status="dead", code=code, message=body.get("message"))
        result["note"] = "token 层 code=%s %s" % (code, DEAD_CODES[code])
        return result
    if not (http_status == 200 and code == 0 and has_stoken):
        result.update(code=code, message=body.get("message"))
        result["note"] = "token 层返回不认识的结果（HTTP %s, code %s, message %s）" % (
            http_status, code, body.get("message"),
        )
        return result

    result["title"] = data.get("title")
    result["code"] = code
    result["message"] = body.get("message")

    if token_only:
        result["status"] = "token_ok"
        result["note"] = "token 层存活（--token-only 未查版权清理，不能等同于 alive）"
        return result

    # ---- 第二层：官方 CLI 读 share_info ----
    payload, err = _invoke_cli(cli_fn, hash_)
    if payload is None:
        result["note"] = "token 层 code=0 但无法确认内容：%s（未判 alive）" % (err or "CLI 不可用")
        return result

    if payload.get("code") not in (0, None):
        pcode = payload.get("code")
        if pcode in DEAD_CODES:
            result.update(status="dead", code=pcode, message=payload.get("msg"))
            result["note"] = "share-detail code=%s %s" % (pcode, DEAD_CODES[pcode])
            return result
        result["note"] = "share-detail 返回 code=%s %s" % (pcode, payload.get("msg") or "")
        return result

    info = (payload.get("data") or {}).get("share_info")
    if not isinstance(info, dict):
        result["note"] = "share-detail 里没有 data.share_info"
        return result

    missing = [k for k in ("size", "partial_violation", "violation_cnt") if k not in info]
    if missing:
        result["note"] = "share_info 缺少字段：%s" % ", ".join(missing)
        return result

    result.update(
        title=info.get("title") or result["title"],
        size=info.get("size"),
        size_human=human_size(info.get("size")),
        file_num=info.get("file_num"),
        all_file_num=info.get("all_file_num"),
        file_only_num=info.get("file_only_num"),
        partial_violation=bool(info.get("partial_violation")),
        violation_cnt=info.get("violation_cnt"),
    )

    violation = bool(info.get("partial_violation")) or int(info.get("violation_cnt") or 0) >= 1
    all_num, only_num = info.get("all_file_num"), info.get("file_only_num")
    counts_differ = (
        isinstance(all_num, int) and isinstance(only_num, int) and all_num != only_num
    )

    if not violation:
        result["status"] = "alive"
        if counts_differ:
            result["note"] = "文件数 %s→%s，无违规记录（数字不等 ≠ 被清理）" % (
                all_num, only_num,
            )
        else:
            result["note"] = "无违规记录"
        return result

    # 有违规记录：必须翻文件列表核实才能叫 half_dead；翻目录失败遵守红线输出 unknown
    files, list_err = _list_share_files(hash_, info.get("first_fid"), cli_fn)
    if files is None:
        result["status"] = "unknown"
        result["note"] = "有违规记录（violation_cnt=%s），但翻目录失败无法确认正片是否还在：%s" % (
            info.get("violation_cnt"), list_err,
        )
        return result

    names = [_entry_name(f) for f in files if not _entry_is_dir(f)]
    videos = [n for n in names if _ext(n) in VIDEO_EXT]
    side = [n for n in names if _ext(n) in SIDE_EXT]

    if videos:
        result["status"] = "alive"
        result["note"] = "有违规记录，但目录里仍有 %d 个视频文件" % len(videos)
    elif side:
        result["status"] = "half_dead"
        result["note"] = "仅剩字幕/图片（%d 个），没有任何视频文件" % len(side)
    else:
        result["status"] = "unknown"
        result["note"] = "有违规记录，但目录为空/只有子目录，无法确认"

    return result


def verify_many(targets, fetch_fn=None, cli_fn=None, token_only=False):
    return [verify_one(t, fetch_fn=fetch_fn, cli_fn=cli_fn, token_only=token_only) for t in targets]


def format_verify_table(results):
    head = "%-14s %-10s %-9s %-26s %s" % ("HASH", "STATUS", "SIZE", "TITLE", "NOTE")
    lines = [head]
    for r in results:
        note = r.get("note") or ""
        if r.get("code") not in (None, 0) and str(r["code"]) not in note:
            note = ("code %s %s" % (r["code"], note)).strip()
        lines.append(
            "%s %s %s %s %s"
            % (
                pad(r.get("hash") or "-", 14),
                pad(r.get("status") or "-", 10),
                pad(r.get("size_human") or "-", 9),
                pad(cut(r.get("title") or "-", 26), 26),
                note,
            )
        )
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    lines.append("")
    lines.append(
        "共 %d 条：%s"
        % (
            len(results),
            "，".join(
                "%s %d" % (k, counts[k])
                for k in ("alive", "token_ok", "dead", "half_dead", "unknown")
                if k in counts
            )
            or "无",
        )
    )
    return "\n".join(lines)


# ---------------------------------------------------------------- 排序

TAG_RULES = {
    "dv": re.compile(r"(?<![A-Za-z])(DV|DoVi)(?![A-Za-z])|dolby[.\s\-_]?vision", re.I),
    "atmos": re.compile(r"(?<![A-Za-z])atmos(?![A-Za-z])", re.I),
    "hdr": re.compile(r"(?<![A-Za-z])HDR10\+?|(?<![A-Za-z])HDR(?![A-Za-z])", re.I),
}

TIER_RULES = [
    ("Remux", re.compile(r"(?<![A-Za-z])remux(?![A-Za-z])", re.I)),
    ("BluRay", re.compile(r"blu-?ray", re.I)),
    ("WEB-DL", re.compile(r"(?<![A-Za-z])web[.\s\-_]?dl(?![A-Za-z])", re.I)),
    ("WEBRip", re.compile(r"(?<![A-Za-z])web[.\s\-_]?rip(?![A-Za-z])", re.I)),
    ("HDTV", re.compile(r"(?<![A-Za-z])hdtv(?![A-Za-z])|录制|电视录制", re.I)),
]

TIER_ORDER = {"Remux": 0, "BluRay": 1, "WEB-DL": 2, "WEBRip": 3, "HDTV": 4, "其他": 5}

# 分辨率档：未标分辨率排在 720p 之后，避免「某某电影 高清版」冒充 1080p 压过明确 720p
RES_RULES = [
    (0, "2160p", re.compile(r"(?<![A-Za-z])(2160p|4K|UHD)(?![A-Za-z])", re.I)),
    (1, "1080p", re.compile(r"(?<![A-Za-z])1080p(?![A-Za-z])", re.I)),
    (2, "720p", re.compile(r"(?<![A-Za-z])720p(?![A-Za-z])", re.I)),
    (4, "480p", re.compile(r"(?<![A-Za-z])(480p|576p)(?![A-Za-z])", re.I)),
]
RES_UNKNOWN = 3

DISC_IMG_RE = re.compile(r"(?<![A-Za-z])(ISO|BDMV)(?![A-Za-z])", re.I)
UNPLAYABLE_RE = re.compile(r"(?<![A-Za-z])(ISO|BDMV)(?![A-Za-z])|蓝光原盘", re.I)


def parse_res_rank(title):
    """返回分辨率档位：2160p/4K=0、1080p=1、720p=2、未标=3、480p=4。"""
    for rank, _, rule in RES_RULES:
        if rule.search(title):
            return rank
    return RES_UNKNOWN


def parse_res_label(title):
    for _, label, rule in RES_RULES:
        if rule.search(title):
            return label
    return "RES?"


def parse_tier(title):
    """从标题解析档位，返回 (tier, quality_guess)。解析不出就是「其他」+ False。"""
    for tier, pattern in TIER_RULES:
        if pattern.search(title):
            return tier, True
    return "其他", False


def parse_size(value):
    """把 12345 / '58.02G' / '2.79 GB' 统一成字节数（解析不了就 None）。"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([KMGTP]?)(?:i?B)?", str(value), re.I)
    if not m:
        return None
    num = float(m.group(1))
    unit = m.group(2).upper()
    factor = {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4, "P": 1024 ** 5}
    return int(num * factor.get(unit, 1))


def rank_warnings(ranked):
    """检测排序里的典型陷阱（如流媒体 DV 压过碟版 Remux）。"""
    warnings = []
    if not ranked:
        return warnings
    top = ranked[0]
    has_remux = any(e["tier"] == "Remux" for e in ranked[1:])
    if top["dv"] and top["tier"] in ("WEB-DL", "WEBRip") and has_remux:
        warnings.append(
            "注意 DV 标签陷阱：当前第 1 名（%s）凭 DV 排在 Remux 之前；"
            "请核对实碟是否有 DV（如诺兰部分影片实碟无 DV），避免流媒体假 DV 压过碟版 Remux。"
            % top["tier"]
        )
    return warnings


def rank_items(items):
    """返回 (ranked, unplayable)。items 里每项至少要有 title。"""
    ranked, unplayable = [], []
    for raw in items:
        if isinstance(raw, str):
            raw = {"title": raw}
        if not isinstance(raw, dict):
            raise ValueError("候选条目必须是对象或字符串：%r" % (raw,))
        title = (raw.get("title") or "").strip()
        if not title:
            raise ValueError("候选条目缺 title：%r" % (raw,))

        size_bytes = parse_size(raw.get("size"))
        entry = {
            "title": title,
            "tier": None,
            "res": parse_res_label(title),
            "quality_guess": False,
            "dv": bool(TAG_RULES["dv"].search(title)),
            "atmos": bool(TAG_RULES["atmos"].search(title)),
            "hdr": bool(TAG_RULES["hdr"].search(title)),
            "size": size_bytes,
            "size_human": human_size(size_bytes),
            "rank": None,
        }

        # 带 Remux 且不含 ISO/BDMV 的「4K蓝光原盘REMUX」可直看，不误杀进 unplayable
        is_remux = bool(TIER_RULES[0][1].search(title))
        has_disc_img = bool(DISC_IMG_RE.search(title))
        if UNPLAYABLE_RE.search(title) and (has_disc_img or not is_remux):
            entry["tier"] = "ISO/BDMV"
            entry["quality_guess"] = True
            unplayable.append(entry)
            continue

        entry["tier"], entry["quality_guess"] = parse_tier(title)
        ranked.append(entry)

    def sort_key(e):
        dolby = 0 if (e["dv"] and e["atmos"]) else (1 if e["dv"] else (2 if e["atmos"] else 3))
        return (
            dolby,
            parse_res_rank(e["title"]),
            TIER_ORDER.get(e["tier"], 9),
            -1 if e["hdr"] else 0,
            -(e["size"] or 0),
        )

    ranked.sort(key=sort_key)
    for i, e in enumerate(ranked, 1):
        e["rank"] = i
    return ranked, unplayable


def format_rank_table(ranked, unplayable):
    lines = [
        "%s %s %s %s %s %s"
        % (pad("#", 4), pad("RES", 6), pad("TIER", 8), pad("SIZE", 10), pad("TAGS", 12), "TITLE"),
    ]
    for e in ranked:
        tags = "/".join(
            t for t in (
                "DV" if e["dv"] else "",
                "Atmos" if e["atmos"] else "",
                "HDR" if e["hdr"] else "",
            ) if t
        ) or "-"
        tier_label = e["tier"] + ("" if e["quality_guess"] else "?")
        lines.append(
            "%s %s %s %s %s %s"
            % (
                pad(e["rank"], 4),
                pad(e.get("res") or "RES?", 6),
                pad(tier_label, 8),
                pad(e["size_human"], 10),
                pad(tags, 12),
                e["title"],
            )
        )
    if unplayable:
        lines.append("")
        lines.append("不可直看（ISO / BDMV / 蓝光原盘，夸克解析不了）：")
        for e in unplayable:
            lines.append("  - %s" % e["title"])
    for w in rank_warnings(ranked):
        lines.append("")
        lines.append("⚠ " + w)
    lines.append("")
    lines.append("可排 %d 条，不可直看 %d 条" % (len(ranked), len(unplayable)))
    return "\n".join(lines)


def load_items(path):
    if path:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    else:
        text = sys.stdin.read()
        if not text.strip():
            raise ValueError("stdin 没有内容，也没有给 JSON 文件")
        data = json.loads(text)
    if isinstance(data, dict):
        for key in ("items", "candidates", "results", "data"):
            if isinstance(data.get(key), list):
                return data[key]
        raise ValueError("JSON 对象里找不到 items / candidates / results / data 列表")
    if isinstance(data, list):
        return data
    raise ValueError("候选清单必须是 JSON 数组或含数组的对象")


# ---------------------------------------------------------------- 环境自检 doctor

def run_doctor(check_net=False, net_fn=None):
    """检查本机工具、Python 可选包、夸克 CLI 和可选站点连通性。"""
    cli_path = os.environ.get("MF_QUARK_CLI", QUARK_CLI)
    pansou_url = os.environ.get("MF_PANSOU_URL", DEFAULT_PANSOU_URL).rstrip("/")

    extractors = [c for c in ("bsdtar", "unrar", "7z") if shutil.which(c)]
    checks = [
        {"name": "python3", "ok": True, "required": True, "detail": sys.version.split()[0]},
        {"name": "curl", "ok": bool(shutil.which("curl")), "required": True, "detail": shutil.which("curl") or "未安装"},
        {
            "name": "extractor (bsdtar/unrar/7z)",
            "ok": bool(extractors),
            "required": True,
            "detail": ", ".join(extractors) if extractors else "均未安装（Linux 装 libarchive-tools）",
        },
        {
            "name": "node",
            "ok": bool(shutil.which("node")),
            "required": False,
            "detail": shutil.which("node") or "未安装（仅夸克 CLI 验活/转存需要）",
        },
        {
            "name": "quark-drive.cjs",
            "ok": os.path.isfile(cli_path),
            "required": False,
            "detail": cli_path if os.path.isfile(cli_path) else ("未找到：%s（无此文件时 verify 请加 --token-only）" % cli_path),
        },
        {
            "name": "Pillow (PIL)",
            "ok": importlib.util.find_spec("PIL") is not None,
            "required": False,
            "detail": "已安装" if importlib.util.find_spec("PIL") else "未安装（读字幕站验证码需 pip install pillow）",
        },
        {
            "name": "zhconv",
            "ok": importlib.util.find_spec("zhconv") is not None,
            "required": False,
            "detail": "已安装" if importlib.util.find_spec("zhconv") else "未安装（assrt 繁转简需 pip install zhconv）",
        },
        {
            "name": "MF_PANSOU_URL",
            "ok": True,
            "required": False,
            "detail": pansou_url + ("（自定义）" if os.environ.get("MF_PANSOU_URL") else "（默认公开实例）"),
        },
    ]

    net_checks = []
    if check_net:
        getter = net_fn or _http_get_text
        targets = [
            ("showpaw", "https://www.showpaw.xyz/"),
            ("kkpans", "https://www.kkpans.com/"),
            ("zimuku", "https://zimuku.org/"),
            ("assrt", "https://assrt.net/"),
            ("pansou", pansou_url + "/"),
        ]
        for name, url in targets:
            try:
                status, _ = getter(url, timeout=8)
                net_checks.append({"name": name, "url": url, "ok": status < 500, "detail": "HTTP %s" % status})
            except Exception as exc:
                net_checks.append({"name": name, "url": url, "ok": False, "detail": str(exc)})

    return {"checks": checks, "net": net_checks}


def format_doctor(report):
    lines = ["环境自检："]
    for c in report["checks"]:
        mark = "OK  " if c["ok"] else ("FAIL" if c["required"] else "WARN")
        lines.append("  [%s] %s  %s" % (mark, pad(c["name"], 28), c["detail"]))
    if report["net"]:
        lines.append("")
        lines.append("站点连通性：")
        for n in report["net"]:
            mark = "OK  " if n["ok"] else "WARN"
            lines.append("  [%s] %s  %s (%s)" % (mark, pad(n["name"], 12), n["detail"], n["url"]))
    return "\n".join(lines)


# ---------------------------------------------------------------- 字幕质量检查 subcheck

SRT_TS_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->")
ASS_TS_RE = re.compile(r"^Dialogue:\s*[^,]*,(\d+):(\d{2}):(\d{2})\.(\d{2}),", re.M)

MAINLAND_WORDS = ("什么", "计划", "源代码", "治愈", "哪里", "这里")
TW_CONVERTED_WORDS = ("什麽", "计画", "原始码", "裡", "治癒", "哪裡", "這裡")
TRAD_MARKERS = ("給", "謝", "這", "說", "個", "們", "為", "點")
SAMPLE_POINTS = (120, 300, 600, 900, 1200, 1800, 2400, 3000, 3400)


def decode_subtitle_bytes(raw):
    """按 utf-8-sig → utf-8 → gb18030 → big5 依次解码，返回 (text, encoding)。"""
    for enc in ("utf-8-sig", "utf-8", "gb18030", "big5"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "unknown(utf-8-replace)"


def extract_timestamps(text):
    """提取所有起始时间（秒，升序），支持 SRT 与 ASS。"""
    times = []
    for h, m, s, ms in SRT_TS_RE.findall(text):
        times.append(int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0)
    if not times:
        for h, m, s, cs in ASS_TS_RE.findall(text):
            times.append(int(h) * 3600 + int(m) * 60 + int(s) + int(cs) / 100.0)
    times.sort()
    return times


def _fmt_sec(sec):
    if sec is None:
        return "-"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return "%02d:%02d:%02d" % (h, m, s)


def analyze_subtitle(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    text, enc = decode_subtitle_bytes(raw)
    ts = extract_timestamps(text)
    ml_hits = {w: text.count(w) for w in MAINLAND_WORDS if text.count(w) > 0}
    tw_hits = {w: text.count(w) for w in TW_CONVERTED_WORDS if text.count(w) > 0}
    trad_count = sum(text.count(c) for c in TRAD_MARKERS)

    ml_total = sum(ml_hits.values())
    tw_total = sum(tw_hits.values())
    if trad_count >= 10:
        style = "traditional"
    elif tw_total > ml_total and tw_total >= 2:
        style = "tw_converted"
    elif ml_total > 0:
        style = "mainland"
    else:
        style = "neutral"

    return {
        "path": path,
        "name": os.path.basename(path),
        "encoding": enc,
        "needs_utf8": enc not in ("utf-8", "utf-8-sig"),
        "lines": len(ts),
        "first_ts": _fmt_sec(ts[0]) if ts else "-",
        "last_ts": _fmt_sec(ts[-1]) if ts else "-",
        "style": style,
        "mainland_hits": ml_hits,
        "tw_hits": tw_hits,
        "trad_count": trad_count,
        "_timestamps": ts,
        "_text": text,
    }


def compare_timelines(ts_a, ts_b):
    """按固定时间点抽样比对两份字幕时间轴，绝不按序号对齐。"""
    if not ts_a or not ts_b:
        return {"verdict": "insufficient_timestamps", "samples": []}
    max_t = min(ts_a[-1], ts_b[-1])
    points = [p for p in SAMPLE_POINTS if p < max_t]
    if not points:
        points = [max_t * r for r in (0.2, 0.5, 0.8)]

    samples = []
    diffs = []
    for p in points:
        ia = bisect.bisect_left(ts_a, p)
        cands_a = [i for i in (ia - 1, ia) if 0 <= i < len(ts_a)]
        ta = min((ts_a[i] for i in cands_a), key=lambda x: abs(x - p))

        ib = bisect.bisect_left(ts_b, ta)
        cands_b = [j for j in (ib - 1, ib, ib + 1) if 0 <= j < len(ts_b)]
        tb = min((ts_b[j] for j in cands_b), key=lambda x: abs(x - ta))

        diff = round(tb - ta, 2)
        diffs.append(diff)
        samples.append({"at": _fmt_sec(p), "a": round(ta, 1), "b": round(tb, 1), "diff_s": diff})

    max_abs = max(abs(d) for d in diffs)
    spread = max(diffs) - min(diffs)
    if max_abs <= 1.5:
        verdict = "same_cut"
    elif spread <= 2.0:
        verdict = "fixed_offset"
    else:
        verdict = "drift_or_diff_cut"
    return {"verdict": verdict, "max_abs_diff_s": round(max_abs, 2), "spread_s": round(spread, 2), "samples": samples}


def run_subcheck(paths, to_utf8_dir=None):
    items = [analyze_subtitle(p) for p in paths]
    if to_utf8_dir is not None:
        for it in items:
            if to_utf8_dir:
                os.makedirs(to_utf8_dir, exist_ok=True)
                out_path = os.path.join(to_utf8_dir, os.path.basename(it["path"]))
            else:
                base, ext = os.path.splitext(it["path"])
                out_path = base + ".utf8" + ext
            with open(out_path, "w", encoding="utf-8") as fh:
                fh.write(it["_text"])
            it["utf8_out"] = out_path

    comparisons = []
    if len(items) >= 2:
        base = items[0]
        for other in items[1:]:
            cmp_res = compare_timelines(base["_timestamps"], other["_timestamps"])
            cmp_res["base"] = base["name"]
            cmp_res["target"] = other["name"]
            comparisons.append(cmp_res)

    style_rank = {"mainland": 0, "neutral": 1, "tw_converted": 2, "traditional": 3}
    best = min(items, key=lambda x: (style_rank.get(x["style"], 9), -x["lines"]))
    public_items = [{k: v for k, v in it.items() if not k.startswith("_")} for it in items]
    return {
        "files": public_items,
        "comparisons": comparisons,
        "recommended": best["name"],
        "reason": "用语=%s，编码=%s，条数=%d" % (best["style"], best["encoding"], best["lines"]),
    }


def format_subcheck(report):
    lines = ["字幕检查："]
    for f in report["files"]:
        note = []
        if f["needs_utf8"]:
            note.append("需转UTF-8")
        if f["tw_hits"]:
            note.append("繁转简词:" + "/".join(f["tw_hits"].keys()))
        if f["trad_count"] >= 10:
            note.append("含繁体(%d)" % f["trad_count"])
        if f.get("utf8_out"):
            note.append("已写:" + f["utf8_out"])
        lines.append(
            "  - %s | %s | %d条 (%s~%s) | %s%s"
            % (
                f["name"], f["encoding"], f["lines"], f["first_ts"], f["last_ts"], f["style"],
                (" | " + "，".join(note)) if note else "",
            )
        )
    for c in report["comparisons"]:
        lines.append(
            "时间轴比对（%s vs %s）：%s（最大差 %ss，波动 %ss）"
            % (c["base"], c["target"], c["verdict"], c.get("max_abs_diff_s", "-"), c.get("spread_s", "-"))
        )
    lines.append("推荐：%s（%s）" % (report["recommended"], report["reason"]))
    return "\n".join(lines)


# ---------------------------------------------------------------- PanSou 搜索

def search_pansou(keyword, clouds=("quark",), limit=15, timeout=90, base_url=None, fetch_fn=None):
    """查 PanSou（强制 src=tg），返回精简后的条目列表，避免原始大 JSON 烧 token。"""
    url = (base_url or os.environ.get("MF_PANSOU_URL") or DEFAULT_PANSOU_URL).rstrip("/") + "/api/search"
    payload = {"kw": keyword, "cloud_types": list(clouds), "src": "tg", "res": "merge"}
    fetcher = fetch_fn or _http_post_json
    status, text = fetcher(url, payload, timeout=timeout)
    if status != 200:
        raise RuntimeError("PanSou HTTP %s: %s" % (status, text[:200]))
    body = json.loads(text)
    merged = (body.get("data") or {}).get("merged_by_type") or {}
    out = []
    for ctype in clouds:
        for item in merged.get(ctype) or []:
            out.append({
                "cloud": ctype,
                "url": item.get("url") or "",
                "password": item.get("password") or "",
                "note": (item.get("note") or "").strip(),
                "datetime": item.get("datetime") or "",
                "source": item.get("source") or "",
            })
            if len(out) >= limit:
                return out
    return out


def format_pansou(items):
    if not items:
        return "PanSou 返回 0 条（若超时不等于没有，请适当增大 --timeout 重试）。"
    lines = ["%s %s %s %s" % (pad("CLOUD", 7), pad("SOURCE", 18), pad("TITLE", 36), "URL")]
    for it in items:
        pwd = (" [码:%s]" % it["password"]) if it["password"] else ""
        lines.append(
            "%s %s %s %s%s"
            % (pad(it["cloud"], 7), pad(cut(it["source"] or "-", 18), 18), pad(cut(it["note"] or "-", 36), 36), it["url"], pwd)
        )
    lines.append("")
    lines.append("共展示 %d 条（夸克链接仍需 mf.py verify 验活）" % len(items))
    return "\n".join(lines)


# ---------------------------------------------------------------- BT 兜底检索

def search_bt(keyword, limit=5, timeout=15, get_fn=None):
    """检索 torrentdownloads.me 并直出 magnet，替代手写 curl+grep。"""
    getter = get_fn or _http_get_text
    search_url = "https://www.torrentdownloads.me/search/?search=" + urllib.parse.quote(keyword)
    status, page = getter(search_url, timeout=timeout)
    if status != 200:
        raise RuntimeError("torrentdownloads HTTP %s" % status)
    paths = []
    seen = set()
    for m in re.finditer(r'href="(/torrent/\d+/[^"]+)"', page):
        p = m.group(1)
        if p not in seen:
            seen.add(p)
            paths.append(p)
        if len(paths) >= limit:
            break
    results = []
    for p in paths:
        detail_url = "https://www.torrentdownloads.me" + p
        try:
            dstatus, dpage = getter(detail_url, timeout=timeout)
            if dstatus != 200:
                continue
        except Exception:
            continue
        mag = re.search(r"magnet:\?xt=urn:btih:[0-9A-Fa-f]{40}[^\"'<>\s]*", dpage)
        size_m = re.search(r"Total Size:</span>\s*([^<]+)", dpage)
        title_m = re.search(r"<h1[^>]*>(.*?)</h1>", dpage, re.S)
        title = html_lib.unescape(re.sub(r"<[^>]+>", "", title_m.group(1))).strip() if title_m else p.rsplit("/", 1)[-1]
        if mag:
            results.append({
                "title": title,
                "size": size_m.group(1).strip() if size_m else "-",
                "magnet": html_lib.unescape(mag.group(0)),
                "page": detail_url,
            })
    return results


def format_bt(items):
    if not items:
        return "torrentdownloads.me 未提取到磁力链接。"
    lines = []
    for i, it in enumerate(items, 1):
        lines.append("%d. [%s] %s" % (i, it["size"], it["title"]))
        lines.append("   %s" % it["magnet"])
    return "\n".join(lines)


# ---------------------------------------------------------------- CLI

def cmd_verify(args):
    results = verify_many(args.targets, token_only=args.token_only)
    if args.json:
        counts = {}
        for r in results:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        print(json.dumps({"results": results, "counts": counts}, ensure_ascii=False, indent=2))
    else:
        print(format_verify_table(results))
    return 0


def cmd_rank(args):
    try:
        items = load_items(args.file)
    except (OSError, ValueError) as exc:
        print("读取候选清单失败：%s" % exc, file=sys.stderr)
        return 2
    try:
        ranked, unplayable = rank_items(items)
    except ValueError as exc:
        print("候选清单不合法：%s" % exc, file=sys.stderr)
        return 2
    if args.json:
        payload = {
            "items": ranked,
            "unplayable": unplayable,
            "warnings": rank_warnings(ranked),
            "counts": {"total": len(items), "ranked": len(ranked), "unplayable": len(unplayable)},
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(format_rank_table(ranked, unplayable))
    return 0


def cmd_doctor(args):
    report = run_doctor(check_net=args.net)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_doctor(report))
    return 0 if all(c["ok"] for c in report["checks"] if c["required"]) else 1


def cmd_subcheck(args):
    try:
        report = run_subcheck(args.files, to_utf8_dir=args.to_utf8)
    except OSError as exc:
        print("读取字幕文件失败：%s" % exc, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_subcheck(report))
    return 0


def cmd_pansou(args):
    clouds = tuple(c.strip() for c in args.cloud.split(",") if c.strip())
    try:
        items = search_pansou(args.keyword, clouds=clouds, limit=args.limit, timeout=args.timeout, base_url=args.url)
    except Exception as exc:
        print("PanSou 检索失败（超时不等于没有，可加大 --timeout 重试）：%s" % exc, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"items": items, "count": len(items)}, ensure_ascii=False, indent=2))
    else:
        print(format_pansou(items))
    return 0


def cmd_bt(args):
    try:
        items = search_bt(args.keyword, limit=args.limit, timeout=args.timeout)
    except Exception as exc:
        print("BT 检索失败：%s" % exc, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"items": items, "count": len(items)}, ensure_ascii=False, indent=2))
    else:
        print(format_bt(items))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="mf.py", description="movie-finder：夸克验活 / 画质排序 / 环境自检 / 字幕比对 / PanSou / BT"
    )
    sub = parser.add_subparsers(dest="command")

    p_verify = sub.add_parser("verify", help="验夸克分享是活/死/半死")
    p_verify.add_argument("targets", nargs="+", help="分享链接或 hash，可以传多个")
    p_verify.add_argument("--token-only", action="store_true", help="仅跑第一层免登录接口（不依赖夸克 CLI）")
    p_verify.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_verify.set_defaults(func=cmd_verify)

    p_rank = sub.add_parser("rank", help="按画质给候选资源排序")
    p_rank.add_argument("file", nargs="?", help="候选清单 JSON；不给就读 stdin")
    p_rank.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_rank.set_defaults(func=cmd_rank)

    p_doc = sub.add_parser("doctor", help="检查本机依赖与可选站点连通性")
    p_doc.add_argument("--net", action="store_true", help="额外检查核心站点连通性")
    p_doc.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_doc.set_defaults(func=cmd_doctor)

    p_sub = sub.add_parser("subcheck", help="检查字幕编码、时间轴同源性与大陆/繁转简用语")
    p_sub.add_argument("files", nargs="+", help="1 个或多个 .srt / .ass 字幕文件")
    p_sub.add_argument("--to-utf8", nargs="?", const="", default=None, help="转存 UTF-8（可给输出目录，不给则写同目录 .utf8 后缀）")
    p_sub.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_sub.set_defaults(func=cmd_subcheck)

    p_ps = sub.add_parser("pansou", help="查 PanSou TG 频道网盘资源（默认强制 src=tg）")
    p_ps.add_argument("keyword", help="搜索关键词")
    p_ps.add_argument("--cloud", default="quark", help="网盘类型，逗号分隔（默认 quark）")
    p_ps.add_argument("--limit", type=int, default=15, help="最多返回条数（默认 15）")
    p_ps.add_argument("--timeout", type=int, default=90, help="超时秒数（默认 90）")
    p_ps.add_argument("--url", default=None, help="自定义 PanSou 地址（也可设 MF_PANSOU_URL）")
    p_ps.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_ps.set_defaults(func=cmd_pansou)

    p_bt = sub.add_parser("bt", help="通过 torrentdownloads.me 兜底检索磁力链接")
    p_bt.add_argument("keyword", help="英文片名/组名关键词")
    p_bt.add_argument("--limit", type=int, default=5, help="最多抓取详情页数（默认 5）")
    p_bt.add_argument("--timeout", type=int, default=15, help="单次请求超时秒数（默认 15）")
    p_bt.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_bt.set_defaults(func=cmd_bt)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
