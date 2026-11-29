# -*- coding: utf-8 -*-
"""校验 SFT collator：prompt 必须全是 -100，assistant 必须是真实 token。

这一步不做，训练跑几小时也可能在学「复述问题」。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from train_qlora import Cfg, SftCollator, build_rows  # noqa: E402


def main() -> int:
    from transformers import AutoTokenizer

    cfg = Cfg()
    tok = AutoTokenizer.from_pretrained(cfg.model_dir, trust_remote_code=True)
    rows = build_rows(cfg.train_file)[:5]
    col = SftCollator(tok, max_length=1024)

    print(f"样本数 {len(rows)}\n")
    ok_all = True

    for i, row in enumerate(rows):
        batch = col([row])
        if not batch:
            print(f"[{i}] collator 返回空，样本被判无效")
            ok_all = False
            continue
        ids = batch["input_ids"][0].tolist()
        labels = batch["labels"][0].tolist()

        n_mask = sum(1 for x in labels if x == -100)
        n_train = len(labels) - n_mask

        # 1) 至少有一个可训练 token
        cond1 = n_train > 0
        # 2) -100 必须集中在前面（prompt 段），后面不能出现 -100
        first_train = next((j for j, x in enumerate(labels) if x != -100), None)
        cond2 = first_train is not None and all(x != -100 for x in labels[first_train:])
        # 3) 可训练段的 token 要和 input_ids 完全一致
        cond3 = all(labels[j] == ids[j] for j in range(len(labels)) if labels[j] != -100)
        # 4) prompt 段长度应大于 0（system + user 至少几十个 token）
        cond4 = n_mask > 10

        status = "OK " if all([cond1, cond2, cond3, cond4]) else "BAD"
        if status == "BAD":
            ok_all = False
        print(f"[{i}] {status} total={len(ids)} prompt={n_mask} train={n_train} "
              f"cond=({cond1},{cond2},{cond3},{cond4})")

        # 打印解码后的可训练段开头，人工确认是 assistant 回答而非问题
        seg = tok.decode([x for x in labels[first_train:first_train + 24] if x != -100])
        print(f"     train_head: {seg!r}")

    # 反例：故意把 messages 改成只有 user，看是否被正确判无效
    bad_row = {"messages": [
        {"role": "system", "content": "x" * 50},
        {"role": "user", "content": "只有问题，没有回答"},
    ]}
    b = col([bad_row])
    print(f"\n反例（无 assistant）：{'正确返回空' if not b else '错误地产生了训练信号'}")

    print("\n结论:", "全部通过" if ok_all else "存在问题，先修再训")
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
