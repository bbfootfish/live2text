#!/bin/bash
# 真·边播边转录：两个进程并行——录制分片 + 轮询转录。
# 用法: ./run_live.sh --source youtube --url URL [--seconds N] [--name NAME]
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$SCRIPT_DIR/../.venv/bin/python"
[ -x "$PY" ] || PY="$SCRIPT_DIR/../../.venv-funasr/bin/python"

SOURCE="streamlink"; URL=""; SECONDS=0; NAME="live_$(date +%Y%m%d_%H%M%S)"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --source) SOURCE="$2"; shift 2;;
    --url) URL="$2"; shift 2;;
    --seconds) SECONDS="$2"; shift 2;;
    --name) NAME="$2"; shift 2;;
    -h|--help) echo "用法: $0 --source youtube|streamlink --url URL [--seconds N] [--name NAME]"; exit 0;;
    *) echo "未知参数: $1"; exit 1;;
  esac
done
[ -z "$URL" ] && { echo "请指定 --url"; exit 1; }
[ ! -x "$PY" ] && { echo "找不到 Python 环境 $PY"; exit 1; }

cd "$SCRIPT_DIR"
OUT="$SCRIPT_DIR/../output"; mkdir -p "$OUT"
SLICE_DIR="$OUT/${NAME}_slices"; RESULT="$OUT/${NAME}.live.txt"; FULL_WAV="$OUT/${NAME}.wav"

echo "=== live2text 实时模式 ==="
echo "源: $SOURCE $URL"
echo "滚动文字: $RESULT （按 Ctrl-C 停止录制）"

"$PY" -c "
import sys; sys.path.insert(0, '$SCRIPT_DIR')
from live import record_slices
from pathlib import Path
d = Path('$SLICE_DIR')
record_slices('$URL', '$SOURCE', d, $SECONDS, Path('$FULL_WAV'))
(d/'DONE').write_text('done')
" & REC_PID=$!

"$PY" -c "
import sys; sys.path.insert(0, '$SCRIPT_DIR')
from live import transcribe_slices
from pathlib import Path
transcribe_slices(Path('$SLICE_DIR'), Path('$RESULT'), Path('${RESULT%.txt}.srt'))
" & TR_PID=$!

trap 'kill $REC_PID $TR_PID 2>/dev/null || true' INT TERM
wait $REC_PID || true
echo "[完成] 录制结束，等待转录收尾..."
wait $TR_PID || true
echo "=== 滚动文字: $RESULT ==="
echo "=== 完整录音: $FULL_WAV ==="
echo "直播结束后: ./finish.sh $NAME"
