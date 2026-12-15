#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条命令跑完出稿流水线：scaffold → check → library（书架 + 索引 + 总台）。

用法：
    python scripts/run.py spec.json --out "<库>/01-编程基础/某某-速读报告.html" \
        --md "<库>/01-编程基础/某某.md" --vault "<库>"

    python scripts/run.py spec.json --out 报告.html              # 只出稿 + 质检
    python scripts/run.py --vault "<库>"                          # 只刷书架与总台

为什么要有它：原来要分三次调用、每次都要把输出读一遍，
既慢又容易漏掉中间那一步。这里一次跑完，只回一行结论。
"""

import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(args):
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def tail(text, n=1):
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return " / ".join(lines[-n:]) if lines else ""


def main():
    ap = argparse.ArgumentParser(description="出稿流水线：scaffold → check → library")
    ap.add_argument("spec", nargs="?", help="spec.json；只刷书架时省略")
    ap.add_argument("--out", help="报告 HTML 路径")
    ap.add_argument("--md", help="笔记 .md 路径")
    ap.add_argument("--vault", help="知识库根目录，给了就在最后刷书架 / 索引 / 总台")
    ap.add_argument("--no-check", action="store_true", help="跳过质检（不推荐）")
    ap.add_argument("--today", help="书架更新日期，默认今天")
    a = ap.parse_args()

    if a.spec:
        if not a.out:
            sys.exit("缺 --out")
        args = [os.path.join(HERE, "scaffold.py"), a.spec, "--out", a.out]
        if a.md:
            args += ["--md", a.md]
        code, out = run(args)
        print("出稿：" + tail(out, 2))
        if code != 0:
            sys.exit(code)

        if not a.no_check:
            code, out = run([os.path.join(HERE, "check.py"), a.out])
            print("质检：" + tail(out, 1))
            if code != 0:
                print("✗ 质检没过，按上面的提示改 spec 再跑一次。")
                sys.exit(code)

    if a.vault:
        args = [os.path.join(HERE, "library.py"), a.vault]
        if a.today:
            args += ["--today", a.today]
        code, out = run(args)
        for line in out.strip().splitlines():
            print(line.replace(os.path.dirname(a.vault) + os.sep, ""))
        if code != 0:
            sys.exit(code)

    if not a.spec and not a.vault:
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())