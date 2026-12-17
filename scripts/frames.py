#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按「画面变化」抽关键帧：换页才收、几乎一样的去重、文件名自带时间码。

用法：
    python scripts/frames.py <视频> --out 帧目录
    python scripts/frames.py <视频> --out 帧目录 --step 0.5 --max-gap 15
    python scripts/frames.py <视频> --out 帧目录 --sheet      # 顺手拼网格大图到 <out>/sheets/
    python scripts/frames.py <视频> --out 帧目录 --engine ffmpeg
    python scripts/frames.py <视频> --out 帧目录 --json

输出 jpg 命名 `00-01-30.jpg`（时-分-秒），直接喂 `visuals.py` 对齐口播；
同目录写 manifest.json（时间码 / 文件 / 分数 / 原因）。

两个引擎，各管一段：
    pyav   默认。PyAV 解码 + Pillow 算相邻采样帧的差（32×18 灰度，平均绝对差 0–1）。
    ffmpeg 备选。ffmpeg 的 select=gt(scene,…) 在 C 层筛，快。下面三种情况走它：
           没装 PyAV；视频 ≥ --ffmpeg-over 秒（默认 1800）且本机有 ffmpeg；--engine ffmpeg 强制。
    两个都没有就报错：pip install av pillow，或装 ffmpeg（加进 PATH / --ffmpeg-bin）。

抽帧判定（两个引擎同一套口径）：
    score    与上一张采样帧的差（pyav：0–1 平均绝对差；ffmpeg：ffmpeg 的 scene 分）
    scene    score ≥ 阈值 且 离上一张已收 ≥ --min-gap 秒 → 收
    same     与「上一张已收」几乎一样 < --same → 这帧是同一画面，不收
    interval 离上一张已收 ≥ --max-gap 秒 还没换页 → 保底收一张
    上限     --max 张（默认 60），超了留分数最高的
"""

import argparse
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

SIZE = (32, 18)          # 算帧差用的小图，够区分「换页」又便宜
JPEG_QUALITY = 88


def fmt_tc(t):
    t = int(round(max(t, 0)))
    return "%02d-%02d-%02d" % (t // 3600, (t % 3600) // 60, t % 60)


def have_pillow():
    return importlib.util.find_spec("PIL") is not None


def have_pyav():
    return importlib.util.find_spec("av") is not None and have_pillow()


def have_ffmpeg(bin_):
    return shutil.which(bin_) is not None


def duration_of(video):
    """能拿到时长就返回秒，拿不到返回 None（只用于 auto 选引擎和打印）。"""
    if importlib.util.find_spec("av") is None:
        return None
    try:
        import av
        with av.open(video) as c:
            return float(c.duration) / 1e6 if c.duration else None
    except Exception:
        return None


def _diff(a, b):
    """两张小灰度图的平均绝对差，归一化到 0–1。"""
    from PIL import ImageChops, ImageStat
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0] / 255.0


def scan_pyav(video, out_dir, a):
    import av

    picked, seen = [], set()
    prev_s = None       # 上一张采样
    kept_s = None       # 上一张已收
    last_t = None
    n_samples = 0
    with av.open(video) as c:
        vs = c.streams.video[0]
        tb = vs.time_base
        next_t = 0.0
        for f in c.decode(video=0):
            if f.pts is None:
                continue
            t = float(f.pts * tb)
            if t + 1e-3 < next_t:
                continue
            next_t = (int(t / a.step + 1e-6) + 1) * a.step - 1e-3
            im = f.to_image()
            s = im.convert("L").resize(SIZE)
            d_prev = None if prev_s is None else _diff(prev_s, s)
            prev_s = s
            n_samples += 1
            d_kept = None if kept_s is None else _diff(kept_s, s)

            reason = None
            if last_t is None:
                reason = "first"
            elif d_kept is not None and d_kept < a.same:
                reason = None                                    # 同一画面，不收
            elif d_prev is not None and d_prev >= a.scene and (t - last_t) >= a.min_gap:
                reason = "scene"
            elif (t - last_t) >= a.max_gap:
                reason = "interval"

            if not reason:
                continue
            name = fmt_tc(t) + ".jpg"
            if name in seen:
                continue
            seen.add(name)
            im.convert("RGB").save(os.path.join(out_dir, name), "JPEG", quality=JPEG_QUALITY)
            picked.append({"t": round(t, 2), "file": name,
                           "score": round(d_prev or 0.0, 3), "reason": reason})
            kept_s, last_t = s, t
    return picked, {"samples": n_samples}


def scan_ffmpeg(video, out_dir, a):
    """ffmpeg 的 select 先筛「换页 / 保底」，剩下的「几乎一样」在这里用 PIL 去。"""
    from PIL import Image, ImageChops, ImageStat

    raw = os.path.join(out_dir, "_raw")
    os.makedirs(raw, exist_ok=True)
    for fn in os.listdir(raw):
        try:
            os.remove(os.path.join(raw, fn))
        except OSError:
            pass

    expr = ("eq(n,0)+gt(scene,{s:.3f})*gte(t-prev_selected_t,{g:.2f})"
            "+gte(t-prev_selected_t,{m:.2f})").format(s=a.scene, g=a.min_gap, m=a.max_gap)
    cmd = [a.ffmpeg_bin, "-hide_banner", "-nostats", "-loglevel", "info", "-i", video,
           "-vf", "select='%s',showinfo" % expr, "-vsync", "vfr", "-q:v", "3",
           os.path.join(raw, "%05d.jpg")]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err = p.stderr.decode("utf-8", "ignore")
    if p.returncode != 0:
        raise RuntimeError("ffmpeg 退出码 %d：%s" % (p.returncode, err.strip()[-600:]))

    times = [float(x) for x in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", err)]
    files = sorted(f for f in os.listdir(raw) if f.lower().endswith((".jpg", ".jpeg", ".png")))
    rows = []
    for i in range(min(len(times), len(files))):
        t = times[i]
        name = fmt_tc(t) + ".jpg"
        if any(r["file"] == name for r in rows):
            continue
        os.replace(os.path.join(raw, files[i]), os.path.join(out_dir, name))
        rows.append({"t": round(t, 2), "file": name, "score": 0.0, "reason": "scene"})

    kept, kept_s = [], None
    for it in rows:
        try:
            im = Image.open(os.path.join(out_dir, it["file"])).convert("L").resize(SIZE)
        except Exception:
            continue
        if kept_s is not None:
            d = ImageStat.Stat(ImageChops.difference(kept_s, im)).mean[0] / 255.0
            if d < a.same:
                try:
                    os.remove(os.path.join(out_dir, it["file"]))
                except OSError:
                    pass
                continue
            it["score"] = round(d, 3)
        it["reason"] = "first" if kept_s is None else it["reason"]
        kept_s = im
        kept.append(it)

    try:
        os.rmdir(raw)
    except OSError:
        pass
    return kept, {"samples": None}


def prune(picked, max_n, out_dir):
    """超上限：留分数最高的（首帧必留），其余删掉。"""
    if len(picked) <= max_n:
        return picked
    order = sorted(range(len(picked)),
                   key=lambda i: (picked[i]["reason"] == "first", picked[i].get("score", 0)),
                   reverse=True)
    keep = set(order[:max_n])
    for i, p in enumerate(picked):
        if i not in keep:
            try:
                os.remove(os.path.join(out_dir, p["file"]))
            except OSError:
                pass
    return [p for i, p in enumerate(picked) if i in keep]


def _font(size=14):
    from PIL import ImageFont
    for p in (r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\arial.ttf",
              "/System/Library/Fonts/Menlo.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)
    except Exception:
        return ImageFont.load_default()


def make_sheets(out_dir, picked, cols=3, per=9, cell_w=360, cell_h=240):
    """把抽出的帧拼成 contact sheet（网格大图、每格带时间码），放 <out>/sheets/sheet-01.jpg …
    给视觉模型一次扫完全片结构用；看细节时再打开原 jpg。"""
    from PIL import Image, ImageDraw
    if not picked or not have_pillow():
        return []
    sheet_dir = os.path.join(out_dir, "sheets")
    os.makedirs(sheet_dir, exist_ok=True)
    for fn in os.listdir(sheet_dir):
        if fn.startswith("sheet-") and fn.endswith(".jpg"):
            try:
                os.remove(os.path.join(sheet_dir, fn))
            except OSError:
                pass
    font = _font(14)
    label_h, gap = 24, 6
    cols = max(1, int(cols))
    per = max(1, int(per))
    sheets = []
    for si in range(0, len(picked), per):
        chunk = picked[si:si + per]
        rows = max(1, (len(chunk) + cols - 1) // cols)
        sheet_w = cols * cell_w + (cols + 1) * gap
        sheet_h = rows * cell_h + (rows + 1) * gap
        canvas = Image.new("RGB", (sheet_w, sheet_h), (17, 16, 16))
        dr = ImageDraw.Draw(canvas)
        for i, it in enumerate(chunk):
            r, c = divmod(i, cols)
            x = gap + c * (cell_w + gap)
            y = gap + r * (cell_h + gap)
            dr.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], fill=(27, 26, 24))
            try:
                im = Image.open(os.path.join(out_dir, it["file"])).convert("RGB")
                im.thumbnail((cell_w - 8, cell_h - label_h - 8))
                canvas.paste(im, (x + (cell_w - im.width) // 2,
                                  y + label_h + (cell_h - label_h - im.height) // 2))
            except Exception:
                dr.text((x + 8, y + label_h + 10), "(load failed)", fill=(229, 67, 46), font=font)
            t = int(round(it["t"]))
            tc = "%02d:%02d:%02d" % (t // 3600, (t % 3600) // 60, t % 60)
            dr.text((x + 8, y + 5), "%s  #%d" % (tc, si + i + 1), fill=(255, 226, 75), font=font)
        name = "sheet-%02d.jpg" % (len(sheets) + 1)
        canvas.save(os.path.join(sheet_dir, name), "JPEG", quality=85)
        sheets.append({"file": "sheets/" + name, "from": chunk[0]["t"], "to": chunk[-1]["t"],
                       "n": len(chunk)})
    return sheets


def main():
    ap = argparse.ArgumentParser(description="按画面变化抽关键帧（PyAV 主 / ffmpeg 备选）")
    ap.add_argument("video", help="视频文件（mp4 / mkv / webm / mov…）")
    ap.add_argument("--out", required=True, help="帧输出目录（jpg 名带时间码，喂 visuals.py）")
    ap.add_argument("--step", type=float, default=1.0, help="采样间隔秒（默认 1）")
    ap.add_argument("--scene", type=float, default=None,
                    help="场景阈值：pyav 默认 0.10（0–1 平均绝对差）；ffmpeg 默认 0.30（ffmpeg 的 scene 分）")
    ap.add_argument("--min-gap", type=float, default=2.0, help="两张已收帧的最短间隔秒（默认 2）")
    ap.add_argument("--max-gap", type=float, default=20.0, help="多久没换画面就保底收一张（默认 20）")
    ap.add_argument("--same", type=float, default=0.02, help="与上一张已收的差 < 此值算同一画面（默认 0.02）")
    ap.add_argument("--max", type=int, default=60, help="最多收几张（默认 60）")
    ap.add_argument("--engine", choices=["auto", "pyav", "ffmpeg"], default="auto")
    ap.add_argument("--ffmpeg-over", type=float, default=1800,
                    help="auto 下视频超过这个秒数就改用 ffmpeg（默认 1800）")
    ap.add_argument("--ffmpeg-bin", default="ffmpeg", help="ffmpeg 可执行文件（默认 PATH 里的 ffmpeg）")
    ap.add_argument("--json", action="store_true", help="只打印 manifest JSON")
    ap.add_argument("--sheet", action="store_true",
                    help="顺手拼 contact sheet（网格大图、带时间码，放 <out>/sheets/），给视觉一次扫全貌")
    ap.add_argument("--sheet-cols", type=int, default=3, help="拼图列数（默认 3）")
    ap.add_argument("--sheet-per", type=int, default=9, help="每张拼图放几帧（默认 9 = 3×3）")
    a = ap.parse_args()

    if not os.path.exists(a.video):
        sys.exit("找不到视频：%s" % a.video)
    if not have_pillow():
        sys.exit("缺 Pillow：pip install pillow（算帧差、存 jpg 要用）")

    av_ok, ff_ok = have_pyav(), have_ffmpeg(a.ffmpeg_bin)
    eng, note = a.engine, ""
    if eng == "auto":
        if av_ok and ff_ok:
            d = duration_of(a.video)
            if d and d >= a.ffmpeg_over:
                eng, note = "ffmpeg", "视频 %.0f 秒 ≥ %.0f，自动走 ffmpeg" % (d, a.ffmpeg_over)
            else:
                eng = "pyav"
        elif av_ok:
            eng = "pyav"
        elif ff_ok:
            eng, note = "ffmpeg", "没装 PyAV，改用 ffmpeg"
        else:
            sys.exit("既没有 PyAV 也没有 ffmpeg：pip install av pillow，或安装 ffmpeg 并加进 PATH")
    elif eng == "pyav" and not av_ok:
        sys.exit("PyAV 不可用：pip install av pillow")
    elif eng == "ffmpeg" and not ff_ok:
        sys.exit("找不到 ffmpeg：%s（用 --ffmpeg-bin 指定路径）" % a.ffmpeg_bin)

    if a.scene is None:
        a.scene = 0.30 if eng == "ffmpeg" else 0.10

    os.makedirs(a.out, exist_ok=True)
    if eng == "pyav":
        picked, meta = scan_pyav(a.video, a.out, a)
    else:
        picked, meta = scan_ffmpeg(a.video, a.out, a)
    picked = prune(picked, a.max, a.out)
    picked.sort(key=lambda x: x["t"])

    manifest = {"video": os.path.abspath(a.video), "engine": eng,
                "duration": round(duration_of(a.video) or 0, 1), "frames": picked}
    sheets = make_sheets(a.out, picked, a.sheet_cols, a.sheet_per) if a.sheet else []
    if sheets:
        manifest["sheets"] = sheets
    io.open(os.path.join(a.out, "manifest.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps(manifest, ensure_ascii=False, indent=1))

    if a.json:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0

    n_scene = sum(1 for p in picked if p["reason"] == "scene")
    print("抽帧：%d 张 → %s（引擎 %s%s）" % (len(picked), a.out, eng, ("，" + note) if note else ""))
    if meta.get("samples"):
        print("      扫描 %.0f 秒 / 采样 %d 帧 / 场景切换 %d 张 / 其余为首帧或保底帧"
              % (manifest["duration"], meta["samples"], n_scene))
    if sheets:
        print("      拼图：%d 张 → %s（先看拼图扫全貌，再按需打开单帧看细节）"
              % (len(sheets), os.path.join(a.out, "sheets")))
    print("      manifest.json 已写 → 对齐口播：python scripts/visuals.py \"%s\" --transcript 字幕.txt --out 工作表.md"
          % a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())