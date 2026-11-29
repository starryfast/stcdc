# -*- coding: utf-8 -*-
"""冒烟生成：确认合并后的 adapter 真能吐出像样的回答，同时对内存设硬闸。

为什么单独写一个脚本：
    infer.py 按 bf16 全量加载（RSS 4.4 GB），在没有余量的机器上会把系统压死。
    这里复用训练链路的 4bit NF4 加载（RSS ~2.5 GB），并在加载完成、
    开始生成前各查一次可用内存，低于阈值就直接退出，不冒险。

用法：
    python scripts/smoke_gen.py --adapter output/cdc-lora-v3/final \
        --prompt "字符串题的数据怎么造才有区分度？" --max-new 24
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from train_qlora import Cfg, load_model, log  # noqa: E402

SYSTEM = (
    "你是 CDC-AI，Code data creation 项目内置的编程助手。"
    "回答要具体，能用表格或代码就别写废话。"
)


def free_mb() -> int:
    import psutil
    return psutil.virtual_memory().available // 1048576


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "configs" / "qlora_cdc.yaml"))
    ap.add_argument("--model", default=None, help="默认用配置里的 model_dir")
    ap.add_argument("--adapter", default=str(ROOT / "output" / "cdc-lora-v3" / "final"),
                    help='传空串表示不挂 adapter（测合并后的完整模型）')
    ap.add_argument("--prompt", default="字符串题的数据怎么造才有区分度？")
    ap.add_argument("--max-new", type=int, default=24)
    ap.add_argument("--min-free-mb", type=int, default=3300,
                    help="可用内存低于此值就中止（默认 3300 ≈ 16GB 的 20%%）")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    gate = args.min_free_mb
    start_free = free_mb()
    log(f"启动前可用 {start_free} MB，闸门 {gate} MB")
    if start_free < gate + 900:
        log(f"余量不足：加载预计占 2.5GB，当前只有 {start_free} MB，退出")
        return 2

    cfg = Cfg.from_yaml(args.config)
    if args.model:
        cfg.model_dir = args.model

    import torch
    from peft import PeftModel

    torch.set_num_threads(cfg.num_threads)
    t0 = time.time()
    model, tok = load_model(cfg)
    log(f"模型加载完成 {time.time()-t0:.1f}s，可用 {free_mb()} MB")

    if args.adapter:
        t1 = time.time()
        model = PeftModel.from_pretrained(model, str(args.adapter), is_trainable=False)
        model.eval()
        log(f"adapter 挂载完成 {time.time()-t1:.1f}s，可用 {free_mb()} MB")
    else:
        model.eval()
        log("未挂 adapter，直接测模型目录本身")

    after_load = free_mb()
    if after_load < gate:
        log(f"加载后可用 {after_load} MB 低于闸门 {gate} MB，不生成，直接退出")
        return 3

    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": args.prompt}]
    text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    ids = tok(text, return_tensors="pt").input_ids
    log(f"prompt {ids.shape[1]} token，开始生成 {args.max_new} 个")

    t2 = time.time()
    with torch.no_grad():
        out = model.generate(
            ids,
            max_new_tokens=args.max_new,
            do_sample=False,
            pad_token_id=tok.eos_token_id,
        )
    dt = time.time() - t2
    new_ids = out[0][ids.shape[1]:]
    answer = tok.decode(new_ids, skip_special_tokens=True)

    print("\n" + "=" * 60)
    print(f"问：{args.prompt}")
    print(f"答（{len(new_ids)} token / {dt:.1f}s = {dt/max(1,len(new_ids)):.1f}s per token）：")
    print("-" * 60)
    print(answer.strip() if answer.strip() else "(空输出)")
    print("=" * 60 + "\n")
    log(f"生成结束，可用 {free_mb()} MB")

    if args.out:
        import json
        p = Path(args.out)
        p.write_text(json.dumps({
            "prompt": args.prompt,
            "answer": answer,
            "new_tokens": int(len(new_ids)),
            "gen_sec": round(dt, 1),
            "sec_per_token": round(dt / max(1, len(new_ids)), 2),
            "adapter": str(args.adapter) if args.adapter else "(none, merged model)",
            "free_mb_after": free_mb(),
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        log(f"写入 {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
