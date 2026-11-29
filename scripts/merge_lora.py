# -*- coding: utf-8 -*-
"""把 LoRA adapter 合并回基座，产出可独立分发的完整模型。

CPU + 16GB 内存下的做法：fp32 合并会到 9GB 峰值，容易 OOM。
所以默认用 bf16 合并，并交给 peft 的 merge_and_unload 在 CPU 上做。
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(ROOT / "models" / "Qwen3.5-2B"))
    ap.add_argument("--adapter", default=str(ROOT / "output" / "cdc-lora-v1" / "final"))
    ap.add_argument("--out", default=str(ROOT / "models" / "CDCAI-Qwen3.5-2B-v1"))
    ap.add_argument("--dtype", default="bfloat16", choices=["float32", "bfloat16", "float16"])
    args = ap.parse_args()

    import torch
    import transformers
    from peft import PeftModel

    dtype = {"float32": torch.float32, "bfloat16": torch.bfloat16, "float16": torch.float16}[args.dtype]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    print(f"[1/4] 加载基座 {args.base}", flush=True)
    model_cls = None
    for name in ("AutoModelForImageTextToText", "AutoModelForCausalLM", "AutoModel"):
        if hasattr(transformers, name):
            model_cls = getattr(transformers, name)
            break
    base = model_cls.from_pretrained(
        args.base, trust_remote_code=True, dtype=dtype, low_cpu_mem_usage=True,
        device_map={"": "cpu"},
    )

    print(f"[2/4] 挂载 adapter {args.adapter}", flush=True)
    model = PeftModel.from_pretrained(base, args.adapter, device_map={"": "cpu"})

    print("[3/4] 合并权重", flush=True)
    merged = model.merge_and_unload()

    print(f"[4/4] 写出 {out}", flush=True)
    merged.save_pretrained(str(out), safe_serialization=True)

    # tokenizer / 预处理配置 / 模板一起拷过去，缺一个都跑不起来
    tok = transformers.AutoTokenizer.from_pretrained(args.base, trust_remote_code=True)
    tok.save_pretrained(str(out))
    for extra in ("chat_template.jinja", "preprocessor_config.json",
                  "video_preprocessor_config.json", "configuration.json"):
        src = Path(args.base) / extra
        if src.exists():
            shutil.copy2(src, out / extra)

    meta = {
        "base_model": "Qwen/Qwen3.5-2B",
        "adapter": str(args.adapter),
        "dtype": args.dtype,
        "owner": "Code data creation (CDC) / starryfast",
        "note": "CDC-AI v1：C++ 数据生成器编写、算法题分析、造数据方案设计",
    }
    (out / "cdc_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
