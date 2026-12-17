#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""字幕缓存 + 平台字幕直取 + 只下音频：同一个视频不必二次转写，能直取就不走妙记。

用法：
    python scripts/transcript.py get   <编号> --vault "<库根>"
    python scripts/transcript.py fetch <链接或BV号> --vault "<库根>"      # 最快：yt-dlp 直取平台字幕（B站 CC / YouTube 字幕）
    python scripts/transcript.py fetch <链接或BV号> --out transcript.txt  # 或不落库，写到文件
    python scripts/transcript.py audio <链接或BV号> --out audio.m4a      # 只下音频（≤64kbps 优先）：无字幕走 ASR 用
    python scripts/transcript.py save  <transcript.txt> --bvid <编号> --vault "<库根>"
    python scripts/transcript.py list  --vault "<库根>"

fetch 的退出码：0 成功；2 平台没给字幕（要登录 / 没开自动字幕）；3 本机没装 yt-dlp。
非 0 就按 SKILL.md 第 1 步的兜底表走（有本机/云 ASR 才转写，否则向用户要文字稿）。
B 站字幕常要登录态：加 --cookies-from-browser edge（或 chrome）读浏览器 cookie。
存到 <库根>/_字幕/<编号>.txt；「编号」就是 meta.编号：B 站 BV…、YouTube 视频 id、抖音数字 id。
只用标准库（fetch/audio 调用外部 yt-dlp 命令或 yt_dlp 模块，不 import）。
"""

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

DIRNAME = "_字幕"
DEFAULT_LANGS = "zh-Hans,zh-CN,zh,ai-zh,zh-Hant,en"


def clean_id(vid):
    v = re.sub(r"[^\w.-]+", "_", (vid or "").strip())
    return v.strip("_") or "unknown"


def path_of(vault, vid):
    return os.path.join(vault, DIRNAME, clean_id(vid) + ".txt")


def cmd_get(a):
    p = path_of(a.vault, a.vid)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        print(p)
        return 0
    print("库里没有这条视频的字幕缓存：%s" % p, file=sys.stderr)
    return 1


def cmd_save(a):
    if not os.path.exists(a.transcript):
        print("找不到字幕文件：%s" % a.transcript, file=sys.stderr)
        return 2
    p = path_of(a.vault, a.bvid)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.abspath(a.transcript) != os.path.abspath(p):
        shutil.copyfile(a.transcript, p)
    n = len(open(p, encoding="utf-8", errors="ignore").read())
    print("已存字幕：%s（%d 字）" % (p, n))
    return 0


def cmd_list(a):
    d = os.path.join(a.vault, DIRNAME)
    if not os.path.isdir(d):
        print("还没有字幕缓存（%s 不存在）" % d)
        return 0
    names = sorted(n for n in os.listdir(d) if n.endswith(".txt"))
    for n in names:
        p = os.path.join(d, n)
        print("%-24s %6d 字" % (n[:-4], len(open(p, encoding="utf-8", errors="ignore").read())))
    print("共 %d 条" % len(names))
    return 0


# ---------------- 平台字幕 → 纯文本（带时间码的 Speaker 1 段） ----------------

def _hms(sec):
    sec = int(max(0, sec))
    return "%02d:%02d:%02d" % (sec // 3600, (sec % 3600) // 60, sec % 60)


def _sec(t):
    """'00:01:23.456' / '01:23.456' / '83.4' → 秒"""
    t = str(t).strip().replace(",", ".")
    parts = t.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return 0.0
    s = 0.0
    for n in nums:
        s = s * 60 + n
    return s


def _clean_cue(s):
    s = re.sub(r"<[^>]+>", "", s)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&nbsp;", " "),
                 ("&#39;", "'"), ("&quot;", '"'), ("&apos;", "'")):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip()


def parse_vtt(raw):
    """WebVTT → [(秒, 文本)]。跳过 NOTE / STYLE 块与 cue 设置。"""
    cues, cur, buf = [], None, []
    for line in raw.splitlines():
        if "-->" in line:
            if cur is not None and buf:
                cues.append((cur, " ".join(buf)))
            cur = _sec(line.split("-->")[0])
            buf = []
        elif not line.strip():
            if cur is not None and buf:
                cues.append((cur, " ".join(buf)))
            cur, buf = None, []
        elif cur is not None:
            if line.strip().startswith(("NOTE", "STYLE", "REGION")):
                continue
            tx = _clean_cue(line)
            if tx:
                buf.append(tx)
    if cur is not None and buf:
        cues.append((cur, " ".join(buf)))
    return cues


def parse_srt(raw):
    cues = []
    for block in re.split(r"\n\s*\n", raw.replace("\r\n", "\n")):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        idx = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if idx is None:
            continue
        t = _sec(lines[idx].split("-->")[0])
        tx = " ".join(_clean_cue(l) for l in lines[idx + 1:]).strip()
        if tx:
            cues.append((t, tx))
    return cues


def parse_json3(raw):
    """YouTube json3 → [(秒, 文本)]"""
    cues = []
    try:
        d = json.loads(raw)
    except Exception:
        return cues
    for ev in d.get("events") or []:
        segs = ev.get("segs") or []
        tx = _clean_cue("".join(s.get("utf8", "") for s in segs))
        if tx:
            cues.append(((ev.get("tStartMs") or 0) / 1000.0, tx))
    return cues


def merge_cues(cues, gap=3.0, span=20.0):
    """把碎 cue 拼成语义段：间隔 ≤gap 秒、总跨度 ≤span 秒就并；去掉自动字幕的滚动重复。"""
    blocks = []  # [start, last_t, [texts]]
    for t, tx in cues:
        if not tx:
            continue
        if blocks and (t - blocks[-1][1]) <= gap and (t - blocks[-1][0]) <= span:
            last = blocks[-1][2][-1] if blocks[-1][2] else ""
            if tx == last or tx in last:
                blocks[-1][1] = t
                continue
            if last and last in tx:
                blocks[-1][2][-1] = tx
            else:
                blocks[-1][2].append(tx)
            blocks[-1][1] = t
        else:
            blocks.append([t, t, [tx]])
    return blocks


def cues_to_text(cues, vid="", title=None):
    blocks = merge_cues(cues)
    cjk = sum(len(re.findall(r"[\u4e00-\u9fa5]", tx)) for _, _, ts in blocks for tx in ts)
    total = sum(len(tx) for _, _, ts in blocks for tx in ts) or 1
    joiner = "" if cjk / float(total) > 0.3 else " "
    head = title or ("平台字幕直取 · %s（yt-dlp，%d 段）" % (vid or "video", len(blocks)))
    out = ["# " + head, ""]
    for st, _end, ts in blocks:
        out.append("Speaker 1 %s" % _hms(st))
        out.append(joiner.join(ts).strip())
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _pick_sub(files, langs):
    """在下载到的字幕文件里挑一个：排除弹幕，中文优先，其次字幕格式。"""
    order = [l.strip().lower() for l in (langs or "").split(",") if l.strip()]
    cands = []
    for f in files:
        base = os.path.basename(f)
        if "danmaku" in base.lower():
            continue
        sz = os.path.getsize(f) if os.path.exists(f) else 0
        if sz <= 0:
            continue
        low = base.lower()
        rank = next((i for i, l in enumerate(order) if (".%s." % l) in low or (".%s-" % l) in low), len(order))
        fmt = 0 if low.endswith(".json3") else 1 if low.endswith(".vtt") else 2 if low.endswith(".srt") else 3
        cands.append((rank, fmt, f))
    cands.sort()
    return cands[0][2] if cands else None


def _read_sub(path):
    raw = io.open(path, encoding="utf-8", errors="ignore").read()
    low = path.lower()
    if low.endswith(".json3"):
        return parse_json3(raw)
    if low.endswith(".srt"):
        return parse_srt(raw)
    return parse_vtt(raw)


def _ytdlp_cmd():
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    try:
        import importlib.util
        if importlib.util.find_spec("yt_dlp") is not None:
            return [sys.executable, "-m", "yt_dlp"]
    except Exception:
        pass
    return None


def cmd_fetch(a):
    url = a.target.strip()
    if not re.match(r"^https?://", url):
        if re.match(r"^BV[0-9A-Za-z]{10}$", url):
            url = "https://www.bilibili.com/video/" + url
        else:
            print("看不懂这个地址：%s（给完整链接，或 BV 号）" % url, file=sys.stderr)
            return 2

    base = _ytdlp_cmd()
    if not base:
        print("本机没装 yt-dlp（退出码 3）。不要自行安装；按 SKILL.md 第 1 步的兜底顺序走（有本机转写引擎跑 transcribe.py，否则向用户要文字稿）。",
              file=sys.stderr)
        return 3

    tmp = tempfile.mkdtemp(prefix="vr-sub-")
    try:
        cmd = base + ["--skip-download", "--write-subs", "--write-auto-subs", "--no-playlist",
                      "--no-progress", "--sub-langs", a.langs,
                      "--sub-format", "json3/vtt/srt/best", "--retries", "2", "--socket-timeout", "15",
                      "-o", os.path.join(tmp, "%(id)s.%(ext)s")]
        if a.cookies:
            cmd += ["--cookies", a.cookies]
        if a.cookies_from_browser:
            cmd += ["--cookies-from-browser", a.cookies_from_browser]
        cmd.append(url)
        try:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=a.timeout)
        except subprocess.TimeoutExpired:
            print("yt-dlp 超时（%d 秒，退出码 2）。不要反复重试，按 SKILL.md 第 1 步兜底。" % a.timeout, file=sys.stderr)
            return 2
        err = p.stderr.decode("utf-8", "ignore")

        files = [os.path.join(tmp, f) for f in os.listdir(tmp)]
        picked = _pick_sub(files, a.langs)
        if not picked:
            hint = ""
            low_err = err.lower()
            if ("logged in" in low_err or "login" in low_err or "cookies" in low_err
                    or "only available" in low_err):
                hint = "（多半要登录态：加 --cookies-from-browser edge / chrome）"
            elif "danmaku" in low_err:
                hint = "（只拿到弹幕，不是字幕）"
            print("平台没给字幕%s（退出码 2）。不要下载整片、不要装 ASR、不要手写 OCR；按 SKILL.md 第 1 步兜底。%s"
                  % (hint, ("\n" + err.strip()[-300:]) if a.verbose else ""), file=sys.stderr)
            return 2

        vid = os.path.basename(picked).split(".")[0]
        cues = _read_sub(picked)
        if not cues:
            print("字幕文件解析出来是空的（格式 %s，退出码 2）。按 SKILL.md 第 1 步兜底。" % os.path.basename(picked),
                  file=sys.stderr)
            return 2
        text = cues_to_text(cues, vid)

        if a.vault:
            dst = path_of(a.vault, a.bvid or vid)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            io.open(dst, "w", encoding="utf-8", newline="\n").write(text)
            print("平台字幕直取成功：%s（%d 段 / %d 字）" % (dst, text.count("Speaker 1 "), len(text)))
            return 0
        dst = a.out or "transcript.txt"
        io.open(dst, "w", encoding="utf-8", newline="\n").write(text)
        print("平台字幕直取成功：%s（%d 段 / %d 字）" % (dst, text.count("Speaker 1 "), len(text)))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cmd_audio(a):
    """只下音频（bestaudio，优先 ≤64kbps）：无字幕视频走 ASR 时用，不下载整片视频。"""
    url = (a.target or "").strip()
    if not re.match(r"^https?://", url):
        if re.match(r"^BV[0-9A-Za-z]{10}$", url):
            url = "https://www.bilibili.com/video/" + url
        else:
            print("看不懂这个地址：%s（给完整链接，或 BV 号）" % url, file=sys.stderr)
            return 2
    base = _ytdlp_cmd()
    if not base:
        print("本机没装 yt-dlp（退出码 3）。", file=sys.stderr)
        return 3
    tmp = tempfile.mkdtemp(prefix="vr-aud-")
    try:
        cmd = base + ["-f", a.format, "--no-playlist", "--no-progress",
                      "--retries", "2", "--socket-timeout", "15",
                      "-o", os.path.join(tmp, "audio.%(ext)s")]
        if a.cookies:
            cmd += ["--cookies", a.cookies]
        if a.cookies_from_browser:
            cmd += ["--cookies-from-browser", a.cookies_from_browser]
        cmd.append(url)
        try:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=a.timeout)
        except subprocess.TimeoutExpired:
            print("yt-dlp 下音频超时（%d 秒，退出码 2）。" % a.timeout, file=sys.stderr)
            return 2
        files = [os.path.join(tmp, f) for f in os.listdir(tmp) if f.startswith("audio.")]
        if p.returncode != 0 or not files:
            if a.verbose:
                print(p.stderr.decode("utf-8", "ignore").strip()[-300:], file=sys.stderr)
            print("音频下载失败（退出码 2）。", file=sys.stderr)
            return 2
        src = max(files, key=os.path.getsize)
        dst = a.out or ("audio" + (os.path.splitext(src)[1] or ".m4a"))
        os.makedirs(os.path.dirname(os.path.abspath(dst)) or ".", exist_ok=True)
        shutil.copyfile(src, dst)
        mb = os.path.getsize(dst) / 1048576.0
        # 超过 24MB 且本机有 ffmpeg：压成 48k 单声道 mp3（云 ASR 常见上限 25MB）
        if mb > 24 and shutil.which("ffmpeg"):
            mp3 = os.path.splitext(dst)[0] + ".mp3"
            p2 = subprocess.run(["ffmpeg", "-y", "-i", dst, "-vn", "-ac", "1", "-b:a", "48k", mp3],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if p2.returncode == 0 and os.path.exists(mp3):
                try:
                    os.remove(dst)
                except OSError:
                    pass
                dst = mp3
                mb = os.path.getsize(dst) / 1048576.0
        print("音频已下载：%s（%.1f MB）" % (dst, mb))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="字幕缓存 + 平台字幕直取 + 只下音频")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("get", help="取字幕缓存：命中打印路径（退出码 0），没有退出码 1")
    g.add_argument("vid", help="视频编号（meta.编号）")
    g.add_argument("--vault", required=True, help="知识库根目录")
    g.set_defaults(fn=cmd_get)

    f = sub.add_parser("fetch", help="yt-dlp 直取平台字幕（失败退出码 2/3，按 SKILL.md 第 1 步兜底）")
    f.add_argument("target", help="视频链接，或 BV 号")
    f.add_argument("--vault", help="给了就直接存进 <库根>/_字幕/<编号>.txt")
    f.add_argument("--bvid", help="编号（默认取平台字幕文件名里的 id）")
    f.add_argument("--out", help="不落库时写到这个文件（默认 transcript.txt）")
    f.add_argument("--cookies", help="yt-dlp --cookies 文件")
    f.add_argument("--cookies-from-browser", help="从浏览器读登录态：edge / chrome / firefox")
    f.add_argument("--langs", default=DEFAULT_LANGS, help="字幕语言优先级（默认 %s）" % DEFAULT_LANGS)
    f.add_argument("--timeout", type=int, default=120, help="yt-dlp 超时秒数（默认 120）")
    f.add_argument("--verbose", action="store_true", help="失败时打印 yt-dlp 末尾输出")
    f.set_defaults(fn=cmd_fetch)

    s = sub.add_parser("save", help="存字幕：transcript.txt → <库根>/_字幕/<编号>.txt")
    s.add_argument("transcript", help="transcript.txt 路径")
    s.add_argument("--bvid", required=True, help="视频编号（meta.编号）")
    s.add_argument("--vault", required=True, help="知识库根目录")
    s.set_defaults(fn=cmd_save)

    au = sub.add_parser("audio", help="只下音频（≤64kbps 优先）：无字幕时给 ASR 用，不下载整片视频")
    au.add_argument("target", help="视频链接，或 BV 号")
    au.add_argument("--out", help="写到这个路径（默认当前目录 audio.<ext>）")
    au.add_argument("--format", default="bestaudio[abr<=64]/bestaudio/best",
                    help="yt-dlp 格式选择（默认 bestaudio ≤64kbps 优先）")
    au.add_argument("--cookies", help="yt-dlp --cookies 文件")
    au.add_argument("--cookies-from-browser", help="从浏览器读登录态：edge / chrome / firefox")
    au.add_argument("--timeout", type=int, default=180, help="yt-dlp 超时秒数（默认 180）")
    au.add_argument("--verbose", action="store_true", help="失败时打印 yt-dlp 末尾输出")
    au.set_defaults(fn=cmd_audio)

    l = sub.add_parser("list", help="看库里存了哪些字幕")
    l.add_argument("--vault", required=True, help="知识库根目录")
    l.set_defaults(fn=cmd_list)

    a = ap.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    sys.exit(main())