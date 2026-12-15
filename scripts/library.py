#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把整个知识库扫成「书架」：00-书架.html + _索引.json。

用法：
    python library.py "D:\\ProGramming\\Obsidian Vault\\流媒体知识库"
    python library.py <库根目录> --today 2026-12-15

读的是各篇笔记的 frontmatter 与正文（一句话、章节），
不读报告 HTML，所以笔记写得规范就等于书架排得整齐。
只用标准库。
"""

import argparse
import datetime as dt
import glob
import io
import json
import os
import re
import sys
from html import escape as esc

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

SKIP = {"00-总台.md", "99-工作流.md", "00-书架.md", "复习队列.md"}


# ---------------- 解析笔记 ----------------

def unquote(v):
    """frontmatter 里带冒号/井号的值会套双引号，读回来要去掉引号并还原转义。"""
    v = str(v).strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        body = v[1:-1]
        if v[0] == "'":
            return body.replace("''", "'")
        return body.replace('\\"', '"').replace("\\\\", "\\")
    return v


def frontmatter(raw):
    m = re.match(r"^---\n(.*?)\n---\n?", raw, re.S)
    if not m:
        return {}, raw
    data = {}
    key = None
    for line in m.group(1).split("\n"):
        if re.match(r"^\s+-\s+", line) and key:
            data.setdefault(key, [])
            if isinstance(data[key], list):
                data[key].append(unquote(line.strip()[2:].strip()))
            continue
        mm = re.match(r"^([\w\u4e00-\u9fa5]+):\s*(.*)$", line)
        if mm:
            key = mm.group(1)
            val = mm.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                data[key] = [unquote(v) for v in val[1:-1].split(",") if v.strip()]
            elif val:
                data[key] = unquote(val)
            else:
                data[key] = []
    return data, raw[m.end():]


def grab_thesis(body):
    m = re.search(r">\s*\[!abstract\][^\n]*\n(?:>\s*(.*)\n?)+", body)
    if not m:
        return ""
    lines = [re.sub(r"^>\s?", "", ln).strip() for ln in m.group(0).split("\n") if ln.startswith(">")]
    return " ".join(l for l in lines[1:] if l).strip()


def grab_headings(body):
    return [h.strip() for h in re.findall(r"^##\s+(.+)$", body, re.M)
            if "回忆卡" not in h and "复习" not in h]


def load(vault):
    items = []
    for path in sorted(glob.glob(os.path.join(vault, "**", "*.md"), recursive=True)):
        name = os.path.basename(path)
        if name in SKIP:
            continue
        raw = io.open(path, encoding="utf-8").read()
        fm, body = frontmatter(raw)
        if "视频笔记" not in (fm.get("tags") or []):
            continue
        folder = os.path.relpath(os.path.dirname(path), vault).replace("\\", "/")
        stem = os.path.splitext(name)[0]
        report = os.path.join(os.path.dirname(path), stem + "-速读报告.html")
        items.append({
            "path": path,
            "folder": folder,
            "title": fm.get("title") or stem,
            "category": fm.get("category") or folder,
            "duration": fm.get("duration", ""),
            "source": fm.get("source", ""),
            "author": fm.get("author", ""),
            "collected": fm.get("collected", ""),
            "tier": fm.get("tier", ""),
            "tags": [t for t in (fm.get("tags") or []) if t != "视频笔记"],
            "keywords": fm.get("keywords") or [],
            "thesis": grab_thesis(body),
            "headings": grab_headings(body),
            "description": fm.get("description", ""),
            "report": os.path.relpath(report, vault).replace("\\", "/") if os.path.exists(report) else "",
        })
    items.sort(key=lambda x: (x["category"], x["collected"] or ""))
    return items


# ---------------- 日期 ----------------

def parse_date(s):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(s or ""))
    return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


# ---------------- 书架 HTML ----------------

CSS = """
:root{--ink:#111010;--paper:#F7F3E8;--white:#fff;--red:#E5432E;--yellow:#FFE24B;--muted:#5b574e;
--sans:"Noto Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif;
--mono:"JetBrains Mono",Consolas,ui-monospace,monospace;--bd:3px solid var(--ink);--hard:8px 8px 0 var(--ink)}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--paper);color:var(--ink);font-family:var(--sans);font-size:16px;line-height:1.7}
::selection{background:var(--ink);color:var(--yellow)}
.wrap{max-width:1180px;margin:0 auto;padding:0 22px 80px}
header{padding:40px 0 0}
.stamp{display:inline-block;font-family:var(--mono);font-size:11px;letter-spacing:.14em;text-transform:uppercase;
background:var(--white);border:2.5px solid var(--ink);padding:6px 10px;box-shadow:3px 3px 0 var(--ink)}
.stamp b{background:var(--red);color:#fff;padding:1px 5px;margin-right:6px}
h1{font-size:clamp(42px,8vw,92px);font-weight:900;letter-spacing:-.05em;line-height:.95;margin:18px 0 0}
h1 em{font-style:normal;background:var(--red);color:#fff;padding:0 8px;display:inline-block;transform:rotate(-1.2deg)}
.sub{margin-top:14px;font-size:16px;font-weight:700;max-width:640px}
.stats{display:grid;grid-template-columns:repeat(4,1fr);border:var(--bd);background:var(--white);
box-shadow:var(--hard);margin:26px 0 0}
.stats div{padding:14px 16px;border-right:2.5px solid var(--ink)}
.stats div:last-child{border-right:0}
.stats dt{font-family:var(--mono);font-size:10px;letter-spacing:.16em;text-transform:uppercase;color:var(--muted)}
.stats dd{font-size:22px;font-weight:900;letter-spacing:-.03em}
.bar{position:sticky;top:0;z-index:20;background:var(--paper);border-bottom:3px solid var(--ink);
margin-top:30px;padding:12px 0;display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.chip{font-family:var(--mono);font-size:11px;letter-spacing:.06em;text-transform:uppercase;cursor:pointer;
background:var(--white);border:2.5px solid var(--ink);padding:5px 9px;box-shadow:3px 3px 0 var(--ink)}
.chip:hover{background:var(--yellow)}
.chip.on{background:var(--ink);color:var(--paper)}
.chip.on b{color:var(--yellow)}
#q{margin-left:auto;font-family:var(--sans);font-size:13px;padding:7px 10px;border:2.5px solid var(--ink);
background:var(--white);box-shadow:3px 3px 0 var(--ink);min-width:200px;outline:none}
#q:focus{background:var(--yellow)}
.shelf{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:20px;margin-top:26px}
.book{border:var(--bd);background:var(--white);box-shadow:var(--hard);display:flex;flex-direction:column;
border-left:14px solid var(--ink);transition:transform .12s ease,box-shadow .12s ease}
.book:hover{transform:translate(-3px,-3px);box-shadow:11px 11px 0 var(--ink)}
.book .top{display:flex;align-items:center;gap:8px;font-family:var(--mono);font-size:10.5px;
letter-spacing:.1em;text-transform:uppercase;padding:12px 14px 0;color:var(--muted);flex-wrap:wrap}
.book .top b{color:var(--ink);font-size:13px}
.book .top .date{margin-left:auto;color:var(--muted)}
.book h3{font-size:19px;font-weight:900;letter-spacing:-.03em;line-height:1.3;padding:6px 14px 0}
.book .thesis{font-size:13px;line-height:1.7;color:#3d3a34;padding:8px 14px 0}
.book .thesis b{background:var(--yellow);padding:0 2px}
.tags{display:flex;flex-wrap:wrap;gap:5px;padding:10px 14px 0}
.tags span{font-family:var(--mono);font-size:10px;letter-spacing:.04em;border:1.5px solid var(--ink);padding:1px 5px}
.book details{margin:12px 14px 0;border-top:2px dotted #c9c1b2;padding-top:8px}
.book summary{cursor:pointer;font-family:var(--mono);font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--red)}
.book details ol{margin:8px 0 0;padding-left:18px;font-size:12.5px;color:#3d3a34;line-height:1.75}
.links{margin-top:auto;display:flex;border-top:2.5px solid var(--ink)}
.links a{flex:1;text-align:center;font-family:var(--mono);font-size:11px;letter-spacing:.1em;text-transform:uppercase;
padding:9px 4px;color:var(--ink);text-decoration:none;border-right:2.5px solid var(--ink)}
.links a:last-child{border-right:0}
.links a:hover{background:var(--yellow)}
.links a.off{color:var(--muted);pointer-events:none;background:var(--paper)}
.empty{grid-column:1/-1;border:var(--bd);background:var(--white);padding:30px;text-align:center;
box-shadow:var(--hard);font-family:var(--mono);font-size:13px;letter-spacing:.1em}
footer{margin-top:50px;border-top:3px solid var(--ink);padding-top:22px;display:flex;justify-content:space-between;
gap:20px;flex-wrap:wrap;font-size:12.5px;color:#3d3a34}
footer .mono{font-family:var(--mono);font-size:11px;letter-spacing:.08em}
footer a{color:var(--ink);text-decoration:none;border-bottom:2px solid var(--red)}
@media (max-width:760px){.stats{grid-template-columns:1fr 1fr}
.stats div:nth-child(2){border-right:0}.stats div:nth-child(n+3){border-top:2.5px solid var(--ink)}
#q{margin-left:0;width:100%}}
@media print{.book:hover{transform:none}.bar{position:static}}
"""

SCRIPT = """
(function(){
  var chips=[].slice.call(document.querySelectorAll('.chip'));
  var q=document.getElementById('q');
  var books=[].slice.call(document.querySelectorAll('.book'));
  var cat='全部';
  function apply(){
    var t=(q.value||'').trim().toLowerCase();
    books.forEach(function(b){
      var okCat=(cat==='全部'||b.dataset.cat===cat);
      var okQ=!t||(b.dataset.text||'').indexOf(t)>=0;
      b.style.display=(okCat&&okQ)?'':'none';
    });
  }
  chips.forEach(function(c){c.addEventListener('click',function(){
    chips.forEach(function(x){x.classList.remove('on')});
    c.classList.add('on');cat=c.dataset.cat;apply();
  })});
  q.addEventListener('input',apply);
  document.addEventListener('keydown',function(e){
    if(e.key==='/'&&document.activeElement!==q){e.preventDefault();q.focus();}
  });
})();
"""


def rich(s):
    """笔记里的 **强调** 在书架上要显示成黄底粗体，而不是两个星号。"""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(s))


def book_html(i, b):
    dur = re.split(r"\s*/\s*", b["duration"])[0].strip() if b["duration"] else ""
    date = '<span class="date">%s</span>' % esc(b["collected"]) if b["collected"] else ""
    tags = "".join("<span>%s</span>" % esc(t) for t in (b["keywords"] or b["tags"])[:6])
    extra = ""
    if b["headings"]:
        extra += "<ol>%s</ol>" % "".join("<li>%s</li>" % esc(h) for h in b["headings"][:8])
    detail = '<details><summary>翻两页 · %d 章</summary>%s</details>' % (
        len(b["headings"]), extra) if extra else ""
    text = " ".join([b["title"], b["thesis"], b.get("description", ""),
                     " ".join(b["tags"]), " ".join(b["keywords"]), " ".join(b["headings"])]).lower()
    report = ('<a href="%s">报告</a>' % esc(b["report"])) if b["report"] else '<a class="off">报告</a>'
    cat_label = re.sub(r"^\d+-", "", b["category"])
    return (
        '<article class="book" data-cat="%s" data-text="%s">'
        '<div class="top"><b>№%02d</b><span>%s</span><span>%s</span>%s</div>'
        '<h3>%s</h3><p class="thesis">%s</p><div class="tags">%s</div>%s'
        '<div class="links">%s<a href="%s" target="_blank" rel="noopener">原片</a></div>'
        '</article>'
    ) % (esc(b["category"]), esc(text), i, esc(cat_label), esc(dur), date,
         esc(b["title"]), rich(b["thesis"]) or "（这篇还没有一句话，补上才能一眼想起）", tags, detail,
         report, esc(b["source"] or "#"))


def shelf_html(items, today, vault):
    cats = []
    for b in items:
        if b["category"] not in cats:
            cats.append(b["category"])
    chips = '<button class="chip on" data-cat="全部">全部 <b>%d</b></button>' % len(items)
    chips += "".join('<button class="chip" data-cat="%s">%s <b>%d</b></button>'
                     % (esc(c), esc(c), sum(1 for b in items if b["category"] == c)) for c in cats)
    n_new = 0
    for b in items:
        d = parse_date(b["collected"])
        if d and 0 <= (today - d).days < 7:
            n_new += 1
    lib = "".join(book_html(i, b) for i, b in enumerate(items, 1)) or \
        '<div class="empty">书架还是空的：入库一个视频，它会自己排上来。</div>'
    updated = today.strftime("%Y-%m-%d")
    tpl = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>书架 · 流媒体知识库</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20viewBox='0%200%2064%2064'%3E%3Crect%20width='64'%20height='64'%20fill='%23111010'/%3E%3Ctext%20x='32'%20y='45'%20font-family='Arial%20Black,Arial,sans-serif'%20font-size='40'%20font-weight='900'%20fill='%23F7F3E8'%20text-anchor='middle'%3E书%3C/text%3E%3Crect%20y='56'%20width='64'%20height='8'%20fill='%23E5432E'/%3E%3C/svg%3E">
<style>@@CSS@@</style>
</head>
<body>
<div class="wrap">
<header>
  <div class="stamp"><b>LIB</b>视频书架 · 流媒体知识库</div>
  <h1>视频<em>书架</em></h1>
  <p class="sub">一屏一本。左边分类、上面搜索、卡片里是<strong>一句话 + 关键词 + 章节</strong>——想不起细节时，翻两页就能回到那个视频讲的那件事。</p>
  <dl class="stats">
    <div><dt>收书</dt><dd>@@N@@</dd></div>
    <div><dt>分类</dt><dd>@@NC@@</dd></div>
    <div><dt>近 7 天新收</dt><dd>@@ND@@</dd></div>
    <div><dt>更新</dt><dd>@@UPD@@</dd></div>
  </dl>
</header>

<div class="bar">@@CHIPS@@
  <input id="q" type="search" placeholder="搜标题 / 关键词 / 章节…（按 / 聚焦）">
</div>

<div class="shelf">@@LIB@@</div>

<footer>
  <div>每本书右上角是收录日期；「翻两页」展开章节速览。<br>报告与笔记都在分类文件夹里，书架只是入口。</div>
  <div class="mono">生成为 @@UPD@@ · library.py<br><a href="00-总台.md">← 回总台</a></div>
</footer>
</div>
<script>@@JS@@</script>
</body>
</html>
"""
    for k, v in (("@@CSS@@", CSS), ("@@JS@@", SCRIPT), ("@@N@@", str(len(items))),
                 ("@@NC@@", str(len(cats))), ("@@ND@@", str(n_new)), ("@@UPD@@", updated),
                 ("@@CHIPS@@", chips), ("@@LIB@@", lib)):
        tpl = tpl.replace(k, v)
    return tpl


# ---------------- 总台（自动重写标记块） ----------------

def tag_kind(t):
    """全小写 ASCII 当技术点（ini / dns），其余当主题（C++ / HTTP / 中文）。"""
    return "tech" if (t.isascii() and t == t.lower()) else "topic"


def _replace_block(raw, name, body):
    start, end = "<!--vr:%s-->" % name, "<!--/vr:%s-->" % name
    i, j = raw.find(start), raw.find(end)
    if i < 0 or j < i:
        return raw, False
    return raw[:i + len(start)] + "\n" + body.strip("\n") + "\n" + raw[j:], True


def dashboard_md(items, today, path):
    """把总台里四个标记块按当前库重写。没有标记就不动这个文件。"""
    if not os.path.exists(path):
        return None
    raw = io.open(path, encoding="utf-8").read()
    if "<!--vr:stats-->" not in raw:
        return None

    cats = sorted({b["category"] for b in items})
    tags = []
    for b in items:
        for t in b["tags"]:
            if t not in tags:
                tags.append(t)
    topics = [t for t in tags if tag_kind(t) == "topic"]
    techs = [t for t in tags if tag_kind(t) == "tech"]

    stats = "**已收录 %d** · 分类 %d · 标签 %d · 最近更新 %s" % (
        len(items), len(cats), len(tags), today.strftime("%Y-%m-%d"))

    rows = ["| 分类 | 收录 | 都在讲什么 | 最新一篇 |", "| :-- | :-: | :-- | :-- |"]
    for c in cats:
        sub = [b for b in items if b["category"] == c]
        kws = []                      # 轮着取，每本书先出第一个标签，避免被第一本占满
        rank = 0
        while len(kws) < 4 and rank < 8:
            grew = False
            for b in sub:
                pool = b["tags"] or b["keywords"]
                if rank < len(pool):
                    k = pool[rank]
                    if k not in kws and len(kws) < 4:
                        kws.append(k)
                        grew = True
            if not grew:
                break
            rank += 1
        last = max(sub, key=lambda b: b["collected"] or "")
        stem = os.path.splitext(os.path.basename(last["path"]))[0]
        rows.append("| **%s** `%s/` | %d | %s | [[%s]] |" % (
            esc(c), esc(c), len(sub), " / ".join(kws[:4]) or "—", stem))

    def chips(ts):
        return " · ".join("[#%s](obsidian://search?query=tag:%s)" % (t, t.replace(" ", "%20")) for t in ts) or "—"

    tag_block = "**主题** ｜ %s\n**技术点** ｜ %s\n**类型** ｜ [#视频笔记](obsidian://search?query=tag:视频笔记)" % (
        chips(topics), chips(techs))

    order = sorted(items, key=lambda b: (b["collected"] or "", b["title"]))
    trows = ["| # | 标题 | UP 主 | 时长 | 分类 | 标签 | 收录 |",
             "| :-: | :-- | :-- | :-: | :-- | :-- | :-- |"]
    for i, b in enumerate(order, 1):
        stem = os.path.splitext(os.path.basename(b["path"]))[0]
        dur = re.split(r"\s*/\s*", b["duration"])[0].strip() if b["duration"] else ""
        report = "[报告](%s)" % b["report"] if b["report"] else "报告缺"
        trows.append("| %d | [[%s]] · [原片](%s) · %s | %s | %s | %s | %s | %s |" % (
            i, stem, b["source"] or "#", report, esc(b["author"] or "—"), dur or "—",
            esc(b["category"]), " / ".join(b["tags"][:5]) or "—", b["collected"] or "—"))

    for name, body in (("stats", stats), ("cats", "\n".join(rows)),
                       ("tags", tag_block), ("table", "\n".join(trows))):
        raw, _ = _replace_block(raw, name, body)

    raw = re.sub(r"(?m)^updated:\s*.*$", "updated: %s" % today.strftime("%Y-%m-%d"), raw, count=1)
    io.open(path, "w", encoding="utf-8", newline="\n").write(raw)
    return path


def build(vault, today=None):
    """扫库 → 书架 + 索引 + 总台。run.py 直接调用，不必再起一个进程。"""
    today = parse_date(today) if isinstance(today, str) else (today or dt.date.today())
    items = load(vault)
    shelf = os.path.join(vault, "00-书架.html")
    io.open(shelf, "w", encoding="utf-8", newline="\n").write(shelf_html(items, today, vault))
    idx = os.path.join(vault, "_索引.json")
    io.open(idx, "w", encoding="utf-8", newline="\n").write(json.dumps(
        {"updated": today.isoformat(), "count": len(items), "books": items}, ensure_ascii=False, indent=2))
    dash = dashboard_md(items, today, os.path.join(vault, "00-总台.md"))
    return {"shelf": shelf, "index": idx, "dashboard": dash, "count": len(items), "items": items}


# ---------------- 找书：「我以前是不是看过讲 DNS 的视频」 ----------------

def search(items, query):
    """在标题 / 关键词 / 标签 / 章节名 / 一句话 / 简介 里找，返回命中位置。"""
    q = (query or "").strip().lower()
    if not q:
        return []
    hits = []
    for b in items:
        where = []
        if q in (b["title"] or "").lower():
            where.append("标题")
        kws = [k for k in (b["keywords"] or []) if q in k.lower()]
        if kws:
            where.append("关键词 %s" % "、".join(kws))
        tags = [t for t in (b["tags"] or []) if q in t.lower()]
        if tags:
            where.append("标签 %s" % "、".join(tags))
        hs = [h for h in (b["headings"] or []) if q in h.lower()]
        if hs:
            where.append("章节「%s」" % "」·「".join(hs[:3]))
        if q in (b["thesis"] or "").lower():
            where.append("一句话")
        if q in (b["description"] or "").lower():
            where.append("简介")
        if q in (b["author"] or "").lower():
            where.append("UP 主")
        if where:
            hits.append({"book": b, "where": where, "score": len(where)})
    hits.sort(key=lambda h: (h["score"], h["book"]["collected"] or ""), reverse=True)
    return hits


def main():
    ap = argparse.ArgumentParser(description="知识库 → 书架页 + 索引 + 总台自动重排")
    ap.add_argument("vault")
    ap.add_argument("--today", help="书架的更新日期，默认今天（YYYY-MM-DD）")
    ap.add_argument("--find", help="按关键词找书，不写文件；例：--find DNS")
    ap.add_argument("--json", action="store_true", help="配合 --find 输出 JSON")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    if not os.path.isdir(a.vault):
        sys.exit("找不到知识库目录：%s" % a.vault)

    if a.find:
        items = load(a.vault)
        hits = search(items, a.find)
        if a.json:
            print(json.dumps([{"title": h["book"]["title"], "where": h["where"],
                               "category": h["book"]["category"],
                               "collected": h["book"]["collected"],
                               "report": h["book"]["report"],
                               "headings": h["book"]["headings"]} for h in hits],
                             ensure_ascii=False, indent=2))
        elif not hits:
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

    res = build(a.vault, a.today)
    if not a.quiet:
        print("书架 → %s（%d 本）" % (res["shelf"], res["count"]))
        print("索引 → %s" % res["index"])
        print("总台 → %s" % (res["dashboard"] if res["dashboard"] else "跳过（没找到 vr 标记块）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
