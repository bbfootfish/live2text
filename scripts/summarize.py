# -*- coding: utf-8 -*-
"""用 OpenAI 兼容的大模型 API 对全文做 3-5 句摘要。

配置走环境变量（见 config.py）：LLM_BASE_URL / LLM_API_KEY / LLM_MODEL。
经验要点：
  - thinking 模型会吃光 max_tokens 导致正文为空 -> max_tokens 给足并兼容 reasoning 回退；
  - 内网服务常被本机 HTTP_PROXY 劫持 -> 用空 ProxyHandler 绕过；
  - base_url 可能已含 /v1，拼接时避免重复。
"""
import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

from config import (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL,
                    LLM_MAX_TOKENS, LLM_TIMEOUT, SUMMARY_PROMPT)


def call_llm(text, model, max_tokens, prompt, timeout):
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        os.environ.pop(k, None)
    os.environ["NO_PROXY"] = "*"
    base = LLM_BASE_URL.rstrip("/")
    url = base + "/chat/completions" if base.endswith("/v1") else base + "/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt + text}],
        "max_tokens": max_tokens,
        "stream": False,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {LLM_API_KEY}"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def extract_answer(resp):
    try:
        msg = resp["choices"][0]["message"]
    except (KeyError, IndexError):
        sys.exit(f"响应格式异常: {json.dumps(resp, ensure_ascii=False)[:500]}")
    content = (msg.get("content") or "").strip()
    if content:
        return content
    reasoning = (msg.get("reasoning") or "").strip()
    if reasoning:
        print("[警告] 正文为空，只拿到 thinking，请增大 max_tokens。", file=sys.stderr)
        return "[思考过程摘录]\n" + reasoning
    sys.exit("模型返回空内容")


def summarize(args):
    text = Path(args.txt).read_text(encoding="utf-8").strip()
    if not text:
        sys.exit("文本文件为空")
    print(f"[摘要] {len(text)} 字，模型 {args.model}，端点 {LLM_BASE_URL}")
    resp = call_llm(text, args.model, args.max_tokens, args.prompt, args.timeout)
    answer = extract_answer(resp)
    out = Path(args.out) if args.out else Path(args.txt).with_suffix(".summary.md")
    md = (f"# 直播摘要\n\n- 全文长度: {len(text)} 字\n- 模型: `{args.model}`\n"
          f"- token 用量: {resp.get('usage', {}).get('total_tokens', '?')}\n\n## 摘要\n\n{answer}\n")
    out.write_text(md, encoding="utf-8")
    print(f"\n{'='*60}\n{answer}\n{'='*60}\n")
    print(f"[摘要] 已保存: {out}")


def main():
    p = argparse.ArgumentParser(description="大模型生成 3-5 句摘要")
    p.add_argument("txt")
    p.add_argument("--model", default=LLM_MODEL)
    p.add_argument("--max-tokens", type=int, default=LLM_MAX_TOKENS)
    p.add_argument("--timeout", type=int, default=LLM_TIMEOUT)
    p.add_argument("--prompt", default=SUMMARY_PROMPT)
    p.add_argument("--out")
    summarize(p.parse_args())


if __name__ == "__main__":
    main()
