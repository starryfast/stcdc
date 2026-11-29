# -*- coding: utf-8 -*-
"""训练步压测：在 16GB 内存下找出「不 OOM 且最快」的配置。

每个配置独立子进程跑，避免内存残留互相干扰。
结论直接决定 configs/qlora_cdc.yaml 的取值。
"""
from __future__ import annotations

import gc
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = str(ROOT / "models" / "Qwen3.5-2B")


def peak_mb() -> float:
    import psutil
    p = psutil.Process()
    return p.memory_info().rss / 1024 / 1024


def run_one(quant: str, dtype_name: str, seqlen: int, grad_ckpt: bool) -> dict:
    import torch
    import transformers

    t_start = time.time()
    dtype = {"float32": torch.float32, "bfloat16": torch.bfloat16}[dtype_name]

    model_cls = getattr(transformers, "AutoModelForImageTextToText", None) or getattr(
        transformers, "AutoModelForCausalLM"
    )

    kwargs: dict = {"trust_remote_code": True, "low_cpu_mem_usage": True}
    if quant == "4bit":
        from transformers import BitsAndBytesConfig
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float32,
            bnb_4bit_use_double_quant=True,
            llm_int8_enable_fp32_cpu_offload=True,
        )
        kwargs["device_map"] = {"": "cpu"}
    else:
        kwargs["dtype"] = dtype
        kwargs["device_map"] = {"": "cpu"}

    model = model_cls.from_pretrained(MODEL_DIR, **kwargs)
    mem_after_load = peak_mb()

    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

    if quant == "4bit":
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=grad_ckpt)

    # 只给语言塔的注意力投影与 MLP 挂 LoRA（与正式训练一致）
    targets = []
    for n, m in model.named_modules():
        if isinstance(m, torch.nn.Linear) and "visual" not in n and "mtp" not in n:
            suffix = n.split(".")[-1]
            if suffix not in targets:
                targets.append(suffix)

    model = get_peft_model(model, LoraConfig(
        r=16, lora_alpha=32, lora_dropout=0.05, bias="none",
        task_type="CAUSAL_LM", target_modules=targets,
    ))
    if grad_ckpt:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})

    n_train = sum(p.numel() for p in model.parameters() if p.requires_grad)

    ids = torch.randint(0, 2000, (1, seqlen), dtype=torch.long)
    labels = ids.clone()

    params = [p for p in model.parameters() if p.requires_grad]
    optim = torch.optim.AdamW(params, lr=1e-4)

    model.train()
    t0 = time.time()
    out = model(input_ids=ids, labels=labels, use_cache=False)
    t_fwd = time.time() - t0
    loss = out.loss
    t0 = time.time()
    loss.backward()
    t_bwd = time.time() - t0
    optim.step()
    optim.zero_grad(set_to_none=True)
    mem_peak = peak_mb()

    res = {
        "quant": quant, "dtype": dtype_name, "seqlen": seqlen, "grad_ckpt": grad_ckpt,
        "mem_after_load_mb": round(mem_after_load),
        "mem_peak_mb": round(mem_peak),
        "fwd_s": round(t_fwd, 2), "bwd_s": round(t_bwd, 2),
        "step_s": round(t_fwd + t_bwd, 2),
        "trainable_m": round(n_train / 1e6, 2),
        "loss": round(float(loss), 4),
        "total_s": round(time.time() - t_start, 1),
        "ok": True,
    }
    print("RESULT " + json.dumps(res, ensure_ascii=False), flush=True)
    return res


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        quant, dtype_name, seqlen, ckpt = sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5] == "1"
        run_one(quant, dtype_name, seqlen, ckpt)
        return 0

    combos = [
        ("bf16", "bf16", "bfloat16", 512, True),
        ("bf16", "bf16", "bfloat16", 1024, True),
        ("4bit", "fp32", "float32", 512, True),
        ("4bit", "fp32", "float32", 1024, True),
    ]

    results = []
    for tag, dtype_name, quant_dtype, seqlen, ckpt in combos:
        cmd = [sys.executable, __file__, "--worker", tag, quant_dtype, str(seqlen), "1" if ckpt else "0"]
        print(f"\n>>> 测 {tag} dtype={quant_dtype} seqlen={seqlen} ckpt={ckpt}", flush=True)
        t0 = time.time()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            out = p.stdout + p.stderr
            line = next((l for l in out.splitlines() if l.startswith("RESULT ")), None)
            if line:
                r = json.loads(line[7:])
                results.append(r)
                print(f"    OK  峰值内存 {r['mem_peak_mb']}MB  单步 {r['step_s']}s  "
                      f"(fwd {r['fwd_s']}s / bwd {r['bwd_s']}s)", flush=True)
            else:
                tail = "\n".join(out.splitlines()[-3:])
                print(f"    FAIL  {tail}", flush=True)
                results.append({"quant": tag, "dtype": quant_dtype, "seqlen": seqlen, "ok": False})
        except subprocess.TimeoutExpired:
            print("    FAIL 超时 600s", flush=True)
            results.append({"quant": tag, "dtype": quant_dtype, "seqlen": seqlen, "ok": False})

    (ROOT / "scripts" / "speed_results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n===== 汇总 =====")
    for r in results:
        if r.get("ok"):
            print(f"{r['quant']:5s} L={r['seqlen']:5d}  单步 {r['step_s']:6.1f}s  "
                  f"峰值 {r['mem_peak_mb']:5d}MB  "
                  f"95样本1epoch≈{r['step_s']*95/60:.0f}min")
        else:
            print(f"{r['quant']:5s} L={r['seqlen']:5d}  失败")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
