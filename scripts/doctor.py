#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境体检：动手前先看这台机器能走哪条路（只用标准库，不装任何东西）。

用法：
    python scripts/doctor.py                 # 打印体检表
    python scripts/doctor.py --vault "<库根>" # 顺带检查库目录能不能写
    python scripts/doctor.py --json          # 给程序读

它只回答「有什么、缺什么、缺了走哪条替代路」，不会安装、不会下载、不会改配置。
"""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _which(*names):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _ver(cmd, timeout=6):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        line = (p.stdout or b"").decode("utf-8", "ignore").strip().splitlines()
        return line[0][:60] if line else ""
    except Exception:
        return ""


def _has_mod(name):
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _hf_model_dirs():
    """找本机已经缓存好的 faster-whisper 模型目录（只看，不下载）。"""
    roots = []
    if os.environ.get("HF_HOME"):
        roots.append(os.path.join(os.environ["HF_HOME"], "hub"))
    roots.append(os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub"))
    if os.environ.get("HUGGINGFACE_HUB_CACHE"):
        roots.append(os.environ["HUGGINGFACE_HUB_CACHE"])
    found = []
    for r in roots:
        if not os.path.isdir(r):
            continue
        for n in os.listdir(r):
            low = n.lower()
            if "whisper" in low and low.startswith("models--"):
                snap = os.path.join(r, n, "snapshots")
                ok = False
                if os.path.isdir(snap):
                    for d in os.listdir(snap):
                        if os.path.exists(os.path.join(snap, d, "model.bin")):
                            ok = True
                if ok:
                    found.append(n)
    return sorted(set(found))


def inspect(vault=None):
    d = {}
    py_ok = sys.version_info >= (3, 8)
    d["python"] = {
        "ok": py_ok,
        "ver": "%d.%d.%d" % sys.version_info[:3],
        "note": "够用（≥3.8）" if py_ok else "太旧，需要 3.8 以上",
    }

    ytdlp = _which("yt-dlp")
    mod = None if ytdlp else (_has_mod("yt_dlp") and "yt_dlp")
    d["yt_dlp"] = {
        "ok": bool(ytdlp or mod),
        "ver": _ver([ytdlp, "--version"]) if ytdlp else ("模块 %s" % mod if mod else ""),
        "note": "能直取平台字幕（秒级）" if (ytdlp or mod)
        else "缺：不能直取平台字幕，只能靠用户给的文字稿/字幕文件",
    }

    ff = _which("ffmpeg")
    d["ffmpeg"] = {
        "ok": bool(ff),
        "ver": _ver([ff, "-version"]) if ff else "",
        "note": "能抽音频、能跑 ffmpeg 抽帧引擎" if ff else "缺：抽帧走 PyAV；不能从视频里抽音频给 ASR",
    }

    av_ok = _has_mod("av") and _has_mod("PIL")
    d["pyav"] = {
        "ok": av_ok,
        "ver": "",
        "note": "能按画面变化抽关键帧（frames.py 主引擎）" if av_ok else "缺：抽帧要装 PyAV + Pillow，或装 ffmpeg；都没有就跳过画面证据",
    }

    fw = _has_mod("faster_whisper")
    models = _hf_model_dirs()
    wcpp = _which("whisper-cli")
    asr_ok = (fw and bool(models)) or bool(wcpp)
    if fw and models:
        asr_note = "本机已装 faster-whisper + 缓存模型（%s）" % ", ".join(models[:2])
    elif fw and not models:
        asr_note = "装了 faster-whisper 但没有已缓存模型——按规则不自动下载，不能直接用"
    elif wcpp:
        asr_note = "本机有 whisper-cli（whisper.cpp）"
    else:
        asr_note = "缺：没有可用的本机 ASR。没字幕时不要自己装、不要手搓；向用户要文字稿"
    d["asr"] = {"ok": bool(asr_ok), "ver": "", "note": asr_note}

    key = ""
    for k in ("VR_ASR_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY"):
        if os.environ.get(k, "").strip():
            key = k
            break
    d["cloud_asr"] = {
        "ok": bool(key),
        "ver": key,
        "note": ("已配置 %s：无字幕时只下最小音频（≤64k），走云 ASR（OpenAI 兼容接口）" % key) if key
        else "未配置云 ASR key（VR_ASR_API_KEY / OPENAI_API_KEY / GROQ_API_KEY）——按规则不自动申请，可不填",
    }

    if vault:
        v = os.path.abspath(vault)
        ok = os.path.isdir(v) and os.access(v, os.W_OK)
        d["vault"] = {
            "ok": ok,
            "ver": v,
            "note": "库目录可写" if ok else "库目录不存在或不可写（只做报告可忽略）",
        }
    return d


def main():
    ap = argparse.ArgumentParser(description="动手前体检：这台机器能走哪条字幕/抽帧路")
    ap.add_argument("--vault", help="知识库根目录（可选）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    a = ap.parse_args()
    d = inspect(a.vault)

    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
        return 0

    print("环境体检（只看不动）")
    for k in ("python", "yt_dlp", "ffmpeg", "pyav", "asr", "cloud_asr", "vault"):
        if k not in d:
            continue
        v = d[k]
        mark = "✓" if v["ok"] else "✗"
        ver = (" " + v["ver"]) if v.get("ver") else ""
        print("  [%s] %-9s%s — %s" % (mark, k, ver, v["note"]))

    can_asr = d["asr"]["ok"] or d["cloud_asr"]["ok"]
    if d["yt_dlp"]["ok"] and can_asr:
        print("字幕路：先 transcript.py fetch 直取平台字幕；取不到自动只下最小音频（transcript.py audio）再转写（本机引擎或云 ASR）。")
    elif d["yt_dlp"]["ok"]:
        print("字幕路：能直取平台字幕；没有字幕时没有可用 ASR——不要自行安装或下载模型，直接向用户要文字稿/字幕文件（或让用户配云 ASR key）。")
    elif can_asr:
        print("字幕路：不能直取平台字幕；拿到音视频后跑 transcribe.py（本机引擎或云 ASR）。")
    else:
        print("字幕路：本机既不能直取平台字幕，也没有本机 ASR——不要自行安装或下载模型，直接向用户要文字稿/字幕文件。")
    return 0


if __name__ == "__main__":
    sys.exit(main())