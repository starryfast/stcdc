# -*- coding: utf-8 -*-
"""生成 1 小时训练用的快速子集。

取舍逻辑：
  - 序列压到 256 token，单样本训练约 55~60s
  - 样本数按四类均衡抽 60 条，保证覆盖面不塌
  - 同类内优先保留「回答较短但结构完整」的样本，减少截断损失

产出 data/cdc_sft_train_fast.jsonl
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "cdc_sft_train.jsonl"
DST = ROOT / "cdc_sft_train_fast.jsonl"

# 四类配额，按原始比例缩放（26:26:25:18 → 17:17:16:10 = 60）
QUOTA = {"code": 17, "problem": 17, "datagen": 16, "project": 10}


def answer_len(row: dict) -> int:
    return len(row["messages"][-1]["content"])


def main() -> int:
    rows = [json.loads(l) for l in SRC.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_cat[r["category"]].append(r)

    picked: list[dict] = []
    for cat, quota in QUOTA.items():
        pool = sorted(by_cat.get(cat, []), key=answer_len)
        # 不用纯最短：取「偏短」但保留多样性——间隔抽样
        if len(pool) <= quota:
            chosen = pool
        else:
            step = len(pool) / quota
            chosen = [pool[min(len(pool) - 1, int(i * step))] for i in range(quota)]
            # 去重后不足则从剩余里补
            seen = {c["id"] for c in chosen}
            for c in pool:
                if len(chosen) >= quota:
                    break
                if c["id"] not in seen:
                    chosen.append(c)
                    seen.add(c["id"])
        picked.extend(chosen)

    picked.sort(key=lambda r: r["id"])
    with DST.open("w", encoding="utf-8", newline="\n") as f:
        for r in picked:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    alens = [answer_len(r) for r in picked]
    print(f"写出 {DST.name}: {len(picked)} 条")
    print(f"  分类: { {k: sum(1 for r in picked if r['category'] == k) for k in QUOTA} }")
    print(f"  回答长度 min={min(alens)} p50={sorted(alens)[len(alens)//2]} max={max(alens)}")
    print(f"  预计单样本 ~58s，{len(picked)} 条 ≈ {len(picked)*58/60:.0f} 分钟")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
