# -*- coding: utf-8 -*-
"""CDC-AI 推理脚本：加载基座 + LoRA adapter，跑单条或多条 prompt。

用法：
  python scripts/infer.py --prompt "写一个生成器骨架"
  python scripts/infer.py --bench                    # 跑内置四类基准题
  python scripts/infer.py --prompt "..." --raw        # 不挂 adapter，对比基座
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SYSTEM = (
    "你是 CDC-AI，Code data creation 项目内置的编程助手，由 starryfast 与 CDC 团队训练。"
    "你擅长 C++ 数据生成器编写、算法题分析与造数据方案设计，回答只讲能落地的做法："
    "先给结论与代码，再补充关键原因；涉及工程细节时给出精确到函数/参数的做法，不写空话。"
)

BENCH = [
    ("code", "写一个 CDC 风格的数据生成器骨架，用 mt19937_64 和可复现种子。"),
    ("problem", "【分析这道题】n 个数，q 次询问区间最大值，n,q ≤ 1e5。"),
    ("datagen", "怎么造数据卡掉 O(n²) 的暴力？"),
    ("project", "CDC 的时间戳目录为什么要多 base 兜底？"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(ROOT / "models" / "Qwen3.5-2B"))
    ap.add_argument("--adapter", default=str(ROOT / "output" / "cdc-lora-v1" / "final"))
    ap.add_argument("--raw", action="store_true", help="不挂 adapter")
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--bench", action="store_true")
    ap.add_argument("--max-new", type=int, default=512)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--top-p", type=float, default=0.9)
    ap.add_argument("--system", default=SYSTEM)
    ap.add_argument("--out", default=None, help="把结果写成 jsonl")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--dtype", default="bfloat16", choices=["float32", "bfloat16"])
    args = ap.parse_args()

    import torch
    import transformers
    from transformers import AutoTokenizer

    if args.threads > 0:
        torch.set_num_threads(args.threads)

    dtype = torch.float32 if args.dtype == "float32" else torch.bfloat16
    print(f"加载基座 {args.model} ({args.dtype})", file=sys.stderr, flush=True)
    model_cls = None
    for name in ("AutoModelForImageTextToText", "AutoModelForCausalLM", "AutoModel"):
        if hasattr(transformers, name):
            model_cls = getattr(transformers, name)
            break
    model = model_cls.from_pretrained(
        args.model, trust_remote_code=True, dtype=dtype,
        low_cpu_mem_usage=True, device_map={"": "cpu"},
    )

    if not args.raw and Path(args.adapter).exists():
        from peft import PeftModel
        print(f"挂载 adapter {args.adapter}", file=sys.stderr, flush=True)
        model = PeftModel.from_pretrained(model, args.adapter, device_map={"": "cpu"})
        model = model.merge_and_unload()

    model.eval()
    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token

    tasks = BENCH if args.bench else ([("custom", args.prompt)] if args.prompt else BENCH)
    results = []

    for tag, prompt in tasks:
        msgs = [
            {"role": "system", "content": args.system},
            {"role": "user", "content": prompt},
        ]
        text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        ids = tok(text, return_tensors="pt").input_ids

        t0 = time.time()
        with torch.no_grad():
            out = model.generate(
                ids,
                max_new_tokens=args.max_new,
                do_sample=args.temperature > 0,
                temperature=max(args.temperature, 1e-5),
                top_p=args.top_p,
                repetition_penalty=1.05,
                pad_token_id=tok.pad_token_id,
                eos_token_id=tok.eos_token_id,
            )
        gen = out[0][ids.shape[1]:]
        answer = tok.decode(gen, skip_special_tokens=True).strip()
        dt = time.time() - t0
        ntok = len(gen)
        tps = ntok / dt if dt > 0 else 0

        print("\n" + "=" * 70)
        print(f"[{tag}] {prompt}")
        print(f"--- {ntok} tok / {dt:.1f}s / {tps:.2f} tok/s ---")
        print(answer)

        results.append({
            "tag": tag, "prompt": prompt, "answer": answer,
            "tokens": ntok, "seconds": round(dt, 2), "tok_per_sec": round(tps, 2),
            "adapter": None if args.raw else args.adapter,
        })

    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8", newline="\n") as f:
            for r in results:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"\n结果写入 {p}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
