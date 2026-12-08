# live2text — 免费直播实时转录 + 大模型总结

把在线直播音频**边播边转成文字**（准实时，中文优先），直播结束后用大模型做**全文摘要**。全程免费：转录在本地跑开源模型，总结可接任意 OpenAI 兼容的 LLM 端点（自建/云免费额度均可）。

> 这是一份**经验固化**：把一次 85 分钟真实直播转录实践中踩过的坑、验证过的参数、取舍理由，整理成可复用的脚本和文档。

## 方案总览

| 环节 | 工具 | 费用 | 说明 |
|---|---|---|---|
| 拉直播音频 | `yt-dlp` / `streamlink` + `ffmpeg` | 开源免费 | YouTube / B站 / Twitch / 通用 m3u8 |
| 准实时转录 | FunASR `paraformer-zh-streaming` | 开源免费 | Apple Silicon 走 Metal(MPS)，边播边出字 |
| 全量修正 | `paraformer-zh` + `fsmn-vad` + `ct-punc` | 开源免费 | VAD 分段 + 标点 + 时间戳，覆盖粗糙流式结果 |
| 文字标点 | `ct-punc` | 开源免费 | 给无标点的实时流补标点、按句分段 |
| 全文摘要 | 任意 OpenAI 兼容 LLM（环境变量配置） | 自建/免费额度 | 3–5 句摘要 |

**为什么 FunASR 而不是 Whisper**：中文场景 paraformer 系列字错率明显更低，且原生支持流式分块、VAD 分段、CT-Transformer 标点——正好匹配「中文、要标点时间戳」的需求。

## 实测数据（Apple M5 / 16GB，85 分钟直播）

- 流式转录 RTF ≈ 0.05–0.15（比实时快 7–20 倍）
- 全量转录 RTF ≈ 0.02–0.11（85 分钟音频几分钟跑完）
- 延迟：分片 20 秒 + 推理，滚动文字滞后约 20–40 秒
- 25,000 字全文摘要：LLM 一次吃下（模型需 ≥ 32K 上下文）

## 安装

```bash
# 1. 系统工具
# macOS:
brew install ffmpeg yt-dlp streamlink deno
# Linux:
sudo apt install ffmpeg && pip install -U yt-dlp streamlink

# 2. Python 环境
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

模型在首次运行时从 ModelScope 自动下载，缓存在 `.model_cache/`（不入库）。

## 配置

### LLM 摘要端点（环境变量）

```bash
export LLM_BASE_URL="https://your-llm.example.com/v1"   # OpenAI 兼容 base URL
export LLM_API_KEY="your-key"                            # 本地服务可任意值
export LLM_MODEL="your-model-name"                       # 建议 ≥32K 上下文
```

### YouTube cookies（反爬）

YouTube 直播拉流常要求登录态。两种方式二选一：

```bash
# 方式 A：导出 cookies 文件（推荐，不入库）
yt-dlp --cookies-from-browser chrome --cookies cookies.txt https://www.youtube.com
# 然后在 config.py 设 YTDLP_COOKIES = ["--cookies", "cookies.txt"]

# 方式 B：直接从浏览器读（脚本默认关闭，按需开启）
# config.py 设 YTDLP_COOKIES = ["--cookies-from-browser", "chrome"]
```

## 使用

### 场景 A：边播边转录（直播中就能看文字）

```bash
cd scripts
./run_live.sh --source youtube --url 'https://www.youtube.com/watch?v=...' --name tonight
```
另一个终端盯文字：
```bash
tail -f ../output/tonight.live.txt
```
或启动浏览器监看页（默认显示标点分段版，可切原始版）：
```bash
python watch.py tonight --port 8899
# 打开 http://127.0.0.1:8899
```

直播结束后收尾：
```bash
./finish.sh tonight
```

### 场景 B：本地音频 / 录一段直播后处理

```bash
./run.sh --file ../audio.wav --name demo
# 或录 60 秒直播：./run.sh --source youtube --url URL --seconds 60 --name demo
```

### 产出文件

| 文件 | 内容 |
|---|---|
| `NAME.live.txt` / `.live.srt` | 准实时滚动文字（粗糙、无标点） |
| `NAME.live.punct.txt` | 滚动文字的标点分段版 |
| `NAME.txt` | 全量修正全文（带标点） |
| `NAME.srt` | 带时间戳字幕 |
| `NAME.json` | 句子级时间戳 + 模型信息 |
| `NAME.summary.md` | LLM 摘要 |

## 关键经验（踩坑记录）

以下是实践中真实遇到的问题和解法，值得单独说明：

1. **不要让 yt-dlp 把音频写进管道再猜容器**：mp4/mpegts 走管道时 ffmpeg 探测不可靠，会采到噪音。正确做法是 `yt-dlp -g` 取音频直链，交给 ffmpeg 原生读 HLS。

2. **ffmpeg 每路输出都要单独指定音频参数**：双输出（分片 + 完整 wav）时，`-ar/-ac/-c:a` 写在输入后只对第一路生效，第二路会回退到源采样率（44.1k 立体声）。每路都要写一遍。

3. **不用 tee muxer 做 segment + wav 双输出**：部分 ffmpeg 版本会报 `Output file does not contain any stream`。改用两个独立输出参数。

4. **分片转录存在竞争条件**：转录进程可能读到 ffmpeg 还没写完的分片，报 `Format not recognised`。解法：读失败重试（等 1 秒），成功后才标记为已处理。

5. **YouTube 反爬**：直播拉流常报 `Sign in to confirm you're not a bot`。需要登录 cookies。直链获取还要加重试（偶发 `SSL UNEXPECTED_EOF` / `No video formats found`）。

6. **本机代理劫持内网 LLM 请求**：`HTTP_PROXY` 会把内网地址也代理掉。用空 `ProxyHandler({})` 的 opener 绕过，或 `--noproxy '*'`。

7. **base_url 重复拼 `/v1`**：配置里 base 已含 `/v1` 时再拼一次会 404。拼接时判断结尾。

8. **thinking 模型吃掉 token 预算**：`max_tokens` 太小时正文为空、只剩 reasoning。`max_tokens` 给足（≥8192），并兼容从 `reasoning` 字段回退。

9. **实时文字与最终文字分离**：流式输出追求低延迟所以粗糙；结束后一定用全量模型重跑一遍覆盖，再送 LLM 摘要。这是质量与实时性的正确取舍。

## 目录结构

```
live2text/
├── README.md
├── requirements.txt
├── .gitignore          # 排除模型/产物/cookies
└── scripts/
    ├── config.py       # 全部配置走环境变量，无真实地址
    ├── capture.py      # 直播采集 -> 16k wav
    ├── transcribe.py   # FunASR 流式/全量转录
    ├── punctuate.py    # 给文字加标点分段
    ├── summarize.py    # LLM 摘要
    ├── live.py         # 分片 + 流式（被 run_live.sh 调用）
    ├── watch.py        # 浏览器监看页
    ├── run_live.sh     # 边播边转录主控
    ├── run.sh          # 录制后处理主控
    └── finish.sh       # 直播结束收尾
```

## 许可

MIT。模型权重各遵守其自身许可（FunASR/ModelScope 公开模型）。
