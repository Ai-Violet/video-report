#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Video-Report 质检。用法：

    python check.py 报告.html
    python check.py 报告.html --json

退出码 0 = 可交付；1 = 有硬性问题。每条都说明「哪里不对、怎么改」。
"""

import argparse
import json
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# 这套版式只认这八个色值，出现别的就是写死了样式
PALETTE = {"#111010", "#F7F3E8", "#FFFFFF", "#E5432E", "#FFE24B", "#5B574E", "#3D3A34", "#C9C1B2", "#000000"}
BANNED = ["本视频", "本期视频", "UP主提到", "UP 主提到", "接下来我们", "大家好", "话不多说", "我们来看看"]

# 体量与 scaffold.py 的 TIERS 保持一致：长片不是短片加长，而是章节更多、有原话、有深入层
TIERS = {
    "S": {"chars": (500, 1700), "screens": 8.5, "sec": (2, 4), "deep": 0, "quote": 0},
    "M": {"chars": (1000, 2200), "screens": 12.5, "sec": (3, 5), "deep": 1, "quote": 1},
    "L": {"chars": (1700, 3500), "screens": 20, "sec": (5, 8), "deep": 3, "quote": 3},
    "XL": {"chars": (1500, 3200), "screens": 25, "sec": (4, 8), "deep": 4, "quote": 3},
}


def strip_tags(s):
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s)


def run(path):
    html = open(path, encoding="utf-8").read()
    text = strip_tags(html)
    res = []

    def add(level, name, detail=""):
        res.append({"level": level, "name": name, "detail": detail})

    left = html.count("{{")
    add("fail" if left else "pass", "槽位已全部替换", "残留 %d 处 {{" % left if left else "")

    ext = []
    if re.search(r"<script[^>]+src=", html):
        ext.append("<script src>")
    if re.search(r"<link[^>]+rel=\"stylesheet\"", html):
        ext.append("<link stylesheet>")
    if re.search(r"url\(\s*['\"]?https?:", html):
        ext.append("CSS url(http)")
    if "@import" in html:
        ext.append("@import")
    add("fail" if ext else "pass", "无外部依赖（离线可用）", "、".join(ext))

    add("fail" if "<img" in html else "pass", "无图片（版式靠排版）",
        "出现 %d 个 <img>" % html.count("<img") if "<img" in html else "")

    bad = sorted({c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}\b", html)} - PALETTE)
    add("fail" if bad else "pass", "配色未越界", "、".join(bad))

    hit = [w for w in BANNED if w in text]
    add("fail" if hit else "pass", "无口播残留话术", "、".join(hit))

    h1 = len(re.findall(r"<h1[ >]", html))
    add("pass" if h1 == 1 else "fail", "只有一个 H1", "实际 %d 个" % h1)

    foot = re.search(r"<footer>(.*?)</footer>", html, re.S)
    ft = strip_tags(foot.group(1)) if foot else ""
    ok = ("原片" in ft) and ("整理" in ft)
    add("pass" if ok else "fail", "页脚有出处与整理时间", "" if ok else "缺少「原片」或「整理」")

    chars = len(re.findall(r"[\u4e00-\u9fa5]", text))
    screens = chars / 300 + 3
    mts = re.search(r'<body[^>]*data-scale="([SMLX]+)"', html)
    tier = mts.group(1) if mts else "S"
    T = TIERS.get(tier, TIERS["S"])
    lo, hi = T["chars"]
    # 量级是参考尺不是配额：只拦「超上限」，写得少不报提示
    if chars > hi:
        add("warn", "正文体量未超 %s 级上限" % tier,
            "%d 字，约 %.1f 屏（参考上限 %d 字）：内容多先砍卡片或拆卷，别压字号" % (chars, screens, hi))
    else:
        add("pass", "正文体量（%s 级）" % tier,
            "%d 字，约 %.1f 屏（典型 %d–%d 字，是参考不是配额）" % (chars, screens, lo, hi))
    if screens > T["screens"] + 0.05:  # 8.5 与 8.5 别因为浮点误差报提示
        add("warn", "屏数未超%s 级上限" % tier, "约 %.1f 屏 > %.1f，考虑拆卷" % (screens, T["screens"]))
    else:
        add("pass", "屏数在%s 级上限内" % tier, "约 %.1f 屏 / %.1f" % (screens, T["screens"]))

    secs = re.findall(r'<section id="([\w-]+)"', html)
    if '<header id="s0">' in html:
        secs = ["s0"] + secs
    n_sec = len([s for s in secs if s != "s0"])
    a, b = T["sec"]
    if n_sec > b:
        add("warn", "章节数未超 %s 级上限" % tier,
            "%d 章 > 典型上限 %d：合并同类章或拆卷" % (n_sec, b))
    else:
        add("pass", "章节数（%s 级）" % tier,
            "%d 章（典型 %d–%d，按原片分段，少也正常）" % (n_sec, a, b))

    q_all = len(re.findall(r'<(?:blockquote|a) class="quote', html))
    q_time = len(re.findall(r'class="t">原话 · \d{1,2}:\d{2}', html))
    q_jump = len(re.findall(r'<a class="quote[^"]*" href="[^"]*[?&#]t=', html))
    if q_all:
        add("pass" if q_time == q_all else "warn", "原话都带时间码",
            "%d 条原话，%d 条有时间码" % (q_all, q_time))
        if q_time:
            add("pass" if q_jump == q_time else "warn", "原话卡能跳回原片",
                "%d 条带码，%d 张整卡可点（应为 <a class=\"quote\" href=\"…?t=秒\">）" % (q_time, q_jump))
    add("pass", "原片原话",
        "%d 条（%s 级典型 ≥%d，原片有值得引的再引）" % (q_all, tier, T["quote"]))

    n_fig = len(re.findall(r'<(?:div|a) class="fig"', html))
    if n_fig:
        f_time = len(re.findall(r'<div class="side">\s*<span class="t">\d{1,2}:\d{2}</span>', html))
        f_jump = len(re.findall(r'<a class="fig" href="[^"]*[?&#]t=', html))
        add("pass" if f_time == n_fig else "warn", "原片图文都带时间码",
            "%d 张图，%d 张能对回原片" % (n_fig, f_time))
        if f_time:
            add("pass" if f_jump == f_time else "warn", "图文卡能跳回原片",
                "%d 张带码，%d 张整卡可点" % (f_time, f_jump))
        f_kind = len(re.findall(r'<em class="kind">', html))
        add("pass" if f_kind >= n_fig else "warn", "图文都标了类型",
            "%d 张图，%d 张标了幻灯片/架构图/代码" % (n_fig, f_kind))
        f_read = len(re.findall(r'class="read">', html))
        add("pass" if f_read >= n_fig else "warn", "每张图文都有一句解读",
            "%d 张图，%d 条解读：转写不是目的" % (n_fig, f_read))

        # 画面重绘（figures[].sketch → 内联 SVG / 版式组件）：不超图文数、只认四种图型、flow 不超 6 节点
        n_sk = len(re.findall(r'class="sketch sk-', html))
        if n_sk:
            add("pass" if n_sk <= n_fig else "warn", "画面重绘不超图文数",
                "%d 张重绘 / %d 张图文" % (n_sk, n_fig) if n_sk > n_fig else "")
            kinds = {k: len(re.findall(r'class="sketch sk-%s"' % k, html))
                     for k in ("flow", "slide", "bars", "cmpw")}
            add("pass", "画面重绘（sketch）",
                "%d 张（流程 %d · 幻灯片 %d · 数字 %d · 对比 %d）"
                % (n_sk, kinds["flow"], kinds["slide"], kinds["bars"], kinds["cmpw"]))
            flows = re.findall(r'<svg class="sk-svg".*?</svg>', html, re.S)
            if flows:
                cnt = [len(re.findall(r'class="sk-n', x)) for x in flows]
                add("pass" if all(2 <= k <= 6 for k in cnt) else "warn", "flow 节点 2–6 个",
                    "节点数 %s" % cnt if any(not 2 <= k <= 6 for k in cnt) else "%d 张流程图" % len(flows))

    n_deep = len(re.findall(r'<details class="deep">', html))
    add("pass", "深入层折叠（%s 级）" % tier,
        "%d 个（%s 级典型 ≥%d，原片有机制可展开再放）" % (n_deep, tier, T["deep"]))

    n_rc = len(re.findall(r'<details class="rc">', html))
    add("pass" if not n_rc else "warn", "无回忆卡残留",
        "发现 %d 张：复习机制已移除，重新生成报告" % n_rc if n_rc else "")

    blurb = re.search(r'<p class="blurb">(.*?)</p>', html, re.S)
    if blurb:
        bt = strip_tags(blurb.group(1))
        bt = re.sub(r"^简介\s*", "", bt).strip()
        add("pass" if len(bt) <= 80 else "warn", "简介精简不抢戏",
            "%d 字（建议 ≤80）：长简介先缩写" % len(bt))

    ch = re.findall(r'<a class="ch" href="([^"]*)"', html)
    if ch:
        dead = [h for h in ch if h in ("", "#")]
        add("pass" if not dead else "warn", "章节轴能跳回原片", "%d 个入口，%d 个没有链接" % (len(ch), len(dead)))

    tt = len(re.findall(r'<span class="tt">\d{1,2}:\d{2}</span>', html))
    if tt:
        linked = len(re.findall(r'<a class="(?:step|trap)[^"]*" href="[^"]*[?&#]t=', html))
        add("pass" if linked == tt else "warn", "步骤 / 坑的时间码能跳回原片",
            "%d 处时间码，%d 张整卡可点（带 t 的步骤与坑应该是 <a>）" % (tt, linked))

    strip = re.search(r'<dl class="metastrip">(.*?)</dl>', html, re.S)
    nlink = len(re.findall(r"<a\s", strip.group(1))) if strip else 0
    add("fail" if nlink < 2 else "pass", "metastrip 里作者与视频地址是链接",
        "找到 %d 个链接（应 ≥2）" % nlink if nlink < 2 else "")

    secs = re.findall(r'<section id="([\w-]+)"', html)
    if '<header id="s0">' in html:
        secs = ["s0"] + secs

    rail = re.search(r'<nav class="rail".*?</nav>', html, re.S)
    if rail:
        nodes = re.findall(r'class="node[^"]*"\s+href="#([\w-]+)"', rail.group(0))
        miss1 = [n for n in nodes if n not in secs]
        miss2 = [s for s in secs if s not in nodes]
        add("fail" if (miss1 or miss2) else "pass", "rail 节点与章节一一对应",
            ("节点指向不存在的 %s；章节没进 rail %s" % (miss1, miss2)) if (miss1 or miss2) else "%d 个节点" % len(nodes))
        tips = len(re.findall(r'class="tip"', rail.group(0)))
        add("pass" if tips == len(nodes) else "warn", "每个节点都有悬停概述",
            "节点 %d 个，tip %d 个" % (len(nodes), tips) if tips != len(nodes) else "")
    else:
        add("fail", "侧边时间轴导航", "未找到 .rail")

    drawer = re.search(r'<nav class="drawer".*?</nav>', html, re.S)
    if drawer:
        dz = re.findall(r'href="#([\w-]+)"', drawer.group(0))
        miss = [x for x in dz if x not in secs]
        add("fail" if miss else "pass", "移动端抽屉指向真实章节", "指向不存在 %s" % miss if miss else "%d 个入口" % len(dz))
        missing_secs = [s for s in secs if s not in dz]
        add("pass" if not missing_secs else "warn", "抽屉覆盖全部章节", "漏了 %s" % missing_secs if missing_secs else "")
        add("pass" if 'id="tabtoc"' in html else "warn", "有拉出抽屉的边缘标签",
            "" if 'id="tabtoc"' in html else "缺 .tabtoc，手机上无法呼出目录")
    else:
        add("fail", "移动端目录抽屉", "未找到 .drawer，窄屏下没有导航")

    thesis = re.search(r'<div class="thesis">(.*?)</div>\s*</header>', html, re.S)
    if thesis:
        foot_spans = len(re.findall(r"<span>", thesis.group(0)))
        add("pass" if 2 <= foot_spans <= 3 else "warn", "一句话底部有 2–3 条动作", "实际 %d 条" % foot_spans)
    else:
        add("fail", "头版有 .thesis 一句话", "未找到 .thesis")

    n_trap = len(re.findall(r'<div class="trap"', html))
    add("pass", "坑（能复现的才算）", "%d 条（原片有坑才写，不凑数）" % n_trap)

    radius = [v for v in re.findall(r"border-radius\s*:\s*([^;}]+)", html) if v.strip() not in ("0", "0px", "none")]
    add("warn" if radius else "pass", "无圆角（版式特征）", "出现 %s" % radius[:3] if radius else "")

    blur = []
    for v in re.findall(r"box-shadow\s*:\s*([^;}]+)", html):
        nums = re.findall(r"(-?\d+(?:\.\d+)?)px", v)
        if len(nums) >= 3 and float(nums[2]) > 0:
            blur.append(v.strip())
    add("warn" if blur else "pass", "阴影零模糊", "含模糊半径 >0：%s" % blur[:2] if blur else "")

    icon = re.search(r'<link rel="icon" href="data:image/svg\+xml,([^"]+)">', html)
    if icon:
        svg = icon.group(1)
        good = ("viewBox='0%200%2064%2064'" in svg or "viewBox='0 0 64 64'" in svg)
        add("pass" if good else "warn", "站内图标是 64×64 内联 SVG",
            "" if good else "viewBox 不是 64×64，16px 下会糊")
        add("pass" if "%23E5432E" in svg else "warn", "图标带红边", "" if "%23E5432E" in svg else "缺底部红边")
    else:
        add("warn", "站内图标", "缺 <link rel=\"icon\">，标签页是白纸图标")

    # 转长图：按钮在不在、是不是零依赖、有没有打印兜底
    has_snap = 'id="snap"' in html and "foreignObject" in html
    add("pass" if has_snap else "warn", "有「转长图」按钮（零依赖出图）",
        "" if has_snap else "缺 #snap 或 foreignObject 渲染，手机上读不了 HTML")
    has_eject = "window.print" in html and 'class="snap"' in html
    add("pass" if has_eject else "warn", "长图失败时退回打印",
        "" if has_eject else "个别浏览器出图会白屏，没有兜底")

    return res, {"file": os.path.basename(path), "chars": chars, "screens": round(screens, 1)}


def main():
    ap = argparse.ArgumentParser(description="Video-Report 质检")
    ap.add_argument("html")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not os.path.exists(a.html):
        sys.exit("找不到文件：%s" % a.html)
    res, meta = run(a.html)
    fails = [r for r in res if r["level"] == "fail"]
    warns = [r for r in res if r["level"] == "warn"]
    if a.json:
        print(json.dumps({"result": res, "summary": meta}, ensure_ascii=False, indent=2))
    else:
        icon = {"pass": "✓", "warn": "·", "fail": "✗"}
        for r in res:
            print("%s %s%s" % (icon[r["level"]], r["name"], ("　—　" + r["detail"]) if r["detail"] else ""))
        print("")
        print("结论：%s（%d 项通过，%d 提示，%d 硬性问题）"
              % ("可交付" if not fails else "需修复", len(res) - len(fails) - len(warns), len(warns), len(fails)))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()