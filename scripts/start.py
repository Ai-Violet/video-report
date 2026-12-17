#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""起步一条龙：链接 → 字幕 → 报告骨架（outline.md）。只用标准库。

它把第 1–2 步里所有「会走错」的分支收进一个脚本：
  体检 → 查字幕缓存 → 平台字幕直取（yt-dlp，秒级）→ 取不到才走 ASR（只下最小音频，不下整片）→ prepare 出骨架

用法：
    python scripts/start.py "<视频链接或BV号>" --vault "<库根>" [--title 原题 --desc 简介]
    python scripts/start.py "<视频链接或BV号>"                     # 没有 Obsidian 库也行：字幕和骨架落在当前目录
    python scripts/start.py "<链接>" --vault "<库根>" --cookies-from-browser edge   # B 站字幕要登录态
    python scripts/start.py "<链接>" --vault "<库根>" --media 本地音视频文件          # 用本地文件转写
    python scripts/start.py "<链接>" --vault "<库根>" --api                          # 强制走云 ASR（需配 key）
    python scripts/start.py --doctor                                                # 只体检

无字幕时：本机有已装好的 ASR 引擎，或环境里配了云 ASR key（VR_ASR_API_KEY / OPENAI_API_KEY /
GROQ_API_KEY），会自动用 yt-dlp 只下最小音频（≤64kbps 优先，通常十几 MB）再转写；
两者都没有 → 停下来向用户要文字稿，不安装、不下模型、不下整片视频。

退出码：
    0  拿到字幕并生成 outline（打印：字幕路径 + 骨架路径 + 下一条命令）
    2  没拿到字幕 —— 停下来，把最后一行提示原样告诉用户（要文字稿/字幕文件），不要再试别的
    3  本机缺 yt-dlp 且没有可用的本机转写 —— 同上，停下来问用户
    4  prepare 失败（字幕文件坏了）

铁律：本脚本只下字幕文件（几 KB），绝不下载整片视频/音频，绝不安装、绝不下载模型。
"""

import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _has_ytdlp():
    if shutil.which("yt-dlp"):
        return True
    try:
        return importlib.util.find_spec("yt_dlp") is not None
    except Exception:
        return False


def _run(script, args, timeout=180, cwd=None):
    env = dict(os.environ)
    env.setdefault("PYTHONUTF8", "1")
    p = subprocess.run([sys.executable, os.path.join(HERE, script)] + list(args),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, env=env, cwd=cwd)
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
    ap.add_argument("--media", help="本地音视频文件：平台取不到字幕时，用已有引擎/云 key 转写")
    ap.add_argument("--no-auto-audio", action="store_true",
                    help="平台没字幕时不自动下最小音频（默认：有本机引擎或云 ASR key 时只下音频转写）")
    ap.add_argument("--api", action="store_true", help="转写时强制走云 ASR（OpenAI 兼容，需配 key）")
    ap.add_argument("--lang", default="zh", help="转写语言（默认 zh；英文视频写 en）")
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

    # 3) 平台取不到字幕：走 ASR（有现成引擎/云 key 才用；只下最小音频，不下整片视频）
    tmp_audio_dir = None
    media = a.media
    if not tpath:
        if media and not os.path.exists(media):
            print("找不到 --media 文件：%s" % media, file=sys.stderr)
            return 2
        engine_ok = False
        if not media and not a.no_auto_audio:
            rc_eng, _oe = _run("transcribe.py", ["--check"], timeout=60)
            engine_ok = (rc_eng == 0)
            if engine_ok and _has_ytdlp():
                tmp_audio_dir = tempfile.mkdtemp(prefix="vr-start-aud-")
                aargs = ["audio", a.target, "--timeout", str(min(a.timeout, 180))]
                if a.cookies:
                    aargs += ["--cookies", a.cookies]
                if a.cookies_from_browser:
                    aargs += ["--cookies-from-browser", a.cookies_from_browser]
                rc_a, out_a = _run("transcript.py", aargs, timeout=min(a.timeout, 180) + 30, cwd=tmp_audio_dir)
                if rc_a == 0:
                    m = re.search(r"音频已下载：(.+?)（([0-9.]+)\s*MB", out_a)
                    if m:
                        p = m.group(1).strip()
                        if not os.path.isabs(p):
                            p = os.path.join(tmp_audio_dir, p)
                        if os.path.exists(p):
                            media = p
                            print("平台没给字幕 → 只下最小音频（%s MB，不下整片视频）…" % m.group(2))
                else:
                    tail = out_a.strip().splitlines()[-1] if out_a.strip() else ""
                    print("只下音频失败：%s" % tail, file=sys.stderr)
        if media:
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
            if a.api:
                args += ["--api"]
            rc, out = _run("transcribe.py", [media] + args, timeout=3600)
            if rc == 0:
                m = re.search(r"转写完成：(.+?)（\d+\s*段", out)
                tpath = (m.group(1).strip() if m else out.strip().splitlines()[-1])
                if not os.path.isabs(tpath) and not os.path.exists(tpath):
                    tpath = os.path.join(os.getcwd(), tpath)
                source = "本机转写" if ("本机" in out or "faster" in out or "whisper-cli" in out) else "云 ASR"
            else:
                lines = out.strip().splitlines() if out.strip() else []
                print(lines[-1] if lines else "转写失败", file=sys.stderr)
    if tmp_audio_dir:
        shutil.rmtree(tmp_audio_dir, ignore_errors=True)

    if not tpath or not os.path.exists(tpath):
        print("没拿到字幕（不是失败，是规则要求：不许自己下整片、装包、下模型、手写 OCR）。")
        if media:
            print("ASR 也没成功（可能没装引擎/没缓存模型/没配云 key），不要换着法子重试。")
        hint = []
        if not a.cookies_from_browser and not a.cookies:
            hint.append("若平台要登录态：加 --cookies-from-browser edge 再试一次")
        if not media:
            hint.append("也可让用户给本地音视频（--media）或文字稿/字幕文件")
            hint.append("想全自动转写：设 VR_ASR_API_KEY（或 OPENAI_API_KEY / GROQ_API_KEY）走云 ASR")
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