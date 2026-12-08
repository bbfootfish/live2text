# -*- coding: utf-8 -*-
"""全局配置。所有与个人或环境相关的参数都通过环境变量提供，仓库内不含任何真实地址。

环境变量：
  LLM_BASE_URL   OpenAI 兼容端点的 base URL，例如 https://your-llm.example.com/v1
  LLM_API_KEY    API key（本地服务可留空或任意值）
  LLM_MODEL      模型名
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
MODEL_CACHE = ROOT / ".model_cache"

# ---------- 采集 / 转录 ----------
SAMPLE_RATE = 16000
CHANNELS = 1
STREAM_CHUNK_SEC = 6          # 流式输出粒度（秒）

# FunASR 模型（均为公开开源模型名）
STREAM_MODEL = "paraformer-zh-streaming"
FULL_MODEL = "paraformer-zh"
VAD_MODEL = "fsmn-vad"
PUNC_MODEL = "ct-punc"
DEVICE = "mps"                # Apple Silicon 用 mps；其他平台改 cpu/cuda

HOTWORDS = ""                 # 专有名词热词，空格分隔

# yt-dlp 通用参数
VENV_BIN = ROOT.parent / ".venv-funasr" / "bin"
YTDLP = str(VENV_BIN / "yt-dlp") if (VENV_BIN / "yt-dlp").exists() else "yt-dlp"
YTDLP_ARGS = ["--no-update", "--remote-components", "ejs:github"]
# YouTube 反爬需要 cookies：用 --cookies cookies.txt（文件不入库）；也可改 --cookies-from-browser chrome
YTDLP_COOKIES = []

# ---------- LLM 摘要（全部来自环境变量） ----------
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://your-llm.example.com/v1")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "local")
LLM_MODEL = os.environ.get("LLM_MODEL", "your-model-name")
LLM_MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "8192"))
LLM_TIMEOUT = int(os.environ.get("LLM_TIMEOUT", "600"))

SUMMARY_PROMPT = """你是一位专业的会议纪要助手。下面是一段在线直播/讲座的全文转录（已带标点和时间戳，可能有少量识别错误）。请用 3-5 句话中文总结核心内容。

要求：
1. 直接给结论，不要套话；
2. 覆盖主要主题和关键观点；
3. 有明确的结论、建议或待办要点出来；
4. 只输出摘要本身。

转录全文：
"""
