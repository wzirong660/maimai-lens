# -*- coding: utf-8 -*-
"""Unified command line entry point.

    python -m maimai_lens <command> [args...]

Commands:
    build-features   parse simai charts into features.jsonl
    segment          split a target chart into difficulty sections
    chain            DP path search (similarity + intensity guards)
    greedy           greedy nearest-neighbour chain
    focus            greedy chain restricted to focus tags (alias of greedy)
    weak             DP chain boosted by your weak tags
    b50              B50 / play-count analysis
"""
from __future__ import annotations

import sys


COMMANDS = {
    "build-features": ("maimai_lens.extract_features", "main"),
    "segment": ("maimai_lens.segment", "main"),
    "chain": ("maimai_lens.chain", "main"),
    "greedy": ("maimai_lens.greedy", "main"),
    "weak": ("maimai_lens.weak_chain", "main"),
    "b50": ("maimai_lens.b50", "main"),
}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "focus":
        cmd = "greedy"
    if cmd not in COMMANDS:
        print("unknown command: %s\n" % cmd, file=sys.stderr)
        print(__doc__, file=sys.stderr)
        return 2
    modname, func = COMMANDS[cmd]
    mod = __import__(modname, fromlist=[func])
    old = sys.argv
    try:
        sys.argv = ["maimai-lens-" + cmd] + rest
        getattr(mod, func)()
    finally:
        sys.argv = old
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
