#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""字幕 → 报告骨架。

用法：
    python prepare.py <transcript.txt>
    python prepare.py <transcript.txt> -o outline.md
    python prepare.py <transcript.txt> --json

只依赖标准库。输出含：语料概况、建议形态、分段文本、金句候选、术语与年份清单。
带 --title / --desc 时，再列「疑似错词」：标题或简介里的专名，字幕里写成了近似词（TOML ↔ Tomail）。
"""

import argparse
import difflib
import json
import os
import re
import sys
from collections import Counter

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# 只在句首/标点后出现的口播填充词，避免误伤正文里的"这个文件"
FILLER_HEAD = r"(?:那么|然后|这个|那个|就是说|所以说|其实|所以呢|接着|接下来)"
INTERJECTION = r"(?:嗯|呃|啊|哎|诶|额)"
CONTRAST = ["但是", "但", "却", "其实", "反而", "代价", "隐患", "问题", "缺点", "坑", "误区"]
TUTORIAL = ["第一步", "首先", "接着", "然后我们", "这一步", "操作"]
SEG_RE = re.compile(r"^\s*(Speaker\s*\d+|说话人\s*\d+)\s+(\d{1,2}:\d{2}:\d{2}(?:\.\d+)?)\s*$", re.M)
YEAR_RE = re.compile(r"(?:19|20)\d{2}")
VER_RE = re.compile(r"\b\d+\.\d+(?:\.\d+)?\b")
PCT_RE = re.compile(r"\d+(?:\.\d+)?%")
LATIN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z][A-Za-z0-9.+#_-]{0,14}")


def clean(text):
    t = re.sub(r"\s+", " ", text).strip()
    t = re.sub(r"(^|[。！？；，、])" + FILLER_HEAD + r"[，、]?", r"\1", t)
    t = re.sub(r"(?<=[，。！？；、\s])" + INTERJECTION + r"+(?=[，。！？；、\s]|$)", "", t)
    t = re.sub(r"([，。！？；、])\s+", r"\1", t)
    return t.strip()


def split_sentences(text):
    parts = re.split(r"(?<=[。！？；?!])", text)
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if len(p) > 70:  # 长句按逗号再切，上限 45 字左右
            chunks, buf = [], ""
            for seg in re.split(r"(?<=[，,])", p):
                if len(buf) + len(seg) > 45 and buf:
                    chunks.append(buf)
                    buf = seg
                else:
                    buf += seg
            if buf:
                chunks.append(buf)
            out.extend(c.strip() for c in chunks if c.strip())
        else:
            out.append(p)
    return out


def parse(path):
    raw = open(path, encoding="utf-8").read()
    header = raw.split("\n", 1)[0]
    duration = ""
    m = re.search(r"\|\s*([\d.]+\s*min\s*[\d.]+\s*s)", header)
    if m:
        duration = m.group(1)

    kw = []
    mk = re.search(r"Keywords:\s*\n(.+?)\n\s*\n", raw, re.S)
    if mk:
        kw = [k.strip() for k in re.split(r"[、,，]", mk.group(1)) if k.strip()]

    segs = []
    marks = list(SEG_RE.finditer(raw))
    for i, mk2 in enumerate(marks):
        start = mk2.end()
        end = marks[i + 1].start() if i + 1 < len(marks) else len(raw)
        body = raw[start:end].strip()
        if body:
            segs.append({"who": mk2.group(1), "t": mk2.group(2), "text": body})
    if not segs:  # 没有说话人时间码，就整篇当作一段
        body = re.sub(r"^.*\n", "", raw, count=1).strip()
        segs = [{"who": "Speaker 1", "t": "00:00:00", "text": body}]
    return raw, duration, kw, segs


def bigrams(text):
    """中文按两字切；拉丁/数字串整词保留，避免 JSON 被切成 JS/SO/ON。"""
    grams = []
    for block in re.findall(r"[\u4e00-\u9fa5]+|[A-Za-z][A-Za-z0-9.+#_-]*|\d+", text):
        if re.match(r"[\u4e00-\u9fa5]", block):
            for i in range(len(block) - 1):
                grams.append(block[i:i + 2])
        elif len(block) >= 2 and not block.isdigit():
            grams.append(block.lower())
    return grams


STOPCHAR = set("的了是在和与及或而就都也还很更最不不没有一个我们你们他们它们这那你我他她它上下中里后前时候以及因为所以但是如果不过可以需要 使用 进行 通过 之类 等等 什么 怎么 这样 那样 起来 一下 一种 一些 只是 还要 就是")


def keywords(sentences, top=20):
    c = Counter(g for g in bigrams("".join(sentences)) if not (set(g) & STOPCHAR))
    return [w for w, n in c.most_common(top * 3) if n >= 2][:top]


def score_sentences(sentences, kws):
    kws = kws[:12]
    rows = []
    for s in sentences:
        if len(s) < 12:
            continue
        sc = min(len(s), 60) / 60.0
        if re.search(r"\d", s):
            sc += 3
        sc += 1.2 * sum(1 for k in kws if k in s) / max(len(kws), 1) * 3
        if any(w in s for w in CONTRAST):
            sc += 1.5
        if len(s) > 90:
            sc -= 2
        rows.append((round(sc, 2), s))
    rows.sort(key=lambda r: -r[0])
    return rows[:10]


TECH_STOP = {"windows", "no", "yes", "on", "off", "so", "ok", "the", "and", "i", "ni", "js", "ml", "p", "v"}


def suspect_words(text, hints):
    """疑似错词：标题 / 简介里的拉丁专名（TOML）↔ 字幕里的近似串（Tomail）。

    只做「嫌疑名单」，不是判错：相似度 0.7–1.0、长度差 ≤2、字幕写法没在提示里出现过。
    """
    want = {}
    for t in LATIN_RE.findall(hints or ""):
        t = t.strip("._-")
        if len(t) >= 3 and not t.isdigit() and t.lower() not in TECH_STOP:
            want.setdefault(t.lower(), t)
    if not want:
        return []
    cnt = Counter()
    for t in LATIN_RE.findall(text):
        t = t.strip("._-")
        if len(t) < 3 or t.isdigit() or t.lower() in TECH_STOP or t.lower() in want:
            continue
        cnt[t] += 1
    out = []
    for w, n in cnt.most_common():
        best = None
        for k, orig in want.items():
            if abs(len(w) - len(k)) > 2:
                continue
            r = difflib.SequenceMatcher(None, w.lower(), k).ratio()
            if 0.7 <= r < 1.0 and (best is None or r > best[1]):
                best = (orig, r)
        if best:
            out.append({"said": w, "hint": best[0], "ratio": round(best[1], 2), "n": n})
    out.sort(key=lambda x: (-x["ratio"], -x["n"]))
    return out[:10]


def suggest_form(text, n_sent):
    latin = Counter(t for t in LATIN_RE.findall(text) if len(t) >= 2 and t.lower() not in TECH_STOP)
    distinct = list(latin)
    avg = len(re.sub(r"\s", "", text)) / max(n_sent, 1)
    tutorial = sum(1 for w in TUTORIAL if w in text)
    years = sorted(set(YEAR_RE.findall(text)))
    if tutorial >= 2:
        return "操作教程", ["三句话", "编号步骤", "坑"], "出现步骤词 %d 处，按顺序讲" % tutorial
    if len(distinct) >= 4 and avg <= 48:
        blocks = ["三句话", "对照表", "逐个体检", "坑", "选型"]
        if len(years) >= 3:
            blocks.insert(3, "时间轴(可选)")
        return ("技术速通（并列多个对象）", blocks,
                "%d 个专名并列、平均 %.0f 字/句：%s" % (len(distinct), avg, " / ".join(distinct[:6])))
    if len(years) >= 3 and len(distinct) <= 3:
        return ("演进史（按时间线讲）", ["三句话", "时间轴", "逐个体检", "引用"],
                "年份 %s 跨 %d 个节点" % (" / ".join(years), len(years)))
    return "单点讲透", ["三句话", "逐个体检", "坑"], "专名并列少（%d 个），平均 %.0f 字/句" % (len(distinct), avg)


def build(path, title="", desc=""):
    raw, duration, kws0, segs = parse(path)
    sentences = []
    for s in segs:
        s["clean"] = clean(s["text"])
        s["sents"] = split_sentences(s["clean"])
        sentences.extend(s["sents"])
    full = "".join(sentences)
    kws = keywords(sentences)
    form, blocks, why = suggest_form(full, len(sentences))
    gold = score_sentences(sentences, kws)
    years = sorted(set(YEAR_RE.findall(full)))
    vers = sorted(set(VER_RE.findall(full)))
    pcts = sorted(set(PCT_RE.findall(full)))
    chars = len(re.sub(r"\s", "", full))
    mins = round(chars / 300, 1)
    hints = (title or "") + " " + (desc or "")
    return {
        "file": os.path.basename(path),
        "duration": duration,
        "keywords_header": kws0,
        "speakers": sorted({s["who"] for s in segs}),
        "segments": segs,
        "sentence_count": len(sentences),
        "chars": chars,
        "reading_minutes": mins,
        "screens_estimate": round(chars / 260 + 3, 1),
        "form": {"type": form, "blocks": blocks, "why": why},
        "keywords": kws,
        "gold": [{"score": s, "text": t} for s, t in gold],
        "years": years,
        "versions": vers,
        "percents": pcts,
        "suspect_words": suspect_words(full, hints) if hints.strip() else [],
    }


def to_markdown(d):
    L = []
    L.append("# 字幕骨架 · %s" % d["file"])
    L.append("")
    L.append("| 项 | 值 |")
    L.append("| --- | --- |")
    L.append("| 时长 | %s |" % (d["duration"] or "—"))
    L.append("| 说话人 | %s |" % "、".join(d["speakers"]))
    L.append("| 清洗后字数 | %d |" % d["chars"])
    L.append("| 句子数 | %d |" % d["sentence_count"])
    L.append("| 正文阅读时长 | 约 %.1f 分钟（300 字/分） |" % d["reading_minutes"])
    L.append("| 报告预计屏数 | 约 %.1f 屏（260 字/屏 + 组件） |" % d["screens_estimate"])
    L.append("")
    L.append("## 建议形态")
    L.append("")
    L.append("**%s** —— 用块：%s。" % (d["form"]["type"], " / ".join(d["form"]["blocks"])))
    L.append("")
    L.append("> %s" % d["form"]["why"])
    L.append("")
    L.append("## 金句候选（用于页脚引用 / 三句话提炼）")
    L.append("")
    for i, g in enumerate(d["gold"][:8], 1):
        L.append("%d. (%.1f) %s" % (i, g["score"], g["text"]))
    L.append("")
    L.append("## 术语 / 关键词")
    L.append("")
    L.append("、".join(d["keywords"]) or "—")
    L.append("")
    if d.get("suspect_words"):
        L.append("## 疑似错词（字幕像听错了，写报告前对照画面 / 官方写法核一遍）")
        L.append("")
        L.append("| 字幕写成 | 标题 / 简介里的写法 | 相似度 | 出现次数 |")
        L.append("| --- | --- | :-: | :-: |")
        for s in d["suspect_words"]:
            L.append("| %s | %s | %.0f%% | %d |" % (s["said"], s["hint"], s["ratio"] * 100, s["n"]))
        L.append("")
    L.append("## 数字清单（写进正文前逐个核对）")
    L.append("")
    L.append("- 年份：%s" % ("、".join(d["years"]) or "—"))
    L.append("- 版本号：%s" % ("、".join(d["versions"]) or "—"))
    L.append("- 百分比：%s" % ("、".join(d["percents"]) or "—"))
    L.append("")
    L.append("## 分段原文（已清洗）")
    L.append("")
    for s in d["segments"]:
        L.append("### %s  %s" % (s["t"], s["who"]))
        L.append("")
        for sent in s["sents"]:
            L.append("- %s" % sent)
        L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="字幕 → 报告骨架")
    ap.add_argument("transcript")
    ap.add_argument("-o", "--out", help="写入文件（默认打印到 stdout）")
    ap.add_argument("--json", action="store_true", help="输出 JSON 而不是 Markdown")
    ap.add_argument("--title", default="", help="平台原题：用来对出「疑似错词」")
    ap.add_argument("--desc", default="", help="视频简介：同上")
    a = ap.parse_args()
    if not os.path.exists(a.transcript):
        sys.exit("找不到字幕文件：%s" % a.transcript)
    d = build(a.transcript, title=a.title, desc=a.desc)
    if a.json:
        out = json.dumps(d, ensure_ascii=False, indent=2)
    else:
        out = to_markdown(d)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(out)
        print("已写入 %s" % a.out)
    else:
        print(out)


if __name__ == "__main__":
    main()