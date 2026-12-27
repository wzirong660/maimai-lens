# -*- coding: utf-8 -*-
"""Server-side QQ group command router.

The QQ agent only forwards the sender openid + message text to the local CLI
(or the token-protected loopback `/api/qq/command`).  This module parses the
plain-text command and reuses the existing website algorithms: B50, review,
ability, completion/FC-AP, chart search, chain V2, arcades, status, random,
fortune, games, and the single-song rating calculator.

``dispatch`` returns the text reply + optional card spec; ``dispatch_rich``
renders the card through qq_images and returns the group-agent payload
``{ok, caption, images, link, fallback_text}``.  Image failure falls back to the
full text.  No command accepts an uid/openid from the message body.  Replies,
captions, image filenames and images never include a full openid, uid or another
player's data.  Personal commands require an existing QQ binding.
"""
from __future__ import annotations

import json
import math
import random
import re
import time
import unicodedata
import urllib.parse
from datetime import datetime

from . import ability, arcade_queue, arcades, chartsearch, player, progress, qq_bridge, recommend, regions, scores

B50_WORDS = ("b50", "查分")
REVIEW_WORDS = ("回顾", "最近")
ABILITY_WORDS = ("能力", "分析")
UPDATE_WORDS = ("更新", "刷新", "更新成绩", "更新数据", "刷新成绩", "刷新数据", "同步成绩", "同步数据")
UNSUPPORTED_QQ_REPLY = "QQ群已精简，去网站用；发 帮助 看可用命令。"
PUBLIC_WORDS = ("帮助", "菜单", "B50", "查分", "最近", "最近游玩", "回顾", "能力", "分析",
                "更新", "刷新", "查成绩", "搜歌", "机厅", "绑定", "解绑", "确认解绑", "我的绑定",
                "排队", "取消", "我的排队", "排队情况", "完成", "默认店")
REMOVED_QQ_WORDS = ("完成表", "未完成", "未完成表", "定数表", "FCAP", "FC/AP", "FC", "AP",
                    "练法", "链法", "随机", "随机推分", "今日运势", "运势", "计算",
                    "猜歌", "开字母", "开字", "地图", "状态", "服务器")
HELP_LINES = [
    "QQ群精简版（直接发，不用 @，也不需要 ! 或 #）：",
    "成绩：B50 / 查分 / 最近 / 最近游玩 / 回顾 / 能力 / 分析",
    "数据：更新 / 刷新（只刷新达成率/DX/B50；最近游玩、PC、FC/FS 需重新扫码）",
    "查成绩：查成绩 曲名",
    "找歌：搜歌 关键词 / 搜歌 曲师 Kai / 搜歌 BPM 180-200 / 搜歌 定数 14-14.5",
    "机厅：机厅 城市或店名",
    "排卡：排队 [店名] [机台号] [1P/2P]；取消 [店名]；我的排队；排队情况 [店名]；完成 [店名]；默认店 [店名]",
    "账号：绑定 6位码；解绑（再发 确认解绑）；我的绑定",
    "QQ群已精简：练法、随机推分、运势、计算、猜歌、完成表、地图、服务器状态等请去网站：%s" % (qq_bridge._public_url()),
    "发 帮助 可随时看这份列表。",
]
FORTUNES = [
    {"name": "大吉", "tone": "适合冲分", "line": "手感在线，先热身再挑一首目标曲。"},
    {"name": "中吉", "tone": "适合稳练", "line": "把舒适带练顺，比硬冲高段更划算。"},
    {"name": "小吉", "tone": "适合补短板", "line": "挑两首弱项配置，慢一点也能涨。"},
    {"name": "吉", "tone": "适合轻练", "line": "今天不必贪多，把节奏和准度找回来。"},
    {"name": "平", "tone": "适合休息", "line": "听歌、看谱面也可以，明天再上强度。"},
]
FORTUNE_COLORS = ("粉", "蓝", "绿", "紫", "橙")
DIFF_ALIASES = {
    "basic": "Basic", "advanced": "Advanced", "expert": "Expert",
    "master": "Master", "remaster": "Re:MASTER", "re:master": "Re:MASTER",
    "re:master": "Re:MASTER", "大师": "Master", "专家": "Expert",
    "高级": "Advanced", "初级": "Basic", "紫": "Master", "红": "Re:MASTER",
}
REGION_ALIASES = {
    "cn": "cn", "国服": "cn", "中国": "cn", "国": "cn",
    "jp": "jp", "日服": "jp", "日本": "jp", "日": "jp",
    "intl": "intl", "国际服": "intl", "国际": "intl",
    "us": "us", "美服": "us", "美国": "us",
    "all": "all", "全部": "all", "全": "all",
}


def _out(reply, link=None, ok=True, card=None):
    value = {"ok": bool(ok), "reply": str(reply).strip()}
    if link:
        value["link"] = str(link)
    if card:
        value["card"] = card
    return value


def _strip_site_urls(text):
    text = re.sub(r'完整 B50：https?://\S+', '', str(text or ''))
    text = re.sub(r'https?://\S+', '', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip()


def _site(path=""):
    base = qq_bridge._public_url().rstrip("/")
    if not path:
        return base + "/"
    return base + "/#/" + str(path).lstrip("#/")


def _api():
    from web import api_server
    return api_server


def _rows():
    return _api()._rows()


def _catalog():
    return _api()._chart_catalog()


def _chart_index_map():
    out = {}
    for item in _catalog():
        if item.get("kind") == "chart" and item.get("chart_id") and item.get("index") is not None:
            out[str(item.get("chart_id"))] = item.get("index")
    return out


def _chart_link(index):
    if index is None:
        return _site("charts")
    return _site("chart/%s" % index)


def _path_link(index):
    if index is None:
        return _site("charts")
    return _site("path/%s" % index)


def _not_bound(reason=""):
    text = "还没绑定 QQ。先到网站 B50 页生成绑定码（%s），再在群里发“绑定 123456”。" % _site("b50")
    if reason:
        text = reason + "\n" + text
    return _out(text)


def _uid(bridge, openid):
    return bridge.uid_for_openid(openid)


def _raw(uid, bridge):
    return player.load_raw(uid, bridge.data_dir)


def _personal(bridge, openid):
    """Return (uid, None) or (None, reply) for commands requiring a binding."""
    uid = _uid(bridge, openid)
    if not uid:
        return None, _not_bound()
    raw = _raw(uid, bridge)
    if not raw:
        return None, _out("绑定关系还在，但找不到该网站账号的成绩数据；请重新到网站 B50 页扫码绑定。\n%s" % _site("b50"))
    return uid, None


def _list(rows, limit=3):
    return "、".join(str(item) for item in (rows or [])[:limit])


def _num(value, default="—"):
    try:
        return str(round(float(value), 4))
    except (TypeError, ValueError):
        return str(default)


def _level(value):
    try:
        return "%.1f" % float(value)
    except (TypeError, ValueError):
        return "未知"


def _fmt_ach(value):
    try:
        return "%.4f%%" % float(value)
    except (TypeError, ValueError):
        return "未知"


def _fmt_iso(value):
    return qq_bridge._format_time(value)


# ------------------------------------------------------------ binding/account
def _cmd_bind(bridge, openid, code, nickname, group_openid):
    if not code:
        return _out("用法：绑定 123456（绑定码在网站 B50 页“绑定 QQ”里生成，6 位数字、10 分钟内有效、一次性）。\n%s" % _site("b50"))
    try:
        result = bridge.bind(code, openid, nickname=nickname or "", group_openid=group_openid or "")
    except qq_bridge.QQBridgeError as exc:
        return _out(exc.message, _site("b50"))
    return _out(result.get("message") or "绑定成功。", _site("b50"))


def _cmd_my_binding(bridge, openid):
    status = bridge.status_by_openid(openid)
    if not status.get("bound"):
        return _out("尚未绑定 QQ。\n先在网站 B50 页生成绑定码，再发“绑定 123456”。", _site("b50"))
    nickname = status.get("nickname") or "QQ 用户"
    return _out("我的绑定：%s（%s），绑定时间 %s。\n在群里发 B50 可查当前玩家摘要。" % (
        nickname, status.get("hint") or "标识 —", _fmt_iso(status.get("boundAt"))), _site("b50"))


def _cmd_unbind(bridge, openid):
    status = bridge.status_by_openid(openid)
    if not status.get("bound"):
        bridge.clear_state(openid, "unbind")
        return _out("尚未绑定 QQ。", _site("b50"))
    bridge.set_state(openid, "unbind", {"type": "confirm_unbind"}, ttl=300)
    return _out("解绑会断开这个 QQ 与当前网站账号；之后 B50、回顾、能力等个人命令会要求重新绑定。\n确认请在 5 分钟内发“确认解绑”；不确认则不会解绑。", _site("b50"))


def _cmd_confirm_unbind(bridge, openid):
    state = bridge.get_state(openid, "unbind")
    if not state or state.get("type") != "confirm_unbind":
        return _out("没有待确认的解绑。先发“解绑”，再确认。", _site("b50"))
    result = bridge.unbind_by_openid(openid)
    bridge.clear_state(openid, "unbind")
    if not result.get("unbound"):
        return _out("尚未绑定 QQ。", _site("b50"))
    return _out("已解绑 QQ。之后发 B50 会提示未绑定；网站可重新生成绑定码。", _site("b50"))


# -------------------------------------------------------------- B50/review
def _cmd_b50(bridge, openid):
    uid = _uid(bridge, openid)
    try:
        summary = bridge.b50_for_openid(openid)
        text = qq_bridge.format_b50_text(summary)
    except qq_bridge.QQBridgeError as exc:
        return _out(exc.message, _site("b50"))
    caption = "B50 · %s · Rating %s" % (summary.get("player_name") or "当前玩家", summary.get("rating", "—"))
    return _out(text, _site("b50"),
                card={"type": "portrait", "uid": uid, "caption": caption} if uid else None)


def _cmd_update(bridge, openid):
    """Refresh this player's scores with the stored Arcade auto-refresh credential."""
    uid, error = _personal(bridge, openid)
    if error:
        return error
    from . import arcade_sync
    if not arcade_sync.available():
        return _out("自动更新组件未安装：请先在 B50 页扫码。", _site("b50"))
    if not arcade_sync.has_credential(uid, bridge.data_dir):
        return _out(
            "还没启用自动更新：先到 B50 页用一张新二维码启用，之后再发“更新”。\n" + _site("b50")
        )
    state = bridge.get_state(openid, "update") or {}
    now = time.time()
    try:
        last = float(state.get("at") or 0)
    except (TypeError, ValueError):
        last = 0
    if now - last < 20:
        return _out("刚刚已经更新过了，稍等 %d 秒再试。" % max(1, int(20 - (now - last))), _site("b50"))
    try:
        result = arcade_sync.refresh_player_sync(uid, bridge.data_dir, rows=_rows(), wait=False)
    except Exception as exc:
        return _out("更新失败：" + (str(exc) or type(exc).__name__), _site("b50"), ok=False)
    try:
        bridge.set_state(openid, "update", {"at": time.time()}, ttl=120)
    except Exception:
        pass
    summary = bridge.b50_for_openid(openid) or {}
    merge = (result or {}).get("merge") or {}
    text = "成绩已更新：Rating %s（B35 %s / B15 %s）。" % (
        summary.get("rating", "—"), summary.get("rating_b35", "—"), summary.get("rating_b15", "—"))
    text += "\n本次合并：+%s 新、%s 条更新。" % (merge.get("added", 0), merge.get("updated", 0))
    if summary.get("last_updated_at"):
        text += "\n最近刷新：" + str(summary.get("last_updated_at"))
    text += "\n再发 B50 可看更新后的结果；“最近游玩 / PC / FC / FS”仍来自上次完整扫码，需重新扫码才会刷新。"
    return _out(text, _site("b50"))


def _unique_activities(activities):
    """Drop exact duplicate activity rows (same time/song/difficulty)."""
    out = []
    seen = set()
    for item in activities or []:
        key = (item.get("time"), item.get("music_id"), item.get("level"))
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _qr_from_text(text):
    try:
        from . import qr_extract
        return qr_extract.normalize_qr(text)
    except Exception:
        return ""


def _recent_qr_prompt():
    return _out(
        "最近游玩要看最新活动，需要一张新二维码：\n"
        "请发一张二维码截图（可配文“二维码”或 @奶萌），或复制 SGWCMAID 开头的二维码文字。\n"
        "奶萌读完会撤回；读完直接给你看最近一个游玩日打的全部曲目（不合并）。\n"
        "（“更新/刷新”只刷新 B50/达成率，不更新最近游玩。）",
        _site("review"),
    )


def _cmd_qr_refresh(bridge, openid, qr):
    """Full QR scan for an already-bound player, then show the latest 5 plays."""
    uid, error = _personal(bridge, openid)
    if error:
        error["qr_used"] = True
        return error
    from . import qr_extract
    try:
        qr_extract.refresh_from_qr(qr, uid, bridge.data_dir)
    except Exception as exc:
        result = _out("二维码读取失败：" + (str(exc) or type(exc).__name__), _site("review"), ok=False)
        result["qr_used"] = True
        return result
    result = _cmd_review(bridge, openid, "recent")
    result["qr_used"] = True
    return result


def _cmd_review(bridge, openid, kind="review"):
    uid, error = _personal(bridge, openid)
    if error:
        return error
    try:
        data = _api()._api_review(uid)
    except Exception:
        return _out("回顾数据暂时读取失败，请稍后重试。", _site("review"))
    if not data.get("ok"):
        return _out(data.get("error") or "回顾数据暂时读取失败。", _site("review"))
    summary = data.get("summary") or {}
    if kind == "recent":
        # 最近一个游玩日：musicList + playList 合并，全部展示，不按歌/难度过滤。
        activities = data.get("today_activities") or []
    else:
        activities = _unique_activities(data.get("activities") or [])
    lines = [
        "回顾：Rating %s（最高 %s）" % (summary.get("rating", "—"), summary.get("highest_rating", "—")),
        "B35 %s / B15 %s；PC %s；成绩 %s（纳入 %s，宴 %s）" % (
            summary.get("b35", "—"), summary.get("b15", "—"), summary.get("total_pc", "—"),
            summary.get("score_count", "—"), summary.get("rated_count", "—"), summary.get("utage_count", "—")),
        "段位：%s；课程 %s 条（映射 %s）" % (
            summary.get("course_rank_name") or "—",
            (data.get("course_meta") or {}).get("count", len(data.get("courses") or [])),
            (data.get("course_meta") or {}).get("mapped_count", "—")),
    ]
    if activities:
        bits = []
        for item in activities[:3]:
            bits.append("%s %s %s %s" % (
                item.get("time_text") or "", item.get("title") or "—",
                item.get("difficulty") or "", _fmt_ach((item.get("current") or {}).get("achievement"))))
        lines.append("最近活动：" + "；".join(bits))
    else:
        lines.append("最近活动：暂无")
    card_data = dict(data)
    # “最近游玩”展示最近一个游玩日的全部记录：同一首歌 / 同一难度也不合并。
    card_data["activities"] = activities
    if kind == "recent":
        card_data["activity_meta"] = data.get("today_meta") or {}
    return _out("\n".join(lines), _site("review"),
                card={"type": kind, "uid": uid, "data": card_data})


def _cmd_ability(bridge, openid):
    uid, error = _personal(bridge, openid)
    if error:
        return error
    try:
        data = _api()._api_ability({}, uid)
    except Exception:
        return _out("能力数据暂时读取失败，请稍后重试。", _site("ability"))
    if not data.get("ok"):
        return _out(data.get("error") or "能力数据暂时读取失败。", _site("ability"))
    weak = [ability.group_label(item.get("tag")) for item in (data.get("weak_tags") or [])[:3] if item.get("tag")]
    strong = [ability.group_label(item.get("tag")) for item in (data.get("strong_tags") or [])[:3] if item.get("tag")]
    rates = ((data.get("b50") or {}).get("rates") or {})
    rate_text = " / ".join("%s %s" % (key, rates[key]) for key in ("SSS+", "SSS", "SS+") if key in rates)
    lines = [
        "能力：Rating %s" % (data.get("rating", "—")),
        "B50 平均达成 %s%%%s" % (
            _num((data.get("b50") or {}).get("avg_ach")),
            ("（%s）" % rate_text) if rate_text else ""),
        "覆盖：纳入 %s/%s（统计 %s，未纳入 %s；缺 chart_stats %s）" % (
            data.get("count", "—"), data.get("total_scores", "—"), data.get("matched", "—"),
            data.get("excluded_total", "—"), data.get("missing_chart_stats", "—")),
        "强项：%s" % (_list(strong) or "暂无"),
        "弱项：%s" % (_list(weak) or "暂无"),
    ]
    name = (data.get("user") or {}).get("name") or "当前玩家"
    caption = "能力 · %s · Rating %s" % (name, data.get("rating") or data.get("rating_b35") or "—")
    return _out("\n".join(lines), _site("ability"),
                card={"type": "portrait", "uid": uid, "caption": caption})


# --------------------------------------------------------- completion/FCAP
def _coverage_line(summary):
    c = summary.get("coverage") or {}
    extra = []
    if c.get("utage"):
        extra.append("宴 %s" % c.get("utage"))
    if c.get("missing_features"):
        extra.append("features缺失 %s" % c.get("missing_features"))
    if c.get("other_region"):
        extra.append("其他区域 %s" % c.get("other_region"))
    if c.get("unknown_region"):
        extra.append("区域未知 %s" % c.get("unknown_region"))
    if c.get("stats_missing"):
        extra.append("缺 chart_stats %s" % c.get("stats_missing"))
    return "CN 唯一 %s；完成 %s / 未完成 %s / 未游玩 %s；%s" % (
        c.get("cn_library", "—"), c.get("complete", "—"), c.get("incomplete", "—"),
        c.get("unplayed", "—"), "、".join(extra) if extra else "无额外缺口")


def _cmd_completion(bridge, openid, kind):
    uid, error = _personal(bridge, openid)
    if error:
        return error
    raw = _raw(uid, bridge)
    try:
        summary, _ = progress.build(_rows(), raw, catalog=_catalog())
    except Exception:
        return _out("完成/成绩统计暂时读取失败，请稍后重试。", _site("scores"))
    if kind == "fc":
        fc = summary.get("fc") or {}
        fs = summary.get("sync") or {}
        lines = [
            "FC/AP（全成绩，含宴/其他区域/未收录）：" + " / ".join(
                "%s %s" % (key, (fc.get("all") or {}).get(key, 0)) for key in ("FC", "FC+", "AP", "AP+")),
            "CN 非宴：" + " / ".join(
                "%s %s" % (key, (fc.get("cn") or {}).get(key, 0)) for key in ("FC", "FC+", "AP", "AP+")),
            "FS/SYNC（全成绩）：" + " / ".join(
                "%s %s" % (key, (fs.get("all") or {}).get(key, 0)) for key in ("FS", "FS+", "FDX", "FDX+", "SYNC")),
        ]
        return _out("\n".join(lines) + "\n全成绩页 → FCAP 统计", _site("scores"),
                    card={"type": "completion", "uid": uid, "kind": kind, "data": summary})
    if kind == "incomplete":
        text = "未完成（有成绩但达成率 <80%%）：%s 首。" % (summary.get("coverage") or {}).get("incomplete", "—")
        return _out(text + "\n" + _coverage_line(summary) + "\n全成绩页 → 未完成表", _site("scores"),
                    card={"type": "completion", "uid": uid, "kind": kind, "data": summary})
    if kind == "constant":
        text = "定数表（CN 唯一谱面）：%s 张。" % (summary.get("coverage") or {}).get("cn_library", "—")
        return _out(text + "\n" + _coverage_line(summary) + "\n全成绩页 → 定数表", _site("scores"),
                    card={"type": "completion", "uid": uid, "kind": kind, "data": summary})
    text = "完成表（达成率 ≥80%%）：完成 %s 首。" % (summary.get("coverage") or {}).get("complete", "—")
    return _out(text + "\n" + _coverage_line(summary) + "\n全成绩页 → 完成表", _site("scores"),
                card={"type": "completion", "uid": uid, "kind": kind, "data": summary})


# --------------------------------------------------------------- chart search
_SEARCH_KEYS = ("曲师", "谱师", "版本", "类别", "bpm", "定数", "等级", "难度", "区域")
_SEARCH_RE = re.compile(r"(?i)(?:^|\s)(曲师|谱师|版本|类别|bpm|定数|等级|难度|区域)\s*")


def _parse_range(value, label):
    text = str(value or "").strip()
    parts = re.split(r"\s*[-~]\s*", text)
    if len(parts) == 1:
        parts = text.split()
    if len(parts) == 1:
        number = float(parts[0])
        return number, number
    if len(parts) == 2:
        low, high = float(parts[0]), float(parts[1])
        if low > high:
            low, high = high, low
        return low, high
    raise ValueError("%s范围格式不对，示例：180-200 或 14-14.5" % label)


def _difficulty(value):
    text = str(value or "").strip()
    return DIFF_ALIASES.get(text.casefold(), text)


def _parse_search_args(text):
    text = str(text or "").strip()
    if not text:
        raise ValueError("用法：搜歌 关键词 / 搜歌 曲师 Kai / 搜歌 BPM 180-200 / 搜歌 定数 14-14.5")
    matches = list(_SEARCH_RE.finditer(text))
    params = {}
    if not matches:
        params["q"] = text
    else:
        prefix = text[:matches[0].start()].strip()
        if prefix:
            params["q"] = prefix
        for index, match in enumerate(matches):
            key = match.group(1).casefold()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            value = text[match.end():end].strip()
            if not value:
                raise ValueError("“%s”后面需要参数。" % match.group(1))
            if key == "bpm":
                params["bpm_min"], params["bpm_max"] = _parse_range(value, "BPM")
            elif key in ("定数", "等级"):
                params["level_min"], params["level_max"] = _parse_range(value, "定数")
            elif key == "曲师":
                params["artist"] = value
            elif key == "谱师":
                params["charter"] = value
            elif key == "版本":
                params["version"] = value
            elif key == "类别":
                params["category"] = value
            elif key == "难度":
                params["difficulty"] = _difficulty(value)
            elif key == "区域":
                params["region"] = REGION_ALIASES.get(value.casefold(), value)
    if not params:
        raise ValueError("没有识别到搜索条件。")
    return params


def _search_link(params):
    mapping = {
        "q": "q", "artist": "artist", "charter": "charter", "version": "version",
        "category": "category", "difficulty": "difficulty", "bpm_min": "bpm_min",
        "bpm_max": "bpm_max", "level_min": "level_min", "level_max": "level_max",
        "region": "region",
    }
    query = {}
    for key, name in mapping.items():
        value = params.get(key)
        if value not in (None, ""):
            if key == "region" and value == "cn":
                continue
            query[name] = value
    return _site("charts" + (("?" + urllib.parse.urlencode(query)) if query else ""))


def _cmd_search(args):
    try:
        params = _parse_search_args(args)
        result = chartsearch.search(
            _catalog(),
            q=params.get("q", ""), region=params.get("region", "cn"),
            difficulty=params.get("difficulty", ""), artist=params.get("artist", ""),
            charter=params.get("charter", ""), version=params.get("version", ""),
            category=params.get("category", ""),
            bpm_min=params.get("bpm_min"), bpm_max=params.get("bpm_max"),
            level_min=params.get("level_min"), level_max=params.get("level_max"),
            page_size=5,
        )
    except ValueError as exc:
        return _out(str(exc), _site("charts"))
    except Exception:
        return _out("搜歌暂时失败，请稍后重试。", _site("charts"))
    link = _search_link(params)
    total = int(result.get("total") or 0)
    if not total:
        return _out("没搜到匹配曲目；换关键词或检查筛选（缺字段不会猜值）。", link)
    lines = ["共 %d 条谱面，先列前 5 条：" % total]
    for pos, item in enumerate((result.get("items") or [])[:5], start=1):
        if item.get("kind") == "missing":
            lines.append("%d. %s · 未收录谱面 / 定数未知 · 曲师 %s" % (
                pos, item.get("title") or "—", item.get("artist") or "未知"))
        else:
            difficulty = item.get("difficulty_name") or "难度未知"
            level = _level(item.get("level_num"))
            lines.append("%d. %s · %s %s · 曲师 %s" % (
                pos, item.get("title") or "—", difficulty, level, item.get("artist") or "未知"))
    reply = "\n".join(lines)
    songs = []
    by_song = {}
    for item in (result.get("items") or [])[:5]:
        if item.get("kind") != "chart":
            continue
        sid = str(item.get("song_id") or "")
        if not sid:
            continue
        song = by_song.get(sid)
        if song is None:
            song = {"song_id": sid, "title": item.get("title") or "—",
                    "artist": item.get("artist") or "", "selected_chart_ids": []}
            by_song[sid] = song
            songs.append(song)
        if item.get("chart_id"):
            song["selected_chart_ids"].append(item.get("chart_id"))
    if songs:
        return _out(reply, link, card={
            "type": "search", "query": args.strip(), "total": total, "songs": songs,
            "caption": "搜歌 · %d 条谱面 · 图中 %d 首歌" % (total, len(songs)),
        })
    return _out(reply, link, card={
        "type": "generic", "title": "搜歌", "subtitle": "前 5 条 · 缺字段不会猜值",
        "caption": "搜歌 · %d 条谱面" % total, "text": reply, "link": link,
    })


# ----------------------------------------------------------------- random
def _cmd_random(bridge, openid):
    uid, error = _personal(bridge, openid)
    if error:
        error["reply"] = "随机推分需要先绑定 B50。\n" + error["reply"]
        return error
    raw = _raw(uid, bridge)
    rows = _rows()
    try:
        out = recommend.recommend(raw, rows, _api()._chart_stats() or {})
    except recommend.RecommendError as exc:
        return _out(exc.message, _site("b50"))
    except Exception:
        return _out("随机推分暂时读取失败，请稍后重试。", _site("charts"))
    rec = out.get("recommendation") if isinstance(out, dict) else None
    if not rec:
        return _out((out or {}).get("message") or
                    "当前没有同时满足强项 + 吃分的推荐（已排除 100.5%+）。", _site("b50"))
    index = _chart_index_map().get(str(rec.get("chart_id") or ""))
    if not index:
        return _out("随机推分暂时找不到谱面索引，请稍后重试。", _site("charts"))
    if rec.get("mode") == "unplayed":
        status = "未游玩（预估，非已知成绩）"
    else:
        status = {"b50": "B50 内", "played_out": "B50 外"}.get(
            rec.get("mode"), rec.get("mode_label") or "—")
    strong = "、".join(hit.get("tag") for hit in (rec.get("strong_hits") or [])[:3]) or "未命中"
    groups = "、".join("%s（%+.2f）" % (ability.group_label(hit.get("group")), float(hit.get("residual") or 0))
                       for hit in (rec.get("group_hits") or [])[:2]) or "—"
    weak = "、".join(hit.get("tag") for hit in (rec.get("weak_hits") or [])[:3])
    lines = [
        "随机推分（全 CN 池，不限于 B50；排除 ≥100.5%）：",
        "%s · %s · 定数 %s" % (
            rec.get("title") or "—", rec.get("difficulty_name") or "难度未知",
            _level(rec.get("level_num"))),
        "状态：%s" % status,
        "命中强项：%s" % strong,
        "能力组：%s" % groups,
    ]
    if weak:
        lines.append("注意弱项：%s（已降权）" % weak)
    lines.append("为什么能吃分：%s" % (rec.get("reason") or ""))
    lines.append("口径：%s" % (out.get("definition") or "全 CN 曲池，排除 100.5%+。"))
    lines.append("想换一首再发 随机 / 随机推分。")
    reply = "\n".join(lines)
    return _out(reply, _chart_link(index), card={
        "type": "random", "uid": uid, "recommendation": rec,
        "definition": out.get("definition") or "",
        "index": index,
    })


# ------------------------------------------------------------------ chain
def _chain_query(text):
    text = str(text or "").strip()
    if not text:
        raise ValueError("用法：练法 曲名或chart ID（例如 练法 raputa 或 练法 11662-5）")
    match = re.fullmatch(r"(\d+-\d+)", text)
    if match:
        return {"chart_id": [match.group(1)], "region": ["cn"], "model": ["v2"]}
    difficulty = None
    m = re.fullmatch(r"(.+?)\s+(Basic|Advanced|Expert|Master|Re:MASTER|Re:Master)", text, re.I)
    if m:
        text = m.group(1).strip()
        difficulty = _difficulty(m.group(2))
    if not text:
        raise ValueError("用法：练法 曲名或chart ID（例如 练法 raputa 或 练法 11662-5）")
    qs = {"query": [text], "region": ["cn"], "model": ["v2"]}
    if difficulty:
        qs["difficulty"] = [difficulty]
    return qs


def _cmd_chain(bridge, openid, target_text):
    try:
        qs = _chain_query(target_text)
        uid = _uid(bridge, openid)
        data = _api()._api_chains(qs, uid=uid)
    except regions.RegionUnavailable as exc:
        return _out(str(exc), _site("charts"))
    except ValueError as exc:
        message = str(exc)
        if message.startswith("找不到这首歌"):
            message = "找不到这首歌；请换完整曲名或 chart ID（例如 11662-5）。"
        return _out(message, _site("charts"))
    except Exception:
        return _out("练法暂时排不出来，请稍后重试。", _site("charts"))
    if not data.get("ok"):
        return _out(data.get("error") or "练法暂时排不出来。", _site("charts"))
    target = data.get("target") or {}
    chains = data.get("chains") or []
    recommended = None
    if chains:
        recommended = sorted(
            chains,
            key=lambda c: (-(float(c.get("average_similarity") or 0.0)), len(c.get("path") or [])),
        )[0]
    if not recommended:
        return _out("练法暂时没有排出推荐链，请换一首/指定 chart ID 再试。", _site("charts"))
    path = recommended.get("path") or []
    first = path[0] if path else {}
    band = data.get("ability_band") or {}
    comfort_low, comfort_high = band.get("comfort_low"), band.get("comfort_high")
    sessions = int(recommended.get("session_count") or len(recommended.get("sessions") or []) or 1)
    stamina = data.get("stamina_profile") or {}
    today_label = stamina.get("today_label") or data.get("today_stamina") or "标准"
    factor = stamina.get("stamina_factor")
    lines = [
        "练法：%s（%s %s）" % (target.get("title") or "—",
                               target.get("difficulty_name") or "难度未知",
                               _level(target.get("level_num"))),
        "首：%s（%s %s）；共 %s 首（含目标）" % (
            first.get("title") or "—", first.get("difficulty_name") or "难度未知",
            _level(first.get("level_num")), len(path)),
        "能力带：%s–%s；%s" % (
            _level(comfort_low) if comfort_low is not None else "未知",
            _level(comfort_high) if comfort_high is not None else "未知",
            "建议拆成 %s 次" % sessions if sessions > 1 else "建议 1 次完成"),
        "体力：今日 %s%s" % (
            today_label, ("（系数 %.2f）" % float(factor)) if isinstance(factor, (int, float)) else ""),
    ]
    if not uid:
        lines.append("未绑定：本次使用默认能力带/体力；绑定 B50 后可按你的能力带排。")
    if data.get("region_limited"):
        lines.append("CN 可用谱面有限，结果可能少于 10 首或使用整谱回退。")
    index = _chart_index_map().get(str(target.get("chart_id") or ""))
    if index is None:
        index = target.get("index")
    return _out("\n".join(lines), _path_link(index),
                card={"type": "chain", "uid": uid, "data": data})


# ----------------------------------------------------------- arcades/status
def _maimai_quantity(store):
    return sum(int(a.get("quantity") or 0) for a in (store.get("arcades") or [])
               if str(a.get("machine_group") or "") == "maimai")


def _cmd_arcade(keyword):
    keyword = str(keyword or "").strip()
    if not keyword:
        return _out("用法：机厅 城市或店名（例如 机厅 广州 / 机厅 街机烈火）。", _site("arcades"))
    try:
        stores = arcades.load_stores()
        matches = arcades.filter_stores(stores, q=keyword)
    except arcades.ArcadeDataUnavailable:
        return _out("机厅数据暂不可用，请稍后重试。", _site("arcades"))
    except Exception:
        return _out("机厅查询暂时失败，请稍后重试。", _site("arcades"))
    if not matches:
        return _out("没找到机厅；换个城市/店名关键词，或去网站看全国机厅地图。", _site("arcades"))
    kw = keyword.lower()
    def _relevance(s):
        hay = "\n".join(str(s.get(k) or "") for k in ("name", "city", "province", "county", "name_pinyin")).lower()
        return 0 if kw in hay else 1
    matches.sort(key=lambda s: (
        _relevance(s),
        0 if _maimai_quantity(s) > 0 else 1,
        -_maimai_quantity(s),
        str(s.get("province") or ""), str(s.get("city") or ""), str(s.get("name") or ""),
        int(s.get("id") or 0),
    ))
    lines = ["机厅匹配“%s”（前 %d 家）：" % (keyword, min(5, len(matches)))]
    for pos, store in enumerate(matches[:5], start=1):
        address = str(store.get("address") or "").strip()
        if len(address) > 36:
            address = address[:35] + "…"
        qty = _maimai_quantity(store)
        map_ok = "可地图" if arcades._coord(store) is not None else "仅列表"
        lines.append("%d. %s · %s%s · 舞萌 %s 台 · %s" % (
            pos, store.get("name") or "—", (store.get("city") or "") + " " if store.get("city") else "",
            address or "地址未收录", qty, map_ok))
    reply = "\n".join(lines)
    return _out(reply, _site("arcades"), card={
        "type": "generic", "title": "机厅", "subtitle": "匹配“%s”" % keyword,
        "caption": "机厅 · %s · 前 %d 家" % (keyword, min(5, len(matches))),
        "text": reply, "link": _site("arcades"),
    })


def _cmd_map():
    try:
        meta = arcades.meta()
    except arcades.ArcadeDataUnavailable:
        return _out("机厅地图数据暂不可用。", _site("arcades"))
    except Exception:
        return _out("机厅地图暂时不可用。", _site("arcades"))
    counts = meta.get("counts") or {}
    lines = [
        "地图：全国机厅 %s 家，舞萌 %s 家；舞萌可叠加地图 %s 家；覆盖 %s 个城市。" % (
            counts.get("stores", "—"), counts.get("maimai", "—"),
            counts.get("maimai_gcj02", "—"), len(meta.get("cities") or [])),
        "地图优先显示能准确定位的门店；台湾/海外和无坐标门店留在列表/详情。",
    ]
    if meta.get("snapshot_at"):
        lines.append("数据快照：%s" % meta.get("snapshot_at"))
    reply = "\n".join(lines)
    return _out(reply, _site("arcades"), card={
        "type": "generic", "title": "地图", "subtitle": "全国机厅与舞萌覆盖",
        "caption": "地图 · 舞萌 %s 家" % counts.get("maimai", "—"),
        "text": reply, "link": _site("arcades"),
    })


def _cmd_status():
    try:
        payload = arcades.status()
    except Exception:
        return _out("服务器状态暂不可用，请稍后重试。", _site("arcades"))
    if not payload or not payload.get("ok") or not payload.get("available"):
        return _out("服务器状态暂不可用，请稍后重试。", _site("arcades"))
    data = payload.get("data") or {}
    lines = [
        "服务器：%s" % (data.get("verdict_text") or data.get("verdict") or "状态未知"),
        "摘要：%s" % (data.get("summary") or "暂无摘要"),
        "数据时间：%s；来源 isMaiDown" % (data.get("timestamp") or payload.get("fetched_at") or "未知"),
    ]
    reply = "\n".join(lines)
    return _out(reply, _site("arcades"), card={
        "type": "generic", "title": "服务器状态", "subtitle": "isMaiDown 当前状态",
        "caption": "服务器 · %s" % (data.get("verdict_text") or data.get("verdict") or "状态未知"),
        "text": reply, "link": _site("arcades"),
    })


# ---------------------------------------------------------------- fortune
def _hash_text_js(text):
    data = str(text or "").encode("utf-16-le")
    h = 2166136261
    for i in range(0, len(data), 2):
        unit = data[i] | (data[i + 1] << 8)
        h ^= unit
        h = (h * 16777619) & 0xFFFFFFFF
    return min(h, 0x100000000 - h)


def _day_key():
    return datetime.now().strftime("%Y-%m-%d")


def _fortune(seed):
    h = _hash_text_js(_day_key() + "|" + (seed or "guest"))
    item = FORTUNES[h % len(FORTUNES)]
    return {
        "name": item["name"], "tone": item["tone"], "line": item["line"],
        "lucky": FORTUNE_COLORS[(h // 7) % len(FORTUNE_COLORS)],
    }


def _cmd_fortune(bridge, openid):
    uid = _uid(bridge, openid)
    name = None
    rating = None
    if uid:
        raw = _raw(uid, bridge)
        if raw:
            try:
                user = (player.build_profile(raw, _rows()).get("user") or {})
                name = user.get("name")
                rating = user.get("rating") or ""
            except Exception:
                name = None
    seed = ("%s|%s" % (name, rating)) if name else "guest"
    f = _fortune(seed)
    who = name or "访客"
    reply = "今日签（仅供娱乐）：%s · %s · %s；%s；幸运色 %s。" % (
        who, f["name"], f["tone"], f["line"], f["lucky"])
    link = _site("b50") if name else _site("charts")
    return _out(reply, link, card={
        "type": "generic", "title": "今日运势", "subtitle": "今日签 · 仅供娱乐",
        "caption": "今日签 · %s" % f["name"], "text": reply, "link": link,
        "note": "仅供娱乐，不代表官方或真实概率",
    })


# ------------------------------------------------------------------- games
def _norm_answer(text):
    text = unicodedata.normalize("NFKC", str(text or "")).lower()
    return re.sub(r"[\s\u3000·・:：()（）\[\]【】'\"“”‘’!！?？.,，、\-]", "", text)


def _game_pool():
    out = []
    seen = set()
    for row in _rows():
        if "cn" not in (row.get("regions") or []):
            continue
        if row.get("difficulty_name") == "宴":
            continue
        chart_id = str(row.get("chart_id") or "")
        if not chart_id or chart_id in seen:
            continue
        seen.add(chart_id)
        out.append(row)
    return out


def _shape_target(row):
    return {
        "chart_id": row.get("chart_id"), "title": row.get("title") or "",
        "difficulty": row.get("difficulty_name") or "未知",
        "level": row.get("level_num"), "bpm": row.get("bpm_max") or row.get("bpm"),
        "tags": list(row.get("top_fine_tags") or [])[:3],
    }


def _clue_text(target):
    return "难度 %s · 定数 %s · BPM %s · 主要难点：%s" % (
        target.get("difficulty") or "未知", _level(target.get("level")),
        _num(target.get("bpm")) if target.get("bpm") is not None else "未知",
        "、".join(target.get("tags") or []) or "无细标签")


def _mask_title(title, visible):
    chars = list(str(title or ""))
    shown = set(int(i) for i in (visible or []))
    return "".join(" " if ch.isspace() else (ch if i in shown else "＿") for i, ch in enumerate(chars))


def _cmd_game_start(bridge, openid, mode):
    if not openid:
        return _out("缺少 QQ 用户标识，请由 QQ 机器人传入 openid。")
    pool = _game_pool()
    if not pool:
        return _out("曲库没有可猜曲目。", _site("charts"))
    target_row = random.choice(pool)
    target = _shape_target(target_row)
    if mode == "guess":
        titles = []
        seen = set()
        for row in pool:
            title = row.get("title") or ""
            if not title or title == target["title"] or title in seen:
                continue
            seen.add(title)
            titles.append(title)
        wrong = random.sample(titles, min(3, len(titles)))
        options = wrong + [target["title"]]
        random.shuffle(options)
        bridge.set_state(openid, "game", {
            "mode": "guess", "chart_id": target["chart_id"], "title": target["title"],
            "options": options,
        }, ttl=1800)
        letters = ["A", "B", "C", "D"]
        lines = ["猜歌：%s" % _clue_text(target)]
        lines.extend("%s. %s" % (letters[i], title) for i, title in enumerate(options))
        lines.append("回复 A/B/C/D 或完整曲名作答。")
        reply = "\n".join(lines)
        return _out(reply, _site("charts"), card={
            "type": "generic", "title": "猜歌", "subtitle": "纯文字猜歌，无音频；回复 A/B/C/D 或曲名",
            "caption": "猜歌 · 回复 A/B/C/D 或曲名", "text": reply, "link": _site("charts"),
        })
    chars = list(target["title"])
    candidates = [i for i, ch in enumerate(chars) if not ch.isspace()]
    initial = max(1, int(len(candidates) * 0.28)) if candidates else 0
    visible = sorted(random.sample(candidates, min(initial, len(candidates)))) if candidates else []
    bridge.set_state(openid, "game", {
        "mode": "letters", "chart_id": target["chart_id"], "title": target["title"],
        "visible": visible,
    }, ttl=1800)
    lines = [
        "开字母：%s" % _clue_text(target),
        "遮字：%s" % _mask_title(target["title"], visible),
        "发“开字”再揭一个字，或直接发完整曲名作答。",
    ]
    reply = "\n".join(lines)
    return _out(reply, _site("charts"), card={
        "type": "generic", "title": "开字母", "subtitle": "纯文字遮字，无音频；发 开字 或曲名",
        "caption": "开字母 · 发 开字 或曲名", "text": reply, "link": _site("charts"),
    })


def _game_answer(bridge, openid, text):
    if not openid:
        return None
    state = bridge.get_state(openid, "game")
    if not state:
        return None
    mode = state.get("mode")
    title = str(state.get("title") or "")
    target_title = _norm_answer(title)
    answer = _norm_answer(text)
    if mode == "guess":
        option = None
        m = re.fullmatch(r"([A-Da-d])(?:[.、:：])?", str(text).strip())
        if m:
            options = state.get("options") or []
            index = "ABCD".index(m.group(1).upper())
            if index < len(options):
                option = options[index]
        if option is None:
            normalized_options = {_norm_answer(item): item for item in (state.get("options") or [])}
            if answer in normalized_options and answer != target_title:
                option = normalized_options[answer]
            elif answer != target_title:
                return _out("还没答对；回复 A/B/C/D 或完整曲名（发 猜歌 可重开）。", _site("charts"))
        correct = (option == title) if option is not None else (answer == target_title)
        bridge.clear_state(openid, "game")
        target = {"title": title, "chart_id": state.get("chart_id")}
        index = _chart_index_map().get(str(target.get("chart_id") or ""))
        if correct:
            return _out("答对了！%s" % title, _chart_link(index))
        return _out("不对，正确答案是：%s" % title, _chart_link(index))
    if mode == "letters":
        if str(text).strip() in ("开字", "再开", "再开一个字", "开"):
            visible = set(int(i) for i in (state.get("visible") or []))
            hidden = [i for i, ch in enumerate(title) if not ch.isspace() and i not in visible]
            if not hidden:
                return _out("已经全部开出；直接发完整曲名作答。", _site("charts"))
            visible.add(random.choice(hidden))
            state["visible"] = sorted(visible)
            bridge.set_state(openid, "game", state, ttl=1800)
            return _out("遮字：%s\n继续发“开字”或完整曲名。" % _mask_title(title, state["visible"]), _site("charts"))
        if answer == target_title:
            bridge.clear_state(openid, "game")
            index = _chart_index_map().get(str(state.get("chart_id") or ""))
            return _out("答对了！%s" % title, _chart_link(index))
        return _out("还没答对；发“开字”再揭一个字，或发完整曲名。", _site("charts"))
    bridge.clear_state(openid, "game")
    return None


# ---------------------------------------------------------------- 查成绩
def _score_query(text):
    text = str(text or "").strip()
    if not text:
        raise ValueError("用法：查成绩 曲名或chart ID（例如 查成绩 raputa / 查成绩 11662-5）；看总览发 B50 或 最近。")
    m = re.fullmatch(r"(\d+-\d+)", text)
    if m:
        return {"chart_id": [m.group(1)], "region": ["cn"]}, None
    difficulty = None
    m = re.fullmatch(r"(.+?)\s+(Basic|Advanced|Expert|Master|Re:MASTER|Re:Master)", text, re.I)
    if m:
        text = m.group(1).strip()
        difficulty = _difficulty(m.group(2))
    qs = {"query": [text], "region": ["cn"]}
    if difficulty:
        qs["difficulty"] = [difficulty]
    return qs, difficulty


def _missing_score_target(query, difficulty, raw, rows):
    if not query:
        return None, None
    result = chartsearch.search(_catalog(), q=query, region="cn", page_size=20)
    missing = next((item for item in (result.get("items") or []) if item.get("kind") == "missing"), None)
    if missing is None:
        return None, None
    normalized = scores.build_scores(raw, rows)
    candidates = [item for item in normalized if str(item.get("music_id")) == str(missing.get("song_id"))]
    if difficulty:
        candidates = [item for item in candidates if item.get("difficulty") == difficulty]
    if not candidates:
        chosen_difficulty = difficulty or "Master"
        target = {
            "chart_id": None, "song_id": str(missing.get("song_id")), "title": missing.get("title"),
            "difficulty_name": chosen_difficulty, "level": None, "level_num": None,
            "missing_features": True,
        }
        return target, None
    chosen = next((item for item in candidates if item.get("difficulty") == "Master"), candidates[0])
    target = {
        "chart_id": None, "song_id": str(missing.get("song_id")), "title": missing.get("title"),
        "difficulty_name": chosen.get("difficulty") or difficulty or "Master",
        "level": None, "level_num": None, "missing_features": True,
    }
    return target, chosen


def _cmd_score(bridge, openid, text):
    uid, error = _personal(bridge, openid)
    if error:
        return error
    raw = _raw(uid, bridge)
    rows = _rows()
    try:
        qs, difficulty = _score_query(text)
    except ValueError as exc:
        return _out(str(exc), _site("scores"))
    target = None
    score = None
    missing_features = False
    try:
        target, _ = _api()._api_target_lookup(qs, "cn")
    except regions.RegionUnavailable as exc:
        return _out(str(exc), _site("charts"))
    except ValueError:
        query = (qs.get("query") or [""])[0]
        target, score = _missing_score_target(query, difficulty, raw, rows)
        missing_features = target is not None
        if target is None:
            return _out("找不到这首歌；换完整曲名或 chart ID（例如 11662-5）。", _site("charts"))
    except Exception:
        return _out("查成绩暂时读取失败，请稍后重试。", _site("scores"))
    if target is None:
        return _out("找不到这首歌；换完整曲名或 chart ID（例如 11662-5）。", _site("charts"))
    if score is None:
        normalized = scores.build_scores(raw, rows)
        score = next((item for item in normalized
                      if target.get("chart_id") and str(item.get("chart_id")) == str(target.get("chart_id"))), None)
    name = ""
    try:
        name = (player.build_profile(raw, rows).get("user") or {}).get("name") or ""
    except Exception:
        name = ""
    index = target.get("index") if target.get("index") is not None else _chart_index_map().get(str(target.get("chart_id") or ""))
    title = target.get("title") or "—"
    difficulty_name = target.get("difficulty_name") or "难度未知"
    level = target.get("level_num")
    prefix = "查成绩：%s（%s %s）" % (title, difficulty_name, _level(level))
    if missing_features:
        prefix += "；features 未收录，定数未知（不伪造）"
    if not score:
        reply = prefix + "\n当前账号未游玩这张谱。"
    else:
        rating = score.get("rating")
        reply = "\n".join([
            prefix,
            "达成率 %s · 评级 %s · 单曲 Rating %s" % (
                _fmt_ach(score.get("achievement")), score.get("rate") or "—",
                rating if rating is not None else "不参与"),
            "DX 分 %s · PC %s · FC %s / FS %s" % (
                score.get("dx_score") if score.get("dx_score") is not None else "—",
                score.get("play_count"), score.get("fc") or "—", score.get("fs") or "—"),
        ])
    link = _chart_link(index) if index is not None else _site("charts?" + urllib.parse.urlencode({"q": title}))
    return _out(reply, link, card={
        "type": "score", "uid": uid, "player_name": name, "target": target,
        "score": score, "missing_features": missing_features, "index": index,
    })


# --------------------------------------------------------------- calculator
def _cmd_calc(args):
    text = unicodedata.normalize("NFKC", str(args or "")).strip()
    parts = [part for part in re.split(r"[\s,，]+", text) if part]
    if len(parts) != 2:
        return _out("用法：计算 定数 达成率（例如 计算 14.0 100.5）。", _site("arcades"))
    try:
        ds, ach = float(parts[0]), float(parts[1])
    except ValueError:
        return _out("格式错误。用法：计算 定数 达成率（例如 计算 14.0 100.5）。", _site("b50"))
    if not (0 < ds <= 15) or not (0 <= ach <= 101):
        return _out("定数需在 0–15、达成率在 0–101 之间。例：计算 14.0 100.5。", _site("b50"))
    rating = player.single_rating(ach, ds)
    note = "；达成率高于 100.5% 时公式按 100.5% 封顶" if ach > 100.5 else ""
    reply = "单曲 Rating：%s（定数 %.1f，达成率 %.4f%%）%s" % (
        rating, ds, ach, note)
    return _out(reply, _site("b50"), card={
        "type": "generic", "title": "单曲 Rating 计算", "subtitle": "公式与网站计算器一致",
        "caption": "单曲 Rating · %s" % rating, "text": reply, "link": _site("b50"),
    })


def _cmd_help():
    reply = "\n".join(HELP_LINES)
    return _out(reply, _site(), card={
        "type": "generic", "title": "帮助", "subtitle": "QQ 群可用命令",
        "caption": "帮助 · 可用命令", "text": reply, "link": _site(),
    })


# ------------------------------------------------------------------ queue
def _queue_name(bridge, uid, openid, nickname=""):
    status = bridge.status_by_openid(openid) if openid else {}
    name = (nickname or status.get("nickname") or "").strip()
    if name:
        return name[:40]
    raw = _raw(uid, bridge) or {}
    user = (((raw.get("api") or {}).get("GetUserDataApi") or {}).get("userData") or {})
    return str(user.get("userName") or "玩家")[:40]


def _queue_identity(bridge, openid, nickname=""):
    uid, error = _personal(bridge, openid)
    if error:
        return None, None, error
    return uid, _queue_name(bridge, uid, openid, nickname), None


def _queue_group_key(bridge, group_openid):
    return bridge.group_hash(group_openid) if group_openid else ""


def _queue_default_store(bridge, group_openid):
    key = _queue_group_key(bridge, group_openid)
    if not key:
        return None, None
    row = arcade_queue.get_group_default(bridge.data_dir, key)
    if not row:
        return None, None
    try:
        store, machines = arcade_queue.resolve_store(row.get("arcade_id"))
    except arcade_queue.QueueError:
        return None, None
    return store, machines


def _queue_label_entry(entry):
    return str(entry.get("queue_label") or "全店队列")


def _queue_entry_line(entry):
    pos = entry.get("position")
    status = entry.get("status")
    if status == "called":
        state = "已叫号（15 分钟内有效）"
    elif status == "waiting":
        state = "等待中" + ((" · 第 %s 位" % pos) if pos else "")
    else:
        state = status or "—"
    return "%s（%s） · %s · 标识 %s" % (
        entry.get("arcade_name") or "—", _queue_label_entry(entry), state,
        entry.get("display_ref") or "—")


def _queue_member_line(entry):
    state = "已叫号（15 分钟内有效）" if entry.get("status") == "called" else "等待中"
    pos = entry.get("position")
    if entry.get("status") == "waiting" and pos:
        state += " · 第 %s 位" % pos
    return "%s（标识 %s） · %s" % (
        entry.get("display_name") or "玩家", entry.get("display_ref") or "—", state)


def _queue_failure(exc):
    if isinstance(exc, arcade_queue.QueueError):
        if exc.code == "not_bound":
            return _not_bound()
        text = exc.message
        if exc.retry_after:
            text += "（约 %s 秒后可再试）" % int(exc.retry_after)
        return _out(text, _site("arcades"))
    return _out("排卡暂时不可用，请稍后重试。", _site("arcades"))


def _parse_queue_join_args(args):
    """Parse 排队 [店名] [机台] [偏好] with an explicit 全店 marker.

    A lone 1P/2P in the machine slot is treated as "that machine + that
    preference" (so 2P means 2 号机/2P); a store-level preference is written
    explicitly as 全店 1P/2P.  This resolves the 1P/2P ambiguity while keeping
    the machine-number aliases 1/1号机/2P.
    """
    text = unicodedata.normalize("NFKC", str(args or "")).strip()
    tokens = text.split()
    preference = None
    machine = None
    store_scope = False

    def is_pref(token):
        return token.casefold() in ("1p", "2p")

    def is_machine(token):
        return bool(re.fullmatch(r"\d+(?:号机)?", token))

    def machine_value(token):
        return token[:-1] if is_pref(token) else token

    # 全店 [1P|2P] can appear after a store name or use the default store.
    if len(tokens) >= 2 and tokens[-2] == "全店" and is_pref(tokens[-1]):
        preference = tokens.pop().upper()
        tokens.pop()
        store_scope = True
    elif tokens and tokens[-1] == "全店":
        tokens.pop()
        store_scope = True
    elif len(tokens) >= 2 and is_pref(tokens[-1]) and (is_pref(tokens[-2]) or is_machine(tokens[-2])):
        preference = tokens.pop().upper()
        machine = machine_value(tokens.pop())
    elif tokens and is_pref(tokens[-1]):
        preference = tokens[-1].upper()
        machine = machine_value(tokens.pop())
    elif tokens and is_machine(tokens[-1]):
        machine = tokens.pop()
        if tokens and is_pref(tokens[-1]):
            preference = tokens.pop().upper()

    # A marker that survived (e.g. 全店 2P 1P) is ambiguous; reject it.
    if tokens and tokens[-1] == "全店":
        if machine is not None:
            raise arcade_queue.QueueError("bad_scope", "全店队列和机台号不能同时写。")
        tokens.pop()
        store_scope = True
        if tokens and is_pref(tokens[-1]):
            if preference is not None:
                raise arcade_queue.QueueError("bad_scope", "偏好只能写一次。")
            preference = tokens.pop().upper()
    if store_scope and machine is not None:
        raise arcade_queue.QueueError("bad_scope", "全店队列和机台号不能同时写。")
    return " ".join(tokens).strip(), machine, preference, store_scope


def _cmd_queue_join(bridge, openid, nickname, group_openid, args):
    uid, name, error = _queue_identity(bridge, openid, nickname)
    if error:
        return error
    try:
        store_text, machine_text, preference, store_scope = _parse_queue_join_args(args)
    except Exception as exc:
        return _queue_failure(exc)
    default_store = None
    if not store_text:
        default_store, machines = _queue_default_store(bridge, group_openid)
        if not default_store:
            return _out("没有默认店；发 排队 店名（如 排队 猫窝（大石店）），或先发 默认店 店名。", _site("arcades"))
        store = default_store
        machine_count = machines
    else:
        try:
            store, machine_count = arcade_queue.resolve_store(store_text)
        except Exception as exc:
            return _queue_failure(exc)
    scope = "store" if store_scope or machine_text is None else "machine"
    try:
        result = arcade_queue.join(
            bridge.data_dir, store["id"], scope=scope, machine_no=machine_text,
            preference=preference or "any", player_uid=uid, display_name=name,
            channel="qq", openid=openid, group_openid=group_openid or "",
        )
    except Exception as exc:
        return _queue_failure(exc)
    entry = result["entry"]
    if entry.get("status") == "called":
        lead = "已到队首，已叫号"
        tail = "15 分钟内有效；发 完成 或 取消。"
    else:
        lead = "当前第 %s 位" % (entry.get("position") or "—")
        tail = "前面 %s 人；到队首后会提醒。" % ((entry.get("position") or 1) - 1)
    lines = [
        "已排队：%s（%s）。" % (entry.get("arcade_name"), entry.get("queue_label")),
        "状态：%s；%s" % (lead, tail),
        "标识：%s；发 我的排队 可看全部。" % entry.get("display_ref"),
    ]
    if default_store is not None:
        lines.append("使用默认店。")
    return _out("\n".join(lines), _site("arcades"))


def _cmd_queue_leave(bridge, openid, args):
    uid, name, error = _queue_identity(bridge, openid)
    if error:
        return error
    store_text = unicodedata.normalize("NFKC", str(args or "")).strip()
    arcade_id = None
    if store_text:
        try:
            store, _ = arcade_queue.resolve_store(store_text)
        except Exception as exc:
            return _queue_failure(exc)
        arcade_id = store["id"]
    try:
        result = arcade_queue.leave(bridge.data_dir, uid, arcade_id=arcade_id)
    except Exception as exc:
        return _queue_failure(exc)
    entry = result["entry"]
    return _out("已取消排队：%s（%s）。" % (entry.get("arcade_name"), entry.get("queue_label")),
                _site("arcades"))


def _cmd_queue_my(bridge, openid):
    uid, name, error = _queue_identity(bridge, openid)
    if error:
        return error
    try:
        data = arcade_queue.my_entries(bridge.data_dir, uid)
    except Exception as exc:
        return _queue_failure(exc)
    entries = data.get("entries") or []
    if not entries:
        return _out("你当前没有有效排队。发 排队 店名 或 排队（有默认店时）加入。", _site("arcades"))
    lines = ["我的排队（%d 个）：" % len(entries)]
    for pos, entry in enumerate(entries, start=1):
        lines.append("%d. %s" % (pos, _queue_entry_line(entry)))
    lines.append("数据为玩家自助排队，到店请以现场为准。")
    reply = "\n".join(lines)
    return _out(reply, _site("arcades"), card={
        "type": "generic", "title": "我的排队", "subtitle": "%d 个有效排队" % len(entries),
        "caption": "我的排队 · %d 个" % len(entries), "text": reply,
        "link": _site("arcades"), "note": "玩家自助排队，到店请以现场为准",
    })


def _cmd_queue_status(bridge, openid, group_openid, args):
    uid, name, error = _queue_identity(bridge, openid)
    if error:
        return error
    store_text = unicodedata.normalize("NFKC", str(args or "")).strip()
    if store_text:
        try:
            store, _ = arcade_queue.resolve_store(store_text)
        except Exception as exc:
            return _queue_failure(exc)
    else:
        store, _ = _queue_default_store(bridge, group_openid)
        if not store:
            return _out("没有默认店；发 排队情况 店名，或先发 默认店 店名。", _site("arcades"))
    try:
        data = arcade_queue.store_status(bridge.data_dir, store["id"], player_uid=uid)
    except Exception as exc:
        return _queue_failure(exc)
    lines = ["排卡：%s（%s · %s 台舞萌）" % (
        data["store"]["name"], data["store"].get("city") or "—", data.get("machine_count") or "未知")]
    sq = data["store_queue"]
    lines.append("全店队列：%d 人" % sq.get("count", 0))
    if sq.get("called"):
        lines.append("  叫号中：%s" % _queue_member_line(sq["called"]))
    for item in sq.get("next") or []:
        lines.append("  等待：%s" % _queue_member_line(item))
    if not sq.get("called") and not sq.get("next"):
        lines.append("  当前无人排队")
    mqs = data.get("machine_queues") or []
    if mqs:
        lines.append("机台队列：")
        for mq in mqs:
            if mq.get("count"):
                bits = ["%s号机：%d 人" % (mq.get("machine_no"), mq.get("count"))]
                if mq.get("called"):
                    bits.append("叫号中 %s（%s）" % (
                        mq["called"].get("display_name") or "玩家", mq["called"].get("display_ref") or "—"))
                if mq.get("next"):
                    bits.append("等待 %s（%s）" % (
                        mq["next"][0].get("display_name") or "玩家", mq["next"][0].get("display_ref") or "—"))
                lines.append("  " + " · ".join(bits))
        if not any(mq.get("count") for mq in mqs):
            lines.append("  各机台当前无人排队")
    my = data.get("my") or []
    if my:
        lines.append("你的排队：")
        for entry in my:
            lines.append("  " + _queue_entry_line(entry))
    lines.append("数据为玩家自助排队，不代表机厅官方；到店请以现场为准。")
    reply = "\n".join(lines)
    return _out(reply, _site("arcades"), card={
        "type": "generic", "title": "排队情况 · %s" % data["store"]["name"],
        "subtitle": "%s · %s 台舞萌" % (data["store"].get("city") or "—", data.get("machine_count") or "未知"),
        "caption": "排队情况 · %s" % data["store"]["name"], "text": reply,
        "link": _site("arcades"), "note": "玩家自助排队，不代表机厅官方；到店请以现场为准",
    })


def _cmd_queue_complete(bridge, openid, args):
    uid, name, error = _queue_identity(bridge, openid)
    if error:
        return error
    store_text = unicodedata.normalize("NFKC", str(args or "")).strip()
    arcade_id = None
    if store_text:
        try:
            store, _ = arcade_queue.resolve_store(store_text)
        except Exception as exc:
            return _queue_failure(exc)
        arcade_id = store["id"]
    try:
        result = arcade_queue.complete(bridge.data_dir, uid, arcade_id=arcade_id)
    except Exception as exc:
        return _queue_failure(exc)
    entry = result["entry"]
    return _out("已完成：%s（%s）；下一位会按顺序叫号。" % (
        entry.get("arcade_name"), entry.get("queue_label")), _site("arcades"))


def _cmd_queue_default(bridge, openid, nickname, group_openid, args):
    uid, name, error = _queue_identity(bridge, openid, nickname)
    if error:
        return error
    key = _queue_group_key(bridge, group_openid)
    if not key:
        return _out("默认店只能在 QQ 群里设置。", _site("arcades"))
    store_text = unicodedata.normalize("NFKC", str(args or "")).strip()
    if not store_text:
        row = arcade_queue.get_group_default(bridge.data_dir, key)
        if not row:
            return _out("本群还没有默认店；发 默认店 店名 设置。", _site("arcades"))
        try:
            store, machines = arcade_queue.resolve_store(row.get("arcade_id"))
        except Exception as exc:
            return _queue_failure(exc)
        return _out("本群默认店：%s（%s · %s 台舞萌）。" % (
            store["name"], store.get("city") or "—", machines or "未知"), _site("arcades"))
    try:
        store, machines = arcade_queue.resolve_store(store_text)
        arcade_queue.set_group_default(bridge.data_dir, key, store)
    except Exception as exc:
        return _queue_failure(exc)
    return _out("默认店已设置：%s（%s · %s 台舞萌）。之后直接发 排队 即可。" % (
        store["name"], store.get("city") or "—", machines or "未知"), _site("arcades"))


# ---------------------------------------------------------------- 模糊说法
def _is_removed_qq_command(text):
    t = unicodedata.normalize("NFKC", str(text or "")).strip().casefold()
    t = re.sub(r"^@\S+\s*", "", t).strip()
    if not t:
        return False
    if any(t == w.casefold() or t.startswith(w.casefold() + " ") for w in REMOVED_QQ_WORDS):
        return True
    if t.startswith(tuple(w.casefold() for w in ("练法", "链法", "随机", "今日运势", "运势", "计算", "猜歌", "开字母", "开字", "完成表", "未完成", "定数表", "fcap", "fc/ap", "地图", "状态", "服务器"))):
        return True
    return False


def _fuzzy_dispatch(bridge, openid, raw, nickname="", group_openid=""):
    """把常见口语归到保留的 QQ 命令；已下线的功能给出统一提示。"""
    text = unicodedata.normalize("NFKC", str(raw or "")).strip()
    compact = re.sub(r"\s+", "", text).casefold()
    if not compact:
        return None

    def hit(pattern):
        return re.search(pattern, compact, re.I) is not None

    if hit(r"(?:帮助|菜单|怎么用|如何使用|用法|你能(?:干|做)(?:什么|嘛|啥|些什么)|你会(?:干|做)?(?:什么|嘛|啥)|有什么(?:功能|指令|命令)|怎么玩|指令|命令列表|教程)"):
        return _cmd_help()
    if hit(r"(?:怎么|如何|怎样|哪里|哪儿|从哪|在哪).{0,6}(?:绑定|绑qq)|(?:绑定码|绑定).{0,6}(?:怎么|如何|在哪|哪里|哪儿|从哪)"):
        return _cmd_bind(bridge, openid, "", nickname, group_openid)
    if hit(r"^(?:帮我)?(?:更新|刷新|同步)(?:一下|下)?(?:我的)?(?:成绩|数据)?$"):
        return _cmd_update(bridge, openid)
    if hit(r"(?:最近|近期|回顾|recent)") and not hit(r"(?:机厅|街机|排队|排卡|绑定|更新|版本|活动|新歌|新曲)"):
        return _recent_qr_prompt()
    if hit(r"(?:b50|查分|rating|成绩|我.{0,4}打得(?:怎么样|如何|好吗|咋样))"):
        return _cmd_b50(bridge, openid)
    if hit(r"(?:能力|强弱|强项|弱项|什么水平|实力|强不强|厉害吗|擅长|分析(?:一下|下)?我|我.{0,2}分析|评价.{0,2}我)"):
        return _cmd_ability(bridge, openid)
    if hit(r"(?:排卡|排队|排个卡|排个队|排一下|占个位|取个号|取号)"):
        m = re.search(r"(?:排卡|排队|排个卡|排个队|排一下|占个位|取个号|取号)\s*(.*)", text, re.S)
        args = m.group(1).strip() if m else ""
        if hit(r"(?:取消|不排了|退了|退队)"):
            return _cmd_queue_leave(bridge, openid, args)
        if hit(r"(?:我的排队|排第几|排到哪|到我了|我排)"):
            return _cmd_queue_my(bridge, openid)
        if hit(r"(?:排队情况|情况|还有多少|多少队|几队|第几)"):
            return _cmd_queue_status(bridge, openid, group_openid, args)
        if hit(r"(?:完成|打完)"):
            return _cmd_queue_complete(bridge, openid, args)
        return _cmd_queue_join(bridge, openid, nickname, group_openid, args)
    m = re.search(r"(?:帮我)?(?:搜歌|找歌|找一下歌|查歌|搜曲|找曲)(?:\s+|一下\s*)?(.*)", text, re.S)
    if m:
        return _cmd_search(m.group(1).strip())
    if hit(r"(?:机厅|街机|打机)"):
        args = text
        for word in ("帮我", "帮忙", "查一下", "查查", "看看", "看一下", "有哪些", "哪里有", "附近", "在哪里", "在哪", "位置", "分布", "有什么", "的", "机厅", "街机", "打机", "吗", "呢", "啊", "？", "?", "。"):
            args = args.replace(word, " ")
        args = re.sub(r"\s+", " ", args).strip(" ，,。")
        return _cmd_arcade(args)
    if _is_removed_qq_command(text):
        return _out(UNSUPPORTED_QQ_REPLY)
    return None


# ---------------------------------------------------------------- dispatch
def dispatch(bridge, openid, text, nickname="", group_openid="", now=None):
    """Parse one QQ message and return {ok, reply, link?} for retained commands."""
    try:
        raw = unicodedata.normalize("NFKC", str(text or "")).strip()
        raw = re.sub(r"^@\S+\s*", "", raw).strip()
        if not raw:
            return _out("请发命令；发 帮助 看列表。")
        if raw[0] in "!#/" or raw.startswith("／"):
            return _out("命令不需要 !、# 或 / 等特殊符号；请直接发 B50 或 帮助。")
        lower = raw.casefold()
        qr = _qr_from_text(raw)
        if qr:
            return _cmd_qr_refresh(bridge, openid, qr)
        if lower in UPDATE_WORDS:
            return _cmd_update(bridge, openid)
        if lower == "最近游玩":
            return _recent_qr_prompt()
        if lower in B50_WORDS:
            return _cmd_b50(bridge, openid)
        if lower in REVIEW_WORDS:
            return _recent_qr_prompt() if lower in ("最近", "最近游玩") else _cmd_review(bridge, openid, "review")
        if lower in ABILITY_WORDS:
            return _cmd_ability(bridge, openid)
        match = re.fullmatch(r"排队情况(?:\s+(.*))?", raw, re.S)
        if match:
            return _cmd_queue_status(bridge, openid, group_openid, match.group(1) or "")
        match = re.fullmatch(r"排队(?:\s+(.*))?", raw, re.S)
        if match:
            return _cmd_queue_join(bridge, openid, nickname, group_openid, match.group(1) or "")
        match = re.fullmatch(r"取消(?:\s+(.*))?", raw, re.S)
        if match:
            arg = re.sub(r"^(?:排队|排卡)\s*", "", (match.group(1) or "").strip())
            return _cmd_queue_leave(bridge, openid, arg)
        if lower == "我的排队":
            return _cmd_queue_my(bridge, openid)
        match = re.fullmatch(r"完成(?:\s+(.*))?", raw, re.S)
        if match:
            arg = re.sub(r"^(?:排队|排卡)\s*", "", (match.group(1) or "").strip())
            return _cmd_queue_complete(bridge, openid, arg)
        match = re.fullmatch(r"默认店(?:\s+(.*))?", raw, re.S)
        if match:
            return _cmd_queue_default(bridge, openid, nickname, group_openid, match.group(1) or "")
        if lower in ("帮助", "菜单"):
            return _cmd_help()
        if lower == "我的绑定":
            return _cmd_my_binding(bridge, openid)
        if lower == "解绑":
            return _cmd_unbind(bridge, openid)
        if lower == "确认解绑":
            return _cmd_confirm_unbind(bridge, openid)
        match = re.fullmatch(r"搜歌(?:\s+(.*))?", raw, re.S)
        if match:
            return _cmd_search(match.group(1) or "")
        match = re.fullmatch(r"机厅(?:\s+(.*))?", raw, re.S)
        if match:
            return _cmd_arcade(match.group(1) or "")
        match = re.fullmatch(r"绑定\s*(.*)", raw, re.S)
        if match:
            code = (match.group(1) or "").strip()
            return _cmd_bind(bridge, openid, code, nickname, group_openid)
        match = re.fullmatch(r"查成绩(?:\s+(.*))?", raw, re.S)
        if match:
            return _cmd_score(bridge, openid, match.group(1) or "")
        if _is_removed_qq_command(raw):
            return _out(UNSUPPORTED_QQ_REPLY)
        fuzzy = _fuzzy_dispatch(bridge, openid, raw, nickname=nickname, group_openid=group_openid)
        if fuzzy is not None:
            return fuzzy
        return _out("没听懂，发 帮助 看命令。")
    except Exception:
        return _out("这条命令没处理成功，请稍后重试；其他命令不受影响。", _site(), ok=False)

def dispatch_rich(bridge, openid, text, nickname="", group_openid="", now=None, image_path=None):
    """Text command -> structured QQ reply with an image card when available.

    Successful image commands return {ok, caption, images, link, fallback_text}.
    If rendering fails, images=[] and caption/fallback_text contain the full
    text rather than silently losing the result.
    """
    if image_path:
        from . import qr_extract
        decoded = qr_extract.decode_qr_image(image_path)
        if decoded:
            text = decoded
        else:
            result = _out("没认出二维码。请发一张清楚一点的二维码截图，或复制 SGWCMAID 开头的文字。",
                          _site("review"), ok=False)
            return {"ok": False, "caption": result["reply"], "images": [], "link": result.get("link", ""),
                    "fallback_text": result["reply"]}
    result = dispatch(bridge, openid, text, nickname=nickname,
                      group_openid=group_openid, now=now)
    card = result.get("card")
    fallback = _strip_site_urls(result.get("reply") or "")
    link = result.get("link") or ""
    ok = bool(result.get("ok", True))
    if card and ok:
        try:
            from . import qq_images
            images = qq_images.render_card(card, bridge)
        except Exception:
            images = []
        if images:
            out = {
                "ok": True,
                "caption": qq_images.caption(card),
                "images": images,
                "link": link,
                "fallback_text": fallback,
            }
            if result.get("qr_used"):
                out["qr_used"] = True
            return out
    out = {"ok": ok, "caption": fallback, "images": [], "link": link, "fallback_text": fallback}
    if result.get("qr_used"):
        out["qr_used"] = True
    return out
