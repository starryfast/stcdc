# -*- coding: utf-8 -*-
"""分步诊断：定位到底慢在加载、前向，还是某一类层。"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = str(ROOT / "models" / "Qwen3.5-2B")


def t() -> float:
    return time.time()


def main() -> int:
    import torch

    print(f"torch {torch.__version__} threads={torch.get_num_threads()}", flush=True)

    from transformers import AutoConfig, AutoTokenizer

    print("--- config ---", flush=True)
    cfg = AutoConfig.from_pretrained(MODEL_DIR, trust_remote_code=True)
    print(f"type={cfg.model_type} arch={cfg.architectures}", flush=True)

    print("--- tokenizer ---", flush=True)
    tok = AutoTokenizer.from_pretrained(MODEL_DIR, trust_remote_code=True)
    print(f"vocab={len(tok)}", flush=True)

    dtype_name = os.environ.get("PROBE_DTYPE", "float32")
    dtype = {"float32": torch.float32, "bfloat16": torch.bfloat16}[dtype_name]
    print(f"--- load model dtype={dtype_name} ---", flush=True)

    import transformers
    model_cls = getattr(transformers, "AutoModelForImageTextToText", None) or getattr(
        transformers, "AutoModelForCausalLM"
    )
    t0 = t()
    model = model_cls.from_pretrained(
        MODEL_DIR, trust_remote_code=True, dtype=dtype,
        low_cpu_mem_usage=True, device_map={"": "cpu"},
    )
    print(f"load done in {t()-t0:.1f}s", flush=True)
    model.eval()

    # 参数分布
    text = getattr(model, "model", None)
    print(f"top module: {type(model).__name__}", flush=True)
    if text is not None:
        for n, c in list(text.named_children())[:8]:
            np = sum(p.numel() for p in c.parameters())
            print(f"  model.{n:24s} {type(c).__name__:34s} {np/1e6:8.2f}M", flush=True)

    # 短序列前向，逐档加长
    for L in (8, 32, 128):
        ids = torch.randint(0, 1000, (1, L), dtype=torch.long)
        t0 = t()
        with torch.no_grad():
            out = model(input_ids=ids, use_cache=False)
        dt = t() - t0
        print(f"forward L={L:4d}  {dt:8.2f}s  ({dt/L*1000:.0f} ms/token)  logits={tuple(out.logits.shape)}", flush=True)

    # 单层测试：找出哪类层慢
    print("--- per-layer probe ---", flush=True)
    layers = None
    for path in ("model.layers", "model.language_model.layers", "model.model.layers"):
        obj = model
        ok = True
        for part in path.split("."):
            if hasattr(obj, part):
                obj = getattr(obj, part)
            else:
                ok = False
                break
        if ok and hasattr(obj, "__len__"):
            layers = obj
            print(f"layers at {path}: {len(obj)}", flush=True)
            break
    if layers is not None:
        print(f"layer0 type={type(layers[0]).__name__}", flush=True)
        for n, c in layers[0].named_children():
            np = sum(p.numel() for p in c.parameters())
            print(f"  {n:16s} {type(c).__name__:30s} {np/1e6:7.2f}M", flush=True)

    print("--- done ---", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
