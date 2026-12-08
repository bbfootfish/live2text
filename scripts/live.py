# -*- coding: utf-8 -*-
"""真·边播边转录：采集进程按 SLICE_SEC 秒切 wav 分片，转录进程轮询新分片。

架构：
  直播 -> ffmpeg -> 分片 wav + 完整 wav
                      |             |
                   转录 worker   事后全量修正
                      |
                   滚动文字 .live.txt

经验：
  - 分片读到一半会 "Format not recognised" -> 读失败重试，成功才标记 processed；
  - ffmpeg 每路输出都要单独指定 -ar/-ac/-c:a，否则第二路回退到源采样率；
  - 不用 tee muxer 的 segment 组合（部分版本丢流），用两个独立输出。
"""
import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from config import (OUTPUT_DIR, SAMPLE_RATE, CHANNELS,
                    YTDLP, YTDLP_ARGS, YTDLP_COOKIES)

SLICE_SEC = 20


def get_stream_url(url, source, retries=5):
    if source == "youtube":
        cmd = [YTDLP] + YTDLP_ARGS + YTDLP_COOKIES + [
            "-g", "-f", "bestaudio[ext=m4a]/bestaudio/best", url]
    else:
        cmd = ["streamlink", "--stream-url", url, "best"]
    last_err = ""
    for i in range(retries):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            urls = [u.strip() for u in out.stdout.splitlines() if u.strip().startswith("http")]
            if urls:
                return urls[0]
            last_err = (out.stderr or out.stdout).strip()
        except subprocess.TimeoutExpired:
            last_err = "取直链超时"
        print(f"[采集] 取直链重试 {i+1}/{retries}: {last_err[:120]}", file=sys.stderr)
        time.sleep(3 * (i + 1))
    sys.exit(f"取直链失败: {last_err[:600]}")


def record_slices(url, source, out_dir, stop_after, full_wav=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    segment_pattern = str(out_dir / "seg_%04d.wav")
    src_input = get_stream_url(url, source)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    if stop_after:
        cmd += ["-t", str(stop_after)]
    cmd += ["-i", src_input, "-vn"]
    afmt = ["-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), "-c:a", "pcm_s16le"]
    cmd += ["-map", "0:a"] + afmt + [
        "-f", "segment", "-segment_time", str(SLICE_SEC),
        "-reset_timestamps", "1", segment_pattern]
    if full_wav:
        cmd += ["-map", "0:a"] + afmt + ["-f", "wav", str(full_wav)]
    print(f"[采集] 分片录制，每 {SLICE_SEC}s -> {out_dir}")
    p = subprocess.Popen(cmd, stderr=subprocess.PIPE)
    try:
        p.wait()
    except KeyboardInterrupt:
        p.terminate()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
    err = p.stderr.read().decode("utf-8", errors="replace").strip()
    if err:
        print(f"[ffmpeg] {err[:500]}")
    return out_dir


def transcribe_slices(out_dir, result_txt, result_srt):
    import numpy as np
    import soundfile as sf
    from funasr import AutoModel
    from config import DEVICE, STREAM_MODEL, MODEL_CACHE

    MODEL_CACHE.mkdir(parents=True, exist_ok=True)
    print(f"[转录] 加载 {STREAM_MODEL} (device={DEVICE}) ...")
    model = AutoModel(model=STREAM_MODEL, device=DEVICE, hub="ms", cache_dir=str(MODEL_CACHE))
    cache, processed, srt_lines = {}, set(), []
    seg_idx, t_offset = 1, 0.0
    chunk_size = [0, 10, 5]
    stride = chunk_size[1] * 960

    with open(result_txt, "w", encoding="utf-8") as ftxt:
        while True:
            new = [s for s in sorted(out_dir.glob("seg_*.wav")) if s not in processed]
            if new:
                for sp in new:
                    audio = sr = None
                    for _ in range(10):  # 分片可能还没写完
                        try:
                            audio, sr = sf.read(str(sp), dtype="float32")
                            break
                        except Exception:
                            time.sleep(1)
                    if audio is None:
                        processed.add(sp)
                        continue
                    processed.add(sp)
                    if audio.ndim > 1:
                        audio = audio.mean(axis=1)
                    if sr != SAMPLE_RATE:
                        import soxr
                        audio = soxr.resample(audio, sr, SAMPLE_RATE)
                    piece = []
                    n_sub = int(np.ceil(len(audio) / stride))
                    for i in range(n_sub):
                        sub = audio[i * stride:(i + 1) * stride]
                        res = model.generate(input=sub, cache=cache,
                                             is_final=(i == n_sub - 1),
                                             chunk_size=chunk_size,
                                             encoder_chunk_look_back=4, decoder_chunk_look_back=1)
                        t = res[0].get("text", "").strip()
                        if t:
                            piece.append(t)
                    line = "".join(piece)
                    if line:
                        t0, t1 = t_offset, t_offset + len(audio) / SAMPLE_RATE
                        print(f"[{t0:06.1f}s] {line}", flush=True)
                        ftxt.write(line + "\n"); ftxt.flush()
                        fmt = lambda x: f"{int(x//3600):02d}:{int(x%3600//60):02d}:{x%60:06.3f}".replace(".", ",")
                        srt_lines.append(f"{seg_idx}\n{fmt(t0)} --> {fmt(t1)}\n{line}\n\n")
                        seg_idx += 1
                    t_offset += len(audio) / SAMPLE_RATE
                    result_srt.write_text("".join(srt_lines), encoding="utf-8")
            else:
                if (out_dir / "DONE").exists():
                    break
                time.sleep(1)
    print(f"[转录] 完成 -> {result_txt}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", choices=["youtube", "streamlink"], default="streamlink")
    p.add_argument("--url", required=True)
    p.add_argument("--seconds", type=int, default=0)
    p.add_argument("--name", default=f"live_{datetime.now():%Y%m%d_%H%M%S}")
    args = p.parse_args()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    base = OUTPUT_DIR / args.name
    slices = base.parent / (base.name + "_slices")
    record_slices(args.url, args.source, slices, args.seconds, base.with_suffix(".wav"))
    (slices / "DONE").write_text("done")
    transcribe_slices(slices, base.with_suffix(".live.txt"), base.with_suffix(".live.srt"))


if __name__ == "__main__":
    main()
