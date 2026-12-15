#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抽帧 → 对齐口播 → 出图文工作表。

没有字幕、或者作者中途往画面里塞幻灯片/架构图/代码时，先跑这个：
把一堆关键帧按时间码对齐到最近一句口播，生成一张待填的表格，
填完就能直接塞进 spec 的 sections[].figures。

用法：
    python visuals.py <帧目录> [--transcript 字幕.txt] [--out 工作表.md] [--json]
    python visuals.py <帧目录> --transcript t.txt --min-gap 20   # 太密的帧先过滤

帧文件名认这些时间写法：00-01-30 / 00_01_30 / 01'30 / t=90 / 90s / 帧序号 0090
认不出来就按 --every（默认 20 秒）顺排，并在输出里标 ⚠。
"""
import argparse
import io
import json
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
SPEAKER = re.compile(r"^\s*(?:Speaker\s*\d+|说话人\s*\d+)\s+(\d{1,2}):(\d{2}):(\d{2})(?:[.,](\d{1,3}))?\s*$", re.I)


def parse_transcript(path):
    """'Speaker 1 00:01:50.220' + 正文 → [(秒, 秒时间码, 正文)]"""
    if not path or not os.path.exists(path):
        return []
    segs, cur = [], None
    buf = []
    for raw in io.open(path, encoding="utf-8", errors="ignore").read().splitlines():
        m = SPEAKER.match(raw)
        if m:
            if cur is not None:
                segs.append((cur, " ".join(x.strip() for x in buf if x.strip())))
            h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3))
            cur, buf = h * 3600 + mi * 60 + s, []
        elif cur is not None and raw.strip():
            buf.append(raw)
    if cur is not None:
        segs.append((cur, " ".join(x.strip() for x in buf if x.strip())))
    return [(s, hhmmss(s), t) for s, t in segs]


def hhmmss(sec):
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)


def time_of_name(name):
    """从文件名猜秒数；猜不出返回 None。

    帧名常带序号前缀（01_00-00-12.jpg），按数字片段判断：
    取能当下「时:分:秒」或「分:秒」解释的最后三个 / 两个数字，前缀当序号丢掉。
    """
    base = os.path.splitext(os.path.basename(name))[0]
    nums = re.findall(r"\d+", base)
    if len(nums) >= 3:
        h, m, s = (int(x) for x in nums[-3:])
        if m < 60 and s < 60 and h < 24:
            return h * 3600 + m * 60 + s
    if len(nums) >= 2:
        m, s = int(nums[-2]), int(nums[-1])
        if m < 60 and s < 60:
            return m * 60 + s
    m = re.search(r"(\d{1,5})\s*(?:s|sec|秒)", base, re.I)
    if m:
        return int(m.group(1))
    if nums and len(nums[-1]) <= 5:
        return int(nums[-1])
    return None


def nearest(segs, sec):
    """最近一句口播（取开始时间 ≤ sec 的最后一条，否则第一条）。"""
    hit = None
    for s in segs:
        if s[0] <= sec:
            hit = s
        else:
            break
    return hit or (segs[0] if segs else None)


def collect(frames_dir):
    files = sorted(f for f in os.listdir(frames_dir) if f.lower().endswith(IMG_EXT))
    rows, prev, guessed = [], -1, 0
    for i, f in enumerate(files, 1):
        sec = time_of_name(f)
        if sec is None:
            sec = (i - 1) * 20
            guessed += 1
        rows.append({"i": i, "file": f, "sec": sec})
    return rows, guessed


def main():
    ap = argparse.ArgumentParser(description="抽帧对齐工作表：帧 + 口播 → 待填图文表")
    ap.add_argument("frames", help="帧目录")
    ap.add_argument("--transcript", help="字幕 / 转写文本（Speaker 1 00:01:50.220 格式）")
    ap.add_argument("--out", help="工作表 Markdown 路径")
    ap.add_argument("--min-gap", type=int, default=0, help="同分钟太密的帧丢弃（秒）")
    ap.add_argument("--every", type=int, default=20, help="帧名没有时间码时按几秒顺排")
    ap.add_argument("--json", action="store_true", help="输出 JSON 骨架到 stdout")
    a = ap.parse_args()

    if not os.path.isdir(a.frames):
        sys.exit("帧目录不存在：%s" % a.frames)
    segs = parse_transcript(a.transcript)
    rows, guessed = collect(a.frames)

    kept = []
    for r in rows:
        if a.min_gap and kept and r["sec"] - kept[-1]["sec"] < a.min_gap:
            continue
        kept.append(r)

    items = []
    for r in kept:
        seg = nearest(segs, r["sec"])
        cue = ("%s %s" % (seg[1], seg[2][:60])) if seg else ""
        items.append({
            "t": hhmmss(r["sec"]),
            "kind": "",
            "what": "",
            "read": "",
            "note": "",
            "_file": r["file"],
            "_cue": cue,
        })

    if a.json:
        print(json.dumps({"figures": items}, ensure_ascii=False, indent=2))
        return 0

    note = "" if segs else "⚠ 没有字幕，只有时间码：图文要靠你自己看，别猜口播内容。\n"
    if guessed:
        note += "⚠ %d 张帧的文件名没有时间码，已按 %d 秒顺排，请手工核对。\n" % (guessed, a.every)

    md = ["# 图文工作表", "",
          "原片帧 %d 张，保留 %d 张；字幕 %d 段。" % (len(rows), len(items), len(segs)), "",
          note,
          "填完把 `figures` 段贴进对应章节（字段见 references/spec.md）。"
          "只要画面里出现了口播没说清的信息才值得写，纯口播脸一律跳过。", "",
          "| # | 时间码 | 帧文件 | 这一帧附近的口播 | 类型 | 画面里有什么 | 读出 |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    for k, it in enumerate(items, 1):
        md.append("| %d | `%s` | %s | %s |  |  |  |" % (
            k, it["t"], it["_file"], it["_cue"].replace("|", "／")))
    md += ["", "## JSON 骨架", "", "```json",
           json.dumps({"figures": items}, ensure_ascii=False, indent=2), "```", ""]

    text = "\n".join(md)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        io.open(a.out, "w", encoding="utf-8", newline="\n").write(text)
        print("工作表 → %s（%d 帧）" % (a.out, len(items)))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())