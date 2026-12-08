#!/bin/bash
# 直播结束后收尾：全量修正 + 标点 + LLM 摘要
# 用法: ./finish.sh NAME
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$SCRIPT_DIR/../.venv/bin/python"
[ -x "$PY" ] || PY="$SCRIPT_DIR/../../.venv-funasr/bin/python"
NAME="${1:?用法: ./finish.sh NAME}"
OUT="$SCRIPT_DIR/../output"; WAV="$OUT/${NAME}.wav"
[ -f "$WAV" ] || { echo "找不到 $WAV"; exit 1; }

echo "[收尾] 全量修正 + 标点 + 时间戳 ..."
"$PY" "$SCRIPT_DIR/transcribe.py" full "$WAV" --out "$OUT/${NAME}.txt"

if [ -f "$OUT/${NAME}.live.txt" ]; then
  echo "[收尾] 给滚动文字补标点分段 ..."
  "$PY" "$SCRIPT_DIR/punctuate.py" "$OUT/${NAME}.live.txt" --out "$OUT/${NAME}.live.punct.txt" 2>/dev/null || true
fi

echo "[收尾] LLM 摘要（需配置 LLM_BASE_URL / LLM_MODEL 环境变量）..."
"$PY" "$SCRIPT_DIR/summarize.py" "$OUT/${NAME}.txt" --out "$OUT/${NAME}.summary.md"

echo "[收尾] 完成:"
echo "  全文:       $OUT/${NAME}.txt"
echo "  字幕:       $OUT/${NAME}.srt"
echo "  滚动标点稿: $OUT/${NAME}.live.punct.txt"
echo "  摘要:       $OUT/${NAME}.summary.md"
