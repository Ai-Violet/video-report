#!/usr/bin/env python3
"""Render assets/readme/usage.gif — the "/video-report" typing demo.

Only needs Pillow plus the system fonts listed below.

    python assets/readme/make_usage_gif.py

Scene: an agent input box where the command is typed character by
character, the slash menu filters down to /video-report, a Bilibili link
gets pasted, the checks tick by, and the finished report card settles in.
"""

from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1000, 520
FPS = 20
DURATION = 6.7

PAPER = (247, 243, 232)
INK = (17, 16, 16)
WHITE = (255, 255, 255)
RED = (229, 67, 46)
YELLOW = (255, 226, 75)
MUTED = (91, 87, 78)
SUB = (61, 58, 52)
FAINT = (170, 163, 149)
LINE = (201, 193, 178)

FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
MONO = str(FONT_DIR / "consola.ttf")
MONO_B = str(FONT_DIR / "consolab.ttf")
CJK = str(FONT_DIR / "msyh.ttc")
CJK_B = str(FONT_DIR / "msyhbd.ttc")

_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, size)
    if key not in _cache:
        _cache[key] = ImageFont.truetype(path, size)
    return _cache[key]


COMMANDS = [
    ("/video-report", "视频 → 速读报告 + 入库"),
    ("/video-shelf", "重建书架与索引"),
]

TYPED = "/video-report"
URL = "https://www.bilibili.com/video/BV1xx411c7mD/"
STATUS = ["读取字幕", "整理章节", "生成报告", "质量检查", "全部通过"]


def is_cjk(ch: str) -> bool:
    return ord(ch) > 0x2E80


def runs(s: str):
    if not s:
        return
    buf, flag = s[0], is_cjk(s[0])
    for ch in s[1:]:
        if is_cjk(ch) == flag:
            buf += ch
        else:
            yield flag, buf
            buf, flag = ch, is_cjk(ch)
    yield flag, buf


def text_mixed(d, x, y, s, size, fill, bold=False):
    """Monospace latin + hei CJK, drawn run by run. Returns the end x."""
    mfont = font(MONO_B if bold else MONO, size)
    cfont = font(CJK_B if bold else CJK, size + 1)
    for flag, chunk in runs(s):
        f = cfont if flag else mfont
        d.text((x, y - 1 if flag else y), chunk, font=f, fill=fill)
        x += d.textlength(chunk, font=f)
    return x


def width_mixed(d, s, size, bold=False):
    mfont = font(MONO_B if bold else MONO, size)
    cfont = font(CJK_B if bold else CJK, size + 1)
    total = 0.0
    for flag, chunk in runs(s):
        total += d.textlength(chunk, font=cfont if flag else mfont)
    return total


def ease_out(p: float) -> float:
    return 1 - (1 - p) ** 3


def clamp01(p: float) -> float:
    return max(0.0, min(1.0, p))


def draw_chrome(d):
    d.rectangle((1, 1, W - 2, H - 2), fill=PAPER, outline=INK, width=3)

    d.rectangle((30, 30, 966, 486), fill=INK)                     # hard shadow
    d.rectangle((24, 24, 956, 480), fill=WHITE, outline=INK, width=3)
    d.rectangle((24, 24, 956, 60), fill=INK)
    text_mixed(d, 44, 36, "AGENT · 工作模式", 14, PAPER)

    for i, colour in enumerate((YELLOW, LINE, RED)):
        x = 904 + i * 18
        d.rectangle((x, 39, x + 11, 50), fill=colour, outline=INK, width=2)


def draw_label_chip(d, y):
    d.rectangle((56, y, 90, y + 24), fill=INK)
    d.text((65, y + 3), "你", font=font(CJK, 15), fill=PAPER)


def draw_typing(d, typed, caret_on):
    d.rectangle((44, 78, 956, 142), fill=WHITE, outline=INK, width=3)
    draw_label_chip(d, 98)

    x = 104
    if typed:
        end = text_mixed(d, x, 96, typed, 21, INK, bold=True)
    else:
        end = x
        text_mixed(d, x, 98, "输入 / 呼叫技能，或直接贴一条链接", 17, FAINT)

    if caret_on:
        cx = int(end + 3)
        d.rectangle((cx, 95, cx + 3, 127), fill=INK)


def draw_sent(d, url, caret_on):
    d.rectangle((44, 78, 956, 170), fill=WHITE, outline=INK, width=3)
    draw_label_chip(d, 92)
    text_mixed(d, 104, 90, TYPED, 21, INK, bold=True)
    end = text_mixed(d, 104, 126, url, 17, SUB)
    if caret_on:
        cx = int(end + 3)
        d.rectangle((cx, 125, cx + 3, 149), fill=INK)


def draw_menu(d, typed):
    matches = [c for c in COMMANDS if c[0].startswith(typed)]
    if not matches:
        return
    top, row_h = 150, 62
    right = 44 + 470
    d.rectangle((50, top + 6, right + 6, top + row_h * len(matches) + 6), fill=INK)
    d.rectangle((44, top, right, top + row_h * len(matches)), fill=WHITE, outline=INK, width=3)

    for i, (cmd, desc) in enumerate(matches):
        y = top + i * row_h
        if i == 0:
            d.rectangle((47, y + 3, right - 3, y + row_h - 3), fill=YELLOW)
        if i:
            d.line([(47, y), (right - 3, y)], fill=INK, width=2)
        d.text((62, y + 10), cmd, font=font(MONO_B, 18), fill=INK)
        text_mixed(d, 62, y + 36, desc, 14, SUB)


def draw_status(d, t):
    shown = [s for i, s in enumerate(STATUS) if t >= 2.78 + i * 0.2]
    if not shown:
        return
    x = 46
    d.text((x, 190), "#", font=font(MONO_B, 15), fill=RED)
    x += d.textlength("# ", font=font(MONO, 15))
    for i, part in enumerate(shown):
        x = text_mixed(d, x, 190, part, 15, RED)
        if i < len(shown) - 1:
            x = text_mixed(d, x, 190, " · ", 15, RED)


def build_card(alpha, offset):
    """Card as its own RGBA layer so it can rise and fade."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    a = int(255 * alpha)
    top = 216 + int(offset)
    bottom = top + 236

    d.rectangle((52, top + 8, 964, bottom + 8), fill=INK + (a,))
    d.rectangle((44, top, 956, bottom), fill=WHITE + (a,), outline=INK + (a,), width=3)

    d.rectangle((62, top + 18, 106, top + 62), fill=RED + (a,))
    d.text((71, top + 30), "№01", font=font(MONO_B, 14), fill=PAPER + (a,))

    d.text((118, top + 20), "一条 9 分钟的技术讲解视频", font=font(CJK_B, 22), fill=INK + (a,))
    text_mixed(d, 118, top + 52, "8:59 · 7 章 · 一句话结论 · 收录 2026-12-15", 14, MUTED + (a,))

    d.line([(62, top + 92), (938, top + 92)], fill=INK + (a,), width=2)

    rows = [
        (62, top + 112, "报告  已生成 · 一页速读"),
        (62, top + 142, "笔记  已存入分类文件夹"),
        (520, top + 112, "书架  新增一本 · 标注收录日期"),
        (520, top + 142, "简介  已精简为一行小字"),
    ]
    for x, y, s in rows:
        text_mixed(d, x, y, s, 14, INK + (a,))

    d.rectangle((62, top + 176, 938, top + 212), fill=YELLOW + (a,), outline=INK + (a,), width=2)
    text_mixed(d, 74, top + 185, "已入库 · 总台加一行 · 书架刷新", 14, INK + (a,), bold=True)
    return layer


def frame(t: float) -> Image.Image:
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    draw_chrome(d)

    typing_start, per_char = 0.55, 0.088
    typed = ""
    if t >= typing_start:
        n = min(len(TYPED), int((t - typing_start) / per_char) + 1)
        typed = TYPED[:n]

    url = ""
    if t >= 2.16:
        head, mid, tail = "https://www.bilibili.com/", "video/", "BV1xx411c7mD/"
        if t < 2.42:
            url = head[: int(len(head) * clamp01((t - 2.16) / 0.2))]
        elif t < 2.58:
            url = head + mid[: int(len(mid) * clamp01((t - 2.42) / 0.12))]
        else:
            url = head + mid + tail[: int(len(tail) * clamp01((t - 2.58) / 0.22))]

    menu_open = 0.68 <= t < 2.12 and typed.startswith("/")
    caret_on = t < 3.0 and (t * 2) % 1 < 0.58 and not menu_open

    if url:
        draw_sent(d, url, caret_on)
    else:
        draw_typing(d, typed, caret_on)

    if menu_open:
        draw_menu(d, typed)

    draw_status(d, t)

    if t >= 3.5:
        p = clamp01((t - 3.5) / 0.55)
        img = Image.alpha_composite(
            img.convert("RGBA"), build_card(ease_out(p), 16 * (1 - ease_out(p)))
        ).convert("RGB")

    if t >= 5.95:
        blank = Image.new("RGB", (W, H), PAPER)
        bd = ImageDraw.Draw(blank)
        draw_chrome(bd)
        draw_typing(bd, "", False)
        img = Image.blend(img, blank, clamp01((t - 5.95) / 0.30))

    return img


def main() -> None:
    out = Path(__file__).with_name("usage.gif")
    total = int(FPS * DURATION)
    frames = [frame(i / FPS) for i in range(total)]

    palette = frames[-1].quantize(colors=64, method=Image.MEDIANCUT)
    quantised = [f.quantize(palette=palette, dither=Image.NONE) for f in frames]
    quantised[0].save(
        out, save_all=True, append_images=quantised[1:],
        duration=int(1000 / FPS), loop=0, optimize=True, disposal=1,
    )
    print(f"{out} · {len(frames)} frames · {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()