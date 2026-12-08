# -*- coding: utf-8 -*-
"""实时转录监看服务：浏览器打开 http://127.0.0.1:8899 自动刷新。

默认显示「标点分段版」（本地 ct-punc 增量处理），可切换到「原始版」。
用法:
  .venv-funasr/bin/python live2text/scripts/watch.py zgdsh_live2 --port 8899
按 Ctrl-C 停止本服务（不影响转录）。
"""
import argparse
import http.server
import threading
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "output"

HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>直播实时转录监看</title>
<style>
 body{font-family:-apple-system,"PingFang SC",sans-serif;max-width:900px;margin:24px auto;padding:0 16px;background:#fafafa;color:#222}
 h1{font-size:20px} .meta{color:#888;font-size:13px;margin-bottom:10px}
 .tabs button{padding:6px 14px;margin-right:6px;border:1px solid #ccc;background:#fff;border-radius:6px;cursor:pointer;font-size:14px}
 .tabs button.on{background:#2c8ef0;color:#fff;border-color:#2c8ef0}
 #box{background:#fff;border:1px solid #ddd;border-radius:8px;padding:16px;line-height:1.9;font-size:16px;white-space:pre-wrap;min-height:300px;max-height:70vh;overflow:auto}
 .dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#2ecc71;animation:pulse 1.5s infinite}
 @keyframes pulse{50%{opacity:.3}}
</style></head><body>
<h1><span class="dot"></span> 直播实时转录监看</h1>
<div class="meta">每 3 秒自动刷新 · __NAME__ · <span id="clock"></span></div>
<div class="tabs">
 <button id="b-punct" class="on" onclick="setMode('punct')">标点分段版</button>
 <button id="b-raw" onclick="setMode('raw')">原始版</button>
</div>
<div id="box">加载中...</div>
<script>
let mode='punct';
function setMode(m){mode=m;
  document.getElementById('b-punct').className=(m==='punct'?'on':'');
  document.getElementById('b-raw').className=(m==='raw'?'on':'');
  refresh();
}
async function refresh(){
  try{
    const r=await fetch('/text?mode='+mode, {cache:'no-store'});
    const t=await r.text();
    const box=document.getElementById('box');
    if(t!==box.textContent){ box.textContent=t; box.scrollTop=box.scrollHeight; }
  }catch(e){ document.getElementById('box').textContent='读取失败: '+e; }
  document.getElementById('clock').textContent=new Date().toLocaleTimeString('zh-CN');
}
setInterval(refresh,3000); refresh();
</script></body></html>"""


class PunctState:
    """增量标点：原文按行增长，只处理新增行，结果缓存并写回 .punct.txt。"""

    def __init__(self, live_txt: Path, punct_txt: Path):
        self.live_txt = live_txt
        self.punct_txt = punct_txt
        self.model = None
        self.processed_lines = 0
        self.buffer = ""
        self.lock = threading.Lock()

    def _ensure_model(self):
        if self.model is None:
            from funasr import AutoModel
            print("[监看] 加载 ct-punc 标点模型（常驻）...", flush=True)
            self.model = AutoModel(model="ct-punc", hub="ms", device="cpu")
            print("[监看] 标点模型就绪", flush=True)

    def refresh(self) -> str:
        with self.lock:
            if not self.live_txt.exists():
                return "(尚无转录内容)"
            lines = self.live_txt.read_text(encoding="utf-8").splitlines()
            if len(lines) > self.processed_lines:
                self._ensure_model()
                from punctuate import punctuate as do_punct
                new_text = "".join(lines[self.processed_lines:])
                if new_text.strip():
                    seg = do_punct(new_text, self.model)
                    if seg:
                        self.buffer += ("\n" if self.buffer else "") + seg
                    self.punct_txt.write_text(self.buffer, encoding="utf-8")
                self.processed_lines = len(lines)
            return self.buffer if self.buffer else "(标点处理中...)"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name", nargs="?", default="zgdsh_live2", help="run_live.sh 的 --name")
    p.add_argument("--port", type=int, default=8899)
    args = p.parse_args()

    live_txt = OUT / f"{args.name}.live.txt"
    punct_txt = OUT / f"{args.name}.live.punct.txt"
    state = PunctState(live_txt, punct_txt)

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/text"):
                mode = "raw"
                if "mode=punct" in self.path:
                    mode = "punct"
                if mode == "raw":
                    body = live_txt.read_text(encoding="utf-8").encode("utf-8") if live_txt.exists() else "(尚无内容)".encode("utf-8")
                else:
                    try:
                        body = state.refresh().encode("utf-8")
                    except Exception as e:
                        body = f"(标点处理失败: {e})".encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            else:
                body = HTML.replace("__NAME__", args.name).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)

        def log_message(self, *a):
            pass

    print(f"[监看] 浏览器访问: http://127.0.0.1:{args.port}")
    print(f"[监看] 标点版: {punct_txt} / 原始版: {live_txt}")
    print("[监看] 默认标点分段版，可切换原始版。Ctrl-C 停止本服务。")
    http.server.HTTPServer(("127.0.0.1", args.port), H).serve_forever()


if __name__ == "__main__":
    main()
