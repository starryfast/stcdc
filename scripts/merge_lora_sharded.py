"""流式合并 LoRA 到基座，按张量分片，内存峰值不随模型体积增长。

为什么不用 peft 的 merge_and_unload：
    它会一次性把 4.3 GB 基座读进内存，再生成一份同样大的合并副本，
    16 GB 机器上必然 OOM。本脚本逐个张量处理，处理完立即落盘，
    峰值只有「最大的那个张量」那么大。

用法：
    python scripts/merge_lora_sharded.py \\
        --base models/Qwen3.5-2B \\
        --adapter output/cdc-lora-v2/final \\
        --out output/CDCAI-Qwen3.5-2B-v1
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 单个 shard 的上限。超过就把当前 shard 落盘，开新的。
SHARD_LIMIT = 1_500 * 1024 * 1024

# 超过这个体积的张量单独占一个 shard，避免和别的叠加把内存顶爆
SOLO_THRESHOLD = 300 * 1024 * 1024


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def human(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB"


def load_adapter_pairs(adapter_path: Path):
    """把 adapter 拆成 {基座权重名: (A, B, scaling)}。

    adapter 里的 key 形如：
        base_model.model.model.language_model.layers.0.linear_attn.in_proj_a.lora_A.weight
    去掉前缀和 .lora_X.weight 后，对应基座的：
        model.language_model.layers.0.linear_attn.in_proj_a.weight
    """
    from safetensors.torch import load_file

    cfg = json.loads((adapter_path / "adapter_config.json").read_text(encoding="utf-8"))
    r = cfg["lora_r"] if "lora_r" in cfg else cfg["r"]
    alpha = cfg["lora_alpha"]

    # rsLoRA 用 alpha/sqrt(r)，普通 LoRA 用 alpha/r
    if cfg.get("use_rslora"):
        scaling = alpha / (r ** 0.5)
    else:
        scaling = alpha / r
    log(f"LoRA r={r} alpha={alpha} -> scaling={scaling:.4f}"
        f"{' (rsLoRA)' if cfg.get('use_rslora') else ''}")

    tensors = load_file(str(adapter_path / "adapter_model.safetensors"))
    log(f"adapter 载入 {len(tensors)} 个张量，合计 {human(sum(t.numel() * t.element_size() for t in tensors.values()))}")

    # 前缀：PEFT 包一层 base_model.model.
    prefixes = ("base_model.model.", "base_model.")

    pairs: dict[str, dict] = {}
    for key, tensor in tensors.items():
        if ".lora_A.weight" not in key and ".lora_B.weight" not in key:
            # DoRA 的 magnitude 向量之类，本模型没用到，直接跳过并告警
            log(f"  跳过非 A/B 张量: {key}")
            continue

        is_a = ".lora_A.weight" in key
        stem = key.split(".lora_")[0]
        for pfx in prefixes:
            if stem.startswith(pfx):
                stem = stem[len(pfx):]
                break
        base_key = stem + ".weight"

        slot = pairs.setdefault(base_key, {})
        slot["A" if is_a else "B"] = tensor

    incomplete = [k for k, v in pairs.items() if "A" not in v or "B" not in v]
    if incomplete:
        raise SystemExit(f"以下层缺少 A 或 B，无法合并：{incomplete[:5]}")

    log(f"识别出 {len(pairs)} 个待合并层")
    return pairs, scaling


def pick_dtype(name: str):
    import torch

    return {"BF16": torch.bfloat16, "F16": torch.float16, "F32": torch.float32}[name]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(ROOT / "models" / "Qwen3.5-2B"))
    ap.add_argument("--adapter", default=str(ROOT / "output" / "cdc-lora-v2" / "final"))
    ap.add_argument("--out", default=str(ROOT / "output" / "CDCAI-Qwen3.5-2B-v1"))
    ap.add_argument("--shard-limit", type=int, default=SHARD_LIMIT)
    ap.add_argument("--dry-run", action="store_true", help="只校验形状，不写文件")
    args = ap.parse_args()

    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file

    base_dir = Path(args.base)
    adapter_dir = Path(args.adapter)
    out_dir = Path(args.out)

    base_file = base_dir / "model.safetensors"
    if not base_file.exists():
        cands = sorted(base_dir.glob("*.safetensors"))
        if len(cands) != 1:
            raise SystemExit(f"{base_dir} 下找不到唯一的 .safetensors，实际有：{[c.name for c in cands]}")
        base_file = cands[0]
    log(f"基座权重大小 {human(base_file.stat().st_size)} -> {base_file.name}")

    pairs, scaling = load_adapter_pairs(adapter_dir)

    # ---- 先扫一遍：确认每个 LoRA 层都能在基座里找到，并校验形状 ----
    merged_keys: list[str] = []
    with safe_open(str(base_file), framework="pt") as f:
        base_keys = list(f.keys())
        for base_key, slot in pairs.items():
            if base_key not in base_keys:
                # 视觉塔与 mtp 不在 LoRA 范围内，这里只可能是命名不匹配
                raise SystemExit(f"基座里找不到 {base_key}，命名映射有误")
            w_shape = tuple(f.get_slice(base_key).get_shape())
            a_shape = tuple(slot["A"].shape)
            b_shape = tuple(slot["B"].shape)
            expect = (b_shape[0], a_shape[1])
            if w_shape != expect:
                raise SystemExit(
                    f"{base_key} 形状不匹配：基座 {w_shape}，B@A 应为 {expect}"
                    f"（A {a_shape}, B {b_shape}）"
                )
            merged_keys.append(base_key)

    log(f"形状校验通过，{len(merged_keys)} 层可合并")
    if args.dry_run:
        log("dry-run 结束，未写文件")
        return 0

    if out_dir.exists():
        log(f"清理旧输出 {out_dir}")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    merged_set = set(merged_keys)
    total = len(base_keys)
    shards: list[str] = []
    weight_map: dict[str, str] = {}

    cur: dict[str, "torch.Tensor"] = {}
    cur_bytes = 0
    shard_idx = 0
    done = 0
    merged_cnt = 0
    t0 = time.time()

    def flush() -> None:
        nonlocal cur, cur_bytes, shard_idx
        if not cur:
            return
        shard_idx += 1
        name = f"model-{shard_idx:05d}.safetensors"
        save_file(cur, str(out_dir / name))
        for k in cur:
            weight_map[k] = name
        shards.append(name)
        log(f"  写出 {name}: {len(cur)} 个张量 {human(cur_bytes)}")
        cur = {}
        cur_bytes = 0

    with safe_open(str(base_file), framework="pt") as f:
        for key in base_keys:
            done += 1
            tensor = f.get_tensor(key)
            nbytes = tensor.numel() * tensor.element_size()

            if key in merged_set:
                slot = pairs[key]
                A = slot["A"].to(torch.float32)
                B = slot["B"].to(torch.float32)
                delta = (B @ A) * scaling
                out = tensor.to(torch.float32) + delta
                tensor = out.to(tensor.dtype)
                merged_cnt += 1
                nbytes = tensor.numel() * tensor.element_size()

            # 超大张量单独成片，避免和别的叠加
            if nbytes > SOLO_THRESHOLD and cur:
                flush()

            cur[key] = tensor
            cur_bytes += nbytes

            if cur_bytes >= args.shard_limit:
                flush()

            if done % 100 == 0 or done == total:
                pct = done / total * 100
                log(f"进度 {done}/{total} ({pct:.0f}%) 已合并 {merged_cnt} 层，"
                    f"耗时 {time.time()-t0:.0f}s")

    flush()
    log(f"合并完成：{merged_cnt} 层被改写，{total - merged_cnt} 个张量原样保留")

    # ---- 写 index ----
    if len(shards) == 1:
        final = out_dir / "model.safetensors"
        (out_dir / shards[0]).rename(final)
        weight_map = {k: final.name for k in weight_map}
        log(f"单片输出，已重命名为 {final.name}")
    else:
        total_size = sum((out_dir / s).stat().st_size for s in shards)
        index = {
            "metadata": {"total_size": total_size},
            "weight_map": weight_map,
        }
        (out_dir / "model.safetensors.index.json").write_text(
            json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        log(f"写 index，{len(shards)} 片，合计 {human(total_size)}")

    # ---- 复制配置与分词器 ----
    copy_names = [
        "config.json", "generation_config.json", "preprocessor_config.json",
        "video_preprocessor_config.json", "configuration.json", "chat_template.jinja",
        "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt",
        "special_tokens_map.json",
    ]
    copied = []
    for name in copy_names:
        src = base_dir / name
        if src.exists():
            shutil.copy2(src, out_dir / name)
            copied.append(name)
    log(f"复制 {len(copied)} 个配置/分词器文件")

    # 记录合并信息，便于溯源
    def rel(x: Path) -> str:
        try:
            return x.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            return x.name

    info = {
        "base_model": rel(base_dir),
        "adapter": rel(adapter_dir),
        "merged_layers": merged_cnt,
        "scaling": scaling,
        "shards": shards,
        "merged_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (out_dir / "merge_info.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    log(f"输出目录 {out_dir}")
    log(f"总耗时 {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
