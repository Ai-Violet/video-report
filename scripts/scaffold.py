#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Video-Report 渲染器：spec.json → 单页速读报告。只用标准库。

    python scaffold.py spec.json --out 报告.html --md 笔记.md

CSS 取自 assets/report-template.html 的 <head>，正文由本脚本拼装：
头版（stamp / sticker / h1 / metastrip / thesis）→ 若干 section（卡片 / 轴 / 步骤 / 坑 / 术语）
→ 页脚 → 右侧半隐藏时间轴导航 + 窄屏目录抽屉 + 回到顶部。
站内图标（内联 SVG，墨黑底 + 纸白首字母 + 红边）随 head 一起注入。

spec 字段见 references/spec.md，范例见 assets/spec-example.json。
"""

import argparse
import io
import json
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets")
TEMPLATE = os.path.join(ASSETS, "report-template.html")

PALETTE = {"#111010", "#F7F3E8", "#FFFFFF", "#E5432E", "#FFE24B", "#5B574E", "#3D3A34", "#C9C1B2"}
STATES = {"": "", "hit": " hit", "bad": " bad", "up": " up"}
_TPL = {}

# 体量分级：报告该有多厚，由原片时长决定，不由模板页数决定。
# sec=章节数区间；chars=正文汉字区间；screens=屏数上限；traps/quotes/depths/matrix/cards=各块条数区间
TIERS = {
    "S": {"label": "短片", "min": 0, "max": 240, "sec": (2, 4), "chars": (500, 1600),
          "screens": 8, "traps": (3, 5), "quotes": (0, 1), "depths": (0, 1), "matrix": (0, 1), "cards": (2, 5),
          "figures": (0, 2)},
    "M": {"label": "中片", "min": 240, "max": 480, "sec": (3, 5), "chars": (1000, 2100),
          "screens": 12, "traps": (3, 5), "quotes": (2, 3), "depths": (1, 3), "matrix": (0, 1), "cards": (3, 6),
          "figures": (0, 3)},
    "L": {"label": "长片", "min": 480, "max": 1800, "sec": (5, 8), "chars": (1700, 3400),
          "screens": 20, "traps": (4, 6), "quotes": (3, 5), "depths": (3, 6), "matrix": (1, 2), "cards": (5, 9),
          "figures": (0, 6)},
    "XL": {"label": "分卷片", "min": 1800, "max": 10 ** 9, "sec": (4, 8), "chars": (1500, 3000),
           "screens": 24, "traps": (4, 6), "quotes": (3, 5), "depths": (4, 8), "matrix": (1, 2), "cards": (5, 9),
           "figures": (0, 8)},
}


def parse_seconds(s):
    """'8:59' / '1:02:03' / '539' / '9:20 / 560 秒' → 秒；认不出来返回 0。"""
    s = str(s or "").strip().replace("：", ":")
    m = re.match(r"\d+(?::\d+)*", s)
    if not m:
        m = re.search(r"\d+", s)
        return int(m.group()) if m else 0
    sec = 0
    for p in m.group().split(":"):
        sec = sec * 60 + int(p)
    return sec


def tier_of(m):
    """meta.体量 优先，否则按时长推断。"""
    t = str(m.get("体量", "")).strip().upper()
    if t in TIERS:
        return t
    sec = parse_seconds(m.get("时长", ""))
    for k in ("S", "M", "L"):
        if TIERS[k]["min"] <= sec < TIERS[k]["max"]:
            return k
    return "XL" if sec >= TIERS["XL"]["min"] else "M"


def deep_link(url, t):
    """把章节时间码接到原片链接上：B 站 ?t=、YouTube &t=、其它 #t=。"""
    sec = parse_seconds(t)
    if not url:
        return "#"
    if "bilibili.com" in url:
        return "%s%st=%d" % (url, "&" if "?" in url else "?", sec)
    if "youtube.com" in url or "youtu.be" in url:
        return "%s%st=%ds" % (url, "&" if "?" in url else "?", sec)
    return "%s#t=%d" % (url, sec)


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def plain(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(s))).strip()


# ---------------- 组件 ----------------

def code_html(block):
    if not block:
        return ""
    return (
        '        <div class="codeblock">\n'
        '          <div class="code-bar"><span class="dot"></span><span>%s</span></div>\n'
        '          <pre>%s</pre>\n'
        '        </div>\n'
    ) % (esc(block.get("file", "")), block.get("body", ""))


def card_html(c):
    cls = "cls wide" if c.get("wide") else "cls"
    rows = "".join(
        '<div><s>%s</s><b>%s</b><i>%s</i></div>' % (esc(s[0]), s[1], s[2] if len(s) > 2 else "")
        for s in c.get("samples", [])
    )
    code = code_html(c.get("codeblock"))
    return (
        '      <article class="%s">\n'
        '        <div class="head"><span class="code">%s</span>'
        '<span class="name">%s<small>%s</small></span></div>\n'
        '        <p class="ess">%s</p>\n'
        '%s'
        '        <div class="samples">\n          %s\n        </div>\n'
        '        <p class="note">%s</p>\n'
        '      </article>\n'
    ) % (cls, esc(c.get("code", "")), esc(c.get("name", "")), esc(c.get("en", "")),
         c.get("ess", ""), code, rows, c.get("note", ""))


def axis_html(a):
    cells = a.get("cells", [])
    bar = []
    for i, c in enumerate(cells):
        cls = ""
        if c[0].startswith("~mid"):
            cls, c = ' class="mid"', [c[0][4:]] + c[1:]
        if c[0].startswith("~end"):
            cls, c = ' class="end"', [c[0][4:]] + c[1:]
        bar.append("<div%s><b>%s</b><span>%s</span></div>" % (cls, esc(c[0]), esc(c[1] if len(c) > 1 else "")))
    label = a.get("label", ["", ""])
    return (
        '    <div class="axis">\n'
        '      <div class="axis-label"><span>%s</span><span>%s</span></div>\n'
        '      <div class="axis-bar">%s</div>\n'
        '      <p class="axis-foot">%s</p>\n'
        '    </div>\n'
    ) % (esc(label[0]), esc(label[1]), "".join(bar), a.get("foot", ""))


def steps_html(items, url=""):
    """带时间码的步骤，整张卡也是链接；时间码做成 h4 尾巴上的小字。"""
    out = []
    for s in items:
        cls = "step%s" % STATES.get(s.get("state", ""), "")
        t = str(s.get("t", "") or "").strip()
        stamp = '<span class="tt">%s</span>' % esc(t) if t else ""
        inner = '<span class="n"></span><div><h4>%s%s</h4><p>%s</p></div>' % (
            esc(s.get("h", "")), stamp, s.get("p", ""))
        if url and t:
            out.append('      <a class="%s" href="%s" target="_blank" rel="noopener">%s</a>\n'
                       % (cls, esc(deep_link(url, t)), inner))
        else:
            out.append('      <div class="%s">%s</div>\n' % (cls, inner))
    return '    <div class="steps">\n%s    </div>\n' % "".join(out)


def traps_html(items, url=""):
    """带时间码的坑，整行也是链接：点一下就回到那个坑发生的时刻。"""
    out = []
    for t in items:
        h = esc(t.get("h", ""))
        if t.get("code"):
            h = h.replace(esc(t["code"]), "<code>%s</code>" % esc(t["code"]))
        stamp = str(t.get("t", "") or "").strip()
        if stamp:
            h = '%s<span class="tt">%s</span>' % (h, esc(stamp))
        body = ('<span class="x">✕</span><div>\n        <h4>%s</h4>\n'
                '        <p>%s</p>\n      </div>' % (h, t.get("p", "")))
        if url and stamp:
            out.append('      <a class="trap" href="%s" target="_blank" rel="noopener">%s</a>\n'
                       % (esc(deep_link(url, stamp)), body))
        else:
            out.append('      <div class="trap">%s</div>\n' % body)
    return '    <div class="traps">\n%s    </div>\n' % "".join(out)


def gloss_html(items):
    out = []
    for k, v in items:
        out.append('      <div><dt>%s</dt><dd>%s</dd></div>\n' % (esc(k), esc(v)))
    return '    <dl class="gloss">\n%s    </dl>\n' % "".join(out)


def chapters_html(items, url):
    out = []
    for c in items:
        out.append(
            '      <a class="ch" href="%s" target="_blank" rel="noopener">'
            '<span class="t">%s</span><div><b>%s</b><span>%s</span></div></a>\n'
            % (esc(deep_link(url, c.get("t", ""))), esc(c.get("t", "")), esc(c.get("h", "")), c.get("p", ""))
        )
    return '    <div class="chapters">\n%s    </div>\n' % "".join(out)


def quotes_html(items, url=""):
    """整张原话卡就是一个链接（和章节轴那几行同一种做法），不加按钮。"""
    out = []
    for q in items:
        cls = "quote wide" if q.get("wide") else "quote"
        t = esc(q.get("t", ""))
        if url and q.get("t"):
            out.append(
                '      <a class="%s" href="%s" target="_blank" rel="noopener">\n'
                '        <span class="t">原话 · %s</span>\n'
                '        <p>%s</p>\n'
                '        <span class="n">%s</span>\n'
                '      </a>\n' % (cls, esc(deep_link(url, q.get("t", ""))), t,
                                   q.get("text", ""), q.get("note", ""))
            )
        else:
            out.append(
                '      <blockquote class="%s">\n'
                '        <span class="t">原话 · %s</span>\n'
                '        <p>%s</p>\n'
                '        <span class="n">%s</span>\n'
                '      </blockquote>\n' % (cls, t, q.get("text", ""), q.get("note", ""))
            )
    return '    <div class="quotes">\n%s    </div>\n' % "".join(out)


SKETCH_TYPES = ("flow", "slides", "bars", "compare")
SKETCH_TAGS = {"flow": "流程", "slides": "幻灯片", "bars": "数字", "compare": "对比"}
_SK_SEQ = [0]


def _sk_tw(s, fs):
    """估文本宽度：中文按 1 个字号，拉丁按 0.56 个字号。"""
    return sum(fs if ord(ch) > 127 else fs * 0.56 for ch in str(s))


def _sk_fit(text, maxw, base, min_):
    fs = float(base)
    while fs > min_ and _sk_tw(text, fs) > maxw:
        fs -= 1
    return fs


def _sk_edge(cx, cy, w, h, dx, dy, pad):
    tx = (w / 2.0 + pad) / abs(dx) if dx else 1e9
    ty = (h / 2.0 + pad) / abs(dy) if dy else 1e9
    s = min(tx, ty)
    return cx + dx * s, cy + dy * s


def _sk_flow(sk):
    ns = []
    for i, n in enumerate((sk.get("nodes") or [])[:6]):
        if isinstance(n, str):
            n = {"label": n}
        ns.append({"id": str(n.get("id") or "n%d" % (i + 1)), "label": str(n.get("label", "")),
                   "sub": str(n.get("sub", "")), "tone": str(n.get("tone", "")).lower()})
    if len(ns) < 2:
        return ""
    n = len(ns)
    cols = 2 if n in (2, 4) else 3
    rows = (n + cols - 1) // cols
    VW, pad, gx, gy = 440, 12, (76 if cols == 2 else 36), 46
    has_sub = any(x["sub"] for x in ns)
    nh = 56 if has_sub else 46
    nw = (VW - 2 * pad - (cols - 1) * gx) / float(cols)
    H = 2 * pad + rows * nh + (rows - 1) * gy
    pos = {}
    for i, nd in enumerate(ns):
        r, c = divmod(i, cols)
        pos[nd["id"]] = (pad + c * (nw + gx), pad + r * (nh + gy))

    _SK_SEQ[0] += 1
    mid = "sk-a%d" % _SK_SEQ[0]
    edges, nodes, labels = [], [], []
    for nd in ns:
        x, y = pos[nd["id"]]
        cx = x + nw / 2.0
        tone = " sk-t-%s" % nd["tone"] if nd["tone"] in ("yellow", "red", "ink") else ""
        fs = _sk_fit(nd["label"], nw - 14, 16, 10)
        if nd["sub"]:
            txt = ('<text class="sk-t" x="%.1f" y="%.1f" font-size="%.1f">%s</text>'
                   '<text class="sk-sub" x="%.1f" y="%.1f" font-size="%.1f">%s</text>'
                   % (cx, y + 25, fs, esc(nd["label"]), cx, y + 42,
                      _sk_fit(nd["sub"], nw - 12, 11.5, 8), esc(nd["sub"])))
        else:
            txt = ('<text class="sk-t" x="%.1f" y="%.1f" font-size="%.1f">%s</text>'
                   % (cx, y + nh / 2.0 + fs * 0.35, fs, esc(nd["label"])))
        nodes.append('<g class="sk-n%s"><rect class="sk-box" x="%.1f" y="%.1f" width="%.1f" height="%.1f"/>%s</g>'
                     % (tone, x, y, nw, nh, txt))

    for e in (sk.get("edges") or [])[:10]:
        if isinstance(e, dict):
            a, b, lab = e.get("from"), e.get("to"), e.get("label", "")
        elif isinstance(e, (list, tuple)) and len(e) >= 2:
            a, b, lab = e[0], e[1], (e[2] if len(e) > 2 else "")
        else:
            continue
        if a not in pos or b not in pos:
            continue
        ax, ay = pos[a]
        bx, by = pos[b]
        acx, acy, bcx, bcy = ax + nw / 2.0, ay + nh / 2.0, bx + nw / 2.0, by + nh / 2.0
        dx, dy = bcx - acx, bcy - acy
        if not dx and not dy:
            continue
        x1, y1 = _sk_edge(acx, acy, nw, nh, dx, dy, 2)
        x2, y2 = _sk_edge(bcx, bcy, nw, nh, -dx, -dy, 5)
        edges.append('<line class="sk-e" x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" marker-end="url(#%s)"/>'
                     % (x1, y1, x2, y2, mid))
        if lab:
            mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            fs = _sk_fit(lab, 64, 9.5, 8.0)
            lw = _sk_tw(lab, fs) + 6
            labels.append('<rect class="sk-elb" x="%.1f" y="%.1f" width="%.1f" height="15"/>'
                          '<text class="sk-et" x="%.1f" y="%.1f" font-size="%.1f">%s</text>'
                          % (mx - lw / 2.0, my - 7.5, lw, mx, my + 3.4, fs, esc(lab)))

    svg = ('<svg class="sk-svg" viewBox="0 0 %d %d" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="画面重绘">'
           '<defs><marker id="%s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
           'markerUnits="userSpaceOnUse" orient="auto"><path class="sk-ah" d="M0 0 L10 5 L0 10 z"/></marker></defs>'
           '%s%s%s</svg>') % (VW, int(round(H)), mid, "".join(edges), "".join(nodes), "".join(labels))
    return '        <div class="sketch sk-flow">%s%s</div>\n' % (_sk_tag("flow"), svg)


def _sk_tag(t):
    return '<span class="sk-tag">画面重绘 · %s</span>' % SKETCH_TAGS[t]


def _sk_slides(sk):
    bl = [b for b in (sk.get("bullets") or [])[:8] if str(b).strip()]
    if not bl:
        return ""
    hit = sk.get("hit")
    hits = set()
    if isinstance(hit, int) and not isinstance(hit, bool):
        hits = {hit}
    elif isinstance(hit, (list, tuple)):
        hits = {h for h in hit if isinstance(h, int)}
    lis = "".join('<li%s>%s</li>' % (' class="hit"' if i in hits else "", esc(b)) for i, b in enumerate(bl))
    return ('        <div class="sketch sk-slide">%s'
            '<div class="sk-slide-t">%s</div><ul>%s</ul></div>\n'
            % (_sk_tag("slides"), esc(sk.get("title", "")), lis))


def _sk_bars(sk):
    unit = str(sk.get("unit", ""))
    items = []
    for it in (sk.get("items") or [])[:8]:
        if not isinstance(it, (list, tuple)) or len(it) < 2:
            continue
        k, raw = str(it[0]), str(it[1]).strip()
        u = unit
        if raw.endswith("%"):
            raw, u = raw[:-1], "%"
        try:
            v = float(raw)
        except ValueError:
            continue
        items.append((k, v, ("%g" % v) + u))
    if not items:
        return ""
    mx = max(v for _, v, _ in items) or 1.0
    rows = []
    for k, v, label in items:
        rows.append('<div class="sk-bar%s"><span class="sk-bar-k">%s</span>'
                    '<span class="sk-bar-tr"><i style="width:%.1f%%"></i></span>'
                    '<b class="sk-bar-v">%s</b></div>'
                    % (" top" if v == mx else "", esc(k), max(0.0, min(100.0, 100.0 * v / mx)), esc(label)))
    return '        <div class="sketch sk-bars">%s%s</div>\n' % (_sk_tag("bars"), "".join(rows))


def _sk_compare(sk):
    cols = [str(c) for c in (sk.get("cols") or [])[:4]]
    rows = [r for r in (sk.get("rows") or [])[:6] if isinstance(r, (list, tuple)) and len(r) >= 2]
    if len(cols) < 2 or not rows:
        return ""
    win = sk.get("win")
    win = win if isinstance(win, int) and not isinstance(win, bool) else -1
    head = '<tr><th class="sk-cmp-k">%s</th>' % esc(sk.get("label", "") or " ")
    for i, c in enumerate(cols):
        head += '<th%s>%s</th>' % (' class="win"' if i == win else "", esc(c))
    head += "</tr>"
    body = []
    for r in rows:
        cells = '<td class="sk-cmp-k">%s</td>' % esc(r[0])
        for i in range(len(cols)):
            v = r[i + 1] if i + 1 < len(r) else ""
            cells += '<td%s>%s</td>' % (' class="win"' if i == win else "", esc(v))
        body.append("<tr>%s</tr>" % cells)
    return ('        <div class="sketch sk-cmpw">%s<table class="sk-cmp">%s%s</table></div>\n'
            % (_sk_tag("compare"), head, "".join(body)))


def sketch_html(sk):
    if not isinstance(sk, dict):
        return ""
    t = str(sk.get("type", "")).strip().lower()
    try:
        if t == "flow":
            return _sk_flow(sk)
        if t == "slides":
            return _sk_slides(sk)
        if t == "bars":
            return _sk_bars(sk)
        if t == "compare":
            return _sk_compare(sk)
    except Exception:
        return ""
    return ""


def figures_html(items, url=""):
    """整张图文卡就是一个链接：跳回原片那一帧。"""
    out = []
    for f in items:
        kind = '<em class="kind">%s</em>' % esc(f["kind"]) if f.get("kind") else ""
        note = '          <p class="note">%s</p>\n' % f["note"] if f.get("note") else ""
        stamp = '<span class="t">%s</span>' % esc(f.get("t", ""))
        sketch = sketch_html(f.get("sketch"))
        if url and f.get("t"):
            out.append(
                '      <a class="fig" href="%s" target="_blank" rel="noopener">\n'
                '        <div class="side">\n'
                '          %s%s\n'
                '        </div>\n'
                '        <div class="body">\n'
                '%s'
                '          <p class="what">%s</p>\n'
                '          <p class="read">%s</p>\n'
                '%s'
                '        </div>\n'
                '      </a>\n' % (esc(deep_link(url, f.get("t", ""))), stamp, kind,
                                 sketch, f.get("what", ""), f.get("read", ""), note)
            )
        else:
            out.append(
                '      <div class="fig">\n'
                '        <div class="side">\n'
                '          %s%s\n'
                '        </div>\n'
                '        <div class="body">\n'
                '%s'
                '          <p class="what">%s</p>\n'
                '          <p class="read">%s</p>\n'
                '%s'
                '        </div>\n'
                '      </div>\n' % (stamp, kind, sketch, f.get("what", ""), f.get("read", ""), note)
            )
    return '    <div class="figs">\n%s    </div>\n' % "".join(out)


def depths_html(items):
    out = []
    for d in items:
        tag = '<em class="tag">%s</em>' % esc(d["tag"]) if d.get("tag") else ""
        out.append(
            '      <details class="deep">\n'
            '        <summary>%s%s</summary>\n'
            '        <div class="body">%s</div>\n'
            '      </details>\n' % (esc(d.get("h", "")), tag, d.get("p", ""))
        )
    return '    <div class="depths">\n%s    </div>\n' % "".join(out)


def matrix_html(m):
    head = "".join("<th>%s</th>" % esc(h) for h in m.get("head", []))
    rowsp = []
    for r in m.get("rows", []):
        rowsp.append("<tr>%s</tr>" % "".join("<td>%s</td>" % (v if i == 0 else v) for i, v in enumerate(r)))
    cap = '<caption>%s</caption>' % esc(m["caption"]) if m.get("caption") else ""
    note = '<div class="note">%s</div>' % m["note"] if m.get("note") else ""
    return (
        '    <div class="matrix">\n'
        '      <table>\n        %s\n        <thead><tr>%s</tr></thead>\n'
        '        <tbody>\n          %s\n        </tbody>\n      </table>\n      %s\n    </div>\n'
    ) % (cap, head, "\n          ".join(rowsp), note)


def section_html(s, url=""):
    body = ""
    if s.get("chapters"):
        body += chapters_html(s["chapters"], url)
    if s.get("cards"):
        body += '    <div class="classes">\n%s    </div>\n' % "".join(card_html(c) for c in s["cards"])
    if s.get("quotes"):
        body += quotes_html(s["quotes"], url)
    if s.get("figures"):
        body += figures_html(s["figures"], url)
    if s.get("matrix"):
        body += matrix_html(s["matrix"])
    if s.get("depths"):
        body += depths_html(s["depths"])
    if s.get("axis"):
        body += axis_html(s["axis"])
    if s.get("steps"):
        body += steps_html(s["steps"], url)
    if s.get("traps"):
        body += traps_html(s["traps"], url)
    if s.get("gloss"):
        body += gloss_html(s["gloss"])
    return (
        '  <section id="%s">\n'
        '    <div class="sechead">\n'
        '      <div>\n'
        '        <span class="no">%s</span>\n'
        '        <h2>%s<em>%s</em></h2>\n'
        '      </div>\n'
        '      <p>%s</p>\n'
        '    </div>\n'
        '%s'
        '  </section>\n\n'
    ) % (s.get("id", ""), esc(s.get("no", "")), s.get("h2", ""), esc(s.get("em", "")), s.get("lead", ""), body)


def header_html(m, thesis):
    foot = "".join('<span>%s → <b>%s</b></span>' % (esc(f["k"]), esc(f["v"])) for f in thesis.get("foot", []))
    blurb = ""
    if m.get("简介"):
        blurb = '    <p class="blurb"><b>简介</b>%s</p>\n\n' % m["简介"]
    kwline = ""
    if m.get("关键词"):
        kwline = '    <p class="kwline">%s</p>\n\n' % "".join(
            '<span>#%s</span>' % esc(k) for k in m["关键词"][:6])
    return (
        '  <header id="s0">\n'
        '    <div class="topline">\n'
        '      <div class="stamp"><b>%s</b>%s · 速读报告</div>\n'
        '      <div class="sticker">%s</div>\n'
        '    </div>\n'
        '\n'
        '    <h1>%s<span class="cn"><em>%s</em></span></h1>\n'
        '\n'
        '    <p class="sub">\n      %s\n    </p>\n'
        '\n'
        '    <dl class="metastrip">\n'
        '      <div><dt>时长</dt><dd>%s</dd></div>\n'
        '      <div><dt>UP 主</dt><dd><a href="%s" target="_blank" rel="noopener">%s</a></dd></div>\n'
        '      <div><dt>视频地址</dt><dd><a href="%s" target="_blank" rel="noopener">%s</a></dd></div>\n'
        '      <div><dt>整理</dt><dd>%s</dd></div>\n'
        '      <div><dt>分类</dt><dd>%s</dd></div>\n'
        '    </dl>\n'
        '\n'
        '%s'
        '    <div class="thesis">\n'
        '      <span class="k">// 一句话</span>\n'
        '      <p>%s</p>\n'
        '      <div class="foot">%s</div>\n'
        '    </div>\n'
        '  </header>\n\n'
    ) % (esc(m.get("栏目编号", "")), esc(m.get("栏目", "")), esc(m.get("贴纸", "")),
         esc(m.get("主词", "")), esc(m.get("强调词", "")), m.get("副题", ""),
         esc(m.get("时长", "")), m.get("作者主页", ""), esc(m.get("作者", "")),
         m.get("视频链接", ""), esc(m.get("编号", "")),
         esc(m.get("日期", "")), esc(m.get("分类", "")),
         blurb + kwline, thesis.get("text", ""), foot)


def footer_html(m, f):
    badges = ""
    for b in f.get("badges", []):
        cls = ' class="g"' if len(b) > 1 and b[1] == "g" else ""
        badges += "<span%s>%s</span>" % (cls, esc(b[0]))
    return (
        '  <footer>\n'
        '    <div class="note">\n'
        '      <b>%s · 速读报告</b><br>\n'
        '      %s\n'
        '      <div class="badge-line">%s</div>\n'
        '    </div>\n'
        '    <div class="src">\n'
        '      原片：<a href="%s" target="_blank" rel="noopener">%s</a><br>\n'
        '      UP 主：<a href="%s" target="_blank" rel="noopener">%s</a><br>\n'
        '      整理：%s\n'
        '    </div>\n'
        '  </footer>\n'
    ) % (esc(m.get("全标题", "")), f.get("note", ""), badges,
         m.get("视频链接", ""), esc(m.get("编号", "")),
         m.get("作者主页", ""), esc(m.get("作者", "")), esc(m.get("日期", "")))


def rail_html(m, sections):
    items = [("s0", "00", "头版", m.get("主词", ""), m.get("贴纸", ""))]
    for i, s in enumerate(sections, 1):
        short = s.get("短名") or s.get("no", "").split("·")[-1].strip()
        items.append((s.get("id", ""), "%02d" % i, s.get("no", ""),
                      "%s%s" % (plain(s.get("h2", "")), plain(s.get("em", ""))), plain(s.get("lead", ""))))
    out = []
    for idx, (sid, num, lab, title, tip) in enumerate(items):
        out.append(
            '  <a class="node%s" href="#%s" aria-label="%s">\n'
            '    <i aria-hidden="true"></i>\n'
            '    <span class="lab">%s %s</span>\n'
            '    <span class="tip"><b>%s / %s</b><strong>%s</strong><span>%s</span></span>\n'
            '  </a>\n' % (" on" if idx == 0 else "", sid, esc(lab), num, esc(lab), num, esc(lab), esc(title), esc(tip))
        )

    drawer = []
    for idx, (sid, num, lab, title, tip) in enumerate(items):
        drawer.append(
            '    <a%s href="#%s"><span class="n">%s</span><span><span class="t">%s</span>'
            '<span class="s">%s</span></span></a>\n'
            % (' class="on"' if idx == 0 else "", sid, num, esc(title), esc(tip))
        )

    return (
        '<!-- ===== 顶部阅读进度条 ===== -->\n'
        '<div class="prog" id="prog" aria-hidden="true"></div>\n\n'
        '<!-- ===== 移动端目录抽屉（<1024px 时代替 rail） ===== -->\n'
        '<button class="tabtoc" id="tabtoc" aria-controls="drawer" aria-expanded="false">目录</button>\n'
        '<div class="scrim" id="scrim" aria-hidden="true"></div>\n'
        '<nav class="drawer" id="drawer" aria-label="目录抽屉">\n'
        '  <div class="dh"><span>目录<b>%s</b></span>'
        '<button class="dx" id="drawerClose" aria-label="关闭目录">✕</button></div>\n'
        '  <div class="dl">\n%s  </div>\n</nav>\n\n'
        '<!-- ===== 右侧半隐藏时间轴导航 ===== -->\n'
        '<nav class="rail" id="rail" aria-label="章节导航">\n'
        '  <span class="line" aria-hidden="true"></span>\n'
        '  <span class="fill" id="railFill" aria-hidden="true"></span>\n'
        '\n%s'
        '</nav>\n\n'
        '<button class="totop" id="totop" aria-label="回到顶部" title="回到顶部">↑</button>\n'
        '<button class="snap" id="snap" type="button" title="把整页导成一张长图，手机上直接看">▤转长图</button>\n\n'
    ) % (esc(m.get("主词", "")), "".join(drawer), "".join(out))


def all_sections(spec):
    """正文章节，按 spec 顺序进导航。"""
    return list(spec.get("sections") or [])


def render(spec):
    m, thesis = spec["meta"], spec.get("thesis", {})
    secs = all_sections(spec)
    url = m.get("视频链接", "")
    body = '<div class="wrap">\n\n' + header_html(m, thesis)
    body += "".join(section_html(s, url) for s in secs)
    body += footer_html(m, spec.get("footer", {})) + "\n</div>\n\n"
    return body + rail_html(m, secs) + script_of(TEMPLATE)


def template(path=None):
    """模板只读一次：一次 run.py 里要出 HTML、取 CSS、取脚本，重复读盘没必要。"""
    p = path or TEMPLATE
    if p not in _TPL:
        _TPL[p] = io.open(p, encoding="utf-8").read()
    return _TPL[p]


def script_of(tpl_path):
    m = re.search(r"<script>.*?</script>", template(tpl_path), re.S)
    return m.group(0) + "\n</body>\n</html>\n"


def icon_letter(m):
    """站点图标里的首字母：取主词里第一个拉丁字母/数字，中文标题退化为 V。"""
    for ch in (m.get("主词") or "").upper():
        if ch.isascii() and ch.isalnum():
            return ch
    for ch in (m.get("全标题") or "").upper():
        if ch.isascii() and ch.isalnum():
            return ch
    return "V"


def build_html(spec):
    head = template().split("<body>")[0]
    title = spec["meta"].get("全标题") or spec["meta"].get("主词", "")
    head = re.sub(r"<title>.*?</title>", "<title>%s · 速读报告</title>" % esc(title), head)
    head = head.replace("{{图标字}}", esc(icon_letter(spec["meta"])))
    tier = tier_of(spec["meta"])
    body = ('<body data-scale="%s" data-tier="%s">\n\n'
            % (tier, esc(TIERS[tier]["label"]))) + render(spec)
    return head + body


def md_cell(s):
    return plain(s).replace("|", "/")


def yaml_q(s):
    """frontmatter 里的字符串：带冒号 / 井号 / 引号 / 方括号就先套双引号，
    否则 Obsidian 会把「Vibe Coding：术语」这行标题截断，书架也就读不到。"""
    s = str(s or "").strip()
    if not s:
        return '""'
    if re.search(r'[:#\[\]{}",\n\t]', s) or s[0] in "-?&*!|>'%@`" or s != s.strip():
        return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')
    return s


def build_note(spec):
    m = spec["meta"]
    title = m.get("全标题") or m.get("主词", "")
    lines = [
        "---",
        "title: %s" % yaml_q(title),
        "source: %s" % yaml_q(m.get("视频链接", "")),
        "bvid: %s" % yaml_q(m.get("编号", "")),
        "author: %s" % yaml_q(m.get("作者", "")),
        "duration: %s" % yaml_q(m.get("时长", "")),
        "category: %s" % yaml_q(m.get("分类", "")),
        "collected: %s" % yaml_q(m.get("日期", "")),
        "tier: %s" % tier_of(m),
        "style: brutal",
    ]
    kws = m.get("关键词") or []
    if kws:
        lines.append("keywords: [%s]" % ", ".join(yaml_q(k) for k in kws))
    if m.get("简介"):
        lines.append("description: %s" % yaml_q(plain(m["简介"])))
    if m.get("原标题") and m.get("原标题") != title:
        lines.append("original_title: %s" % yaml_q(m["原标题"]))
    lines += ["tags:", "  - 视频笔记"]
    for t in m.get("tags", []) or []:
        lines.append("  - %s" % t)
    lines += ["---", "", "# %s" % title, ""]

    thesis = plain(spec.get("thesis", {}).get("text", ""))
    if thesis:
        lines += ["> [!abstract] 一句话", "> %s" % thesis, ""]
    lines.append("**视频地址**：%s · %s · UP 主 [%s](%s)"
                 % (m.get("视频链接", ""), m.get("时长", ""), m.get("作者", ""), m.get("作者主页", "")))
    lines.append("**速读报告**：[[%s|打开网页版（含完整图表与样例）]]" % m.get("报告文件名", ""))
    if m.get("简介"):
        lines.append("**简介**：%s" % plain(m["简介"]))
    if kws:
        lines.append("**关键词**：%s" % " · ".join(kws))
    lines.append("")

    for s in all_sections(spec):
        head = plain(s.get("h2", "")) + plain(s.get("em", ""))
        lines += ["## %s" % head, ""]
        if s.get("lead"):
            lines += ["> %s" % plain(s["lead"]), ""]
        if s.get("chapters"):
            for c in s["chapters"]:
                lines.append("- `%s` **%s**：%s" % (c.get("t", ""), plain(c.get("h", "")), plain(c.get("p", ""))))
            lines.append("")
        if s.get("cards"):
            lines += ["| 编号 | 名称 | 本质 | 注意 |", "| --- | --- | --- | --- |"]
            for c in s["cards"]:
                lines.append("| **%s** | %s | %s | %s |" % (
                    md_cell(c.get("code", "")), md_cell(c.get("name", "")),
                    md_cell(c.get("ess", "")), md_cell(c.get("note", ""))))
            lines.append("")
        if s.get("quotes"):
            for q in s["quotes"]:
                lines.append("> **%s 原话**：「%s」" % (q.get("t", ""), plain(q.get("text", ""))))
                if q.get("note"):
                    lines.append("> — %s" % plain(q["note"]))
                lines.append("")
        if s.get("figures"):
            for f in s["figures"]:
                kind = "【%s】" % f["kind"] if f.get("kind") else ""
                lines.append("- `%s` %s**画面**：%s" % (f.get("t", ""), kind, plain(f.get("what", ""))))
                lines.append("  - **读出**：%s" % plain(f.get("read", "")))
                if f.get("note"):
                    lines.append("  - %s" % plain(f["note"]))
            lines.append("")
        if s.get("matrix"):
            mx = s["matrix"]
            lines += ["| %s |" % " | ".join(plain(h) for h in mx.get("head", [])),
                      "| %s |" % " | ".join("---" for _ in mx.get("head", []))]
            for r in mx.get("rows", []):
                lines.append("| %s |" % " | ".join(md_cell(v) for v in r))
            lines.append("")
        if s.get("steps"):
            for i, st in enumerate(s["steps"], 1):
                at = "（%s）" % st["t"] if st.get("t") else ""
                lines.append("%d. **%s**%s：%s" % (i, plain(st.get("h", "")), at, plain(st.get("p", ""))))
            lines.append("")
        if s.get("traps"):
            for t in s["traps"]:
                at = "（%s）" % t["t"] if t.get("t") else ""
                lines.append("- **%s**%s：%s" % (plain(t.get("h", "")), at, plain(t.get("p", ""))))
            lines.append("")
        if s.get("gloss"):
            for k, v in s["gloss"]:
                lines.append("- **%s** — %s" % (k, v))
            lines.append("")
        if s.get("depths"):
            for d in s["depths"]:
                lines += ["> [!note]- 深入：%s" % plain(d.get("h", "")), "> %s" % plain(d.get("p", "")), ""]
    lines += ["---", "", "← 返回 [[00-总台]] · 书架 [[00-书架.html|书架]]", ""]
    return "\n".join(lines)


def sketch_problems(f):
    """figures[].sketch 的规模与语法检查：图是画回报告的门面，画歪了不如不画。"""
    sk = f.get("sketch")
    if sk is None:
        return []
    t = f.get("t") or "?"
    if not isinstance(sk, dict):
        return ["图文 %s 的 sketch 要是对象（type: flow / slides / bars / compare）" % t]
    tp = str(sk.get("type", "")).strip().lower()
    if tp not in SKETCH_TYPES:
        return ["图文 %s 的 sketch.type 不认识：%s（只认 flow / slides / bars / compare）" % (t, tp)]
    out = []
    if not sketch_html(sk):
        out.append("图文 %s 的 sketch 画不出来（缺必填字段，见 spec.md）" % t)
    if tp == "flow":
        ns = sk.get("nodes") or []
        es = sk.get("edges") or []
        if not 2 <= len(ns) <= 6:
            out.append("图文 %s 的 flow 节点要 2–6 个，实际 %d" % (t, len(ns)))
        if len(es) > 10:
            out.append("图文 %s 的 flow 连线最多 10 条，实际 %d" % (t, len(es)))
        ids = set()
        for i, n in enumerate(ns):
            if isinstance(n, dict):
                ids.add(str(n.get("id") or "n%d" % (i + 1)))
                lab = str(n.get("label", ""))
            else:
                ids.add("n%d" % (i + 1))
                lab = str(n)
            if len(lab) > 12:
                out.append("图文 %s 的 flow 节点标签太长（≤12 字）：%s" % (t, lab[:14]))
        bad = [e for e in es if isinstance(e, (list, tuple)) and len(e) >= 2
               and (e[0] not in ids or e[1] not in ids)]
        if bad:
            out.append("图文 %s 的 flow 连线指向不存在的节点：%s"
                       % (t, "、".join("%s→%s" % (b[0], b[1]) for b in bad[:3])))
    elif tp == "slides":
        bl = sk.get("bullets") or []
        if not 2 <= len(bl) <= 6:
            out.append("图文 %s 的 slides 要点要 2–6 条，实际 %d" % (t, len(bl)))
    elif tp == "bars":
        it = sk.get("items") or []
        if not 2 <= len(it) <= 6:
            out.append("图文 %s 的 bars 数据要 2–6 条，实际 %d" % (t, len(it)))
    elif tp == "compare":
        cols = sk.get("cols") or []
        rows = sk.get("rows") or []
        if not 2 <= len(cols) <= 4:
            out.append("图文 %s 的 compare 对比列要 2–4 列，实际 %d" % (t, len(cols)))
        if not 1 <= len(rows) <= 6:
            out.append("图文 %s 的 compare 对比行要 1–6 行，实际 %d" % (t, len(rows)))
    return out


def validate(spec):
    warn = []
    m = spec.get("meta", {})
    for k in ("主词", "强调词", "副题", "时长", "作者", "作者主页", "编号", "视频链接", "日期", "分类"):
        if not m.get(k):
            warn.append("meta 缺字段：%s" % k)
    tier = tier_of(m)
    T = TIERS[tier]
    secs = spec.get("sections") or []
    if not T["sec"][0] <= len(secs) <= T["sec"][1]:
        warn.append("%s 级（%s，%s）建议 %d–%d 个正文章节，实际 %d 个 —— 长片不要压成短片的篇幅"
                    % (tier, T["label"], m.get("时长", "?"), T["sec"][0], T["sec"][1], len(secs)))
    ids = [s.get("id") for s in secs]
    if len(set(ids)) != len(ids):
        warn.append("section id 重复：%s" % ids)
    foot = spec.get("thesis", {}).get("foot") or []
    if not 2 <= len(foot) <= 3:
        warn.append("thesis.foot 建议 2–3 条，实际 %d" % len(foot))

    def total(key):
        if key == "matrix":  # matrix 是单对象，计数看有几个章节带表
            return sum(1 for s in secs if s.get("matrix"))
        return sum(len(s.get(key) or []) for s in secs)

    for key, name in (("cards", "分类卡"), ("quotes", "原片原话"), ("figures", "原片图文"),
                      ("depths", "深入层"), ("matrix", "速查表")):
        lo, hi = T[key]
        n = total(key)
        if n and not lo <= n <= hi:
            warn.append("%s 级建议%s %d–%d 个，实际 %d 个" % (tier, name, lo, hi, n))
        elif not n and lo > 0 and key in ("quotes", "depths"):
            warn.append("%s 级（%s）缺%s：长片要贴回原片，不能只留结论" % (tier, m.get("时长", "?"), name))

    n_trap = total("traps")
    lo_t, hi_t = T["traps"]
    if n_trap < lo_t:
        warn.append("%s 级建议坑 ≥%d 条，实际 %d 条" % (tier, lo_t, n_trap))
    elif n_trap > hi_t:
        warn.append("%s 级坑最多 %d 条，实际 %d 条，多余的并进深入层" % (tier, hi_t, n_trap))

    for s in secs:
        for c in s.get("cards") or []:
            if not c.get("samples"):
                warn.append("卡片「%s」没有 samples" % c.get("name"))
            if len(c.get("samples") or []) > 5:
                warn.append("卡片「%s」样例超过 5 条，卡片会撑高" % c.get("name"))
        if s.get("em") and s["em"] in plain(s.get("h2", "")):
            warn.append("强调词「%s」已在标题里出现" % s["em"])
        for q in s.get("quotes") or []:
            if not re.match(r"^\d{1,2}:\d{2}", str(q.get("t", ""))):
                warn.append("原话「%s…」缺时间码（形如 03:12）" % plain(q.get("text", ""))[:12])
        for f in s.get("figures") or []:
            if not re.match(r"^\d{1,2}:\d{2}", str(f.get("t", ""))):
                warn.append("图文「%s…」缺时间码（形如 04:12）：抽了帧就要能回原片对位"
                            % plain(f.get("what", ""))[:12])
            if not (f.get("what") or "").strip():
                warn.append("图文 %s 没有画面转写：图里写了什么必须落成文字" % f.get("t"))
            if not (f.get("read") or "").strip():
                warn.append("图文 %s 没有解读：转写不是目的，要说这张图改变了什么判断" % f.get("t"))
            for msg in sketch_problems(f):
                warn.append(msg)
        for st in s.get("steps") or []:
            if st.get("t") and not re.match(r"^\d{1,2}:\d{2}", str(st["t"])):
                warn.append("步骤「%s」时间码写法不对（形如 03:12）" % plain(st.get("h", ""))[:12])
        for tp in s.get("traps") or []:
            if tp.get("t") and not re.match(r"^\d{1,2}:\d{2}", str(tp["t"])):
                warn.append("坑「%s」时间码写法不对（形如 06:40）" % plain(tp.get("h", ""))[:12])

    if not m.get("视频链接"):
        stamps = sum(len(s.get("quotes") or []) + len(s.get("figures") or [])
                     + len(s.get("steps") or []) + len(s.get("traps") or [])
                     + len(s.get("chapters") or []) for s in secs)
        if stamps:
            warn.append("meta.视频链接 为空：%d 处时间码只能显示、点不动" % stamps)

    rec = spec.get("recall") or []
    if rec:
        warn.append("spec 里还有 recall：复习机制已移除，删掉这一段（报告不再出回忆卡）")
    blurb = plain(m.get("简介", ""))
    if len(blurb) > 80:
        warn.append("meta.简介 超过 80 字（实际 %d）：长简介先精简，别抢一句话结论的戏" % len(blurb))
    if not m.get("关键词"):
        warn.append("meta.关键词 为空：书架和索引靠它检索")
    bad = sorted({c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}", json.dumps(spec, ensure_ascii=False))} - PALETTE)
    if bad:
        warn.append("spec 里出现非新粗野色值：%s" % "、".join(bad))
    return warn


def build(spec_path, out=None, md=None, quiet=False):
    """spec.json → 报告 / 笔记。给 run.py 直接调用，省掉一次解释器启动。"""
    spec = json.load(io.open(spec_path, encoding="utf-8"))
    warns = validate(spec)
    res = {"html": None, "md": None, "warns": warns, "kb": 0.0}
    if not quiet:
        for w in warns:
            print("⚠ %s" % w)

    need_html = out or not md
    html = build_html(spec) if need_html else ""
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
        io.open(out, "w", encoding="utf-8", newline="\n").write(html)
        res["html"] = out
        res["kb"] = len(html.encode("utf-8")) / 1024.0
        if not quiet:
            print("HTML → %s（%.1f KB）" % (out, res["kb"]))
    if md:
        os.makedirs(os.path.dirname(os.path.abspath(md)) or ".", exist_ok=True)
        io.open(md, "w", encoding="utf-8", newline="\n").write(build_note(spec))
        res["md"] = md
        if not quiet:
            print("笔记 → %s" % md)
    if not out and not md:
        sys.stdout.write(html)
    return res


def main():
    ap = argparse.ArgumentParser(description="规格 JSON → 新粗野版报告 HTML / 笔记")
    ap.add_argument("spec")
    ap.add_argument("--out", help="输出 HTML 路径")
    ap.add_argument("--md", help="同时输出 Obsidian 笔记")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    res = build(a.spec, a.out, a.md, a.quiet)
    return 1 if any("缺字段" in w for w in res["warns"]) else 0


if __name__ == "__main__":
    sys.exit(main())
