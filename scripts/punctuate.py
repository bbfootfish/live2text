# -*- coding: utf-8 -*-
"""给无标点的 ASR 文字加标点并分段（用本地 ct-punc 模型，免费）。

用法:
  punctuate.py input.txt [--out output.txt]
  punctuate.py input.txt --inplace     # 直接覆盖原文件（会先备份 .raw.txt）

说明：ct-punc 一次处理有长度上限，长文本按段切分后逐段处理再合并。
"""
import argparse
import re
from pathlib import Path

# ct-punc 单次输入建议长度（字符）；过长会截断
MAX_CHARS = 400


def split_chunks(text: str, limit: int = MAX_CHARS):
    """按句子边界/长度切块，尽量不切断语义。"""
    # 先按已有标点切，再按长度硬切
    units = re.split(r"(?<=[。！？!?；;])", text)
    chunks, cur = [], ""
    for u in units:
        if len(cur) + len(u) > limit and cur:
            chunks.append(cur)
            cur = ""
        # 单元本身过长则硬切
        while len(u) > limit:
            if cur:
                chunks.append(cur); cur = ""
            chunks.append(u[:limit]); u = u[limit:]
        cur += u
    if cur:
        chunks.append(cur)
    return [c for c in chunks if c.strip()]


def punctuate(text: str, model) -> str:
    """对文本加标点，输出分段文本（每段一句）。"""
    chunks = split_chunks(text)
    out = []
    for c in chunks:
        res = model.generate(input=c)
        t = res[0].get("text", "").strip() if res else ""
        if t:
            out.append(t)
    # 按句末标点切分成行；合并时去掉重复空白
    lines = []
    for block in out:
        for s in re.split(r"(?<=[。！？!?])", block):
            s = s.strip()
            if s:
                lines.append(s)
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description="给 ASR 文字加标点并分段")
    p.add_argument("txt", help="输入文本文件")
    p.add_argument("--out", help="输出文件（默认 <name>.punct.txt）")
    p.add_argument("--inplace", action="store_true", help="覆盖原文件，原文件备份为 .raw.txt")
    args = p.parse_args()

    path = Path(args.txt)
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"空文件: {path}")

    from funasr import AutoModel
    print("[标点] 加载 ct-punc 模型（本地）...")
    model = AutoModel(model="ct-punc", hub="ms", device="cpu")

    print(f"[标点] 处理 {len(text)} 字...")
    result = punctuate(text, model)

    if args.inplace:
        backup = path.with_suffix(".raw.txt")
        backup.write_text(text, encoding="utf-8")
        path.write_text(result, encoding="utf-8")
        print(f"[标点] 原文件备份: {backup}")
        print(f"[标点] 已覆盖: {path}")
    else:
        out = Path(args.out) if args.out else path.with_suffix(".punct.txt")
        out.write_text(result, encoding="utf-8")
        print(f"[标点] 已保存: {out}")
    print("\n=== 预览（前 10 行）===")
    print("\n".join(result.splitlines()[:10]))


if __name__ == "__main__":
    main()
