#!/bin/bash
# 录制后处理：本地文件或直播录 N 秒 -> 转录 -> 摘要（不做实时滚动）
# 用法: ./run.sh --file audio.wav [--name NAME] [--skip-summary]
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$SCRIPT_DIR/../.venv/bin/python"
[ -x "$PY" ] || PY="$SCRIPT_DIR/../../.venv-funasr/bin/python"
FILE=""; URL=""; SOURCE="youtube"; SECONDS=0; NAME=""; SKIP_SUMMARY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --file) FILE="$2"; shift 2;;
    --url) URL="$2"; shift 2;;
    --source) SOURCE="$2"; shift 2;;
    --seconds) SECONDS="$2"; shift 2;;
    --name) NAME="$2"; shift 2;;
    --skip-summary) SKIP_SUMMARY=1; shift;;
    -h|--help) echo "用法: $0 --file audio.wav 或 --url URL --source youtube|streamlink [--seconds N]"; exit 0;;
    *) echo "未知参数: $1"; exit 1;;
  esac
done
[ -z "$FILE" ] && [ -z "$URL" ] && { echo "请指定 --file 或 --url"; exit 1; }

cd "$SCRIPT_DIR"
OUT="$SCRIPT_DIR/../output"; mkdir -p "$OUT"
NAME="${NAME:-live_$(date +%Y%m%d_%H%M%S)}"
WAV="$OUT/${NAME}.wav"

if [ -n "$FILE" ]; then
  echo "[1/3] 使用本地文件: $FILE"
  if [[ "$FILE" == *.wav ]]; then cp "$FILE" "$WAV";
  else ffmpeg -hide_banner -loglevel error -y -i "$FILE" -ar 16000 -ac 1 -c:a pcm_s16le "$WAV"; fi
else
  echo "[1/3] 录制直播..."
  "$PY" capture.py --source "$SOURCE" --url "$URL" --seconds "$SECONDS" --out "$WAV"
fi
echo "[2/3] 全量转录..."
"$PY" transcribe.py full "$WAV" --out "$OUT/${NAME}.txt"
if [ "$SKIP_SUMMARY" -eq 0 ]; then
  echo "[3/3] LLM 摘要..."
  "$PY" summarize.py "$OUT/${NAME}.txt" --out "$OUT/${NAME}.summary.md"
fi
echo "完成，产物在 $OUT"
