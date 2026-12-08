# -*- coding: utf-8 -*-
"""直播音频采集：统一输出 16kHz/单声道/16bit wav。

来源：
  - youtube   : yt-dlp 取音频直链 -> ffmpeg 原生读 HLS
  - streamlink: streamlink 取直链 -> ffmpeg 读（B站/Twitch/通用 m3u8）
  - --file    : 本地音频文件

关键经验：不要让 yt-dlp 把音频写进管道再猜容器（mp4/mpegts 管道探测不可靠），
取直链后交给 ffmpeg 原生读取更稳。
"""
import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

from config import SAMPLE_RATE, CHANNELS, OUTPUT_DIR, YTDLP, YTDLP_ARGS, YTDLP_COOKIES


def check_tools():
    missing = [t for t in ("ffmpeg", "yt-dlp", "streamlink") if not shutil.which(t)]
    if missing:
        sys.exit(f"缺少工具: {', '.join(missing)}。请安装 ffmpeg yt-dlp streamlink")


def get_stream_url(args) -> str:
    if args.source == "youtube":
        cmd = [YTDLP] + YTDLP_ARGS + YTDLP_COOKIES + [
            "-g", "-f", "bestaudio[ext=m4a]/bestaudio/best", args.url]
        desc = "YouTube 音频直链"
    else:
        cmd = ["streamlink", "--stream-url", args.url, "best"]
        desc = "Streamlink 流直链"

    print(f"[采集] 获取 {desc} ...")
    last_err = ""
    for i in range(5):  # YouTube 偶发 SSL/风控，重试
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            urls = [u.strip() for u in out.stdout.splitlines() if u.strip().startswith("http")]
            if urls:
                print(f"[采集] 直链已获取（{len(urls)} 条）")
                return urls[0]
            last_err = (out.stderr or out.stdout).strip()
        except subprocess.TimeoutExpired:
            last_err = "取直链超时"
        print(f"[采集] 重试 {i+1}/5: {last_err[:120]}", file=sys.stderr)
        time.sleep(3 * (i + 1))
    sys.exit(f"[错误] 取直链失败: {last_err[:600]}")


def record(args, wav_path: Path):
    src_input = get_stream_url(args) if not args.file else args.file
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    if args.seconds:
        cmd += ["-t", str(args.seconds)]
    cmd += ["-i", src_input, "-vn", "-ar", str(SAMPLE_RATE),
            "-ac", str(CHANNELS), "-c:a", "pcm_s16le", str(wav_path)]
    print(f"[采集] 开始录制 -> {wav_path}")
    proc = subprocess.Popen(cmd, stderr=subprocess.PIPE)
    try:
        proc.wait()
    except KeyboardInterrupt:
        print("\n[采集] 用户中断")
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    err = proc.stderr.read().decode("utf-8", errors="replace").strip()
    if err:
        print(f"[ffmpeg] {err[:500]}")
    if wav_path.exists() and wav_path.stat().st_size > 44:
        dur = (wav_path.stat().st_size - 44) / (SAMPLE_RATE * CHANNELS * 2)
        print(f"[采集] 完成，{dur:.1f} 秒")
        return wav_path
    sys.exit("[错误] 未采集到有效音频，请检查地址/网络/代理/cookies")


def main():
    check_tools()
    p = argparse.ArgumentParser(description="直播音频采集 -> 16k wav")
    p.add_argument("--source", choices=["youtube", "streamlink"])
    p.add_argument("--url")
    p.add_argument("--file")
    p.add_argument("--seconds", type=int, default=0)
    p.add_argument("--out")
    args = p.parse_args()
    if not args.file and not args.url:
        sys.exit("请指定 --url 或 --file")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = Path(args.out) if args.out else OUTPUT_DIR / f"live_{time.strftime('%Y%m%d_%H%M%S')}.wav"
    record(args, out)


if __name__ == "__main__":
    main()
