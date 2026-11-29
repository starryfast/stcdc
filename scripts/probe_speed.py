# -*- coding: utf-8 -*-
"""优化探测：找到 CPU 上能跑得动的最优配置。

测四件事：
  1. 完整模型 vs 只跑语言塔（visual tower 是否白跑）
  2. fp32 vs bf16 速度
  3. 序列变长的边际成本（外推训练时长）
  4. 反传代价
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = str(ROOT / "models" / "Qwen3.5-2B")


def bench(fn, warmup: int = 1, repeat: int = 1) -> float:
    for _ in range(warmup):
        fn()
    t0 = time.time()
    for _ in range(repeat):
        fn()
    return (time.time() - t0) / repeat


def main() -> int:
    import torch
    from transformers import AutoTokenizer

    import transformers
    model_cls = getattr(transformers, "AutoModelForImageTextToText", None) or getattr(
        transformers, "AutoModelForCausalLM"
    )

    tok = AutoTokenizer.from_pretrained(MODEL_DIR, trust_remote_code=True)
    vocab_keep = 2000  # 用低位 token id，避开特殊 token

    results = []

    for dtype_name in ("float32", "bfloat16"):
        dtype = {"float32": torch.float32, "bfloat16": torch.bfloat16}[dtype_name]
        print(f"\n===== dtype={dtype_name} =====", flush=True)
        model = model_cls.from_pretrained(
            MODEL_DIR, trust_remote_code=True, dtype=dtype,
            low_cpu_mem_usage=True, device_map={"": "cpu"},
        )
        model.eval()

        # 1) 完整模型
        for L in (128, 512, 1024):
            ids = torch.randint(0, vocab_keep, (1, L), dtype=torch.long)
            with torch.no_grad():
                dt = bench(lambda: model(input_ids=ids, use_cache=False), warmup=1, repeat=1)
            print(f"full   L={L:5d}  {dt:7.2f}s  {dt/L*1000:6.1f} ms/tok", flush=True)
            results.append(("full", dtype_name, L, dt))

        # 2) 只跑语言塔
        lm = getattr(model, "model", None)
        lm = getattr(lm, "language_model", None) if lm is not None else None
        if lm is not None:
            for L in (128, 512):
                ids = torch.randint(0, vocab_keep, (1, L), dtype=torch.long)
                with torch.no_grad():
                    dt = bench(lambda: lm(input_ids=ids, use_cache=False), warmup=1, repeat=1)
                print(f"lang   L={L:5d}  {dt:7.2f}s  {dt/L*1000:6.1f} ms/tok", flush=True)
                results.append(("lang", dtype_name, L, dt))

        # 3) 单层成本（判断是否线性）
        layers = None
        for path in ("model.language_model.layers",):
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
        if layers is not None:
            layer0 = layers[0]
            hidden = None
            for L in (128, 512):
                # 找一个 Linear 的 in_features 当 hidden
                for m in layer0.modules():
                    if isinstance(m, torch.nn.Linear):
                        hidden = m.in_features
                        break
                if hidden is None:
                    hidden = 2048
                x = torch.randn(1, L, hidden, dtype=dtype)
                with torch.no_grad():
                    try:
                        dt = bench(lambda: layer0(x), warmup=1, repeat=1)
                        print(f"layer0 L={L:5d}  {dt:7.2f}s  ({L/dt:6.1f} tok/s)", flush=True)
                    except Exception as e:
                        print(f"layer0 失败: {type(e).__name__}: {e}", flush=True)
                        break

        # 4) 反传（L=512，只对 logits 求均值，测梯度链路耗时）
        ids = torch.randint(0, vocab_keep, (1, 512), dtype=torch.long)
        model.train()
        t0 = time.time()
        out = model(input_ids=ids, use_cache=False)
        loss = out.logits.float().mean()
        loss.backward()
        dt = time.time() - t0
        print(f"train  L=512  {dt:7.2f}s (fwd+bwd)", flush=True)
        results.append(("train", dtype_name, 512, dt))

        del model
        import gc
        gc.collect()

    print("\n===== 外推：每样本训练耗时（fwd+bwd，按 L=512 实测比例）=====", flush=True)
    base = [r for r in results if r[0] == "train"]
    for _, d, L, dt in base:
        for target in (768, 1024):
            est = dt * (target / L)
            print(f"  {d} L={target}: 约 {est:.0f}s/样本 → 95 样本 3 epoch = {est*95*3/3600:.1f}h", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
