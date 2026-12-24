# -*- coding: utf-8 -*-
"""Read the local, field-trimmed Arcadegent China arcade snapshot."""
from __future__ import annotations

import gzip
import json
import math
import os
import re
import threading
import time
import urllib.request
from datetime import datetime, time as datetime_time, timedelta
from zoneinfo import ZoneInfo
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "data" / "arcades"
DATA_FILE = DEFAULT_DIR / "arcades-cn.jsonl.gz"
MANIFEST_FILE = DEFAULT_DIR / "manifest.json"
STATUS_URL = os.environ.get("MAIMAI_LENS_ISMaiDOWN_URL", "https://mai.chongxi.us/api/bot")
STATUS_ATTRIBUTION = {
    "name": "isMaiDown by Chongxi",
    "url": "https://mai.chongxi.us",
    "source_url": "https://mai.chongxi.us/api/bot",
}
STATUS_CACHE_SECONDS = 30.0
_STATUS_LOCK = threading.Lock()
_STATUS_CACHE = {"at": 0.0, "payload": None}
BEIJING = ZoneInfo("Asia/Shanghai")
OPEN_STATUS_NOTE = "按数据营业时间与当前北京时间估算，非实时。"
WEEKDAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DATA_LOCK = threading.Lock()
_DATA_CACHE = {"path": None, "mtime": None, "stores": [], "manifest": {}}


class ArcadeDataUnavailable(RuntimeError):
    pass


def _data_dir() -> Path:
    return Path(os.environ.get("MAIMAI_LENS_ARCADE_DATA", DEFAULT_DIR))


def _read_lines(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_stores() -> list[dict]:
    file_path = _data_dir() / "arcades-cn.jsonl.gz"
    if not file_path.is_file():
        raise ArcadeDataUnavailable("机厅数据尚未构建：请运行 scripts/update_arcades.py")
    mtime = file_path.stat().st_mtime
    with _DATA_LOCK:
        if _DATA_CACHE["path"] == str(file_path) and _DATA_CACHE["mtime"] == mtime:
            return _DATA_CACHE["stores"]
        stores = _read_lines(file_path)
        manifest_path = file_path.parent / "manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            manifest = {}
        _DATA_CACHE.update({"path": str(file_path), "mtime": mtime, "stores": stores, "manifest": manifest})
        return stores


def load_manifest() -> dict:
    load_stores()
    return dict(_DATA_CACHE["manifest"])


def _machine_groups(store: dict) -> set[str]:
    return {str(a.get("machine_group") or "") for a in (store.get("arcades") or []) if a.get("machine_group")}


def _has_machine(store: dict, machine: str) -> bool:
    if not machine or machine == "all":
        return True
    return machine in _machine_groups(store)


def maimai_quantity_info(store: dict) -> dict:
    """Return the maimai quantity without guessing missing/unknown values."""
    entries = [
        arcade for arcade in (store.get("arcades") or [])
        if str(arcade.get("machine_group") or "") == "maimai"
    ]
    if not entries:
        return {"has_maimai": False, "known": False, "quantity": None}
    total = 0
    for arcade in entries:
        raw = arcade.get("quantity")
        if raw is None or raw == "" or isinstance(raw, bool):
            return {"has_maimai": True, "known": False, "quantity": None}
        try:
            quantity = int(raw)
        except (TypeError, ValueError):
            return {"has_maimai": True, "known": False, "quantity": None}
        if quantity < 0:
            return {"has_maimai": True, "known": False, "quantity": None}
        total += quantity
    return {"has_maimai": True, "known": True, "quantity": total}


def maimai_quantity(store: dict) -> int | None:
    good = maimai_quantity_info(store)
    return good["quantity"] if good["known"] else None


def _now_beijing(now=None) -> datetime:
    if now is None:
        return datetime.now(BEIJING)
    if now.tzinfo is None:
        return now.replace(tzinfo=BEIJING)
    return now.astimezone(BEIJING)


def _parse_clock(text) -> int | None:
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(text or ""))
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return None
    return hour * 60 + minute


def _parse_opening_row(row: dict) -> dict | None:
    if not isinstance(row, dict):
        return None
    day = str(row.get("day") or "").strip().lower()
    if day not in WEEKDAY_KEYS:
        return None
    open_min = _parse_clock(row.get("open"))
    if open_min is None:
        return None
    close_text = str(row.get("close") or "").strip()
    match = re.fullmatch(r"(?:\+(\d+)\s+)?(\d{1,2}):(\d{2})", close_text)
    if not match:
        return None
    offset = int(match.group(1) or 0)
    close_hour, close_minute = int(match.group(2)), int(match.group(3))
    if close_hour > 23 or close_minute > 59 or offset > 2:
        return None
    close_min = close_hour * 60 + close_minute
    if offset == 0 and close_min <= open_min:
        offset = 1
    return {
        "day": WEEKDAY_KEYS.index(day),
        "open": open_min,
        "close": close_min,
        "offset": offset,
    }


def opening_status(store: dict, now=None) -> dict:
    """Estimate open/closed/unknown using the stored weekly hours."""
    rows = store.get("opening_hours") or []
    if not rows:
        return {"status": "unknown", "label": "未知", "note": OPEN_STATUS_NOTE}
    parsed = []
    valid_days = set()
    invalid_days = set()
    for row in rows:
        item = _parse_opening_row(row)
        day = str((row or {}).get("day") or "").strip().lower() if isinstance(row, dict) else ""
        if item is None:
            if day in WEEKDAY_KEYS:
                invalid_days.add(WEEKDAY_KEYS.index(day))
            continue
        parsed.append(item)
        valid_days.add(item["day"])
    if not parsed:
        return {"status": "unknown", "label": "未知", "note": OPEN_STATUS_NOTE}
    current = _now_beijing(now)
    weekday = current.weekday()
    for item in parsed:
        previous_days = (weekday - item["day"]) % 7
        start_date = current.date() - timedelta(days=previous_days)
        open_dt = datetime.combine(
            start_date, datetime_time(item["open"] // 60, item["open"] % 60), tzinfo=current.tzinfo
        )
        close_dt = datetime.combine(
            start_date + timedelta(days=item["offset"]),
            datetime_time(item["close"] // 60, item["close"] % 60),
            tzinfo=current.tzinfo,
        )
        if open_dt <= current < close_dt:
            return {"status": "open", "label": "营业中", "note": OPEN_STATUS_NOTE}
    if weekday in valid_days and weekday not in invalid_days:
        return {"status": "closed", "label": "已打烊", "note": OPEN_STATUS_NOTE}
    return {"status": "unknown", "label": "未知", "note": OPEN_STATUS_NOTE}


def filter_stores(stores: Iterable[dict], *, q: str = "", province: str = "",
                  city: str = "", machine: str = "all", maimai_qty: str = "all",
                  map_filter: str = "all", open_filter: str = "all", now=None) -> list[dict]:
    q = (q or "").strip().lower()
    province = (province or "").strip()
    city = (city or "").strip()
    machine = (machine or "all").strip()
    maimai_qty = (maimai_qty or "all").strip()
    map_filter = (map_filter or "all").strip()
    open_filter = (open_filter or "all").strip()
    if maimai_qty not in ("all", "1", "2", "4", "unknown"):
        maimai_qty = "all"
    if map_filter not in ("all", "map", "list"):
        map_filter = "all"
    if open_filter not in ("all", "open", "closed", "unknown"):
        open_filter = "all"
    checked_now = _now_beijing(now) if open_filter != "all" else None
    out = []
    for store in stores:
        if not _has_machine(store, machine):
            continue
        if province and store.get("province") != province:
            continue
        if city and store.get("city") != city:
            continue
        quantity = maimai_quantity_info(store)
        if maimai_qty == "unknown":
            if not quantity["has_maimai"] or quantity["known"]:
                continue
        elif maimai_qty != "all":
            if not quantity["known"] or int(quantity["quantity"] or 0) < int(maimai_qty):
                continue
        if map_filter == "map" and _coord(store) is None:
            continue
        if map_filter == "list" and _coord(store) is not None:
            continue
        if open_filter != "all":
            state = opening_status(store, checked_now)["status"]
            if state != open_filter:
                continue
        if q:
            parts = [
                store.get("name"), store.get("name_pinyin"), store.get("address"),
                store.get("transport"), store.get("province"), store.get("city"),
                store.get("county"),
            ]
            parts.extend(a.get("title_name") for a in (store.get("arcades") or []))
            if q not in "\n".join(str(p or "") for p in parts).lower():
                continue
        out.append(store)
    return out


def _coord(store: dict) -> tuple[float, float] | None:
    if store.get("coord_system") != "gcj02":
        return None
    try:
        lat = float(store.get("latitude"))
        lng = float(store.get("longitude"))
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return lat, lng


def summary(store: dict, now=None) -> dict:
    arcades = store.get("arcades") or []
    groups = sorted({a.get("machine_group").split("exact:", 1)[-1] for a in arcades if a.get("machine_group")})
    quantity = maimai_quantity_info(store)
    state = opening_status(store, now)
    return {
        "id": store.get("id"),
        "name": store.get("name"),
        "address": store.get("address"),
        "province": store.get("province"),
        "city": store.get("city"),
        "county": store.get("county"),
        "coord_system": store.get("coord_system"),
        "latitude": store.get("latitude"),
        "longitude": store.get("longitude"),
        "map_eligible": _coord(store) is not None,
        "source": store.get("source"),
        "price": store.get("price"),
        "arcade_count": sum(1 for a in arcades),
        "maimai": quantity["has_maimai"],
        "maimai_quantity": quantity["quantity"],
        "maimai_quantity_known": quantity["known"],
        "open_status": state["status"],
        "open_label": state["label"],
        "machine_groups": groups[:6],
        "machine_names": [a.get("title_name") for a in arcades[:6]],
    }


def meta() -> dict:
    stores = load_stores()
    manifest = load_manifest()
    machine_counts = Counter()
    machine_labels = {}
    for store in stores:
        groups = Counter()
        for arcade in store.get("arcades") or []:
            group = str(arcade.get("machine_group") or "")
            if group and group not in groups:
                groups[group] += 1
                machine_counts[group] += 1
                machine_labels[group] = arcade.get("title_name")
    group_labels = {
        "maimai": "舞萌 DX", "taiko": "太鼓之达人", "chunithm": "CHUNITHM",
        "sdvx": "SOUND VOLTEX", "iidx": "beatmania IIDX", "ddr": "DanceDanceRevolution",
        "jubeat": "jubeat", "wacca": "WACCA", "ongeki": "オンゲキ", "gitadora": "GITADORA",
        "piu": "Pump It Up",
    }
    machines = [
        {"key": key, "label": group_labels.get(key, label), "count": machine_counts[key]}
        for key, label in sorted(machine_labels.items(), key=lambda item: (-machine_counts[item[0]], item[1] or ""))
    ]
    provinces = Counter(str(s.get("province") or "") for s in stores if s.get("province"))
    cities = Counter((str(s.get("province") or ""), str(s.get("city") or "")) for s in stores if s.get("city"))
    city_list = [
        {"province": province, "name": city, "count": count}
        for (province, city), count in sorted(cities.items())
    ]
    province_list = [{"name": name, "count": count} for name, count in sorted(provinces.items())]
    counts = {
        "stores": len(stores),
        "maimai": sum(1 for s in stores if _has_machine(s, "maimai")),
        "gcj02": sum(1 for s in stores if s.get("coord_system") == "gcj02"),
        "maimai_gcj02": sum(1 for s in stores if _has_machine(s, "maimai") and s.get("coord_system") == "gcj02"),
        "no_coord": sum(1 for s in stores if not s.get("coord_system")),
    }
    origin = manifest.get("source") or {}
    return {
        "ok": True,
        "scope": "CN",
        "license": manifest.get("license") or "MPL-2.0",
        "snapshot_at": origin.get("upstream_manifest_generated_at") or manifest.get("built_at"),
        "source": origin,
        "data": {
            "path": "data/arcades/arcades-cn.jsonl.gz",
            "manifest": "/api/arcades/manifest",
            "license_file": "/api/arcades/license",
            "source_readme": "/api/arcades/source",
            "source_manifest": "/api/arcades/source-manifest",
        },
        "counts": {**counts, "maimai_quantity_unknown": sum(
            1 for s in stores
            if maimai_quantity_info(s)["has_maimai"] and not maimai_quantity_info(s)["known"]
        )},
        "machines": machines,
        "provinces": province_list,
        "cities": city_list,
        "map_note": "地图只叠加 coord_system=gcj02 的门店（中国大陆/港澳）；台湾、海外 WGS-84 与无坐标门店在列表/详情中保留，不直接叠加到 GCJ-02 瓦片。",
        "attribution": {
            "dataset": "Arcadegent merged arcade dataset · MPL-2.0",
            "repository": "https://github.com/Vorest3679/Arcadegent",
            "map_base": "高德地图栅格瓦片（GCJ-02；无需项目自备 key）",
            "sources": [
                {"name": "BEMANICN 全国音游地图", "url": "https://map.bemanicn.com"},
                {"name": "nearcade", "url": "https://nearcade.cn"},
                {"name": "Zenius -I- vanisher.com", "url": "https://zenius-i-vanisher.com/v5.2/arcades.php"},
            ],
        },
    }


def _sort_stores(stores: list[dict], sort: str) -> None:
    if sort == "maimai_desc":
        def quantity_key(store):
            info = maimai_quantity_info(store)
            if info["has_maimai"] and info["known"]:
                group = 0
                quantity = -int(info["quantity"] or 0)
            elif info["has_maimai"]:
                group = 1
                quantity = 0
            else:
                group = 2
                quantity = 0
            return (group, quantity, str(store.get("province") or ""),
                    str(store.get("city") or ""), str(store.get("name") or ""),
                    int(store.get("id") or 0))
        stores.sort(key=quantity_key)
        return
    if sort == "name":
        stores.sort(key=lambda s: (
            str(s.get("name_pinyin") or s.get("name") or ""), str(s.get("name") or ""),
            str(s.get("city") or ""), int(s.get("id") or 0)
        ))
        return
    stores.sort(key=lambda s: (str(s.get("province") or ""), str(s.get("city") or ""),
                               str(s.get("name") or ""), int(s.get("id") or 0)))


def list_stores(*, q: str = "", province: str = "", city: str = "", machine: str = "all",
                maimai_qty: str = "all", map_filter: str = "all",
                open_filter: str = "all", sort: str = "default",
                page: int = 1, page_size: int = 40, now=None) -> dict:
    stores = load_stores()
    base_total = len(filter_stores(stores, machine=machine))
    filtered = filter_stores(
        stores, q=q, province=province, city=city, machine=machine,
        maimai_qty=maimai_qty, map_filter=map_filter, open_filter=open_filter, now=now,
    )
    sort = (sort or "default").strip()
    _sort_stores(filtered, sort)
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 40)))
    total = len(filtered)
    pages = max(1, math.ceil(total / page_size))
    page = min(page, pages)
    start = (page - 1) * page_size
    items = [summary(s, now) for s in filtered[start:start + page_size]]
    return {
        "ok": True, "total": total, "base_total": base_total,
        "page": page, "page_size": page_size, "pages": pages,
        "items": items,
        "counts": {
            "filtered": total, "base_total": base_total,
            "map_eligible": sum(1 for s in filtered if _coord(s) is not None),
        },
    }


def map_payload(*, q: str = "", province: str = "", city: str = "", machine: str = "all",
                maimai_qty: str = "all", map_filter: str = "all",
                open_filter: str = "all", now=None) -> dict:
    stores = load_stores()
    filtered = filter_stores(
        stores, q=q, province=province, city=city, machine=machine,
        maimai_qty=maimai_qty, map_filter=map_filter, open_filter=open_filter, now=now,
    )
    if map_filter == "list":
        return {
            "ok": True, "scope": "stores" if city else "cities", "city": city,
            "total": len(filtered), "map_eligible": 0, "items": [],
            "map_filter": "list",
            "note": "当前筛选为仅列表，地图不显示点位；WGS-84/无坐标门店仍在列表。",
        }
    if city:
        points = []
        for s in filtered:
            coord = _coord(s)
            if coord is None:
                continue
            points.append({
                "id": s.get("id"), "name": s.get("name"), "city": s.get("city"),
                "province": s.get("province"), "latitude": coord[0], "longitude": coord[1],
                "maimai": _has_machine(s, "maimai"),
            })
        return {
            "ok": True, "scope": "stores", "city": city,
            "total": len(filtered), "map_eligible": len(points), "items": points,
            "map_filter": map_filter,
            "note": "只返回 GCJ-02 点位；WGS-84/无坐标门店在列表和详情中。",
        }
    buckets = defaultdict(list)
    for s in filtered:
        coord = _coord(s)
        if coord is None:
            continue
        buckets[(s.get("province") or "", s.get("city") or "")].append((coord, s))
    items = []
    for (province_name, city_name), rows in sorted(buckets.items()):
        lat = sum(c[0] for c, _ in rows) / len(rows)
        lng = sum(c[1] for c, _ in rows) / len(rows)
        items.append({
            "province": province_name, "city": city_name,
            "count": len(rows), "latitude": lat, "longitude": lng,
            "maimai": sum(1 for _, s in rows if _has_machine(s, "maimai")),
        })
    return {
        "ok": True, "scope": "cities", "items": items,
        "total": len(filtered), "map_eligible": sum(len(v) for v in buckets.values()),
        "map_filter": map_filter,
        "note": "城市级聚合；点击城市再按城市加载 GCJ-02 门店点位。",
    }


def manifest_text() -> str:
    path = _data_dir() / "manifest.json"
    return path.read_text(encoding="utf-8") if path.is_file() else "{}"


def license_text() -> str:
    path = _data_dir() / "LICENSE"
    if not path.is_file():
        raise ArcadeDataUnavailable("机厅数据许可证文件缺失")
    return path.read_text(encoding="utf-8")


def source_readme_text() -> str:
    path = _data_dir() / "SOURCE_README.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def source_manifest() -> dict:
    path = _data_dir() / "arcadegent-manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def detail(store_id: int) -> dict | None:
    for store in load_stores():
        if int(store.get("id") or 0) == int(store_id):
            out = dict(store)
            quantity = maimai_quantity_info(store)
            state = opening_status(store)
            out["map_eligible"] = _coord(store) is not None
            out["coord_label"] = {"gcj02": "GCJ-02（高德/腾讯）", "wgs84": "WGS-84（GPS）"}.get(
                out.get("coord_system") or "", "无坐标")
            out["maimai_quantity"] = quantity["quantity"]
            out["maimai_quantity_known"] = quantity["known"]
            out["open_status"] = state["status"]
            out["open_label"] = state["label"]
            out["open_note"] = state["note"]
            return out
    return None


def _parse_status(raw: dict) -> dict:
    services = []
    for item in raw.get("services") or []:
        if not isinstance(item, dict):
            continue
        services.append({
            "key": item.get("key"), "name": item.get("name"), "state": item.get("state"),
            "state_text": item.get("state_text"), "latency": item.get("latency"),
            "duration_text": item.get("duration_text"),
        })
    return {
        "version": raw.get("version"),
        "timestamp": raw.get("timestamp"),
        "verdict": raw.get("verdict") or raw.get("status"),
        "verdict_text": raw.get("verdict_text") or raw.get("status_text"),
        "summary": raw.get("summary"),
        "services": services,
        "broadcast": raw.get("broadcast"),
        "reports": raw.get("reports"),
        "url": raw.get("url") or "https://mai.chongxi.us",
    }


def _fetch_status() -> dict:
    request = urllib.request.Request(
        STATUS_URL, headers={"Accept": "application/json", "User-Agent": "maimai-lens arcade-status"}
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        raw = json.loads(response.read().decode("utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("unexpected status payload")
    return _parse_status(raw)


def status() -> dict:
    now = time.time()
    with _STATUS_LOCK:
        cached = _STATUS_CACHE["payload"]
        if cached is not None and now - float(_STATUS_CACHE["at"]) < STATUS_CACHE_SECONDS:
            payload = dict(cached)
            payload["cached"] = True
            payload["age_seconds"] = round(now - float(_STATUS_CACHE["at"]), 1)
            return payload
    try:
        data = _fetch_status()
        payload = {
            "ok": True, "available": True, "source": STATUS_ATTRIBUTION,
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "data": data,
            "cached": False, "age_seconds": 0,
        }
    except Exception as exc:  # network/CORS/upstream changes must not break the page
        payload = {
            "ok": False, "available": False, "source": STATUS_ATTRIBUTION,
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "error": "服务器状态暂不可用（%s）" % type(exc).__name__,
            "cached": False, "age_seconds": 0,
        }
    with _STATUS_LOCK:
        _STATUS_CACHE.update({"at": now, "payload": payload})
    return payload


def clear_caches() -> None:
    with _DATA_LOCK:
        _DATA_CACHE.update({"path": None, "mtime": None, "stores": [], "manifest": {}})
    with _STATUS_LOCK:
        _STATUS_CACHE.update({"at": 0.0, "payload": None})
