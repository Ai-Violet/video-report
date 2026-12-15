#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""字幕 → 报告 的信息覆盖度检查。

用法：
    python coverage.py transcript.txt spec.json
    python coverage.py transcript.txt 报告.html        # 直接查成稿
    python coverage.py transcript.txt spec.json --min 0.7

查的是「有没有把原片讲过的东西丢掉」：专名、年份/版本/百分比、原片反复出现的词。
退出码 0 = 覆盖度达标；1 = 丢得太多，说明报告脱离了原片。
只用标准库。
"""

import argparse
import io
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prepare  # noqa: E402  复用字幕清洗与关键词

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def spec_text(path):
    raw = io.open(path, encoding="utf-8").read()
    if path.lower().endswith(".json"):
        return json.dumps(json.loads(raw), ensure_ascii=False)
    raw = re.sub(r"<script.*?</script>", " ", raw, flags=re.S)
    raw = re.sub(r"<style.*?</style>", " ", raw, flags=re.S)
    return re.sub(r"<[^>]+>", " ", raw)


def latin_terms(text):
    c = Counter()
    for t in prepare.LATIN_RE.findall(text):
        t = t.strip("._-")
        if len(t) < 2 or t.lower() in prepare.TECH_STOP:
            continue
        if t.isdigit():
            continue
        c[t] += 1
    # 频率 ≥2 或首字母大写的算「片中讲到的专名」
    return [w for w, n in c.most_common() if n >= 2 or w[:1].isupper()][:28]


def run(transcript, target):
    d = prepare.build(transcript)
    said = "".join(s["clean"] for s in d["segments"])
    reported = spec_text(target)
    low = reported.lower()

    terms = latin_terms(said)
    miss_t = [t for t in terms if t.lower() not in low]

    years = d["years"]
    miss_y = [y for y in years if y not in reported]
    vers = d["versions"]
    miss_v = [v for v in vers if v not in reported]
    pcts = d["percents"]
    miss_p = [p for p in pcts if p not in reported]

    kws = d["keywords"][:16]
    miss_k = [k for k in kws if k not in reported]

    gold = [g["text"] for g in d["gold"][:6]]
    hit_g = sum(1 for g in gold if any(seg in reported for seg in re.split(r"[，。！？；]", g) if len(seg) >= 8))

    def ratio(miss, all_):
        return 1.0 if not all_ else 1 - len(miss) / float(len(all_))

    r_term = ratio(miss_t, terms)
    r_num = ratio(miss_y + miss_v + miss_p, years + vers + pcts)
    r_kw = ratio(miss_k, kws)
    return {
        "chars_said": d["chars"],
        "chars_report": len(re.findall(r"[\u4e00-\u9fa5]", reported)),
        "terms": (len(terms) - len(miss_t), len(terms), miss_t, r_term),
        "numbers": (len(years) + len(vers) + len(pcts) - len(miss_y + miss_v + miss_p),
                    len(years) + len(vers) + len(pcts),
                    miss_y + miss_v + miss_p, r_num),
        "keywords": (len(kws) - len(miss_k), len(kws), miss_k, r_kw),
        "gold": (hit_g, len(gold)),
    }


def main():
    ap = argparse.ArgumentParser(description="字幕 → 报告 覆盖度检查")
    ap.add_argument("transcript")
    ap.add_argument("target", help="spec.json 或 报告.html")
    ap.add_argument("--min", type=float, default=0.75, help="专名覆盖下限，默认 0.75")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    for p in (a.transcript, a.target):
        if not os.path.exists(p):
            sys.exit("找不到文件：%s" % p)
    if not os.path.exists(a.transcript):
        sys.exit("找不到字幕：%s" % a.transcript)

    r = run(a.transcript, a.target)
    t_ok, t_all, t_miss, r_term = r["terms"]
    n_ok, n_all, n_miss, r_num = r["numbers"]
    k_ok, k_all, k_miss, r_kw = r["keywords"]
    g_ok, g_all = r["gold"]

    fails = []
    if r_term < a.min:
        fails.append("专名覆盖 %.0f%% < %.0f%%" % (r_term * 100, a.min * 100))
    if n_all and r_num < 0.6:
        fails.append("数字覆盖 %.0f%% < 60%%" % (r_num * 100))

    if a.json:
        print(json.dumps({
            "terms": {"hit": t_ok, "all": t_all, "missing": t_miss},
            "numbers": {"hit": n_ok, "all": n_all, "missing": n_miss},
            "keywords": {"hit": k_ok, "all": k_all, "missing": k_miss},
            "gold": {"hit": g_ok, "all": g_all},
            "pass": not fails, "fails": fails,
        }, ensure_ascii=False, indent=2))
    else:
        print("原片 %d 字 → 报告 %d 字（压缩到 %.0f%%）"
              % (r["chars_said"], r["chars_report"], 100.0 * r["chars_report"] / max(r["chars_said"], 1)))
        print("")
        print("%s 专名 %d/%d（%.0f%%）" % ("✓" if r_term >= a.min else "✗", t_ok, t_all, r_term * 100))
        if t_miss:
            print("   原片讲到、报告没提：%s" % "、".join(t_miss[:14]))
        print("%s 数字 %d/%d（%.0f%%）" % ("✓" if (not n_all or r_num >= 0.6) else "✗", n_ok, n_all, r_num * 100))
        if n_miss:
            print("   漏掉的数字：%s" % "、".join(n_miss[:14]))
        print("· 高频词 %d/%d（%.0f%%）" % (k_ok, k_all, r_kw * 100))
        if k_miss:
            print("   原片反复说、报告没落词：%s" % "、".join(k_miss[:12]))
        print("· 金句命中 %d/%d" % (g_ok, g_all))
        print("")
        print("结论：%s" % ("覆盖度达标" if not fails else "报告脱离了原片 —— " + "；".join(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())