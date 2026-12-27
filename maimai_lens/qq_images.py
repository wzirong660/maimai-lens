# -*- coding: utf-8 -*-
"""Server-side HTML/CSS image cards for QQ replies.

Cards are rendered by the local Chromium headless shell, captured at 1080px
width, and written to a QQ-bot-readable outbox directory.  The HTML contains
only display data (never an openid or player UID); cover images are local
files.  The outbox path is configurable with MAIMAI_LENS_QQ_OUTBOX and defaults
to ``~/.dsh-qqbot/workspace/qq-outbox``.

Image generation is best-effort: callers must keep a text fallback.  A card
cache key includes player id + raw/features/chart_stats/segments mtimes +
template version, and the filename is an HMAC digest (no uid/openid).
"""
from __future__ import annotations

import glob
import hashlib
import hmac
import html
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

from . import ability, player, qq_bridge

ROOT = Path(__file__).resolve().parent.parent
COVERS = ROOT / "web" / "covers"
CARD_CSS = ROOT / "web" / "qqcards.css"
CARD_VERSION = "qqcards-v11"
CARD_WIDTH = 1080
OUTBOX = Path(os.environ.get("MAIMAI_LENS_QQ_OUTBOX") or
              (Path.home() / ".dsh-qqbot" / "workspace" / "qq-outbox")).expanduser()
BROWSER_CACHE = (Path.home() / "Library" / "Caches" / "ms-playwright" if sys.platform == "darwin"
                else Path.home() / ".cache" / "ms-playwright")


def _e(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def _api():
    from web import api_server
    return api_server


def _rows():
    return _api()._rows()


def _site(path=""):
    base = qq_bridge._public_url().rstrip("/")
    if not path:
        return base + "/"
    return base + "/#/" + str(path).lstrip("#/")


def _fmt_meta_time(value):
    return qq_bridge._format_time(value)


def _level(value):
    try:
        return "%.1f" % float(value)
    except (TypeError, ValueError):
        return "未知"


def _ach(value):
    try:
        return "%.4f%%" % float(value)
    except (TypeError, ValueError):
        return "—"


def _num(value):
    return value if value is not None else "—"


def _diff_class(name):
    return {
        "Basic": "basic", "Advanced": "advanced", "Expert": "expert",
        "Master": "master", "Re:MASTER": "remaster", "Re:Master": "remaster",
    }.get(str(name or ""), "unknown")


def _cover(candidates, title, cls="cover", style="", size=30):
    values = []
    for value in candidates or []:
        text = str(value or "").strip()
        if text and text not in values:
            values.append(text)
    for value in values:
        path = COVERS / (value.replace("/", "_") + ".webp")
        if path.is_file():
            return '<img class="%s" style="%s" src="%s" alt="%s">' % (
                cls, style, html.escape(path.resolve().as_uri()), _e(title))
    initial = "?"
    for ch in str(title or ""):
        if not ch.isspace():
            initial = ch
            break
    return '<span class="%s fallback" style="%s">%s</span>' % (
        cls, style, _e(initial))


def _chart_prefix(chart_id):
    return str(chart_id or "").split("-", 1)[0]


def _b50_cover(entry):
    return _cover([entry.get("id"), _chart_prefix(entry.get("chart_id"))], entry.get("title"))


def _recent_cover(item):
    return _cover([item.get("music_id"), _chart_prefix(item.get("chart_id"))], item.get("title"),
                  style="width:42px;height:42px")


def _cover_row(candidates, title, style="", cls="cover"):
    return _cover(candidates, title, cls=cls, style=style)


_DIFF_STYLES = {
    1: ("B", "basic", "Basic"),
    2: ("A", "advanced", "Advanced"),
    3: ("E", "expert", "Expert"),
    4: ("M", "master", "Master"),
    5: ("R", "remaster", "Re:Master"),
}


def _song_rows(chart_id=None, song_id=None):
    """Return every CN difficulty row for one song, ordered Basic -> Re:Master."""
    sid = str(song_id or _chart_prefix(chart_id) or "")
    rows = [r for r in _rows()
            if str(r.get("song_id") or _chart_prefix(r.get("chart_id"))) == sid]
    return sorted(rows, key=lambda r: (int(r.get("difficulty") or 0), str(r.get("chart_id") or "")))


def _difficulty_rings(rows, selected_chart_ids=None, compact=False):
    """Four/five colored difficulty circles, each with its constant beside it."""
    selected = {str(x) for x in (selected_chart_ids or []) if x}
    parts = []
    for row in rows or []:
        try:
            number = int(row.get("difficulty") or 0)
        except (TypeError, ValueError):
            continue
        label, cls, name = _DIFF_STYLES.get(number, (None, None, None))
        if not label:
            continue
        chosen = " selected" if str(row.get("chart_id") or "") in selected else ""
        level = _level(row.get("level_num"))
        parts.append(
            '<span class="diff-pair%s" title="%s %s">'
            '<span class="diff-circle %s">%s</span>'
            '<span class="diff-const">%s</span></span>' % (
                chosen, _e(name), _e(level), cls, label, _e(level)))
    if not parts:
        return ""
    return '<div class="diff-rings%s">%s</div>' % (" compact" if compact else "", "".join(parts))


def _footer(note, link, generated_at=None):
    when = generated_at or datetime.now().strftime("%Y-%m-%d %H:%M")
    return '<div class="footer"><span>%s</span><span>MAIMAI LENS · %s</span></div>' % (
        _e(note), _e(when))


def _page(body, footer):
    css = CARD_CSS.read_text(encoding="utf-8") if CARD_CSS.is_file() else ""
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>maimai-lens QQ card</title>
<style>%s</style></head><body><div class="page">%s%s</div>
<script>
function qqcardMeasure() {
  try {
    var page = document.querySelector('.page');
    var h = Math.ceil(page.getBoundingClientRect().height);
    document.documentElement.setAttribute('data-page-height', String(h));
  } catch (e) {
    document.documentElement.setAttribute('data-page-height', '1400');
  }
}
window.addEventListener('load', function () {
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(qqcardMeasure);
  else qqcardMeasure();
});
</script></body></html>""" % (css, body, footer)


def _to_jpeg(png_path, jpg_path):
    """Convert a screenshot to a compact JPEG; prefer Pillow, fall back to macOS sips."""
    try:
        from PIL import Image
    except ImportError:
        if sys.platform == "darwin":
            subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "88",
                            str(png_path), "--out", str(jpg_path)], check=True,
                           capture_output=True, timeout=30)
            return
        raise
    with Image.open(png_path) as image:
        image.convert("RGB").save(jpg_path, "JPEG", quality=88, optimize=True, progressive=True)


def _top(kicker, title, subtitle, right=""):
    return '<div class="top"><div class="top-main"><p class="kicker">%s</p><h1 class="title">%s</h1>' \
           '<p class="subtitle">%s</p></div>%s</div>' % (
               _e(kicker), _e(title), _e(subtitle), right or "")


def _top_right_rating(label, rating, sub=""):
    return '<div class="top-right"><span class="rating-label">%s</span><span class="rating-big">%s</span>%s</div>' % (
        _e(label), _e(rating if rating is not None else "—"),
        ('<div class="sub-stats">%s</div>' % _e(sub)) if sub else "")


def _pill(label, value):
    return '<span class="pill"><span>%s</span><b>%s</b></span>' % (_e(label), _e(value))


def _b50_row(entry, rank):
    difficulty = entry.get("level_index") or "难度未知"
    chart_id = entry.get("chart_id")
    rings = _difficulty_rings(_song_rows(chart_id=chart_id), [chart_id], compact=True)
    if not rings:
        rings = '<span class="diff %s">%s</span><span class="level">%s</span>' % (
            _diff_class(difficulty), _e(difficulty), _e(_level(entry.get("level_value"))))
    return ('<div class="b50-row">'
            '<span class="rank">%d</span>%s'
            '<span class="b50-main"><span class="row-title">%s</span>%s</span>'
            '<span class="ach">%s</span>'
            '<span class="rating-col">%s</span></div>') % (
        rank, _b50_cover(entry), _e(entry.get("title") or "—"),
        rings, _e(_ach(entry.get("achievements"))), _e(_num(entry.get("dx_rating"))))


def _b50_card(card, bridge):
    uid = card.get("uid")
    raw = player.load_raw(uid, bridge.data_dir)
    if not raw:
        raise RuntimeError("player data missing")
    profile = player.build_profile(raw, _rows())
    user = profile.get("user") or {}
    b35 = sorted(profile.get("b35") or [], key=lambda e: -(float(e.get("dx_rating") or 0)))
    b15 = sorted(profile.get("b15") or [], key=lambda e: -(float(e.get("dx_rating") or 0)))
    meta = player.data_meta(raw)
    name = user.get("name") or "未命名玩家"
    subtitle = "全成绩 %s 首 · PC %s · 来自本地当前绑定账号" % (
        profile.get("score_count", "—"), profile.get("total_pc", "—"))
    right = _top_right_rating("Rating", profile.get("rating"),
                              "B35 %s / B15 %s" % (profile.get("rating_b35", "—"), profile.get("rating_b15", "—")))
    left = '<section class="panel b50-col"><div class="section-head"><h2>B35</h2><span>%d 首</span></div>%s</section>' % (
        len(b35), "".join(_b50_row(entry, i) for i, entry in enumerate(b35, start=1)))
    right_rows = "".join(_b50_row(entry, i) for i, entry in enumerate(b15, start=1))
    mini = ('<section class="panel mini-summary"><h3>数据</h3><div class="mini-lines">'
            '<div><span>B35 单曲合计</span><b>%s</b></div>'
            '<div><span>B15 单曲合计</span><b>%s</b></div>'
            '<div><span>全成绩</span><b>%s</b></div>'
            '<div><span>PC</span><b>%s</b></div>'
            '</div></section>') % (
        _e(profile.get("rating_b35", "—")), _e(profile.get("rating_b15", "—")),
        _e(profile.get("score_count", "—")), _e(profile.get("total_pc", "—")))
    right_col = '<section class="panel b50-col"><div class="section-head"><h2>B15</h2><span>%d 首</span></div>%s</section>%s' % (
        len(b15), right_rows, mini)
    body = _top("BEST 50", "B50", "%s · 按单曲 Rating 降序" % name, right)
    body += '<div class="cols">%s<div>%s</div></div>' % (left, right_col)
    note = "数据更新 %s；PC/FC/FS 来自 %s 完整扫码，自动更新可能陈旧" % (
        _fmt_meta_time(meta.get("last_updated_at")), _fmt_meta_time(meta.get("full_scan_at")))
    return _page(body, _footer(note, _site("b50")))


def _recent_rows(activities, limit=15, show_pc=True):
    rows = []
    for item in (activities or [])[:limit]:
        current = item.get("current") or {}
        pc = ('<span class="recent-pc">PC %s</span>' % _e(_num(current.get("play_count")))) if show_pc else ''
        rows.append('<div class="recent-row">'
                    '<span class="recent-time">%s</span>%s'
                    '<span class="recent-title"><strong>%s</strong><small>%s %s</small></span>'
                    '<span class="recent-ach">%s</span>'
                    '%s</div>' % (
                        _e(item.get("time_text") or "—"), _recent_cover(item),
                        _e(item.get("title") or "—"), _e(item.get("difficulty") or "难度未知"),
                        _e(item.get("level_text") or "定数未知"),
                        _e(_ach(current.get("achievement"))), pc))
    return "".join(rows)


def _recent_card(card, bridge):
    data = card.get("data") or {}
    activities = data.get("activities") or []
    summary = data.get("summary") or {}
    name = data.get("user_name") or "当前玩家"
    meta = data.get("activity_meta") or {}
    body = _top("RECENT PLAY", "最近游玩",
                "%s · %s · musicList %s + playList %s → %d 条（不合并）" % (
                    name, meta.get("date") or "最近一个游玩日",
                    meta.get("music_list_count", "—"), meta.get("play_list_count", "—"), len(activities)),
                _top_right_rating("Rating", summary.get("rating")))
    rows = _recent_rows(activities, len(activities), show_pc=False)
    if not rows:
        rows = '<div class="note" style="padding:28px 8px;font-size:18px">最近一个游玩日还没有可展示的游玩记录。</div>'
    body += '<section class="panel" style="padding:10px 14px">%s</section>' % rows
    body += '<p class="note">只取最近一个有游玩记录的日子（%s）；musicList + playList 合并，同一首歌 / 同一难度也保留、不合并；成绩为当前最佳。不是逐局历史。</p>' % _e(meta.get("date") or "—")
    note = "最近活动来自 GetUserActivityApi；数据更新 %s" % _fmt_meta_time(summary.get("last_play_date"))
    return _page(body, _footer(note, _site("review")))


def _score_card(card, bridge):
    target = card.get("target") or {}
    score = card.get("score")
    name = card.get("player_name") or "当前玩家"
    title = target.get("title") or "—"
    difficulty = target.get("difficulty_name") or "难度未知"
    body = _top("SCORE", "查成绩", "%s · CN 曲库" % name)
    cover = _cover([target.get("song_id"), _chart_prefix(target.get("chart_id"))], title,
                   cls="cover score-cover", style="width:200px;height:200px")
    if not score:
        body += ('<section class="panel score-unplayed"><h2>未游玩</h2><p>%s（%s %s）当前账号没有成绩。</p></section>' % (
            _e(title), _e(difficulty), _e(_level(target.get("level_num")))))
    else:
        body += ('<section class="panel score-hero"><div>%s</div><div>'
                 '<h2 class="score-title">%s</h2><div class="score-badges">%s %s %s</div>'
                 '<div class="score-ach">%s<small>%s</small></div>'
                 '<div class="score-metrics">'
                 '<div class="metric"><span>单曲 Rating</span><b>%s</b></div>'
                 '<div class="metric"><span>评级</span><b>%s</b></div>'
                 '<div class="metric"><span>DX 分</span><b>%s</b></div>'
                 '<div class="metric"><span>PC</span><b>%s</b></div>'
                 '<div class="metric"><span>FC</span><b>%s</b></div>'
                 '<div class="metric"><span>FS</span><b>%s</b></div>'
                 '</div></div></section>') % (
            cover, _e(title),
            '<span class="diff %s">%s</span>' % (_diff_class(difficulty), _e(difficulty)),
            '<span class="level">定数 %s</span>' % _e(_level(target.get("level_num"))),
            ('<span class="pill"><span>features 未收录</span></span>' if card.get("missing_features") else ""),
            _e(_ach(score.get("achievement"))), _e("当前最佳成绩"),
            _e(score.get("rating") if score.get("rating") is not None else "不参与"),
            _e(score.get("rate") or "—"), _e(_num(score.get("dx_score"))),
            _e(_num(score.get("play_count"))), _e(score.get("fc") or "—"), _e(score.get("fs") or "—"))
    if card.get("missing_features"):
        body += '<p class="note">features 未收录：定数、BPM 等字段未知，不伪造；该曲不参与单曲 Rating。</p>'
    rings = _difficulty_rings(_song_rows(target.get("chart_id")), [target.get("chart_id")])
    if rings:
        body += ('<section class="panel score-diffs"><div class="score-ring-label">这首歌的全难度定数</div>%s</section>'
                 % rings)
    note = "单曲成绩来自当前全成绩；PC/FC/FS 来自最近完整扫码，自动更新可能陈旧"
    return _page(body, _footer(note, _site("chart/%s" % card.get("index")) if card.get("index") is not None
                              else _site("charts?" + urllib.parse.urlencode({"q": target.get("title", "")}))))


def _review_card(card, bridge):
    data = card.get("data") or {}
    summary = data.get("summary") or {}
    activities = data.get("activities") or []
    name = data.get("user_name") or "当前玩家"
    body = _top("REVIEW", "回顾", "%s · 本地成绩与活动摘要" % name,
                _top_right_rating("Rating", summary.get("rating")))
    boxes = [
        ("最高 Rating", summary.get("highest_rating")),
        ("B35", summary.get("b35")), ("B15", summary.get("b15")),
        ("PC", summary.get("total_pc")), ("全成绩", summary.get("score_count")),
        ("纳入分析", summary.get("rated_count")), ("宴", summary.get("utage_count")),
        ("段位", summary.get("course_rank_name")), ("Class", summary.get("class_rank_name")),
        ("课程记录", (data.get("course_meta") or {}).get("count", "—")),
    ]
    body += '<div class="review-grid">%s</div>' % "".join(
        '<div class="stat-box"><span>%s</span><b>%s</b></div>' % (_e(label), _e(value))
        for label, value in boxes)
    rows = _recent_rows(activities, 3)
    if rows:
        body += '<section class="panel review-recent"><h2>最近活动</h2>%s</section>' % rows
    body += '<p class="note">最近活动不是逐局历史；更多记录与课程见回顾页。</p>'
    note = "回顾只读当前绑定账号；最高 Rating / 段位来自官方接口"
    return _page(body, _footer(note, _site("review")))


def _ability_card(card, bridge):
    data = card.get("data") or {}
    user = data.get("user") or {}
    b50 = data.get("b50") or {}
    body = _top("ABILITY", "能力", "%s · 全成绩对全服同谱平均的残差" % (user.get("name") or "当前玩家"),
                _top_right_rating("Rating", data.get("rating") or user.get("rating")))
    weak = "".join('<span class="tag">%s</span>' % _e(ability.group_label(item.get("tag"))) for item in (data.get("weak_tags") or [])[:4])
    strong = "".join('<span class="tag strong">%s</span>' % _e(ability.group_label(item.get("tag"))) for item in (data.get("strong_tags") or [])[:4])
    rates = b50.get("rates") or {}
    rate_text = " / ".join("%s %s" % (k, rates[k]) for k in ("SSS+", "SSS", "SS+") if k in rates)
    body += ('<div class="ability-top">'
             '<section class="panel ability-stats"><h2>B50 平均达成 %s%%</h2>'
             '<p>%s</p><p>覆盖率：纳入 %s/%s（统计 %s，未纳入 %s；缺 chart_stats %s）</p>'
             '<div class="tag-row">强项：%s</div><div class="tag-row">弱项：%s</div></section>'
             '<div class="panel" style="padding:17px"><h2 style="margin:0 0 8px;font-size:20px">标签结论</h2>'
             '<p class="small-note">强项标签和弱项标签按残差与权重排序；只展示前 3–4 个。</p>'
             '<div class="pill-row">%s</div><div class="pill-row">%s</div></div></div>') % (
        _e(round(float(b50.get("avg_ach") or 0), 2)), _e(rate_text or "B50 评级暂无"),
        _e(data.get("count", "—")), _e(data.get("total_scores", "—")), _e(data.get("matched", "—")),
        _e(data.get("excluded_total", "—")), _e(data.get("missing_chart_stats", "—")),
        _e("、".join(ability.group_label(item.get("tag")) for item in (data.get("strong_tags") or [])[:3]) or "暂无"),
        _e("、".join(ability.group_label(item.get("tag")) for item in (data.get("weak_tags") or [])[:3]) or "暂无"),
        strong or "暂无", weak or "暂无")
    groups = data.get("groups") or {}
    max_abs = max([abs(float(v)) for v in groups.values()] or [1.0]) or 1.0
    rows = []
    for key, value in groups.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = 0.0
        width = max(2, min(100, abs(number) / max_abs * 100))
        rows.append('<div class="group"><div class="group-top"><span>%s</span><b>%+.2f</b></div>'
                    '<div class="bar"><i style="width:%.1f%%"></i></div></div>' % (_e(ability.group_label(key)), number, width))
    body += '<section class="panel" style="padding:17px"><h2 style="margin:0 0 7px;font-size:22px">8 个能力组</h2><div class="group-grid">%s</div></section>' % "".join(rows)
    note = "能力组为相对全服同谱平均的差值；手序（旧称手）= 单手/跨手/反手/换手/跳跃"
    return _page(body, _footer(note, _site("ability")))


def _chain_card(card, bridge):
    data = card.get("data") or {}
    target = data.get("target") or {}
    chains = data.get("chains") or []
    recommended = sorted(chains, key=lambda c: (-(float(c.get("average_similarity") or 0)), len(c.get("path") or [])))[0] if chains else None
    if not recommended:
        raise RuntimeError("chain missing")
    path = recommended.get("path") or []
    band = data.get("ability_band") or {}
    sessions = int(recommended.get("session_count") or 1)
    title = target.get("title") or "—"
    body = _top("CHAIN V2", "练法", "%s · %s %s" % (title, target.get("difficulty_name") or "难度未知", _level(target.get("level_num"))),
                '<div class="top-right"><span class="rating-label">能力带</span><span class="rating-big" style="font-size:34px">%s–%s</span><div class="sub-stats">%s</div></div>' % (
                    _e(_level(band.get("comfort_low"))), _e(_level(band.get("comfort_high"))),
                    _e("建议拆 %d 次" % sessions if sessions > 1 else "建议 1 次完成")))
    rings = _difficulty_rings(_song_rows(target.get("chart_id")), [target.get("chart_id")])
    if rings:
        body += '<div class="panel" style="padding:11px 18px;margin-bottom:12px">%s</div>' % rings
    rows = []
    for i, step in enumerate(path, start=1):
        role = step.get("role") or "练习"
        rows.append('<div class="chain-row%s">'
                    '<span class="chain-num">%d</span>%s'
                    '<span class="chain-title"><strong>%s</strong><small>%s %s</small></span>'
                    '<span class="chain-role">%s · %s</span>'
                    '<span class="chain-sim">匹配 %.3f</span></div>' % (
                        " is-target" if step.get("is_target") else "", i,
                        _cover([step.get("song_id"), _chart_prefix(step.get("chart_id"))], step.get("title"),
                               style="width:34px;height:34px"),
                        _e(step.get("title") or "—"), _e(step.get("difficulty_name") or "难度未知"),
                        _e(_level(step.get("level_num"))), _e(role), _e(step.get("stamina_band") or ""),
                        float(step.get("similarity") or 0)))
    body += '<section class="panel chain-hero"><h2>共 %d 首（含目标）</h2><p>首：%s；目标：%s</p><p>%s</p></section>' % (
        len(path), _e((path[0].get("title") if path else "—")), _e(title), _e(data.get("reason") or ""))
    body += '<section class="panel chain-list">%s</section>' % "".join(rows)
    body += '<p class="note">能力带、拆分和体力来自链条 V2；目标已标出。未绑定玩家使用默认能力带/体力。</p>'
    note = "练法只使用 CN 曲库；数据与网站 #/path 同一套算法"
    index = None
    try:
        chart_id = str(target.get("chart_id") or "")
        for item in _api()._chart_catalog():
            if str(item.get("chart_id")) == chart_id and item.get("index") is not None:
                index = item.get("index")
                break
    except Exception:
        index = target.get("index")
    link = _site("path/%s" % index) if index is not None else _site("charts")
    return _page(body, _footer(note, link))


def _completion_card(card, bridge):
    data = card.get("data") or {}
    kind = card.get("kind") or "complete"
    coverage = data.get("coverage") or {}
    title = {"complete": "完成表", "incomplete": "未完成表", "constant": "定数表", "fc": "FC/AP 统计"}.get(kind, "完成表")
    body = _top("SCORES", title, "CN 唯一谱面 %s 张 · 当前绑定账号" % coverage.get("cn_library", "—"))
    if kind == "fc":
        fc = data.get("fc") or {}
        fs = data.get("sync") or {}
        def row(mapping):
            return "".join('<div><span>%s</span><b>%s</b></div>' % (_e(k), _e(mapping.get(k, 0))) for k in ("FC", "FC+", "AP", "AP+"))
        body += ('<div class="completion-fc"><div class="fc-box"><h3>全成绩（含宴/其他区域/未收录）</h3>'
                 '<div class="fc-row">%s</div></div><div class="fc-box"><h3>CN 非宴</h3><div class="fc-row">%s</div></div></div>'
                 '<div class="completion-fc"><div class="fc-box"><h3>全成绩 FS / SYNC</h3><div class="fc-row">%s</div></div>'
                 '<div class="fc-box"><h3>覆盖</h3><div class="fc-row">CN %s 首 · 缺 chart_stats %s</div></div></div>') % (
            row(fc.get("all") or {}), row(fc.get("cn") or {}),
            "".join('<div><span>%s</span><b>%s</b></div>' % (_e(k), _e((fs.get("all") or {}).get(k, 0))) for k in ("FS", "FS+", "FDX", "FDX+", "SYNC")),
            _e(coverage.get("cn_library", "—")), _e(coverage.get("stats_missing", "—")))
    else:
        body += '<div class="completion-grid">%s</div>' % "".join(
            '<div class="stat-box"><span>%s</span><b>%s</b></div>' % (_e(label), _e(value))
            for label, value in (
                ("CN 唯一分母", coverage.get("cn_library")),
                ("完成 ≥80%", coverage.get("complete")),
                ("未完成 <80%", coverage.get("incomplete")),
                ("未游玩", coverage.get("unplayed"))))
    extra = []
    for label, key in (("CN 匹配", "cn_matched"), ("宴", "utage"), ("其他区域", "other_region"),
                       ("区域未知", "unknown_region"), ("features 缺失", "missing_features"),
                       ("缺 chart_stats", "stats_missing")):
        if coverage.get(key):
            extra.append("%s %s" % (label, coverage.get(key)))
    body += '<section class="panel completion-gap"><strong>raw 成绩 %s 首</strong>；%s。<br>完成 = 有成绩且达成率 ≥80%%；未完成 = 有成绩但 <80%%；未游玩 = CN 无成绩；宴不参与 CN 分母。</section>' % (
        _e(coverage.get("raw_scores", "—")), _e("、".join(extra) if extra else "无额外缺口"))
    note = "分母为 CN 唯一谱面；网页全成绩页提供完整表与筛选"
    return _page(body, _footer(note, _site("scores")))


def _random_card(card, bridge):
    rec = card.get("recommendation") or {}
    if not rec:
        entry = card.get("entry") or {}
        title = entry.get("title") or "—"
        body = _top("RANDOM", "随机推分", "全 CN 曲池")
        entry_rings = _difficulty_rings(_song_rows(entry.get("chart_id")), [entry.get("chart_id")])
        if entry_rings:
            body += '<div class="panel" style="padding:11px 18px;margin-bottom:12px">%s</div>' % entry_rings
        body += ('<section class="panel random-card"><div>%s</div><div>'
                 '<h2 class="random-title">%s</h2>'
                 '<p class="random-meta">%s · 定数 %s</p>'
                 '</div></section>') % (
            _cover([entry.get("id"), _chart_prefix(entry.get("chart_id"))], title,
                   cls="cover random-cover", style="width:210px;height:210px"),
            _e(title), _e(entry.get("level_index") or "难度未知"),
            _e(_level(entry.get("level_value"))))
        return _page(body, _footer("随机推分：全 CN 曲池，排除 100.5%+。",
                                   _site("charts")))
    title = rec.get("title") or "—"
    mode = rec.get("mode")
    if rec.get("estimated") or mode == "unplayed":
        status = "未游玩 · 预估"
    elif mode == "b50":
        status = "B50 内"
    else:
        status = "B50 外 · 已游玩"
    strong = "、".join(hit.get("tag") for hit in (rec.get("strong_hits") or [])[:4]) or "—"
    groups = "、".join("%s（%+.2f）" % (ability.group_label(hit.get("group")), float(hit.get("residual") or 0))
                       for hit in (rec.get("group_hits") or [])[:3])
    weak = "、".join(hit.get("tag") for hit in (rec.get("weak_hits") or [])[:3])
    body = _top("RANDOM PUSH", "随机推分", "全 CN 曲池 · 强项匹配 + 吃分门槛")
    rec_rings = _difficulty_rings(_song_rows(rec.get("chart_id")), [rec.get("chart_id")])
    if rec_rings:
        body += '<div class="panel" style="padding:11px 18px;margin-bottom:12px">%s</div>' % rec_rings
    body += ('<section class="panel random-card"><div>%s</div>'
             '<div class="random-main">'
             '<div class="random-badges"><span class="random-badge">%s</span>'
             '<span class="random-badge subtle">%s %s</span></div>'
             '<h2 class="random-title">%s</h2>'
             '<p class="random-meta">%s · 定数 %s</p>'
             '<p class="random-strong">命中强项：%s</p>'
             '%s%s'
             '<div class="random-reason">%s</div>'
             '</div></section>') % (
        _cover([rec.get("song_id"), _chart_prefix(rec.get("chart_id"))], title,
               cls="cover random-cover", style="width:210px;height:210px"),
        _e(status), _e(rec.get("bucket_label") or "B50"), _e("末位 %s" % (rec.get("floor") if rec.get("floor") is not None else "—")),
        _e(title), _e(rec.get("difficulty_name") or "难度未知"), _e(_level(rec.get("level_num"))),
        _e(strong),
        ('<p class="random-meta">能力组：%s</p>' % _e(groups)) if groups else "",
        ('<p class="random-weak">注意弱项：%s（已降权）</p>' % _e(weak)) if weak else "",
        _e(rec.get("reason") or ""),
    )
    note = "全 CN 曲池；排除 ≥100.5%；B50 内看 Rating 提升，B50 外看对应档末位线；未游玩为预估；手序（旧称手）"
    link = _site("chart/%s" % card.get("index")) if card.get("index") is not None else _site("charts")
    return _page(body, _footer(note, link))


def _generic_card(card, bridge):
    title = card.get("title") or "查询结果"
    subtitle = card.get("subtitle") or ""
    text = card.get("text") or ""
    body = _top("MAIMAI LENS", title, subtitle)
    body += '<section class="panel generic-body"><pre class="generic-text">%s</pre></section>' % _e(text)
    note = card.get("note") or "数据来自当前本地服务；以网站页面为准"
    return _page(body, _footer(note, card.get("link") or _site()))


def _search_card(card, bridge):
    songs = card.get("songs") or []
    total = card.get("total", len(songs))
    body = _top("SONG SEARCH", "搜歌",
                "%s · 共 %s 条谱面 · 图中 %d 首歌" % (
                    card.get("query") or "关键词", total, len(songs)))
    body += ('<div class="ring-legend">'
             '<span><i class="diff-circle basic">B</i>Basic</span>'
             '<span><i class="diff-circle advanced">A</i>Advanced</span>'
             '<span><i class="diff-circle expert">E</i>Expert</span>'
             '<span><i class="diff-circle master">M</i>Master</span>'
             '<span><i class="diff-circle remaster">R</i>Re:Master</span>'
             '<em>圈旁数字 = 定数</em></div>')
    rows_html = []
    for song in songs:
        sid = song.get("song_id")
        title = song.get("title") or "—"
        rings = _difficulty_rings(_song_rows(song_id=sid), song.get("selected_chart_ids"))
        if not rings:
            continue
        rows_html.append(
            '<div class="song-row">%s'
            '<div class="song-info"><div class="song-title">%s</div>'
            '<div class="song-artist">%s</div></div>'
            '%s</div>' % (
                _cover([sid], title, cls="song-cover"),
                _e(title), _e(song.get("artist") or "曲师未知"), rings))
    if not rows_html:
        raise RuntimeError("search card has no chart rows")
    body += '<div class="song-list">%s</div>' % "".join(rows_html)
    note = "圈内字母按 B/A/E/M/R 对应五种难度，圈旁是定数；本首歌所有难度都列出，高亮圈 = 本次命中的难度。"
    return _page(body, _footer(note, _site("charts")))


def build_html(card, bridge):
    kind = card.get("type")
    if kind == "b50":
        return _b50_card(card, bridge)
    if kind == "recent":
        return _recent_card(card, bridge)
    if kind == "review":
        return _review_card(card, bridge)
    if kind == "ability":
        return _ability_card(card, bridge)
    if kind == "chain":
        return _chain_card(card, bridge)
    if kind == "completion":
        return _completion_card(card, bridge)
    if kind == "score":
        return _score_card(card, bridge)
    if kind == "random":
        return _random_card(card, bridge)
    if kind == "generic":
        return _generic_card(card, bridge)
    if kind == "search":
        return _search_card(card, bridge)
    raise ValueError("unknown card type: %s" % kind)


def caption(card):
    kind = card.get("type")
    if kind == "portrait":
        return card.get("caption") or "玩家能力画像"
    if kind == "b50":
        summary = card.get("summary") or {}
        return "B50 · %s · Rating %s" % (summary.get("player_name") or "当前玩家", summary.get("rating", "—"))
    if kind == "recent":
        data = card.get("data") or {}
        return "最近游玩 · %s 条" % len(data.get("activities") or [])
    if kind == "review":
        data = card.get("data") or {}
        return "回顾 · Rating %s" % ((data.get("summary") or {}).get("rating", "—"))
    if kind == "ability":
        data = card.get("data") or {}
        user = data.get("user") or {}
        name = user.get("name") or ""
        return "能力 · %sRating %s" % (
            (name + " · ") if name else "",
            data.get("rating") or user.get("rating") or "—")
    if kind == "chain":
        data = card.get("data") or {}
        target = data.get("target") or {}
        chains = data.get("chains") or []
        recommended = sorted(chains, key=lambda c: (-(float(c.get("average_similarity") or 0)), len(c.get("path") or [])))[0] if chains else {}
        return "练法 · %s · %s 首" % (target.get("title") or "—", len(recommended.get("path") or []))
    if kind == "completion":
        data = card.get("data") or {}
        c = data.get("coverage") or {}
        title = {"complete": "完成表", "incomplete": "未完成表", "constant": "定数表", "fc": "FC/AP 统计"}.get(
            card.get("kind"), "完成表")
        if card.get("kind") == "fc":
            fc = (data.get("fc") or {}).get("all") or {}
            return "FC/AP 统计 · FC %s / FC+ %s / AP %s / AP+ %s" % (
                fc.get("FC", 0), fc.get("FC+", 0), fc.get("AP", 0), fc.get("AP+", 0))
        return "%s · 完成 %s / 未完成 %s / 未游玩 %s" % (title, c.get("complete", "—"), c.get("incomplete", "—"), c.get("unplayed", "—"))
    if kind == "score":
        target = card.get("target") or {}
        score = card.get("score")
        return "查成绩 · %s%s" % (target.get("title") or "—",
                                 (" · " + _ach(score.get("achievement"))) if score else " · 未游玩")
    if kind == "random":
        rec = card.get("recommendation") or {}
        if rec:
            status = "未游玩预估" if rec.get("estimated") or rec.get("mode") == "unplayed" else (
                "B50 内" if rec.get("mode") == "b50" else "B50 外")
            return "随机推分 · %s · %s · %s" % (
                rec.get("title") or "—", rec.get("difficulty_name") or "难度未知", status)
        entry = card.get("entry") or {}
        return "随机 · %s · %s" % (entry.get("title") or "—", entry.get("level_index") or "难度未知")
    if kind == "search":
        return "搜歌 · %s 条谱面 · 图中 %s 首歌" % (card.get("total", "—"), len(card.get("songs") or []))
    return card.get("caption") or card.get("title") or "查询结果"


def _browser():
    explicit = os.environ.get("MAIMAI_LENS_CHROME")
    candidates = []
    if explicit:
        candidates.append(explicit)
    candidates.extend(glob.glob(str(BROWSER_CACHE / "chromium_headless_shell-*" /
                                    "chrome-headless-shell-mac-arm64" / "chrome-headless-shell")))
    candidates.extend(glob.glob(str(BROWSER_CACHE / "chromium_headless_shell-*" /
                                    "chrome-headless-shell-linux64" / "chrome-headless-shell")))
    candidates.extend(glob.glob(str(BROWSER_CACHE / "chromium-*" / "chrome-mac" / "Google Chrome for Testing.app" /
                                    "Contents" / "MacOS" / "Google Chrome for Testing")))
    candidates.extend(glob.glob(str(BROWSER_CACHE / "chromium-*" / "chrome-linux*" / "chrome")))
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for path in candidates:
        if path and Path(path).is_file():
            return str(path)
    raise RuntimeError("headless Chromium not available")


def _cache_parts(card, bridge):
    uid = str(card.get("uid") or "")
    data_dir = Path(bridge.data_dir)
    parts = [CARD_VERSION, str(card.get("type") or ""), uid, str(card.get("kind") or "")]
    if uid:
        raw_path = data_dir / "players" / uid / "raw.json"
        parts.append("raw:%s" % (raw_path.stat().st_mtime_ns if raw_path.is_file() else 0))
        hist = data_dir / "players" / uid / "history.jsonl"
        parts.append("hist:%s" % (hist.stat().st_mtime_ns if hist.is_file() else 0))
    for name in ("features.jsonl", "chart_stats.json", "segments.jsonl.gz"):
        path = data_dir / name
        parts.append("%s:%s" % (name, path.stat().st_mtime_ns if path.is_file() else 0))
    if card.get("type") == "score":
        target = card.get("target") or {}
        parts.append("chart:%s;%s" % (target.get("chart_id"), target.get("title")))
    if card.get("type") == "chain":
        parts.append("chain:%s" % (str(card.get("data", {}).get("target", {}).get("chart_id") or "")))
    if card.get("type") == "generic":
        parts.append("text:%s" % hashlib.sha256(str(card.get("text") or "").encode("utf-8")).hexdigest())
        parts.append("title:%s" % str(card.get("title") or ""))
    if card.get("type") == "search":
        parts.append("search:%s" % hashlib.sha256(str((
            card.get("query"), card.get("total"),
            [(s.get("song_id"), tuple(s.get("selected_chart_ids") or [])) for s in (card.get("songs") or [])],
        )).encode("utf-8")).hexdigest())
    return "\n".join(parts)


def render_card(card, bridge):
    """Render one card; return [absolute png path]."""
    if not card:
        return []
    if card.get("type") == "portrait":
        from . import qq_portrait
        return qq_portrait.render(card, bridge)
    browser = _browser()
    OUTBOX.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(OUTBOX, 0o755)
    except OSError:
        pass
    key = hmac.new(bridge.secret().encode("utf-8"), _cache_parts(card, bridge).encode("utf-8"),
                   hashlib.sha256).hexdigest()[:20]
    kind = re.sub(r"[^a-z0-9_-]", "", str(card.get("type") or "card"))
    target = OUTBOX / ("qq-%s-%s.jpg" % (kind, key))
    if target.is_file() and target.stat().st_size > 1024:
        return [str(target)]
    html_text = build_html(card, bridge)
    with tempfile.TemporaryDirectory(prefix="maimai-qqcard-") as temp:
        temp_dir = Path(temp)
        html_path = temp_dir / "card.html"
        png_path = temp_dir / "card.png"
        html_path.write_text(html_text, encoding="utf-8")
        uri = html_path.resolve().as_uri()
        headless_flag = os.environ.get("MAIMAI_LENS_HEADLESS", "--headless=new")
        profile_dir = temp_dir / "chrome-profile"
        common = [browser, headless_flag, "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                  "--allow-file-access-from-files", "--virtual-time-budget=3500",
                  "--user-data-dir=" + str(profile_dir), "--disable-dev-shm-usage",
                  "--no-first-run", "--no-default-browser-check"]
        measure = subprocess.run(common + ["--dump-dom", uri], capture_output=True, timeout=40)
        dom = measure.stdout.decode("utf-8", "replace")
        match = re.search(r'data-page-height="([0-9.]+)"', dom)
        height = int(math.ceil(float(match.group(1)))) if match else 0
        if height <= 0:
            raise RuntimeError("could not measure card height")
        height = max(320, min(height, 4096))
        shot = subprocess.run(common + [
            "--force-device-scale-factor=1", "--window-size=%d,%d" % (CARD_WIDTH, height),
            "--screenshot=" + str(png_path), uri,
        ], capture_output=True, timeout=40)
        if shot.returncode != 0 or not png_path.is_file() or png_path.stat().st_size <= 1024:
            raise RuntimeError("screenshot failed")
        jpg_path = png_path.with_suffix(".jpg")
        try:
            _to_jpeg(png_path, jpg_path)
        except Exception as exc:
            raise RuntimeError("jpeg conversion failed") from exc
        tmp_out = target.with_name(target.name + ".tmp")
        shutil.copy2(jpg_path, tmp_out)
        os.chmod(tmp_out, 0o644)
        os.replace(tmp_out, target)
    now = time.time()
    for old in list(OUTBOX.glob("qq-*.png")) + list(OUTBOX.glob("qq-*.jpg")):
        try:
            if now - old.stat().st_mtime > 7 * 86400:
                old.unlink()
        except OSError:
            pass
    return [str(target)]
