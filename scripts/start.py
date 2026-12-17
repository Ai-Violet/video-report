#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""起步一条龙：链接 → 字幕 → 报告骨架（outline.md）。只用标准库。

它把第 1–2 步里所有「会走错」的分支收进一个脚本：
  体检 → 查字幕缓存 → 平台字幕直取（yt-dlp，秒级）→（仅当本机有引擎）本机转写 → prepare 出骨架

用法：
    python scripts/start.py "<视频链接或BV号>" --vault "<库根>" [--title 原题 --desc 简介]
    python scripts/start.py "<视频链接或BV号>"                     # 没有 Obsidian 库也行：字幕和骨架落在当前目录
    python scripts/start.py "<链接>" --vault "<库根>" --cookies-from-browser edge   # B 站字幕要登录态
    python scripts/start.py "<链接>" --vault "<库根>" --media 本地音视频文件          # 平台取不到时用本机 ASR
    python scripts/start.py --doctor                                                # 只体检

退出码：
    0  拿到字幕并生成 outline（打印：字幕路径 + 骨架路径 + 下一条命令）
    2  没拿到字幕 —— 停下来，把最后一行提示原样告诉用户（要文字稿/字幕文件），不要再试别的
    3  本机缺 yt-dlp 且没有可用的本机转写 —— 同上，停下来问用户
    4  prepare 失败（字幕文件坏了）

铁律：本脚本只下字幕文件（几 KB），绝不下载整片视频/音频，绝不安装、绝不下载模型。
"""

import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _run(script, args, timeout=180):
    env = dict(os.environ)
    env.setdefault("PYTHONUTF8", "1")
    p = subprocess.run([sys.executable, os.path.join(HERE, script)] + list(args),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, env=env)
    out = (p.stdout or b"").decode("utf-8", "ignore")
    return p.returncode, out


def _vid_from(target):
    """从链接里认视频编号（meta.编号）：B 站 BV…、YouTube id、抖音数字 id。认不出返回 None。"""
    t = (target or "").strip()
    m = re.search(r"(BV[0-9A-Za-z]{10})", t)
    if m:
        return m.group(1)
    m = re.search(r"(?:youtube\.com/watch\?[^ ]*v=|youtu\.be/|youtube\.com/shorts/)([A-Za-z0-9_-]{11})", t)
    if m:
        return m.group(1)
    m = re.search(r"douyin\.com/video/(\d+)", t)
    if m:
        return m.group(1)
    return None


def _parse_saved_path(out):
    m = re.search(r"直取成功：(.+?)（\d+\s*段", out)
    return m.group(1).strip() if m else ""


def main():
    ap = argparse.ArgumentParser(description="起步一条龙：链接 → 字幕 → outline.md（只下字幕，不下整片）")
    ap.add_argument("target", nargs="?", help="视频链接（或 B 站 BV 号）")
    ap.add_argument("--vault", help="知识库根目录（可省：不落库，字幕与骨架放当前目录）")
    ap.add_argument("--title", default="", help="平台原题（给 prepare 对疑似错词用）")
    ap.add_argument("--desc", default="", help="视频简介")
    ap.add_argument("--outline", default="outline.md", help="骨架输出路径（默认 ./outline.md）")
    ap.add_argument("--cookies", help="yt-dlp --cookies 文件")
    ap.add_argument("--cookies-from-browser", help="从浏览器读登录态：edge / chrome / firefox")
    ap.add_argument("--langs", default="", help="字幕语言优先级（默认交给 transcript.py）")
    ap.add_argument("--timeout", type=int, default=120, help="yt-dlp 超时秒数（默认 120）")
    ap.add_argument("--media", help="本地音视频文件：平台取不到字幕时，仅用本机已装好的 ASR 转写")
    ap.add_argument("--lang", default="zh", help="本机转写语言（默认 zh）")
    ap.add_argument("--model", help="faster-whisper 模型名/本地目录（默认用已缓存的）")
    ap.add_argument("--model-bin", help="whisper-cli 的本地 ggml 模型")
    ap.add_argument("--doctor", action="store_true", help="只做环境体检")
    ap.add_argument("--verbose", action="store_true", help="失败时多打印一点 yt-dlp 信息")
    a = ap.parse_args()

    if a.doctor or not a.target:
        rc, out = _run("doctor.py", (["--vault", a.vault] if a.vault else []), timeout=60)
        print(out.rstrip())
        return 0 if a.doctor else 2

    tpath, source = "", ""
    vid = _vid_from(a.target)
    fetch_rc = 0

    # 1) 字幕缓存（只在有库根时查）
    if vid and a.vault:
        rc, out = _run("transcript.py", ["get", vid, "--vault", a.vault], timeout=30)
        if rc == 0 and out.strip():
            tpath, source = out.strip().splitlines()[-1].strip(), "字幕缓存"

    # 2) 平台字幕直取（只下字幕文件）
    if not tpath:
        if a.vault:
            args = ["fetch", a.target, "--vault", a.vault, "--timeout", str(a.timeout)]
        else:
            args = ["fetch", a.target, "--out", "transcript.txt", "--timeout", str(a.timeout)]
        if vid:
            args += ["--bvid", vid]
        if a.cookies:
            args += ["--cookies", a.cookies]
        if a.cookies_from_browser:
            args += ["--cookies-from-browser", a.cookies_from_browser]
        if a.langs:
            args += ["--langs", a.langs]
        if a.verbose:
            args.append("--verbose")
        rc, out = _run("transcript.py", args, timeout=a.timeout + 30)
        if rc == 0:
            tpath, source = _parse_saved_path(out), "平台字幕直取"
            if not tpath:
                if a.vault:
                    # 兜底：刚写入 _字幕 的最新文件
                    d = os.path.join(a.vault, "_字幕")
                    if os.path.isdir(d):
                        fs = [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".txt")]
                        if fs:
                            tpath = max(fs, key=os.path.getmtime)
                else:
                    tpath = "transcript.txt"
        else:
            fetch_rc = rc

    # 3) 平台取不到：只有给了 --media 且本机有引擎才试一次本机转写
    if not tpath and a.media:
        if not os.path.exists(a.media):
            print("找不到 --media 文件：%s" % a.media, file=sys.stderr)
            return 2
        if a.vault:
            args = ["--vault", a.vault, "--lang", a.lang]
            if vid:
                args += ["--bvid", vid]
        else:
            args = ["--out", "transcript.txt", "--lang", a.lang]
        if a.model:
            args += ["--model", a.model]
        if a.model_bin:
            args += ["--model-bin", a.model_bin]
        rc, out = _run("transcribe.py", [a.media] + args, timeout=3600)
        if rc == 0:
            m = re.search(r"本机转写完成：(.+?)（\d+\s*段", out)
            tpath, source = (m.group(1).strip() if m else out.strip().splitlines()[-1]), "本机转写"
        else:
            print(out.strip().splitlines()[-1] if out.strip() else "本机转写失败", file=sys.stderr)

    if not tpath or not os.path.exists(tpath):
        print("没拿到字幕（不是失败，是规则要求：不许自己下整片、装 ASR、手写 OCR）。")
        if a.media:
            print("本机转写也没成功（可能没装引擎/没缓存模型），不要换着法子重试。")
        hint = []
        if not a.cookies_from_browser and not a.cookies:
            hint.append("若平台要登录态：加 --cookies-from-browser edge 再试一次")
        if not a.media:
            hint.append("也可让用户给本地音视频（--media，本机有引擎时转写）")
        print("请这样告诉用户：这条视频平台没给字幕——请给我文字稿或字幕文件，或换一条有字幕的链接。")
        if hint:
            print("（备选：%s）" % "；".join(hint))
        return 3 if fetch_rc == 3 else 2

    # 4) prepare：字幕 → 骨架
    args = [tpath, "-o", a.outline]
    if a.title:
        args += ["--title", a.title]
    if a.desc:
        args += ["--desc", a.desc]
    rc, out = _run("prepare.py", args, timeout=120)
    if rc != 0:
        print(out.rstrip(), file=sys.stderr)
        return 4

    print("字幕：%s（来源：%s）" % (tpath, source))
    print("骨架：%s（已写入）" % os.path.abspath(a.outline))
    print("下一步：读 %s 写 spec.json，再跑：" % a.outline)
    if a.vault:
        print('  python scripts/run.py spec.json --out "<库>/<分类>/<标题>-速读报告.html" '
              '--md "<库>/<分类>/<标题>.md" --vault "%s" --transcript "%s"' % (a.vault, tpath))
    else:
        print('  python scripts/run.py spec.json --out "<标题>-速读报告.html" '
              '--md "<标题>.md" --transcript "%s"' % tpath)
    return 0


if __name__ == "__main__":
    sys.exit(main())