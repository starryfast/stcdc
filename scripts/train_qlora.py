# -*- coding: utf-8 -*-
"""CDC-AI QLoRA 微调脚本（Qwen3.5-2B，CPU/单卡通用）。

设计取舍，都是被这台机器逼出来的：
  - 没有 CUDA：默认 CPU 后端，torch 线程数拉满
  - 16GB 内存：梯度检查点 + batch=1 + 梯度累积
  - 2B 多模态模型：只给语言塔挂 LoRA，视觉塔与 MTP 层冻结
  - loss 只算 assistant 段：prompt 全部 -100

用法：
  python scripts/train_qlora.py --config configs/qlora_cdc.yaml
  python scripts/train_qlora.py --max-steps 20 --no-4bit      # 冒烟测试
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

# 视觉塔、MTP、输出头一律不挂 LoRA
EXCLUDE_PREFIX = ("visual", "vision_tower", "vision", "multi_modal_projector", "mtp", "lm_head")


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------------------------------------------------------------- memory
_PROC = None


def mem_snapshot() -> dict:
    """返回 (进程 RSS MB, 系统可用 MB, 系统总内存 MB)。psutil 缺失时返回空。"""
    global _PROC
    try:
        import psutil
        if _PROC is None:
            _PROC = psutil.Process()
        vm = psutil.virtual_memory()
        return {
            "rss_mb": round(_PROC.memory_info().rss / 1048576),
            "avail_mb": round(vm.available / 1048576),
            "total_mb": round(vm.total / 1048576),
            "percent": vm.percent,
        }
    except Exception:
        return {}


def mem_trim_if_needed(threshold_pct: float = 88.0) -> bool:
    """可用内存吃紧时释放本进程工作集。

    Windows 的 EmptyWorkingSet 只是把页面标记为可换出，
    不会丢数据；但在内存充裕时调用反而会让后续访问变慢。
    所以只在真的紧张时才动。
    """
    snap = mem_snapshot()
    if not snap or snap.get("percent", 0) < threshold_pct:
        return False
    try:
        import ctypes
        import ctypes.wintypes as wt
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.SetProcessWorkingSetSize.argtypes = [wt.HANDLE, ctypes.c_size_t, ctypes.c_size_t]
        ok = k32.SetProcessWorkingSetSize(k32.GetCurrentProcess(),
                                          ctypes.c_size_t(-1), ctypes.c_size_t(-1))
        import gc
        gc.collect()
        after = mem_snapshot()
        log(f"[mem] 内存 {snap['percent']}% 触发 trim -> "
            f"RSS {snap.get('rss_mb')}MB => {after.get('rss_mb')}MB")
        return bool(ok)
    except Exception as e:
        log(f"[mem] trim 失败: {type(e).__name__}: {e}")
        return False


# ---------------------------------------------------------------- config
@dataclass
class Cfg:
    model_dir: str = str(ROOT / "models" / "Qwen3.5-2B")
    train_file: str = str(ROOT / "data" / "cdc_sft_train.jsonl")
    eval_file: str = str(ROOT / "data" / "cdc_sft_eval.jsonl")
    output_dir: str = str(ROOT / "output" / "cdc-lora-v1")

    # 量化与精度
    load_4bit: bool = True
    compute_dtype: str = "float32"      # CPU 上 bf16 反传不稳，默认 fp32
    train_dtype: str = "float32"

    # LoRA
    lora_r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    target_modules: list[str] = field(default_factory=list)   # 空 = 自动探测

    # 训练
    max_length: int = 1536
    batch_size: int = 1
    grad_accum: int = 8
    epochs: float = 3.0
    max_steps: int = -1
    lr: float = 2e-4
    weight_decay: float = 0.01
    warmup_ratio: float = 0.03
    grad_clip: float = 1.0
    grad_checkpoint: bool = True
    resume_from: str = ""               # 空 = 新建 LoRA；非空 = 从该 adapter 续训
    seed: int = 20261113
    num_threads: int = 0                # 0 = 用满物理核
    log_every: int = 1
    save_every: int = 200
    eval_every: int = 0                 # 0 = 不中途评估
    device: str = "cpu"

    @classmethod
    def from_yaml(cls, path: str) -> "Cfg":
        import yaml
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        flat: dict[str, Any] = {}
        for k, v in raw.items():
            flat[k.replace("-", "_")] = v
        known = {f.name for f in cls.__dataclass_fields__.values()}
        unknown = set(flat) - known
        if unknown:
            log(f"[warn] 配置里有未知键，已忽略: {sorted(unknown)}")
        return cls(**{k: v for k, v in flat.items() if k in known})


# ---------------------------------------------------------------- data
def build_rows(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def render_pair(tok, messages: list[dict]) -> tuple[list[int], list[int]]:
    """返回 (full_ids, prompt_ids)。

    prompt 用 add_generation_prompt=True 渲染（末尾带 <|im_start|>assistant\\n），
    full 用同样消息 + assistant 内容渲染。要求 prompt 是 full 的严格前缀。
    """
    # transformers 5.x 的 apply_chat_template(tokenize=True) 默认返回 BatchEncoding，
    # 必须显式 return_dict=False 才是 list[int]，否则前缀比较恒为 False。
    full_ids = tok.apply_chat_template(
        messages, tokenize=True, add_generation_prompt=False, return_dict=False
    )
    try:
        prompt_ids = tok.apply_chat_template(
            messages[:-1], tokenize=True, add_generation_prompt=True, return_dict=False
        )
    except Exception:
        # 只有 system 或消息结构异常时，模板可能直接抛错。
        # 返回空 prompt，交给调用方的兜底逻辑按 marker 定位。
        prompt_ids = []
    return list(full_ids), list(prompt_ids)


class SftCollator:
    """把样本拼成 input_ids / labels / attention_mask，按 batch 内最长截断 padding。"""

    def __init__(self, tok, max_length: int):
        self.tok = tok
        self.max_length = max_length
        self.pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        self.skipped = 0

    def __call__(self, batch: list[dict]) -> dict:
        import torch

        feats = []
        for row in batch:
            msgs = row.get("messages") or []
            # 没有 assistant 段就没有训练信号，直接跳过
            if not msgs or msgs[-1].get("role") != "assistant":
                self.skipped += 1
                continue

            full_ids, prompt_ids = render_pair(self.tok, msgs)

            # prompt_ids 为空或不是 full 的严格前缀时，走 marker 兜底定位。
            # 模板一旦变动，这个假设就会失效，必须显式检查而不是静默错位。
            if not prompt_ids or full_ids[: len(prompt_ids)] != prompt_ids:
                prompt_len = self._find_assistant_start(full_ids)
            else:
                prompt_len = len(prompt_ids)

            ids = full_ids[: self.max_length]
            labels = [-100] * min(prompt_len, len(ids)) + ids[min(prompt_len, len(ids)):]
            labels = labels[: len(ids)]

            # 至少要有 1 个可训练 token，否则这条样本无效
            if all(l == -100 for l in labels):
                self.skipped += 1
                continue
            feats.append((ids, labels))

        if not feats:
            return {}

        maxlen = max(len(x[0]) for x in feats)
        input_ids, labels, masks = [], [], []
        for ids, lab in feats:
            pad = maxlen - len(ids)
            input_ids.append(ids + [self.pad_id] * pad)
            labels.append(lab + [-100] * pad)
            masks.append([1] * len(ids) + [0] * pad)

        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
            "attention_mask": torch.tensor(masks, dtype=torch.long),
        }

    def _find_assistant_start(self, ids: list[int]) -> int:
        """兜底：找最后一个 <|im_start|>assistant 的位置。"""
        marker = "<|im_start|>assistant\n"
        marker_ids = self.tok(marker, add_special_tokens=False).input_ids
        n = len(marker_ids)
        for i in range(len(ids) - n, -1, -1):
            if ids[i : i + n] == marker_ids:
                return i + n
        return max(0, len(ids) // 2)


# ---------------------------------------------------------------- model
def find_target_modules(model, exclude: tuple[str, ...] = EXCLUDE_PREFIX) -> list[str]:
    import torch.nn as nn
    names: set[str] = set()
    for n, m in model.named_modules():
        if not isinstance(m, nn.Linear):
            continue
        if any(n == p or n.startswith(p + ".") or f".{p}." in n for p in exclude):
            continue
        names.add(n.split(".")[-1])
    return sorted(names)


def load_model(cfg: Cfg):
    import torch
    import transformers
    from transformers import AutoConfig, AutoTokenizer

    log(f"loading tokenizer from {cfg.model_dir}")
    tok = AutoTokenizer.from_pretrained(cfg.model_dir, trust_remote_code=True)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token

    dtype_map = {
        "float32": torch.float32,
        "bfloat16": torch.bfloat16,
        "float16": torch.float16,
    }
    train_dtype = dtype_map[cfg.train_dtype]

    kwargs: dict[str, Any] = {"trust_remote_code": True, "low_cpu_mem_usage": True}

    if cfg.load_4bit and cfg.device == "cpu":
        from transformers import BitsAndBytesConfig
        log("4bit 量化加载（nf4 + double quant），CPU 反量化")
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=dtype_map[cfg.compute_dtype],
            bnb_4bit_use_double_quant=True,
            llm_int8_enable_fp32_cpu_offload=True,
        )
        kwargs["device_map"] = {"": cfg.device}
    else:
        kwargs["dtype"] = train_dtype
        kwargs["device_map"] = {"": cfg.device}

    model_cls = None
    for name in ("AutoModelForImageTextToText", "AutoModelForCausalLM", "AutoModel"):
        if hasattr(transformers, name):
            model_cls = getattr(transformers, name)
            break
    log(f"model class = {model_cls.__name__}")
    model = model_cls.from_pretrained(cfg.model_dir, **kwargs)
    return model, tok


def attach_lora(cfg: Cfg, model):
    from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training

    if cfg.load_4bit:
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=cfg.grad_checkpoint)

    # 续训：已在训练中的 adapter 直接接着走，不再随机初始化。
    # LoRA 的 B 矩阵初值是 0，重建一次等于把之前学到的全部丢掉。
    if cfg.resume_from:
        ckpt = Path(cfg.resume_from)
        if not ckpt.exists():
            raise FileNotFoundError(f"找不到续训 checkpoint: {ckpt}")
        log(f"续训：从 {ckpt} 加载 adapter（is_trainable=True）")
        model = PeftModel.from_pretrained(model, str(ckpt), is_trainable=True)
        model.print_trainable_parameters()
        return model

    targets = cfg.target_modules or find_target_modules(model)
    log(f"LoRA target_modules ({len(targets)}): {targets}")

    lcfg = LoraConfig(
        r=cfg.lora_r,
        lora_alpha=cfg.lora_alpha,
        lora_dropout=cfg.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=targets,
        # 多模态模型里 visual / mtp 不参与，靠 target_modules 已经排除
    )
    model = get_peft_model(model, lcfg)
    model.print_trainable_parameters()
    return model


# ---------------------------------------------------------------- train
def evaluate(model, loader, device: str) -> float:
    import torch
    model.eval()
    total, n = 0.0, 0
    with torch.no_grad():
        for batch in loader:
            if not batch:
                continue
            batch = {k: v.to(device) for k, v in batch.items()}
            out = model(**batch)
            total += out.loss.item()
            n += 1
    model.train()
    return total / max(1, n)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "configs" / "qlora_cdc.yaml"))
    ap.add_argument("--model-dir", default=None)
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--max-steps", type=int, default=None)
    ap.add_argument("--epochs", type=float, default=None)
    ap.add_argument("--no-4bit", action="store_true")
    ap.add_argument("--lr", type=float, default=None)
    ap.add_argument("--max-length", type=int, default=None)
    ap.add_argument("--batch-size", type=int, default=None)
    ap.add_argument("--grad-accum", type=int, default=None)
    ap.add_argument("--num-threads", type=int, default=None)
    ap.add_argument("--resume", default=None, help="从已有 adapter 目录续训")
    ap.add_argument("--no-ckpt", action="store_true", help="关闭梯度检查点（更快，吃内存）")
    ap.add_argument("--epochs-float", type=float, default=None, help="同 --epochs，允许小数")
    args = ap.parse_args()

    cfg = Cfg.from_yaml(args.config) if Path(args.config).exists() else Cfg()
    for k, v in {
        "model_dir": args.model_dir,
        "output_dir": args.output_dir,
        "max_steps": args.max_steps,
        "epochs": args.epochs,
        "lr": args.lr,
        "max_length": args.max_length,
        "batch_size": args.batch_size,
        "grad_accum": args.grad_accum,
        "num_threads": args.num_threads,
        "resume_from": args.resume,
    }.items():
        if v is not None:
            setattr(cfg, k, v)
    if args.no_4bit:
        cfg.load_4bit = False
    if args.no_ckpt:
        cfg.grad_checkpoint = False
    if args.epochs_float is not None:
        cfg.epochs = args.epochs_float

    import torch
    from torch.utils.data import DataLoader
    from transformers import get_cosine_schedule_with_warmup

    torch.manual_seed(cfg.seed)
    if cfg.num_threads > 0:
        torch.set_num_threads(cfg.num_threads)
    log(f"threads = {torch.get_num_threads()}")

    out_dir = Path(cfg.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "run_config.json").write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8"
    )

    model, tok = load_model(cfg)
    model = attach_lora(cfg, model)

    if cfg.grad_checkpoint:
        try:
            model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
            log("gradient checkpointing: on")
        except Exception as e:
            log(f"[warn] gradient checkpointing 失败: {e}")

    if hasattr(model, "config"):
        model.config.use_cache = False

    collator = SftCollator(tok, cfg.max_length)
    train_rows = build_rows(cfg.train_file)
    eval_rows = build_rows(cfg.eval_file) if Path(cfg.eval_file).exists() else []
    log(f"train={len(train_rows)} eval={len(eval_rows)}")

    train_loader = DataLoader(
        train_rows,
        batch_size=cfg.batch_size,
        shuffle=True,
        collate_fn=collator,
        drop_last=False,
    )
    eval_loader = (
        DataLoader(eval_rows, batch_size=1, shuffle=False, collate_fn=collator)
        if eval_rows
        else None
    )

    # 总步数
    steps_per_epoch = max(1, math.ceil(len(train_rows) / (cfg.batch_size * cfg.grad_accum)))
    total_steps = cfg.max_steps if cfg.max_steps > 0 else int(steps_per_epoch * cfg.epochs)
    warmup = max(1, int(total_steps * cfg.warmup_ratio))

    params = [p for p in model.parameters() if p.requires_grad]
    n_trainable = sum(p.numel() for p in params)
    log(f"trainable params = {n_trainable/1e6:.2f}M")
    log(f"steps/epoch = {steps_per_epoch}  total_steps = {total_steps}  warmup = {warmup}")

    optim = torch.optim.AdamW(params, lr=cfg.lr, weight_decay=cfg.weight_decay)
    sched = get_cosine_schedule_with_warmup(optim, warmup, total_steps)

    try:
        scaler = torch.amp.GradScaler("cpu", enabled=(cfg.train_dtype == "float16"))
    except Exception:
        scaler = None

    model.train()
    device = cfg.device
    t_start = time.time()
    global_step = 0
    micro = 0
    running = 0.0
    running_cnt = 0
    loss_history: list[dict] = []
    best_eval = float("inf")

    optim.zero_grad(set_to_none=True)

    for epoch in range(10_000):
        if global_step >= total_steps:
            break
        for batch in train_loader:
            if not batch:
                continue
            batch = {k: v.to(device) for k, v in batch.items()}
            out = model(**batch)
            loss = out.loss
            if not torch.isfinite(loss):
                log(f"[warn] step {global_step} loss 非有限值 {loss.item()}，跳过该 micro-batch")
                optim.zero_grad(set_to_none=True)
                micro = 0
                continue

            (loss / cfg.grad_accum).backward()
            running += loss.item()
            running_cnt += 1
            micro += 1

            if micro >= cfg.grad_accum:
                torch.nn.utils.clip_grad_norm_(params, cfg.grad_clip)
                optim.step()
                sched.step()
                optim.zero_grad(set_to_none=True)
                micro = 0
                global_step += 1

                if global_step % cfg.log_every == 0:
                    avg = running / max(1, running_cnt)
                    elapsed = time.time() - t_start
                    eta = elapsed / global_step * (total_steps - global_step)
                    ms = mem_snapshot()
                    log(
                        f"ep{epoch+1} step {global_step}/{total_steps} "
                        f"loss {avg:.4f} lr {sched.get_last_lr()[0]:.2e} "
                        f"{elapsed/global_step:.1f}s/step eta {eta/60:.1f}min "
                        f"rss {ms.get('rss_mb','?')}MB avail {ms.get('avail_mb','?')}MB"
                    )
                    loss_history.append(
                        {"step": global_step, "loss": round(avg, 6),
                         "lr": sched.get_last_lr()[0], "sec": round(elapsed, 1),
                         **{k: ms[k] for k in ("rss_mb", "avail_mb", "percent") if k in ms}}
                    )
                    running, running_cnt = 0.0, 0

                    # 每 5 步检查一次内存压力，紧张就 trim
                    if global_step % 5 == 0:
                        mem_trim_if_needed()

                if cfg.eval_every and global_step % cfg.eval_every == 0 and eval_loader:
                    el = evaluate(model, eval_loader, device)
                    log(f"eval loss = {el:.4f}")
                    loss_history.append({"step": global_step, "eval_loss": round(el, 6)})
                    if el < best_eval:
                        best_eval = el
                        model.save_pretrained(str(out_dir / "best"))
                        log(f"保存 best（eval {el:.4f}）")

                if cfg.save_every and global_step % cfg.save_every == 0:
                    ck = out_dir / f"checkpoint-{global_step}"
                    model.save_pretrained(str(ck))
                    log(f"保存 {ck.name}")

                if global_step >= total_steps:
                    break

    model.save_pretrained(str(out_dir / "final"))
    tok.save_pretrained(str(out_dir / "final"))
    (out_dir / "loss_history.json").write_text(
        json.dumps(loss_history, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 训练摘要
    elapsed = time.time() - t_start
    summary = {
        "global_step": global_step,
        "epochs_done": round(global_step / max(1, steps_per_epoch), 2),
        "elapsed_sec": round(elapsed, 1),
        "sec_per_step": round(elapsed / max(1, global_step), 3),
        "trainable_params": n_trainable,
        "skipped_samples": collator.skipped,
        "final_loss": loss_history[-1]["loss"] if loss_history else None,
        "best_eval_loss": None if best_eval == float("inf") else best_eval,
        "config": asdict(cfg),
    }
    (out_dir / "train_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log(f"完成：{global_step} 步，用时 {elapsed/60:.1f} 分钟")
    log(f"adapter 在 {out_dir/'final'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
