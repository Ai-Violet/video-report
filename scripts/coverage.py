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


def _flat(s):
    """去掉标签、空白与标点，用来比对逐字原话。"""
    s = re.sub(r"<[^>]+>", "", s or "")
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[，。！？；：、,.!?;:\"'“”‘’（）()《》〈〉【】\[\]「」『』—–\-…·|]", "", s)
    return s.lower()


def claims_from_spec(spec):
    """spec.json 里「是判断」的文字：一句话、导语、卡的本质与提醒、章节 / 步骤 / 坑 / 深入层的正文。"""
    out = []
    th = spec.get("thesis") or {}
    if th.get("text"):
        out.append(("一句话", th["text"]))
    for sec in spec.get("sections") or []:
        tag = sec.get("短名") or sec.get("no") or ""
        if sec.get("lead"):
            out.append(("第 %s 章 导语" % tag, sec["lead"]))
        for c in sec.get("cards") or []:
            nm = c.get("code") or c.get("name") or ""
            if c.get("ess"):
                out.append(("卡 %s 本质" % nm, c["ess"]))
            if c.get("note"):
                out.append(("卡 %s 提醒" % nm, c["note"]))
        for c in sec.get("chapters") or []:
            if c.get("p"):
                out.append(("章节 %s" % (c.get("h") or ""), c["p"]))
        for c in sec.get("steps") or []:
            if c.get("p"):
                out.append(("步骤 %s" % (c.get("h") or ""), c["p"]))
        for c in sec.get("traps") or []:
            if c.get("p"):
                out.append(("坑 %s" % (c.get("h") or ""), c["p"]))
        for c in sec.get("depths") or []:
            if c.get("p"):
                out.append(("深入层 %s" % (c.get("h") or ""), c["p"]))
    return out


def claims_from_html(raw):
    """成稿没有 spec 时的退路：正文句子，排除原话卡（原话另有逐字核对）。"""
    h = re.sub(r"<(script|style|nav|footer)[^>]*>.*?</\1>", " ", raw, flags=re.S)
    h = re.sub(r'<(?:blockquote|a)\b[^>]*class="[^"]*\bquote\b[^"]*"[^>]*>.*?</(?:blockquote|a)>', " ", h, flags=re.S)
    h = re.sub(r"<[^>]+>", " ", h)
    h = h.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " ")
    out = []
    for s in re.split(r"[。！？；\n]+", h):
        s = s.strip(" ，,、")
        if len(re.findall(r"[\u4e00-\u9fa5]", s)) >= 10:
            out.append(("正文", s))
    return out


def claim_report(said, target):
    """断言回指：报告里每条判断的用词，有多少能在字幕里找到落点（中文两字词重合度）。"""
    spec = None
    if target.lower().endswith(".json"):
        try:
            spec = json.loads(io.open(target, encoding="utf-8").read())
        except Exception:
            return None
        cl = claims_from_spec(spec)
    elif target.lower().endswith((".html", ".htm")):
        cl = claims_from_html(io.open(target, encoding="utf-8").read())
    else:
        return None
    said_g = {g for g in prepare.bigrams(said) if not (set(g) & prepare.STOPCHAR)}
    rows = []
    for label, text in cl:
        gs = [g for g in prepare.bigrams(text) if not (set(g) & prepare.STOPCHAR)]
        if len(gs) < 4:
            continue
        hit = sum(1 for g in gs if g in said_g)
        rows.append((hit / float(len(gs)), label, re.sub(r"<[^>]+>", "", text)))
    if not rows:
        return None
    low = [r for r in rows if r[0] < 0.40]
    scores = sorted(r[0] for r in rows)
    return {
        "all": len(rows), "low": len(low), "median": round(scores[len(scores) // 2], 2),
        "lowest": [{"score": round(s, 2), "label": lb, "text": t[:60]} for s, lb, t in sorted(rows)[:6]],
    }


def _lev(a, b):
    """a 与 b 的最小编辑距离（b 可多截尾巴：min(最后一行) 允许 quote 是 b 的子串）。"""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return min(prev)


def _quote_dist(qflat, saidflat, tol=2):
    """原话与字幕的最小编辑距离：0=逐字命中，1–2=近似（多半是修正了 ASR 错字），>tol 或找不到=对不上。"""
    if qflat in saidflat:
        return 0
    if len(qflat) < 4:
        return 99
    import difflib
    sm = difflib.SequenceMatcher(None, qflat, saidflat)
    m = sm.find_longest_match(0, len(qflat), 0, len(saidflat))
    if m.size < max(4, int(len(qflat) * 0.5)):
        return 99
    best = 99
    base = m.b - m.a
    for off in range(-tol - 2, tol + 3):
        s = base + off
        if s < 0:
            continue
        w = saidflat[s: s + len(qflat) + tol]
        if not w:
            continue
        best = min(best, _lev(qflat, w))
        if best == 0:
            return 0
    return best


def quote_report(spec, said, tol=2):
    """quotes 是否来自字幕：逐字命中 / 近似（≤tol 字，多为修正 ASR 错字）/ 对不上。
    标了 "fixed": true 的原话，校改过的字不算错（状态仍记录，但不算对不上）。"""
    flat_said = _flat(said)
    rows = []
    for sec in spec.get("sections") or []:
        for q in sec.get("quotes") or []:
            t = q.get("text") or ""
            if not t.strip():
                continue
            dist = _quote_dist(_flat(t), flat_said, tol)
            fixed = bool(q.get("fixed"))
            if dist == 0:
                status = "verbatim"
            elif dist <= tol:
                status = "near"
            elif fixed:
                status = "fixed"
            else:
                status = "miss"
            rows.append((status, q.get("t", ""), re.sub(r"<[^>]+>", "", t), dist, fixed))
    return rows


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
    out = {
        "chars_said": d["chars"],
        "chars_report": len(re.findall(r"[\u4e00-\u9fa5]", reported)),
        "terms": (len(terms) - len(miss_t), len(terms), miss_t, r_term),
        "numbers": (len(years) + len(vers) + len(pcts) - len(miss_y + miss_v + miss_p),
                    len(years) + len(vers) + len(pcts),
                    miss_y + miss_v + miss_p, r_num),
        "keywords": (len(kws) - len(miss_k), len(kws), miss_k, r_kw),
        "gold": (hit_g, len(gold)),
        "claims": claim_report(said, target),
        "quotes": [],
    }
    try:
        spec = json.loads(io.open(target, encoding="utf-8").read()) if target.lower().endswith(".json") else None
    except Exception:
        spec = None
    if spec is not None:
        out["quotes"] = quote_report(spec, said)
    return out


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
            "claims": r["claims"],
            "quotes": [{"status": st, "verbatim": st == "verbatim", "dist": dist, "fixed": fx,
                        "t": tt, "text": text} for st, tt, text, dist, fx in r["quotes"]],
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
        cl = r.get("claims")
        if cl:
            print("· 断言可回指 %d 条：%d 条低于 40%%（中位 %.0f%%）"
                  % (cl["all"], cl["low"], cl["median"] * 100))
            if cl["low"]:
                print("   回指偏低（写前先回字幕找原句；找不到就删，或标「整理者补充」）：")
                for it in cl["lowest"]:
                    if it["score"] < 0.40:
                        print("   - %2.0f%% [%s] %s" % (it["score"] * 100, it["label"], it["text"][:44]))
        qs = r.get("quotes") or []
        if qs:
            q_v = sum(1 for st, *_ in qs if st == "verbatim")
            q_n = sum(1 for st, *_ in qs if st == "near")
            q_f = sum(1 for st, *_ in qs if st == "fixed")
            q_m = sum(1 for st, *_ in qs if st == "miss")
            print("%s 原话 %d/%d 能在字幕里对上（逐字 %d · 近似 %d · 标 fixed %d）"
                  % ("✓" if q_m == 0 else "·", q_v + q_n + q_f, len(qs), q_v, q_n, q_f))
            for st, tt, text, dist, _fx in qs:
                if st == "miss":
                    print("   对不上（改写过 / 拼接过 / 抄错；ASR 错字校正过的在 quotes 里加 \"fixed\": true）：%s  「%s」"
                          % (tt, text[:40]))
                elif st == "near":
                    print("   近似 %d 字（多半是改了 ASR 错字；确认无误可加 \"fixed\": true）：%s  「%s」"
                          % (dist, tt, text[:40]))
        print("")
        print("结论：%s" % ("覆盖度达标" if not fails else "报告脱离了原片 —— " + "；".join(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())