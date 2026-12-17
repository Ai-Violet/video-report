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
| `全标题` | 页脚、`<title>`、笔记标题、文件名；**照录平台原题**（去掉「【】」等符号与过长修饰），缺省取主词。不改写、不判「标题党」 |
| `副题` | 一句话说清这条视频讲了什么、结论是什么（不要求「反常识」），可含 `<b>`，60 字内 |
| `时长` `作者` `作者主页` `编号` `视频链接` `日期` `分类` | metastrip 五格；作者与编号（页面标签为「视频地址」）只显示 ID 文字，URL 藏进 href |
| `简介` | 可省。视频简介的精简版，≤80 字；渲染成 metastrip 下方一行小字，并进笔记 `description` 与索引。长简介先缩写，删掉引流、群号等无关内容 |
| `原标题` | 可省。平台原题全文（含「【】」等）；当 `全标题` 对原题做过清理或截短时填，进笔记 frontmatter `original_title` 备查，不上报告 |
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

## sections（章节按原片自己的分段列；S 2–4、M 3–5、L 5–8、XL 4–8 只是典型值，不是配额）

公共字段：`id`（`s1`…）、`no`（`01 · 五类`）、`短名`（rail 标签，2–4 字，如 `五类` / `过检`）、`h2`（标题前半）、`em`（标题末尾红底词）、`lead`（章节右侧一句导语）。

区块按 key 自动出现，可叠加（顺序固定：章节轴 → 卡片 → 原话 → 图文 → 速查表 → 深入层 → 轴 → 步骤 → 坑 → 术语）。**原片没有内容的区块就不要写——不凑数**：

| key | 结构 | 用途 |
| --- | --- | --- |
| `chapters` | `[{t, h, p}]` | 原片章节轴。`t` 是时间码（`03:12`），`h` 章节名，`p` 一句「这章解决了什么」。链接自动接原片 `?t=`，原片有分段就带 |
| `cards` | `[{code, name, en, wide, ess, codeblock{file, body}, samples[[编号, 名称, 备注]], note}]` | 分类卡。普卡 1/3 宽，`wide:true` 占 1/2，适合条目 ≥4 的类别；`codeblock.body` 内可写 `<span class="k/v/p/c/q">` 行级高亮 |
| `quotes` | `[{t, text, note, wide, fixed}]` | 原片原话。`text` 逐字引用字幕，`note` 写「为什么值得记」；`wide:true` 独占一行。修正了 ASR 错字的加 `"fixed": true`（原话近似 ≤2 字不报错） |
| `figures` | `[{t, kind, what, read, note, sketch}]` | 原片图文。`what` 是画面里写了什么（OCR + 结构），`read` 是一句解读，`kind` 取 `幻灯片` / `架构图` / `代码` / `终端` / `表格` / `手写` / `实拍`；`sketch` 可选，把画面用版式重画出来（见下）。没字幕的片子靠它立骨架 |
| `matrix` | `{caption, head[列名], rows[[...]], note}` | 速查表。第一阶段列用等宽粗体；长片的对照关系放这里 |
| `depths` | `[{h, p, tag}]` | 深入层，渲染成 `<details>` 折叠。`p` 可写 `<p>` / `<ul><li>` / `<b>` / `<i>`；`tag` 是右上角小标（如 `底层` `反例`） |
| `axis` | `{label[2], cells[[值, 说明]], foot}` | 6 格光谱。`~mid` 前缀＝黄格，`~end` 前缀＝红格，如 `["~mid404","没有这个资源"]` |
| `steps` | `[{h, p, state, t}]` | 编号步骤，`state` 取 `""` / `hit` / `bad` / `up`；`t` 是原片时间码（`03:12`、`1:03:20`、`192`），填了整张卡变链接 |
| `traps` | `[{h, code, p, t}]` | 坑，`code` 是标题里要高亮的那个词；`t` 同上 |
| `gloss` | `[[术语, 解释]]` | 2×N 术语表 |

## figures[].sketch：把画面画回报告

`figures[]` 里可选加一个 `sketch` 对象，`scaffold.py` 用版式把它画进图文卡（在 `what` 上方），**不嵌原片截图**。四种图型，照着原片那一帧抄结构，不发挥：

```json
{"type":"flow","nodes":[{"id":"c","label":"浏览器","sub":"客户端"},{"id":"g","label":"网关","sub":"Nginx","tone":"yellow"},{"id":"o","label":"源站"}],
 "edges":[["c","g","HTTP 请求"],["g","o"]]}
```
- **flow** 流程 / 架构图：`nodes` 2–6 个（`id`、`label` ≤12 字、`sub` 可选小字、`tone` 取 `yellow`/`red`/`ink` 标重点），`edges` ≤10 条（`[from,to]` 或 `[from,to,"边标签"]`）。按 2–3 列自动排布，画成内联 SVG 方框 + 箭头。
- **slides** 幻灯片 / 要点页：`{"type":"slides","title":"五类","bullets":["1xx 信息","2xx 成功"],"hit":1}`。`bullets` 2–6 条，`hit` 是高亮行（下标或下标数组）。
- **bars** 数字条：`{"type":"bars","unit":"%","items":[["4xx",45],["5xx",30]]}`。`items` 2–6 条，最大值自动红条。
- **compare** 对比表：`{"type":"compare","label":"维度","cols":["4xx","5xx"],"rows":[["谁的问题","请求方","服务端"]],"win":0}`。`cols` 2–4 列、`rows` 1–6 行，`win` 是获胜列（下标，可省）。

规则：只画原片那一帧真的画了的东西（节点名照画面抄）；一帧里没有结构（人脸、实拍、纯文字页）就不写 `sketch`，只留 `what/read`；每张图仍占 `figures` 张数上限，一张图最多一个 sketch。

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
python scripts/run.py spec.json --out 报告.html --md 笔记.md --vault "<库根>" --transcript 字幕.txt   # 出稿+质检+覆盖度+落库，一次跑完
python scripts/coverage.py 字幕.txt spec.json    # 专名 / 数字 / 高频词有没有漏（也可单独跑）
python scripts/check.py 报告.html                # 分级质检，退出码 0 才算可交付
```

`run.py --transcript` 在质检通过后顺带跑覆盖度，只回一行结论（专名 / 数字 / 原话 / 回指偏低条数）；没过退出码 1。
`coverage.py` 查两类：**有没有漏**——原片讲到而报告没提的专名（低于 75% 报错）、年份版本百分比（低于 60% 报错）、高频词与金句命中；**有没有编**——断言回指（每条判断在字幕里的落点比例，<40% 的列出来提醒）与 `quotes` 与字幕的距离（逐字 / 近似 ≤2 字算对上，标了 `fixed` 的也算；>2 字才列「对不上」）。
`check.py` 查：残留槽位、外链依赖、图片、越界配色、口播话术、H1 数量、页脚出处、正文体量（按 S/M/L/XL，**只提示超上限，不因为写得少报⚠**）、屏数、章节数（同上）、原话时间码、图文时间码/类型/解读、步骤时间码、坑时间码、深入层数量、回忆卡残留（旧版复习机制已移除）、简介 ≤80 字、metastrip 两个链接、rail 节点与章节、悬停概述、抽屉入口与覆盖、foot 条数、圆角、模糊阴影、站点图标。

写 spec 时的两个坑（都由脚本兜住，但知道更好）：标题含半角 `:` 或 `#` 时笔记 frontmatter 会自动套引号、读回来再脱引号，别手动加引号；`meta.视频链接` 空着就只出时间码、点不动，`validate()` 会提醒。