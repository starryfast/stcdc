# -*- coding: utf-8 -*-
"""评测对比：同一个 eval 集上，基座 vs 挂 LoRA 的 loss 与困惑度。

为什么用 loss 而不是逐条生成：
  Qwen3.5 的解码走 `fused_recurrent_gated_delta_rule` 参考实现，
  CPU 上逐 token 生成极慢（一条 256 token 要几分钟）。
  loss 只跑一次前向（256 token 约 2s），几秒就能给出客观数字。

用法：
  python scripts/eval_compare.py                # 基座 + adapter 都测
  python scripts/eval_compare.py --raw-only
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from train_qlora import Cfg, SftCollator, build_rows  # noqa: E402


def eval_loss(model, rows, tok, max_length: int) -> tuple[float, int]:
    import torch

    col = SftCollator(tok, max_length)
    total, n = 0.0, 0
    model.eval()
    with torch.no_grad():
        for row in rows:
            batch = col([row])
            if not batch:
                continue
            out = model(**batch)
            total += out.loss.item()
            n += 1
    return (total / max(1, n)), n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(ROOT / "models" / "Qwen3.5-2B"))
    ap.add_argument("--adapter", default=str(ROOT / "output" / "cdc-lora-v1" / "final"))
    ap.add_argument("--train-file", default=str(ROOT / "data" / "cdc_sft_train_fast.jsonl"))
    ap.add_argument("--eval-file", default=str(ROOT / "data" / "cdc_sft_eval.jsonl"))
    ap.add_argument("--max-length", type=int, default=256)
    ap.add_argument("--raw-only", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "output" / "eval_compare.json"))
    args = ap.parse_args()

    import torch
    import transformers
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token

    # eval 集只有 8 条，太薄；再从训练集抽 8 条做「已知样本」对比，
    # 这两个数字放在一起才有意义：前者看泛化，后者看拟合。
    eval_rows = build_rows(args.eval_file)
    train_rows = build_rows(args.train_file)[:8]

    model_cls = getattr(transformers, "AutoModelForImageTextToText", None) or getattr(
        transformers, "AutoModelForCausalLM"
    )

    result: dict = {"eval_file": args.eval_file, "max_length": args.max_length}

    t0 = time.time()
    print(">>> 加载基座", flush=True)
    model = model_cls.from_pretrained(
        args.model, trust_remote_code=True, dtype=torch.bfloat16,
        low_cpu_mem_usage=True, device_map={"": "cpu"},
    )

    l_eval, n1 = eval_loss(model, eval_rows, tok, args.max_length)
    l_train, n2 = eval_loss(model, train_rows, tok, args.max_length)
    result["base"] = {
        "eval_loss": round(l_eval, 4), "eval_ppl": round(math.exp(l_eval), 2), "n_eval": n1,
        "known_loss": round(l_train, 4), "known_ppl": round(math.exp(l_train), 2), "n_known": n2,
    }
    print(f"基座   eval_loss={l_eval:.4f} ppl={math.exp(l_eval):.2f} | "
          f"已知样本 loss={l_train:.4f}", flush=True)

    if not args.raw_only:
        print(">>> 挂载 adapter", flush=True)
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, args.adapter, device_map={"": "cpu"})
        model = model.merge_and_unload()

        l_eval2, _ = eval_loss(model, eval_rows, tok, args.max_length)
        l_train2, _ = eval_loss(model, train_rows, tok, args.max_length)
        result["lora"] = {
            "eval_loss": round(l_eval2, 4), "eval_ppl": round(math.exp(l_eval2), 2),
            "known_loss": round(l_train2, 4), "known_ppl": round(math.exp(l_train2), 2),
        }
        result["delta"] = {
            "eval_loss": round(l_eval2 - l_eval, 4),
            "eval_loss_pct": round((l_eval2 - l_eval) / max(1e-9, l_eval) * 100, 2),
            "known_loss": round(l_train2 - l_train, 4),
            "known_loss_pct": round((l_train2 - l_train) / max(1e-9, l_train) * 100, 2),
        }
        print(f"LoRA   eval_loss={l_eval2:.4f} ppl={math.exp(l_eval2):.2f} | "
              f"已知样本 loss={l_train2:.4f}", flush=True)
        print(f"变化   eval {result['delta']['eval_loss']:+.4f} "
              f"({result['delta']['eval_loss_pct']:+.2f}%) | "
              f"known {result['delta']['known_loss']:+.4f} "
              f"({result['delta']['known_loss_pct']:+.2f}%)", flush=True)

    result["elapsed_sec"] = round(time.time() - t0, 1)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n写入 {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
