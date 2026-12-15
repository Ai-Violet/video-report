# 知识库接入规则

Obsidian 库根目录：`D:\ProGramming\Obsidian Vault\流媒体知识库`

```
流媒体知识库/
├── 00-总台.md              ← 后台：分类导航 / 标签 / 全部视频表
├── 00-书架.html            ← 书架：分类筛选 + 搜索 + 一句话 + 关键词 + 收录日期（library.py 生成）
├── _索引.json              ← 机器索引，给检索用（library.py 生成）
├── 01-编程基础/
│   ├── HTTP状态码-速读报告.html
│   └── HTTP状态码.md
└── 99-工作流.md            ← 流程说明（人看的那份）
```

## 目录与命名

- 分类目录：`NN-短名`，编号补零，**只建有用的**，不留空目录。
- 一份视频 = 同目录两个同名文件：`<标题>-速读报告.html` + `<标题>.md`。
- 标题优先用视频原题，去掉"【】"和过长修饰，控制在 20 字内；**标题党弃用原题**，按内容另拟，原题存 `meta.原标题`（笔记 frontmatter `original_title`）。
- 新分类出现时，在总台「分类导航」表加一行，并在预留分类里划掉它。

## 分类体系

| 编号 | 分类 | 收什么 |
| --- | --- | --- |
| 01 | 编程基础 | 语言语法、数据格式、协议与底层概念 |
| 02 | 工程工具 | Git、Docker、编辑器、CLI、构建 |
| 03 | 系统与网络 | 操作系统、网络、分布式 |
| 04 | 数据与存储 | 数据库、缓存、架构 |
| 05 | 前端与设计 | CSS、交互、视觉 |
| 06 | AI 与算法 | 模型、算法、工具链 |

## 笔记（由 `scaffold.py --md` 生成）

- frontmatter：`title` `source` `bvid` `author` `duration` `category` `collected` `tier` `style` `keywords` `description` `tags`；弃用原标题时多一个 `original_title`。
- 标签三层：`#视频笔记`（全带）+ 主题标签（`#HTTP` `#状态码`）+ 技术点（小写，`#ini` `#toml`）。
- 正文：一句话（callout）→ **视频地址 · 时长 · UP 主 · 简介**（一行小字）→ 各章节的章节轴 / 表格 / 原话 / 步骤 / 坑 / 术语 / 深入层（callout 折叠）→ 返回总台与书架。
- 笔记是**精简版**，一屏能扫完；报告才是完整版，不要把报告全文复制进 md。
- `keywords`、`description` 与 `tier` 不是装饰：书架卡片、搜索、`_索引.json` 都读这几个字段。

## 书架两件套（`library.py` 生成，随手重跑）

```bash
python scripts/library.py "<知识库根目录>"
```

| 产物 | 内容 | 何时刷 |
| --- | --- | --- |
| `00-书架.html` | 分类 chips + 搜索框 + 每本一张卡（一句话 / 简介 / 关键词 / 收录日期 / 章节书签） | 每次入库后 |
| `_索引.json` | 全库结构化索引（标题、关键词、简介、章节、报告路径） | 同上 |

- 只覆盖这两个生成物，不动用户手写的 md 与 html。
- 不做复习排期：日期只记录收录时间，不生成提醒。旧库里如有历史生成的 `复习队列.md`，可删。

## 总台（00-总台.md）三处要改

1. **顶部统计**：`已收录 N · 分类 N · 标签 N · 最近更新 YYYY-MM-DD`。
2. **分类导航表**：对应分类「收录」+1，「最新一篇」改成新笔记的 wikilink。
3. **全部视频表**：加一行 `| 序号 | [[笔记]] · [原片](url) · [报告](xxx-速读报告.html) | UP 主 | 时长 | 分类 | 标签 | 收录 |`。

新标签补进「标签管理」区，格式：`[#标签](obsidian://search?query=tag:标签)`。

## 元信息里的两个链接

头版 `dl.metastrip` 的「UP 主」「视频地址」两格必须是链接，页面上只显示 ID 文字（`WaterRun`、`BV1Hrnq6aEjH`），不显示 URL。元信息条与一句话结论之间可放一行 `.blurb` 简介（来自 `meta.简介`，≤80 字，长简介先精简）：

| 平台 | 作者主页 | 原片 |
| --- | --- | --- |
| B 站 | `https://space.bilibili.com/<mid>`，`mid` 取提取结果里的 `metadata.owner_mid` | `https://www.bilibili.com/video/<bvid>/` |
| YouTube | `https://www.youtube.com/@<handle>`（或 `/channel/<id>`） | 原始 watch 链接 |
| 抖音 | `https://www.douyin.com/user/<sec_uid>` | 分享链接规范化后的视频页 |
| 其它 | 拿不到主页就退化为原片链接，不要编 | 原片链接 |

全部带 `target="_blank" rel="noopener"`。样式已在模板里（`border-bottom:2px solid var(--yellow)`，hover 整块变黄）——不要改成蓝色下划线。

## 硬规矩

- 只写库内文件，不动用户其它目录；不移动、不重命名用户已有文件。
- HTML 与 md 同目录；wikilink 用 `[[标题-速读报告.html|打开网页版]]`（带扩展名 Obsidian 才定位得到 html）。
- 报告单文件自包含：CSS/JS 内联，不引外部资源，**不放图片**——版式靠排版，离线、秒开、可打印。
- 站点图标用内联 SVG data URI，不落地图片文件。