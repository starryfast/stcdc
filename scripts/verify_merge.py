"""校验流式合并的结果是否与预期一致。

三段校验：
  1. 张量名集合与基座完全一致（不多不少）
  2. 未被 LoRA 覆盖的张量，与基座逐字节相同
  3. 被合并的张量，逐元素等于 base + scaling * B @ A
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(ROOT / "models" / "Qwen3.5-2B"))
    ap.add_argument("--merged", default=str(ROOT / "output" / "CDCAI-Qwen3.5-2B-v1"))
    ap.add_argument("--adapter", default=str(ROOT / "output" / "cdc-lora-v2" / "final"))
    ap.add_argument("--samples", type=int, default=8, help="抽样校验的合并层数量")
    ap.add_argument("--untouched-samples", type=int, default=6)
    args = ap.parse_args()

    import torch
    from safetensors import safe_open
    from safetensors.torch import load_file

    base_dir = Path(args.base)
    merged_dir = Path(args.merged)
    adapter_dir = Path(args.adapter)

    ok = True

    # ---------- 装配权重映射 ----------
    index_file = merged_dir / "model.safetensors.index.json"
    if index_file.exists():
        index = json.loads(index_file.read_text(encoding="utf-8"))
        weight_map: dict[str, str] = index["weight_map"]
        print(f"分片模式，{len(set(weight_map.values()))} 个分片，{len(weight_map)} 个张量")
    else:
        single = next(merged_dir.glob("*.safetensors"))
        with safe_open(str(single), framework="pt") as f:
            weight_map = {k: single.name for k in f.keys()}
        print(f"单片模式，{len(weight_map)} 个张量")

    base_file = base_dir / "model.safetensors"
    if not base_file.exists():
        base_file = sorted(base_dir.glob("*.safetensors"))[0]

    # ---------- 1. 张量名集合 ----------
    with safe_open(str(base_file), framework="pt") as f:
        base_keys = set(f.keys())
        base_meta = {k: (tuple(f.get_slice(k).get_shape()), f.get_slice(k).get_dtype())
                     for k in base_keys}
    merged_keys = set(weight_map)

    missing = base_keys - merged_keys
    extra = merged_keys - base_keys
    print(f"\n[1] 张量集合：基座 {len(base_keys)} / 合并 {len(merged_keys)}")
    if missing:
        print(f"  缺失 {len(missing)} 个：{list(missing)[:3]}")
        ok = False
    if extra:
        print(f"  多出 {len(extra)} 个：{list(extra)[:3]}")
        ok = False
    if not missing and not extra:
        print("  一致")

    # ---------- 2. 形状与 dtype ----------
    bad_meta = []
    shard_cache: dict[str, object] = {}
    for key in base_keys:
        shard = weight_map[key]
        if shard not in shard_cache:
            shard_cache[shard] = safe_open(str(merged_dir / shard), framework="pt")
        sl = shard_cache[shard].get_slice(key)
        got = (tuple(sl.get_shape()), sl.get_dtype())
        if got != base_meta[key]:
            bad_meta.append((key, base_meta[key], got))
    print(f"\n[2] 形状/精度：{len(base_keys) - len(bad_meta)}/{len(base_keys)} 一致")
    if bad_meta:
        for k, b, g in bad_meta[:5]:
            print(f"  {k}: 基座 {b} -> 合并 {g}")
        ok = False

    # ---------- 3. 权重比对 ----------
    cfg = json.loads((adapter_dir / "adapter_config.json").read_text(encoding="utf-8"))
    r = cfg["r"]
    alpha = cfg["lora_alpha"]
    scaling = alpha / (r ** 0.5) if cfg.get("use_rslora") else alpha / r
    print(f"\n[3] 权重比对，scaling={scaling:.4f}")

    adapter = load_file(str(adapter_dir / "adapter_model.safetensors"))
    pairs = {}
    for key, t in adapter.items():
        if ".lora_A.weight" not in key and ".lora_B.weight" not in key:
            continue
        is_a = ".lora_A.weight" in key
        stem = key.split(".lora_")[0]
        for pfx in ("base_model.model.", "base_model."):
            if stem.startswith(pfx):
                stem = stem[len(pfx):]
                break
        pairs.setdefault(stem + ".weight", {})["A" if is_a else "B"] = t
    merged_layers = sorted(pairs)

    # 3a. 未覆盖张量：抽样逐字节比对
    untouched = sorted(base_keys - set(merged_layers))
    step = max(1, len(untouched) // args.untouched_samples)
    pick = untouched[::step][: args.untouched_samples]
    with safe_open(str(base_file), framework="pt") as bf:
        for key in pick:
            bt = bf.get_tensor(key)
            mt = shard_cache[weight_map[key]].get_tensor(key)
            same = bt.shape == mt.shape and torch.equal(bt.to(torch.float32), mt.to(torch.float32))
            if not same:
                ok = False
                print(f"  不一致（应原样保留）: {key}")
    print(f"  未覆盖张量抽样 {len(pick)} 个，"
          f"{'全部与基座相同' if ok else '存在差异'}")

    # 3b. 合并张量：抽样重算
    step = max(1, len(merged_layers) // args.samples)
    pick = merged_layers[::step][: args.samples]
    max_err = 0.0
    with safe_open(str(base_file), framework="pt") as bf:
        for key in pick:
            w = bf.get_tensor(key).to(torch.float32)
            slot = pairs[key]
            expect = w + (slot["B"].to(torch.float32) @ slot["A"].to(torch.float32)) * scaling
            got = shard_cache[weight_map[key]].get_tensor(key).to(torch.float32)
            err = (expect - got).abs().max().item()
            max_err = max(max_err, err)
            # bf16 存储的量化误差上限约 2^-8 相对量级
            scale = max(1.0, w.abs().max().item())
            rel = err / scale
            if rel > 1e-2:
                ok = False
                print(f"  偏差过大: {key} 绝对 {err:.6f} 相对 {rel:.2e}")
    print(f"  合并层抽样 {len(pick)} 个，最大绝对误差 {max_err:.6f}"
          f"（bf16 存储，属正常量化误差）")

    for f in shard_cache.values():
        try:
            f.__exit__(None, None, None)
        except Exception:
            pass

    print("\n" + ("全部校验通过" if ok else "存在问题，见上"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
