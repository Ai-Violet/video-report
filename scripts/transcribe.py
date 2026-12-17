#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本机 ASR 适配：只用这台机器上已经装好的引擎和已经缓存的模型。

铁律（写给模型看，也写给用户看）：
- 不联网下载模型，不 pip 安装任何包，不写新的 ASR / OCR 脚本；
- 没有引擎、没有已缓存模型 → 退出码 3，停下来向用户要文字稿 / 字幕文件。

用法：
    python scripts/transcribe.py --check                       # 看本机有没有可用引擎
    python scripts/transcribe.py <音视频文件> --out transcript.txt
    python scripts/transcribe.py <音视频文件> --vault "<库根>" --bvid BV…   # 存进 _字幕/<编号>.txt
    python scripts/transcribe.py <音视频文件> --model <本地模型目录>         # 指定模型（不下载）

引擎：faster-whisper（已安装 + 模型已缓存） > whisper-cli（whisper.cpp 在 PATH 且给了 -m 模型）
退出码：0 成功；2 输入/解码失败；3 没引擎 / 没模型；4 转写结果是空的。
"""

import argparse
import io
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import transcript as tr  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _has_mod(name):
    try:
        import importlib.util
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _find_model():
    """本机已缓存的 faster-whisper 模型（返回可传给 WhisperModel 的名字，或 None）。只用缓存。"""
    if os.environ.get("VR_WHISPER_MODEL") and os.path.isdir(os.environ["VR_WHISPER_MODEL"]):
        return os.environ["VR_WHISPER_MODEL"]
    roots = []
    if os.environ.get("HF_HOME"):
        roots.append(os.path.join(os.environ["HF_HOME"], "hub"))
    roots.append(os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub"))
    for r in roots:
        if not os.path.isdir(r):
            continue
        for n in sorted(os.listdir(r)):
            if n.lower().startswith("models--") and "whisper" in n.lower():
                snap = os.path.join(r, n, "snapshots")
                if os.path.isdir(snap):
                    for d in sorted(os.listdir(snap)):
                        if os.path.exists(os.path.join(snap, d, "model.bin")):
                            # 名字形如 models--Systran--faster-whisper-small → small
                            low = n.lower()
                            if "faster-whisper-" in low:
                                return low.split("faster-whisper-")[-1] or "small"
                            return d
    return None


def _engine_info():
    fw = _has_mod("faster_whisper")
    model = _find_model() if fw else None
    wcpp = shutil.which("whisper-cli")
    return {"faster_whisper": fw, "model": model, "whisper_cli": wcpp}


def _extract_wav(src, dst):
    """用 ffmpeg 抽 16k 单声道 wav（没有 ffmpeg 就返回 False）。"""
    ff = shutil.which("ffmpeg")
    if not ff:
        return False
    p = subprocess.run([ff, "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", dst],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 44


def _run_faster_whisper(src, model_arg, lang, tmpdir):
    os.environ.setdefault("HF_HUB_OFFLINE", "1")  # 强制只用本地缓存，绝不联网拉模型
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    from faster_whisper import WhisperModel
    model = WhisperModel(model_arg, device=os.environ.get("VR_ASR_DEVICE", "auto"),
                         compute_type=os.environ.get("VR_ASR_COMPUTE", "int8"),
                         local_files_only=True)
    audio = src
    wav = os.path.join(tmpdir, "audio16k.wav")
    if _extract_wav(src, wav):
        audio = wav
    try:
        segments, _info = model.transcribe(audio, language=lang or None, beam_size=5,
                                           vad_filter=True, condition_on_previous_text=False)
        cues = []
        for s in segments:
            tx = (s.text or "").strip()
            if tx:
                cues.append((float(s.start), tx))
        return cues
    except TypeError as e:
        # 旧版 faster-whisper 与新版 PyAV 不兼容（metadata_errors）时，用 ffmpeg 抽出的 wav 再读一遍
        if os.path.exists(wav) and "metadata_errors" in str(e):
            import wave
            wf = wave.open(wav, "rb")
            raw = wf.readframes(wf.getnframes())
            wf.close()
            try:
                import numpy as np
            except Exception:
                raise
            pcm = np.frombuffer(raw, dtype=np.int16).astype("float32") / 32768.0
            segments, _info = model.transcribe(pcm, language=lang or None, beam_size=5,
                                               vad_filter=True, condition_on_previous_text=False)
            return [(float(s.start), (s.text or "").strip()) for s in segments if (s.text or "").strip()]
        raise


def _run_whisper_cli(exe, src, model_bin, lang, tmpdir):
    wav = os.path.join(tmpdir, "audio16k.wav")
    if not _extract_wav(src, wav):
        raise RuntimeError("whisper-cli 需要 ffmpeg 才能从视频/音频里抽出 16k wav")
    prefix = os.path.join(tmpdir, "out")
    cmd = [exe, "-m", model_bin, "-f", wav, "-l", (lang or "zh"), "-osrt", "-of", prefix]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    srt = prefix + ".srt"
    if p.returncode != 0 or not os.path.exists(srt):
        raise RuntimeError("whisper-cli 失败：%s" % (p.stdout or b"").decode("utf-8", "ignore")[-300:])
    return tr.parse_srt(io.open(srt, encoding="utf-8", errors="ignore").read())


def cmd_check(a):
    info = _engine_info()
    if info["faster_whisper"] and info["model"]:
        print("可用：faster-whisper（本机缓存模型：%s）" % info["model"])
        return 0
    if info["whisper_cli"]:
        print("可用：whisper-cli（whisper.cpp，需要 --model 指定本地 ggml 模型）")
        return 0
    print("不可用：本机没有已装好的 ASR 引擎或已缓存模型。")
    print("按规则不自动安装、不下载模型——请停下来向用户要文字稿/字幕文件。")
    return 3


def main():
    ap = argparse.ArgumentParser(description="本机 ASR 适配（只用已装好的引擎与已缓存模型，不下载）")
    ap.add_argument("src", nargs="?", help="本地音视频文件（mp4 / mkv / m4a / mp3 / wav…）")
    ap.add_argument("--check", action="store_true", help="只看本机有没有可用引擎")
    ap.add_argument("--out", help="输出 transcript.txt 路径（默认 transcript.txt）")
    ap.add_argument("--vault", help="给了就存进 <库根>/_字幕/<编号>.txt")
    ap.add_argument("--bvid", help="视频编号（meta.编号），配合 --vault 用")
    ap.add_argument("--model", help="faster-whisper 模型名，或本地模型目录（绝不联网下载）")
    ap.add_argument("--model-bin", help="whisper-cli 用的 ggml 模型文件路径")
    ap.add_argument("--lang", default="zh", help="语言（默认 zh；英文视频写 en）")
    a = ap.parse_args()

    if a.check:
        return cmd_check(a)
    if not a.src or not os.path.exists(a.src):
        print("找不到输入文件：%s（不要自己下载整片，先按 SKILL.md 第 1 步取字幕）" % (a.src or ""), file=sys.stderr)
        return 2

    info = _engine_info()
    tmpdir = tempfile.mkdtemp(prefix="vr-asr-")
    try:
        cues, engine = [], ""
        if info["faster_whisper"] and (a.model or info["model"]):
            model_arg = a.model or info["model"]
            try:
                cues = _run_faster_whisper(a.src, model_arg, a.lang, tmpdir)
                engine = "faster-whisper · %s" % model_arg
            except TypeError as e:
                print("faster-whisper 与当前 PyAV 不兼容（%s）；有 ffmpeg 时会自动改用 wav 重试。" % e, file=sys.stderr)
            except Exception as e:
                print("faster-whisper 失败：%s" % e, file=sys.stderr)
        if not cues and info["whisper_cli"] and a.model_bin and os.path.exists(a.model_bin):
            try:
                cues = _run_whisper_cli(info["whisper_cli"], a.src, a.model_bin, a.lang, tmpdir)
                engine = "whisper-cli（whisper.cpp）"
            except Exception as e:
                print("whisper-cli 失败：%s" % e, file=sys.stderr)

        if not info["faster_whisper"] and not info["whisper_cli"]:
            print("本机没有可用的 ASR 引擎（只认已装好的 faster-whisper / whisper-cli）。", file=sys.stderr)
            print("不要自行 pip 装包、不要下载模型、不要手写 ASR/OCR 脚本；请向用户要文字稿或字幕文件。", file=sys.stderr)
            return 3
        if not cues:
            print("没有转出内容（引擎=%s）。不要换着法子重试；请向用户要文字稿。" % engine, file=sys.stderr)
            return 4

        vid = a.bvid or os.path.splitext(os.path.basename(a.src))[0]
        text = tr.cues_to_text(cues, vid, title="本机 ASR · %s · 仅作文字来源，不能当原话逐字引用" % (engine or "asr"))
        if a.vault:
            dst = tr.path_of(a.vault, vid)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
        else:
            dst = a.out or "transcript.txt"
        io.open(dst, "w", encoding="utf-8", newline="\n").write(text)
        print("本机转写完成：%s（%d 段 / %d 字，引擎：%s）" % (dst, text.count("Speaker 1 "), len(text), engine))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())