#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local QQ-bot bridge CLI (image-first commands / bind / B50 / status / unbind).

Image-first entry for the QQ group agent (returns JSON):
    python scripts/qq_bridge.py command --openid "$openid" --text "$text"
    # => {"ok": ..., "caption": ..., "images": ["/.../qq-outbox/..."],
    #     "link": ..., "fallback_text": ...}
    # If images is non-empty, send caption + images. Otherwise send fallback_text.

Legacy/plain-text entry and binding helpers:
    python scripts/qq_bridge.py handle --openid "$openid" --text "B50"
    python scripts/qq_bridge.py handle --openid "$openid" --text "绑定 123456" \
        --nickname "$nickname" --group-openid "$group_openid"
    python scripts/qq_bridge.py --json handle --openid "$openid" --text "B50"

The CLI reads the local binding store directly, so it is not reachable from the
network. It never prints the QQ openid, a binding code, or a token; image paths
under the configured QQ outbox are intentional return values. A token is only
needed by the optional loopback HTTP bridge.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from maimai_lens import arcade_queue, qq_bridge, paths  # noqa: E402
from maimai_lens.qq_bridge import QQBridgeError  # noqa: E402


def _openid(args) -> str:
    return (getattr(args, "openid", None) or os.environ.get("QQ_OPENID") or "").strip()


def _group_openid(args) -> str:
    return (getattr(args, "group_openid", None) or os.environ.get("QQ_GROUP_OPENID") or "").strip()


def _nickname(args) -> str:
    return (getattr(args, "nickname", None) or os.environ.get("QQ_NICKNAME") or "").strip()


def _json_out(payload) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _time_local(value) -> str:
    return qq_bridge._format_time(value)


def _status_text(status: dict) -> str:
    if not status.get("bound"):
        return "尚未绑定 QQ。"
    nickname = status.get("nickname") or "QQ 用户"
    return "已绑定 QQ：%s（%s），绑定时间：%s" % (
        nickname, status.get("hint") or "标识 —", _time_local(status.get("boundAt")))


def _bind(bridge, args, code=None) -> int:
    openid = _openid(args)
    if not openid:
        print("缺少 QQ 用户标识，请由 QQ 机器人传入 openid。")
        return 0
    try:
        result = bridge.bind(
            code if code is not None else args.code,
            openid,
            nickname=_nickname(args),
            group_openid=_group_openid(args),
        )
    except QQBridgeError as exc:
        if args.json:
            _json_out({"ok": False, "error": exc.message, "code": exc.code})
        else:
            print(exc.message)
        return 0
    if args.json:
        _json_out(result)
    else:
        print(result.get("message") or "绑定成功。")
    return 0


def _b50(bridge, args) -> int:
    openid = _openid(args)
    if not openid:
        print("缺少 QQ 用户标识，请由 QQ 机器人传入 openid。")
        return 0
    try:
        summary = bridge.b50_for_openid(openid)
    except QQBridgeError as exc:
        if args.json:
            _json_out({"ok": False, "error": exc.message, "code": exc.code})
        else:
            print(exc.message)
        return 0
    if args.json:
        _json_out({"ok": True, "summary": summary, "text": qq_bridge.format_b50_text(summary)})
    else:
        print(qq_bridge.format_b50_text(summary))
    return 0


def _status(bridge, args) -> int:
    openid = _openid(args)
    if not openid:
        print("缺少 QQ 用户标识，请由 QQ 机器人传入 openid。")
        return 0
    status = bridge.status_by_openid(openid)
    if args.json:
        _json_out({"ok": True, "status": status})
    else:
        print(_status_text(status))
    return 0


def _unbind(bridge, args) -> int:
    openid = _openid(args)
    if not openid:
        print("缺少 QQ 用户标识，请由 QQ 机器人传入 openid。")
        return 0
    result = bridge.unbind_by_openid(openid)
    if args.json:
        _json_out(result)
    else:
        print(result.get("message") or "已解绑 QQ")
    return 0


def _rich_command(bridge, args) -> int:
    """Full image-first structured reply for the QQ group agent."""
    from maimai_lens import qq_commands
    # The full QR login pulls in vendor code whose logs/warnings may write to
    # stdout. Keep stdout reserved for the single JSON payload the QQ tool reads.
    with _stdout_to_stderr():
        result = qq_commands.dispatch_rich(
            bridge,
            _openid(args),
            str(args.text or ""),
            nickname=_nickname(args),
            group_openid=_group_openid(args),
            image_path=getattr(args, "image_path", None) or None,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0


@contextlib.contextmanager
def _stdout_to_stderr():
    """Route fd 1 (including child processes) to stderr while doing QR work."""
    sys.stdout.flush()
    saved = os.dup(1)
    try:
        os.dup2(2, 1)
        yield
    finally:
        sys.stdout.flush()
        os.dup2(saved, 1)
        os.close(saved)


def _handle(bridge, args) -> int:
    if args.json:
        return _rich_command(bridge, args)
    raw = unicodedata.normalize("NFKC", str(args.text or "")).strip()
    # groupPrompt normally removes the mention; also accept "@机器人 B50".
    text = re.sub(r"^@\S+\s*", "", raw).strip()
    if not text:
        print("请直接发 B50 查询成绩，或发“绑定 123456”关联网站账号（不要加 ! 或 #）。")
        return 0
    if "!" in text or "#" in text or text.startswith("/"):
        print("命令不需要 !、# 或 / 等特殊符号；请直接发 B50 或 绑定 123456。")
        return 0
    if text.lower() == "b50":
        return _b50(bridge, args)
    match = re.fullmatch(r"绑定\s*([0-9]{6})", text)
    if match:
        return _bind(bridge, args, code=match.group(1))
    print("暂不支持这个命令。请发 B50 查询成绩，或发“绑定 123456”绑定 QQ（不需要特殊符号）。")
    return 0


def _notifications(args) -> int:
    data_dir = args.data_dir
    if args.ack is not None:
        result = arcade_queue.ack_notification(data_dir, args.ack)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.fail is not None:
        result = arcade_queue.fail_notification(data_dir, args.fail, args.error or "send_failed")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.export_targets:
        result = arcade_queue.export_targets(data_dir, args.export_targets, limit=args.limit or 200)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    result = arcade_queue.notifications_pending(data_dir, limit=args.limit or 100)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _group_id_from_args(args) -> str:
    group_id = _group_openid(args)
    if not group_id and getattr(args, "group_file", None):
        import json as _json
        payload = _json.loads(Path(args.group_file).read_text(encoding="utf-8"))
        group_id = str(payload.get("groupOpenid") or "").strip()
    return group_id


def _queue_admin(bridge, args) -> int:
    if args.sweep:
        result = arcade_queue.sweep(bridge.data_dir)
        print(json.dumps({"ok": True, **result}, ensure_ascii=False, indent=2))
        return 0
    if args.clear_all or args.clear_store:
        if args.clear_all:
            result = arcade_queue.admin_clear(bridge.data_dir, all_stores=True)
        else:
            result = arcade_queue.admin_clear(bridge.data_dir, arcade_id=int(args.clear_store))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.set_default:
        group_id = _group_id_from_args(args)
        if not group_id:
            print(json.dumps({"ok": False, "error": "缺少群标识；请提供 --group-file 或 QQ_GROUP_OPENID。"},
                             ensure_ascii=False, indent=2))
            return 0
        if not args.store_id:
            print(json.dumps({"ok": False, "error": "缺少 --store-id。"}, ensure_ascii=False, indent=2))
            return 0
        store, machines = arcade_queue.resolve_store(args.store_id)
        result = arcade_queue.set_group_default(bridge.data_dir, bridge.group_hash(group_id), store)
        print(json.dumps({"ok": True, "default": result, "machine_count": machines}, ensure_ascii=False,
                         indent=2))
        return 0
    result = arcade_queue.admin_list(bridge.data_dir, active_only=not args.all)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=paths.DATA_DIR,
                        help="private data directory (default: MAIMAI_LENS_DATA or repo data/)")
    parser.add_argument("--json", action="store_true", help="machine-readable JSON output")
    sub = parser.add_subparsers(dest="command", required=True)

    bind = sub.add_parser("bind", help="bind a QQ openid with a 6-digit code")
    bind.add_argument("--code", required=True)
    bind.add_argument("--openid", default="")
    bind.add_argument("--nickname", default="")
    bind.add_argument("--group-openid", default="")

    b50 = sub.add_parser("b50", help="print the bound player's B50 summary")
    b50.add_argument("--openid", default="")

    status = sub.add_parser("status", help="show whether the QQ is bound")
    status.add_argument("--openid", default="")

    unbind = sub.add_parser("unbind", help="unbind by QQ openid")
    unbind.add_argument("--openid", default="")

    handle = sub.add_parser("handle", help="handle a plain QQ group command (legacy text output)")
    handle.add_argument("--text", required=True)
    handle.add_argument("--openid", default="")
    handle.add_argument("--nickname", default="")
    handle.add_argument("--group-openid", default="")
    handle.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="output the image-first structured JSON (same as command)")

    command = sub.add_parser("command", help="image-first structured JSON command for the QQ group agent")
    command.add_argument("--text", required=True)
    command.add_argument("--image-path", default="", help="local QR screenshot path (optional)")
    command.add_argument("--openid", default="")
    command.add_argument("--nickname", default="")
    command.add_argument("--group-openid", default="")

    notifications = sub.add_parser("notifications", help="list / acknowledge / export queue notifications")
    notifications.add_argument("--list", action="store_true", help="list pending notifications (default)")
    notifications.add_argument("--ack", type=int, default=None, help="mark notification as sent")
    notifications.add_argument("--fail", type=int, default=None, help="record a failed send attempt")
    notifications.add_argument("--error", default="", help="failure text to record")
    notifications.add_argument("--export-targets", default="", metavar="PATH",
                               help="write a local 600 target map (openids are not printed)")
    notifications.add_argument("--limit", type=int, default=100)

    admin = sub.add_parser("queue-admin", help="local queue maintenance / default-store setup")
    admin.add_argument("--list", action="store_true", help="list active queue entries (default)")
    admin.add_argument("--all", action="store_true", help="include closed entries in --list")
    admin.add_argument("--sweep", action="store_true", help="expire old entries and promote next")
    admin.add_argument("--clear-all", action="store_true", help="cancel all active entries")
    admin.add_argument("--clear-store", type=int, default=None, metavar="ID")
    admin.add_argument("--set-default", action="store_true", help="set a group's default store")
    admin.add_argument("--store-id", type=int, default=None, metavar="ID")
    admin.add_argument("--group-file", default="", metavar="PATH",
                       help="JSON containing groupOpenid (local 600 file; identifier is never printed)")
    admin.add_argument("--group-openid", default="", help="group identifier (or QQ_GROUP_OPENID / --group-file)")
    return parser


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    bridge = qq_bridge.QQBridge(args.data_dir)
    try:
        if args.command == "bind":
            return _bind(bridge, args)
        if args.command == "b50":
            return _b50(bridge, args)
        if args.command == "status":
            return _status(bridge, args)
        if args.command == "unbind":
            return _unbind(bridge, args)
        if args.command == "handle":
            return _handle(bridge, args)
        if args.command == "command":
            return _rich_command(bridge, args)
        if args.command == "notifications":
            return _notifications(args)
        if args.command == "queue-admin":
            return _queue_admin(bridge, args)
    except Exception as exc:
        if args.json:
            _json_out({"ok": False, "error": "QQ 桥接服务暂不可用，请稍后重试"})
        else:
            print("QQ 桥接服务暂不可用，请稍后重试")
        if os.environ.get("QQ_BRIDGE_DEBUG"):
            sys.stderr.write("qq_bridge error: %s: %s\n" % (type(exc).__name__, exc))
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
