# -*- coding: utf-8 -*-
"""把分片的 safetensors 合并成单个 model.safetensors。

为什么不用 torch.load + save_file：
    save_file 需要把所有张量先读进内存，4.3 GB 模型 + 4.3 GB 输出 = 8.6 GB，
    16 GB 机器上必然 OOM。这里直接操作 safetensors 的二进制格式：
    只搬字节，不解码张量，峰值内存只有几十 MB。

safetensors 文件结构：
    [8 字节小端 header 长度 N][N 字节 JSON header][连续的张量数据]

用法：
    python scripts/merge_shards_single.py \
        --src output/CDCAI-Qwen3.5-2B-v3 \
        --out 发布/CDCAI-Qwen3.5-2B-v3-single
"""
from __future__ import annotations

import argparse
import json
import shutil
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def read_header(path: Path) -> tuple[dict, int]:
    """返回 (header dict, 数据区起始偏移)。"""
    with path.open("rb") as f:
        raw = f.read(8)
        if len(raw) != 8:
            raise SystemExit(f"{path.name} 不是合法的 safetensors")
        n = struct.unpack("<Q", raw)[0]
        header = json.loads(f.read(n).decode("utf-8"))
    return header, 8 + n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "output" / "CDCAI-Qwen3.5-2B-v3"))
    ap.add_argument("--out", default=str(ROOT / "发布" / "CDCAI-Qwen3.5-2B-v3-single"))
    args = ap.parse_args()

    src = Path(args.src)
    out = Path(args.out)

    index_path = src / "model.safetensors.index.json"
    if not index_path.exists():
        raise SystemExit(f"{src} 里没有 model.safetensors.index.json，可能已经是单文件")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    shard_names: list[str] = sorted(set(index["weight_map"].values()))
    log(f"共 {len(shard_names)} 个分片，{len(index['weight_map'])} 个张量")

    # ---- 第一遍：读所有分片的 header，算出总数据区大小 ----
    plans = []          # [(shard_path, data_start, header)]
    combined: dict[str, dict] = {}
    offset = 0
    for name in shard_names:
        p = src / name
        header, data_start = read_header(p)
        meta = header.pop("__metadata__", None)
        if meta is not None and "__metadata__" not in combined:
            combined["__metadata__"] = meta
        for tname, info in header.items():
            if tname in combined:
                raise SystemExit(f"张量重复：{tname}")
            size = info["data_offsets"][1] - info["data_offsets"][0]
            combined[tname] = {
                "dtype": info["dtype"],
                "shape": info["shape"],
                "data_offsets": [offset, offset + size],
            }
            offset += size
        plans.append((p, data_start, header))
        log(f"  {name}: {len(header)} 个张量，数据区从 {data_start} 开始")

    log(f"合并后数据区 {offset/1024/1024/1024:.3f} GB，张量 {len(combined)} 个")

    # ---- 第二遍：写 header + 逐张量搬字节 ----
    out.mkdir(parents=True, exist_ok=True)
    target = out / "model.safetensors"
    header_bytes = json.dumps(combined, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # safetensors 要求 header 8 字节对齐（填充空格）
    pad = (-len(header_bytes)) % 8
    header_bytes += b" " * pad

    t0 = time.time()
    with target.open("wb") as fo:
        fo.write(struct.pack("<Q", len(header_bytes)))
        fo.write(header_bytes)
        for p, data_start, header in plans:
            with p.open("rb") as fi:
                for tname, info in header.items():
                    rel_start, rel_end = info["data_offsets"]
                    fi.seek(data_start + rel_start)
                    remaining = rel_end - rel_start
                    while remaining:
                        chunk = fi.read(min(8 * 1024 * 1024, remaining))
                        if not chunk:
                            raise SystemExit(f"{p.name} 读取中断：{tname}")
                        fo.write(chunk)
                        remaining -= len(chunk)
    log(f"写出 {target.name}：{target.stat().st_size/1024/1024/1024:.3f} GB，{time.time()-t0:.0f}s")

    # ---- 复制配置，去掉 index ----
    for f in src.iterdir():
        if f.is_file() and f.name not in ("model.safetensors.index.json",) and not f.name.startswith("model-"):
            shutil.copy2(f, out / f.name)
    info = {
        "source_shards": shard_names,
        "tensors": len(combined),
        "bytes": offset,
        "merged_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (out / "merge_single_info.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    log(f"配置已复制，输出目录 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
