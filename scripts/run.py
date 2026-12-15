#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条命令跑完出稿流水线：scaffold → check → library（书架 + 索引 + 总台）。

用法：
    python scripts/run.py spec.json --out "<库>/01-编程基础/某某-速读报告.html" \
        --md "<库>/01-编程基础/某某.md" --vault "<库>"

    python scripts/run.py spec.json --out 报告.html        # 只出稿 + 质检
    python scripts/run.py --vault "<库>"                    # 只刷书架与总台
    python scripts/run.py --find DNS --vault "<库>"         # 我是不是看过讲 DNS 的视频？

为什么是一个脚本：原来三步要起三个解释器、三次把输出读回来。
现在三个阶段在同一个进程里跑，中间结果走返回值，只在最后回几行结论。
"""

import argparse
import importlib
import os
import sys
import time

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

scaffold = importlib.import_module("scaffold")
checker = importlib.import_module("check")
library = importlib.import_module("library")


def main():
    ap = argparse.ArgumentParser(description="出稿流水线：scaffold → check → library")
    ap.add_argument("spec", nargs="?", help="spec.json；只刷书架或只查找时省略")
    ap.add_argument("--out", help="报告 HTML 路径")
    ap.add_argument("--md", help="笔记 .md 路径")
    ap.add_argument("--vault", help="知识库根目录，给了就在最后刷书架 / 索引 / 总台")
    ap.add_argument("--find", help="在库里按关键词找书，不出稿")
    ap.add_argument("--no-check", action="store_true", help="跳过质检（不推荐）")
    ap.add_argument("--strict", action="store_true", help="把质检的提示也当失败")
    ap.add_argument("--today", help="书架更新日期，默认今天")
    ap.add_argument("--time", action="store_true", help="打印各阶段耗时")
    ap.add_argument("--quiet", action="store_true", help="不打印 spec 的逐条提示")
    a = ap.parse_args()
    t0 = time.perf_counter()
    marks = []

    def mark(name):
        marks.append((name, time.perf_counter() - t0))

    if a.find:
        if not a.vault:
            sys.exit("--find 需要同时给 --vault")
        items = library.load(a.vault)
        hits = library.search(items, a.find)
        if not hits:
            print("库里还没有讲「%s」的视频。" % a.find)
        else:
            print("「%s」命中 %d 本：" % (a.find, len(hits)))
            for h in hits:
                b = h["book"]
                print("  · %s（%s · %s）— %s" % (b["title"], b["category"], b["collected"] or "无日期",
                                                "；".join(h["where"])))
                if b["report"]:
                    print("    报告：%s" % b["report"])
        return 0

    fails = warns = 0
    if a.spec:
        if not a.out:
            sys.exit("缺 --out")
        res = scaffold.build(a.spec, a.out, a.md, quiet=a.quiet)
        size = "（%.1f KB）" % res["kb"] if res["kb"] else ""
        print("出稿：%s%s%s" % (res["html"], size, " + 笔记" if res["md"] else ""))
        mark("出稿")

        if not a.no_check:
            items, meta = checker.run(res["html"])
            fails = sum(1 for r in items if r["level"] == "fail")
            warns = sum(1 for r in items if r["level"] == "warn")
            passed = len(items) - fails - warns
            print("质检：%d 项通过 · %d 提示 · %d 硬性问题%s"
                  % (passed, warns, fails, "（%s 字 / %s 屏）" % (meta["chars"], meta["screens"])))
            if fails:
                for r in items:
                    if r["level"] == "fail":
                        print("      ✗ %s %s" % (r["name"], r["detail"]))
                print("✗ 质检没过：按上面的位置改 spec，再跑一次这条命令。")
                return 1
            if a.strict and warns:
                print("✗ --strict：提示也算失败。")
                return 1
            mark("质检")

    if a.vault:
        res = library.build(a.vault, a.today)
        print("书架：%d 本 → %s" % (res["count"], os.path.basename(res["shelf"])))
        print("总台：%s" % ("已重排" if res["dashboard"] else "跳过（没找到 vr 标记块）"))
        mark("落库")

    if not a.spec and not a.vault:
        ap.print_help()
        return 0

    if a.time:
        print("耗时：%s · 总 %.2fs" % (" / ".join("%s %.2fs" % m for m in marks),
                                     time.perf_counter() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())