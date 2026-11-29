"""CDC-AI 在线推理服务：Gradio 界面 + OpenAI 兼容 API。

部署在 ModelScope 创空间（免费 CPU 2 核 16 GB）。
同一个进程同时提供：
    GET  /v1/models               列出模型
    POST /v1/chat/completions     OpenAI 兼容对话接口（支持 stream）
    POST /api/generate            简化接口，只要 prompt 和 max_tokens
    GET  /healthz                 健康检查
    /                             Gradio 网页界面

推理后端优先级：
    1. llama.cpp（GGUF 文件存在时）—— CPU 上快 5~20 倍，推荐
    2. transformers（兜底）—— 一定能跑，但 CPU 上很慢
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Iterator

import gradio as gr

# ---------------------------------------------------------------- 配置

MODEL_DIR = Path(os.environ.get("CDC_MODEL_DIR", "CDCAI-Qwen3.5-2B-v1"))
GGUF_PATH = Path(os.environ.get("CDC_GGUF", "cdcai-q4_k_m.gguf"))
N_THREADS = int(os.environ.get("CDC_THREADS", "4"))
N_CTX = int(os.environ.get("CDC_CTX", "4096"))
MODEL_ID = os.environ.get("CDC_MODEL_ID", "cdcai-qwen3.5-2b-v1")

SYSTEM_PROMPT = (
    "你是 CDC-AI，Code data creation 团队训练的助手，"
    "擅长 C++ 测试数据生成、算法题分析、Windows 工程问题排查。"
    "回答要具体，给可执行的步骤或代码，不要空泛。"
)

# ---------------------------------------------------------------- 后端

_lock = threading.Lock()
_llm = None          # llama.cpp 实例
_hf = None           # transformers 实例
_tok = None
_backend = "unknown"


def load_backend() -> str:
    """按优先级加载推理后端，返回实际使用的后端名。"""
    global _llm, _hf, _tok, _backend

    if GGUF_PATH.exists():
        try:
            from llama_cpp import Llama

            print(f"[backend] 加载 GGUF {GGUF_PATH} ({GGUF_PATH.stat().st_size/1024/1024:.1f} MB)")
            _llm = Llama(
                model_path=str(GGUF_PATH),
                n_ctx=N_CTX,
                n_threads=N_THREADS,
                n_batch=256,
                verbose=False,
            )
            _backend = "llama.cpp"
            print(f"[backend] llama.cpp 就绪，{N_THREADS} 线程，上下文 {N_CTX}")
            return _backend
        except Exception as e:  # noqa: BLE001
            print(f"[backend] llama.cpp 不可用：{type(e).__name__}: {e}")

    # 兜底：transformers。CPU 上慢，但保证能出结果。
    import torch
    import transformers

    print(f"[backend] 回退 transformers，加载 {MODEL_DIR}")
    torch.set_num_threads(N_THREADS)
    cls = None
    for name in ("AutoModelForImageTextToText", "AutoModelForCausalLM", "AutoModel"):
        if hasattr(transformers, name):
            cls = getattr(transformers, name)
            break
    _hf = cls.from_pretrained(
        str(MODEL_DIR), trust_remote_code=True, dtype=torch.bfloat16,
        low_cpu_mem_usage=True, device_map={"": "cpu"},
    )
    _hf.eval()
    _tok = transformers.AutoTokenizer.from_pretrained(str(MODEL_DIR), trust_remote_code=True)
    _backend = "transformers"
    print("[backend] transformers 就绪（速度较慢）")
    return _backend


def build_messages(messages: list[dict]) -> list[dict]:
    """没有 system 时补一条，让模型知道自己的身份。"""
    if not messages or messages[0].get("role") != "system":
        return [{"role": "system", "content": SYSTEM_PROMPT}, *messages]
    return messages


def generate(messages: list[dict], max_tokens: int = 256,
             temperature: float = 0.7, top_p: float = 0.95) -> str:
    msgs = build_messages(messages)

    with _lock:
        if _backend == "llama.cpp":
            out = _llm.create_chat_completion(
                messages=msgs,
                max_tokens=max_tokens,
                temperature=temperature,
                top_p=top_p,
            )
            return out["choices"][0]["message"]["content"].strip()

        # transformers 路径
        import torch

        text = _tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        ids = _tok(text, return_tensors="pt").input_ids
        with torch.no_grad():
            out = _hf.generate(
                ids,
                max_new_tokens=max_tokens,
                do_sample=temperature > 0,
                temperature=max(temperature, 1e-5),
                top_p=top_p,
                pad_token_id=_tok.eos_token_id,
            )
        return _tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True).strip()


def generate_stream(messages: list[dict], max_tokens: int = 256,
                    temperature: float = 0.7, top_p: float = 0.95) -> Iterator[str]:
    msgs = build_messages(messages)

    if _backend == "llama.cpp":
        with _lock:
            for chunk in _llm.create_chat_completion(
                messages=msgs, max_tokens=max_tokens,
                temperature=temperature, top_p=top_p, stream=True,
            ):
                delta = chunk["choices"][0].get("delta", {})
                piece = delta.get("content")
                if piece:
                    yield piece
        return

    # transformers 不支持简单流式，整段生成后按字符吐
    text = generate(msgs, max_tokens, temperature, top_p)
    for i in range(0, len(text), 4):
        yield text[i:i + 4]
        time.sleep(0.01)


# ---------------------------------------------------------------- HTTP 接口

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import StreamingResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402


class ChatRequest(BaseModel):
    model: str | None = None
    messages: list[dict[str, Any]]
    max_tokens: int = 256
    temperature: float = 0.7
    top_p: float = 0.95
    stream: bool = False


class GenRequest(BaseModel):
    prompt: str
    max_tokens: int = 256
    temperature: float = 0.7


def attach_api(demo: gr.Blocks) -> FastAPI:
    """把 OpenAI 兼容路由挂到 Gradio 底层的 FastAPI 上。"""
    app: FastAPI = demo.app

    @app.get("/healthz")
    def healthz():
        return {
            "status": "ok",
            "backend": _backend,
            "model_dir": str(MODEL_DIR),
            "gguf": GGUF_PATH.exists(),
        }

    @app.get("/v1/models")
    def list_models():
        return {
            "object": "list",
            "data": [{
                "id": MODEL_ID,
                "object": "model",
                "created": int(time.time()),
                "owned_by": "code-data-creation",
            }],
        }

    @app.post("/v1/chat/completions")
    def chat_completions(req: ChatRequest):
        if not req.messages:
            raise HTTPException(status_code=400, detail="messages 不能为空")

        if req.stream:
            def sse() -> Iterator[str]:
                for piece in generate_stream(
                    req.messages, req.max_tokens, req.temperature, req.top_p
                ):
                    payload = {
                        "id": "chatcmpl-cdcai",
                        "object": "chat.completion.chunk",
                        "created": int(time.time()),
                        "model": MODEL_ID,
                        "choices": [{"index": 0, "delta": {"content": piece},
                                     "finish_reason": None}],
                    }
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                done = {
                    "id": "chatcmpl-cdcai",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": MODEL_ID,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                }
                yield f"data: {json.dumps(done, ensure_ascii=False)}\n\n"
                yield "data: [DONE]\n\n"

            return StreamingResponse(sse(), media_type="text/event-stream")

        content = generate(req.messages, req.max_tokens, req.temperature, req.top_p)
        return {
            "id": "chatcmpl-cdcai",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": MODEL_ID,
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }

    @app.post("/api/generate")
    def simple_generate(req: GenRequest):
        text = generate(
            [{"role": "user", "content": req.prompt}],
            req.max_tokens, req.temperature, 0.95,
        )
        return {"output": text, "backend": _backend}

    return app


# ---------------------------------------------------------------- Gradio 界面

def ui_chat(message: str, history: list, max_tokens: int, temperature: float):
    if not message.strip():
        return "", history
    msgs = []
    for turn in history:
        if isinstance(turn, dict):
            msgs.append({"role": turn["role"], "content": turn["content"]})
        else:
            user_msg, bot_msg = turn[0], turn[1]
            msgs.append({"role": "user", "content": user_msg})
            if bot_msg:
                msgs.append({"role": "assistant", "content": bot_msg})
    msgs.append({"role": "user", "content": message})

    history = history + [(message, "")]
    acc = ""
    for piece in generate_stream(msgs, int(max_tokens), temperature, 0.95):
        acc += piece
        history[-1] = (message, acc)
        yield "", history
    return "", history


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="CDC-AI") as demo:
        gr.Markdown(
            f"""
# CDC-AI · Qwen3.5-2B QLoRA
CDC 团队训练的测试数据生成与题目分析助手。后端：`{_backend}`

**API 用法**：`POST /v1/chat/completions`（OpenAI 兼容），
模型名 `{MODEL_ID}`，详见页面底部。
            """
        )
        chatbot = gr.Chatbot(height=460, label="对话")
        with gr.Row():
            msg = gr.Textbox(placeholder="问点什么，比如：怎么造数据卡掉 O(n^2) 的暴力？",
                             scale=6, label="")
            send = gr.Button("发送", variant="primary", scale=1)
        with gr.Row():
            max_tokens = gr.Slider(32, 1024, value=256, step=32, label="最大生成长度")
            temperature = gr.Slider(0.0, 1.5, value=0.7, step=0.1, label="温度")

        gr.Examples(
            examples=[
                ["怎么造数据卡掉 O(n^2) 的暴力？"],
                ["Inno Setup 卸载卡在 42% 一般是什么原因？"],
                ["QLoRA 训练 loss 不下降，按什么顺序排查？"],
                ["写一个生成随机树的 C++ 代码，n 个点，深度不超过 k"],
            ],
            inputs=msg,
        )

        send.click(ui_chat, [msg, chatbot, max_tokens, temperature], [msg, chatbot])
        msg.submit(ui_chat, [msg, chatbot, max_tokens, temperature], [msg, chatbot])

        gr.Markdown(
            f"""
---
### API

```bash
curl -X POST http://127.0.0.1:7860/v1/chat/completions \\
  -H "Content-Type: application/json" \\
  -d '{{
    "model": "{MODEL_ID}",
    "messages": [{{"role": "user", "content": "怎么造数据卡掉暴力？"}}],
    "max_tokens": 256
  }}'
```

Python（OpenAI SDK 直接用）：

```python
from openai import OpenAI
client = OpenAI(base_url="http://127.0.0.1:7860/v1", api_key="not-needed")
r = client.chat.completions.create(
    model="{MODEL_ID}",
    messages=[{{"role": "user", "content": "怎么造数据卡掉暴力？"}}],
)
print(r.choices[0].message.content)
```
            """
        )
    return demo


# ---------------------------------------------------------------- 启动

if __name__ == "__main__":
    load_backend()
    demo = build_ui()
    app = attach_api(demo)
    demo.queue(max_size=16).launch(
        server_name="0.0.0.0",
        server_port=int(os.environ.get("PORT", "7860")),
        show_api=False,
    )
