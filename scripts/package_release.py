#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把工程整理成可直接推送到 GitCode / GitHub 的发布目录。

做四件事：
  1. 剔除模型权重、训练产物、虚拟环境
  2. 补齐 LICENSE / README / MODEL_CARD / docs
  3. 生成 CHECKSUMS.txt
  4. 打印体积与文件清单

用法：
  python scripts/package_release.py                # 打包到 dist/cdc-ai-v1
  python scripts/package_release.py --zip           # 额外产出 zip
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

INCLUDE_DIRS = ["data", "scripts", "configs", "docs"]
INCLUDE_FILES = ["README.md", "MODEL_CARD.md", "LICENSE", "requirements.txt", ".gitignore"]

# 这些即使落在 include 目录里也要排除
EXCLUDE_PATTERNS = [
    "*.jsonl", "*.safetensors", "*.bin", "*.gguf", "*.log",
    "__pycache__", "*.pyc", ".venv", "output", "models",
    "speed_results.json",
]


def skip(path: Path) -> bool:
    import fnmatch
    name = path.name
    for pat in EXCLUDE_PATTERNS:
        if fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(str(path), pat):
            return True
    return False


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dist" / "cdc-ai-v1"))
    ap.add_argument("--zip", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    n_files = 0
    total = 0

    for f in INCLUDE_FILES:
        src = ROOT / f
        if src.exists():
            shutil.copy2(src, out / f)
            n_files += 1
            total += src.stat().st_size

    for d in INCLUDE_DIRS:
        src_dir = ROOT / d
        if not src_dir.exists():
            continue
        for src in src_dir.rglob("*"):
            if src.is_dir() or skip(src):
                continue
            rel = src.relative_to(ROOT)
            dst = out / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            n_files += 1
            total += src.stat().st_size

    # 校验清单
    lines = []
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.name != "CHECKSUMS.txt":
            lines.append(f"{sha256(p)}  {p.relative_to(out).as_posix()}")
    (out / "CHECKSUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"输出目录 {out}")
    print(f"文件数   {n_files + 1}")
    print(f"总体积   {total/1024:.1f} KB")
    print("\n文件清单:")
    for p in sorted(out.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(out).as_posix():45s} {p.stat().st_size/1024:8.1f} KB")

    if args.zip:
        zpath = out.with_suffix(".zip")
        shutil.make_archive(str(out), "zip", out)
        print(f"\nzip 包   {zpath}  {zpath.stat().st_size/1024/1024:.1f} MB")

    print("\n下一步：")
    print("  git init && git add . && git commit -m 'CDC-AI v1'")
    print("  git remote add origin https://gitcode.com/starryfast/CDCAI.git")
    print("  git push -u origin master")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
