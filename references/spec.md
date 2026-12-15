# 规格文件（spec.json）

`scripts/scaffold.py` 的输入。结构交给脚本，判断留给你。

```bash
python scripts/scaffold.py spec.json --out 报告.html --md 笔记.md
```

可跑示例：`assets/spec-example.json`（《HTTP 状态码》那篇，一键复现）。缺必填项会打 `⚠`，非白名单色值也会被拦。

## meta

| 键 | 说明 |
| --- | --- |
| `栏目编号` | 报头印章里的数字，如 `01` |
| `栏目` | 印章其余文字，如 `编程基础` → 显示「01 编程基础 · 速读报告」 |
| `贴纸` | 右上黄底短句，≤10 字，如 `原片逐句整理 · 96 秒` |
| `主词` | H1 第一行，极大字，如 `HTTP`；同时决定站点图标首字母 |
| `强调词` | H1 第二行，红底反白，如 `状态码`；不能是主词子串 |
| `全标题` | 页脚、`<title>`、笔记标题；缺省取主词 |
| `副题` | 一句话讲反常识，可含 `<b>`，60 字内 |
| `时长` `作者` `作者主页` `编号` `视频链接` `日期` `分类` | metastrip 五格；作者与编号（页面标签为「视频地址」）只显示 ID 文字，URL 藏进 href |
| `简介` | 可省。视频简介的精简版，≤80 字；渲染成 metastrip 下方一行小字，并进笔记 `description` 与索引。长简介先缩写，删掉引流、群号等无关内容 |
| `原标题` | 可省。仅当平台原题是标题党、被弃用时填；进笔记 frontmatter `original_title` 备查，不上报告 |
| `报告文件名` | 笔记 wikilink 指向 |
| `tags` | 数组，写进笔记 frontmatter |
| `关键词` | 数组，3–6 个人话搜索词；书架与 `_索引.json` 靠它检索 |
| `体量` | 可省。`S/M/L/XL`；省略时按 `时长` 自动判级（见 `scale.md`） |

## thesis（一句话，必填）

```json
{"text": "响应第一行的三个数字，是<mark>请求停在哪</mark>的地图。",
 "foot": [{"k": "4xx", "v": "改请求"}, {"k": "5xx", "v": "等恢复"}]}
```

`foot` 固定 2–3 条，格式「情形 → 动作」。`text` 可含 `<mark>`（黄底）与 `<b>`。

## sections（章节数由体量决定：S 2–4、M 3–5、L 5–8、XL 4–8）

公共字段：`id`（`s1`…）、`no`（`01 · 五类`）、`短名`（rail 标签，2–4 字，如 `五类` / `过检`）、`h2`（标题前半）、`em`（标题末尾红底词）、`lead`（章节右侧一句导语）。

区块按 key 自动出现，可叠加（顺序固定：章节轴 → 卡片 → 原话 → 图文 → 速查表 → 深入层 → 轴 → 步骤 → 坑 → 术语）：

| key | 结构 | 用途 |
| --- | --- | --- |
| `chapters` | `[{t, h, p}]` | 原片章节轴。`t` 是时间码（`03:12`），`h` 章节名，`p` 一句「这章解决了什么」。链接自动接原片 `?t=`，长片必带 |
| `cards` | `[{code, name, en, wide, ess, codeblock{file, body}, samples[[编号, 名称, 备注]], note}]` | 分类卡。普卡 1/3 宽，`wide:true` 占 1/2，适合条目 ≥4 的类别；`codeblock.body` 内可写 `<span class="k/v/p/c/q">` 行级高亮 |
| `quotes` | `[{t, text, note, wide}]` | 原片原话。`text` 逐字引用字幕，`note` 写「为什么值得记」；`wide:true` 独占一行 |
| `figures` | `[{t, kind, what, read, note}]` | 原片图文。`what` 是画面里写了什么（OCR + 结构），`read` 是一句解读，`kind` 取 `幻灯片` / `架构图` / `代码` / `终端` / `表格` / `手写` / `实拍`。没字幕的片子靠它立骨架 |
| `matrix` | `{caption, head[列名], rows[[...]], note}` | 速查表。第一阶段列用等宽粗体；长片的对照关系放这里 |
| `depths` | `[{h, p, tag}]` | 深入层，渲染成 `<details>` 折叠。`p` 可写 `<p>` / `<ul><li>` / `<b>` / `<i>`；`tag` 是右上角小标（如 `底层` `反例`） |
| `axis` | `{label[2], cells[[值, 说明]], foot}` | 6 格光谱。`~mid` 前缀＝黄格，`~end` 前缀＝红格，如 `["~mid404","没有这个资源"]` |
| `steps` | `[{h, p, state, t}]` | 编号步骤，`state` 取 `""` / `hit` / `bad` / `up`；`t` 是原片时间码（`03:12`、`1:03:20`、`192`），填了整张卡变链接 |
| `traps` | `[{h, code, p, t}]` | 坑，`code` 是标题里要高亮的那个词；`t` 同上 |
| `gloss` | `[[术语, 解释]]` | 2×N 术语表 |

## footer

```json
{"note": "……为<b>整理者补充</b>，非原片内容。",
 "badges": [["Bilibili", ""], ["1:36", "g"], ["01-编程基础", ""]]}
```

`badges` 第二项写 `g` 就是白底，否则黄底。

## 转义规则

- **可写 HTML**：`副题`、`简介`、`thesis.text`、`cards[].ess`、`cards[].note`、`cards[].codeblock.body`、`cards[].samples[][]`（第二、三列）、`steps[].p`、`traps[].p`、`footer.note`、`sections[].lead`、`chapters[].p`、`quotes[].text/note`、`figures[].what/read/note`、`matrix.rows[][]`、`depths[].p`。
- 其余（`code`/`name`/`en`/`h`/`h2`/`em`/`no`/`gloss` 等）按纯文本转义。

## 写完就验

```bash
python scripts/coverage.py 字幕.txt spec.json    # 专名 / 数字 / 高频词有没有漏
python scripts/check.py 报告.html                # 分级质检，退出码 0 才算可交付
```

`coverage.py` 查：原片讲到而报告没提的专名（低于 75% 报错）、年份版本百分比（低于 60% 报错）、高频词与金句命中。
`check.py` 查：残留槽位、外链依赖、图片、越界配色、口播话术、H1 数量、页脚出处、正文体量（按 S/M/L/XL）、屏数、章节数、原话时间码、图文时间码/类型/解读、步骤时间码、坑时间码、深入层数量、回忆卡残留（旧版复习机制已移除）、简介 ≤80 字、metastrip 两个链接、rail 节点与章节、悬停概述、抽屉入口与覆盖、foot 条数、坑条数、圆角、模糊阴影、站点图标。

写 spec 时的两个坑（都由脚本兜住，但知道更好）：标题含半角 `:` 或 `#` 时笔记 frontmatter 会自动套引号、读回来再脱引号，别手动加引号；`meta.视频链接` 空着就只出时间码、点不动，`validate()` 会提醒。