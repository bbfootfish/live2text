# -*- coding: utf-8 -*-
"""FunASR 转录：
  - stream : 准实时流式（paraformer-zh-streaming，低延迟但文字粗糙）
  - full   : 全量修正（paraformer-zh + fsmn-vad + ct-punc，带标点时间戳）

首次运行自动下载公开模型。Apple Silicon 走 MPS，其他平台改 config.DEVICE。
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from config import (DEVICE, STREAM_MODEL, FULL_MODEL, VAD_MODEL, PUNC_MODEL,
                    STREAM_CHUNK_SEC, MODEL_CACHE, SAMPLE_RATE, HOTWORDS, OUTPUT_DIR)


def read_wav_16k(path: Path):
    audio, sr = sf.read(str(path), dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != SAMPLE_RATE:
        import soxr
        audio = soxr.resample(audio, sr, SAMPLE_RATE)
    return audio


def ts(seconds: float) -> str:
    ms = int(seconds * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def stream_transcribe(args):
    wav = Path(args.wav)
    audio = read_wav_16k(wav)
    from funasr import AutoModel
    print(f"[流式] 加载 {STREAM_MODEL} (device={DEVICE}) ...")
    model = AutoModel(model=STREAM_MODEL, device=DEVICE, hub="ms", cache_dir=str(MODEL_CACHE))

    out_txt = Path(args.out) if args.out else wav.with_suffix(".live.txt")
    out_srt = out_txt.parent / (out_txt.stem.replace(".live", "") + ".live.srt")
    cache = {}
    chunk_size = [0, 10, 5]
    stride = chunk_size[1] * 960
    chunk = int(STREAM_CHUNK_SEC * SAMPLE_RATE)
    srt_lines, seg_idx = [], 1
    start = time.time()

    with open(out_txt, "w", encoding="utf-8") as ftxt:
        for bi in range(int(np.ceil(len(audio) / chunk))):
            seg = audio[bi * chunk:(bi + 1) * chunk]
            piece = []
            n_sub = int(np.ceil(len(seg) / stride))
            for i in range(n_sub):
                sub = seg[i * stride:(i + 1) * stride]
                res = model.generate(input=sub, cache=cache,
                                     is_final=(i == n_sub - 1),
                                     chunk_size=chunk_size,
                                     encoder_chunk_look_back=4, decoder_chunk_look_back=1)
                t = res[0].get("text", "").strip()
                if t:
                    piece.append(t)
            line = "".join(piece)
            t0, t1 = bi * STREAM_CHUNK_SEC, min((bi + 1) * STREAM_CHUNK_SEC, len(audio) / SAMPLE_RATE)
            if line:
                print(f"[{ts(t0)}] {line}", flush=True)
                ftxt.write(line + "\n"); ftxt.flush()
                srt_lines.append(f"{seg_idx}\n{ts(t0).replace('.', ',')} --> {ts(t1).replace('.', ',')}\n{line}\n\n")
                seg_idx += 1
    out_srt.write_text("".join(srt_lines), encoding="utf-8")
    print(f"[流式] 完成 RTF={(time.time()-start)/(len(audio)/SAMPLE_RATE):.3f} -> {out_txt}")


def full_transcribe(args):
    wav = Path(args.wav)
    audio = read_wav_16k(wav)
    from funasr import AutoModel
    print(f"[全量] 加载 {FULL_MODEL}+{VAD_MODEL}+{PUNC_MODEL} (device={DEVICE}) ...")
    model = AutoModel(model=FULL_MODEL, vad_model=VAD_MODEL, punc_model=PUNC_MODEL,
                      device=DEVICE, hub="ms", cache_dir=str(MODEL_CACHE))

    kwargs = {"batch_size_s": 300}
    if HOTWORDS:
        kwargs["hotword"] = HOTWORDS
    start = time.time()
    res = model.generate(input=audio, **kwargs)[0]
    dur = len(audio) / SAMPLE_RATE
    print(f"[全量] 完成 RTF={(time.time()-start)/dur:.3f}")

    out_txt = Path(args.out) if args.out else wav.with_suffix(".txt")
    out_srt = out_txt.with_suffix(".srt")
    text = res.get("text", "").strip()
    out_txt.write_text(text, encoding="utf-8")

    srt_lines = []
    for i, seg in enumerate(res.get("sentence_info", []), 1):
        s = seg.get("sentence", "").strip()
        if not s:
            continue
        t0, t1 = seg.get("start", 0) / 1000, seg.get("end", 0) / 1000
        srt_lines.append(f"{i}\n{ts(t0).replace('.', ',')} --> {ts(t1).replace('.', ',')}\n{s}\n\n")
    if not srt_lines and text:
        srt_lines.append(f"1\n{ts(0).replace('.', ',')} --> {ts(dur).replace('.', ',')}\n{text}\n\n")
    out_srt.write_text("".join(srt_lines), encoding="utf-8")
    out_txt.with_suffix(".json").write_text(
        json.dumps({"text": text, "sentences": res.get("sentence_info", []),
                    "duration_sec": dur, "models": {"asr": FULL_MODEL, "vad": VAD_MODEL, "punc": PUNC_MODEL}},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[全量] 结果: {out_txt} / {out_srt}")
    print(f"[预览] {text[:200]}")


def main():
    p = argparse.ArgumentParser(description="FunASR 转录")
    p.add_argument("mode", choices=["stream", "full"])
    p.add_argument("wav")
    p.add_argument("--out")
    args = p.parse_args()
    MODEL_CACHE.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        import torch
        if DEVICE == "mps" and not torch.backends.mps.is_available():
            import config
            config.DEVICE = "cpu"
    except Exception:
        pass
    (stream_transcribe if args.mode == "stream" else full_transcribe)(args)


if __name__ == "__main__":
    main()
