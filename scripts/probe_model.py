# -*- coding: utf-8 -*-
"""探针：确认 Qwen3.5-2B 在当前机器上能否加载、能否前向、速度多少。

不做训练，只回答四个问题：
  1. transformers 认不认 qwen3_5 架构
  2. 有哪些 Linear / Conv1d 层（决定 QLoRA 的 target_modules）
  3. 4bit 量化在这台机器上是否可用
  4. 一次前向要多久（决定训练可行性）
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "models" / "Qwen3.5-2B"


def sec(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(MODEL_DIR))
    ap.add_argument("--load", action="store_true", help="真的加载权重（耗时耗内存）")
    ap.add_argument("--dtype", default="float32", choices=["float32", "bfloat16", "float16"])
    ap.add_argument("--quant", default="none", choices=["none", "4bit"])
    ap.add_argument("--forward", action="store_true", help="跑一次前向测速")
    args = ap.parse_args()

    import torch
    import transformers
    from transformers import AutoConfig, AutoTokenizer

    sec("环境")
    print(f"python       {sys.version.split()[0]}")
    print(f"torch        {torch.__version__}")
    print(f"transformers {transformers.__version__}")
    print(f"threads      {torch.get_num_threads()}")
    print(f"cuda         {torch.cuda.is_available()}")
    try:
        import torch.xpu as xpu
        print(f"xpu          {xpu.is_available()} count={xpu.device_count()}")
    except Exception as e:
        print(f"xpu          N/A ({type(e).__name__})")

    sec("配置")
    cfg = AutoConfig.from_pretrained(args.model, trust_remote_code=True)
    print(f"model_type   {cfg.model_type}")
    print(f"architectures {getattr(cfg, 'architectures', None)}")
    text_cfg = getattr(cfg, "text_config", None)
    if text_cfg is not None:
        print(f"text layers  {text_cfg.num_hidden_layers}  hidden={text_cfg.hidden_size}  vocab={text_cfg.vocab_size}")
        lt = getattr(text_cfg, "layer_types", None)
        if lt:
            from collections import Counter
            print(f"layer_types  {dict(Counter(lt))}")
    vis = getattr(cfg, "vision_config", None)
    if vis is not None:
        print(f"vision depth {vis.depth}  hidden={vis.hidden_size}")

    sec("tokenizer")
    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    print(f"vocab_size   {len(tok)}")
    print(f"has_template {bool(tok.chat_template)}")
    msgs = [
        {"role": "system", "content": "你是 CDC-AI。"},
        {"role": "user", "content": "写一个生成器"},
    ]
    rendered = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
    print(f"chat_render_len {len(rendered)}")
    print("--- 前 300 字 ---")
    print(rendered[:300])

    if not args.load:
        sec("跳过权重加载（加 --load 才会真加载）")
        return 0

    dtype = {"float32": torch.float32, "bfloat16": torch.bfloat16, "float16": torch.float16}[args.dtype]

    sec(f"加载权重 dtype={args.dtype} quant={args.quant}")
    model_cls = None
    for name in ("AutoModelForImageTextToText", "AutoModelForCausalLM", "AutoModel"):
        if hasattr(transformers, name):
            model_cls = getattr(transformers, name)
            print(f"using         {name}")
            break
    if model_cls is None:
        print("找不到可用的 AutoModel 类")
        return 1

    kwargs: dict = {"trust_remote_code": True, "torch_dtype": dtype, "low_cpu_mem_usage": True}
    if args.quant == "4bit":
        from transformers import BitsAndBytesConfig
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float32,
            bnb_4bit_use_double_quant=True,
            llm_int8_enable_fp32_cpu_offload=True,
        )
        kwargs["device_map"] = {"": "cpu"}
        kwargs.pop("torch_dtype", None)

    t0 = time.time()
    try:
        model = model_cls.from_pretrained(args.model, **kwargs)
    except Exception:
        traceback.print_exc()
        return 1
    print(f"load_time    {time.time() - t0:.1f}s")

    n_all = sum(p.numel() for p in model.parameters())
    print(f"params_all   {n_all/1e9:.3f}B")

    # 分层统计 Parameter
    buckets: dict[str, int] = {}
    for n, p in model.named_parameters():
        key = n.split(".")[0] + "." + (n.split(".")[1] if len(n.split(".")) > 1 else "")
        buckets[key] = buckets.get(key, 0) + p.numel()
    print("--- 参数分布 top10 ---")
    for k, v in sorted(buckets.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {k:45s} {v/1e6:8.1f}M")

    sec("可训练层清单（决定 target_modules）")
    from collections import Counter
    lin_names, conv_names = Counter(), Counter()
    lin_detail: list[str] = []
    for n, m in model.named_modules():
        if isinstance(m, torch.nn.Linear):
            lin_names[n.split(".")[-1]] += 1
            if len(lin_detail) < 12:
                lin_detail.append(n)
        elif isinstance(m, torch.nn.Conv1d):
            conv_names[n.split(".")[-1]] += 1
    print("Linear 后缀统计:")
    for k, v in lin_names.most_common():
        print(f"  {k:24s} x{v}")
    print("Conv1d 后缀统计:")
    for k, v in conv_names.most_common():
        print(f"  {k:24s} x{v}")
    print("--- Linear 全名样例 ---")
    for n in lin_detail:
        print(f"  {n}")

    sec("vision tower 是否会被 PEFT 误匹配")
    vis_prefixes = {n.split(".")[0] for n in lin_detail}
    print(f"顶层模块名: {vis_prefixes}")

    if args.forward:
        sec("前向测速")
        model.eval()
        ids = tok(rendered, return_tensors="pt").input_ids
        print(f"seq_len      {ids.shape}")
        t0 = time.time()
        with torch.no_grad():
            out = model(input_ids=ids, use_cache=False)
        dt = time.time() - t0
        print(f"forward      {dt:.2f}s  logits={tuple(out.logits.shape)}")

        # 反传测试（只测一个小张量，确认梯度链路通）
        model.train()
        t0 = time.time()
        out = model(input_ids=ids, use_cache=False)
        loss = out.logits.float().mean()
        loss.backward()
        print(f"backward     {time.time() - t0:.2f}s  loss={loss.item():.4f}")
        n_grad = sum(1 for p in model.parameters() if p.grad is not None)
        print(f"grad_tensors {n_grad}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
