#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""字幕缓存：同一个视频不必二次转写。

用法：
    python scripts/transcript.py get  <编号> --vault "<库根>"
    python scripts/transcript.py save <transcript.txt> --bvid <编号> --vault "<库根>"
    python scripts/transcript.py list --vault "<库根>"

存到 <库根>/_字幕/<编号>.txt。
get 命中：打印字幕路径并退出码 0；没有：退出码 1（不造空文件）。
「编号」就是 meta.编号：B 站 BV…、YouTube 视频 id、抖音数字 id。
只用标准库。
"""

import argparse
import os
import re
import shutil
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

DIRNAME = "_字幕"


def clean_id(vid):
    v = re.sub(r"[^\w.-]+", "_", (vid or "").strip())
    return v.strip("_") or "unknown"


def path_of(vault, vid):
    return os.path.join(vault, DIRNAME, clean_id(vid) + ".txt")


def cmd_get(a):
    p = path_of(a.vault, a.vid)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        print(p)
        return 0
    print("库里没有这条视频的字幕缓存：%s" % p, file=sys.stderr)
    return 1


def cmd_save(a):
    if not os.path.exists(a.transcript):
        print("找不到字幕文件：%s" % a.transcript, file=sys.stderr)
        return 2
    p = path_of(a.vault, a.bvid)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.abspath(a.transcript) != os.path.abspath(p):
        shutil.copyfile(a.transcript, p)
    n = len(open(p, encoding="utf-8", errors="ignore").read())
    print("已存字幕：%s（%d 字）" % (p, n))
    return 0


def cmd_list(a):
    d = os.path.join(a.vault, DIRNAME)
    if not os.path.isdir(d):
        print("还没有字幕缓存（%s 不存在）" % d)
        return 0
    names = sorted(n for n in os.listdir(d) if n.endswith(".txt"))
    for n in names:
        p = os.path.join(d, n)
        print("%-24s %6d 字" % (n[:-4], len(open(p, encoding="utf-8", errors="ignore").read())))
    print("共 %d 条" % len(names))
    return 0


def main():
    ap = argparse.ArgumentParser(description="字幕缓存：同一视频不再二次转写")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("get", help="取字幕：命中打印路径（退出码 0），没有退出码 1")
    g.add_argument("vid", help="视频编号（meta.编号）")
    g.add_argument("--vault", required=True, help="知识库根目录")
    g.set_defaults(fn=cmd_get)

    s = sub.add_parser("save", help="存字幕：transcript.txt → <库根>/_字幕/<编号>.txt")
    s.add_argument("transcript", help="transcript.txt 路径")
    s.add_argument("--bvid", required=True, help="视频编号（meta.编号）")
    s.add_argument("--vault", required=True, help="知识库根目录")
    s.set_defaults(fn=cmd_save)

    l = sub.add_parser("list", help="看库里存了哪些字幕")
    l.add_argument("--vault", required=True, help="知识库根目录")
    l.set_defaults(fn=cmd_list)

    a = ap.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    sys.exit(main())