# -*- coding: utf-8 -*-
"""CDC-AI SFT 数据构建：把 seeds 合并、校验、分层切分。

产出：
  data/cdc_sft_train.jsonl
  data/cdc_sft_eval.jsonl
  data/dataset_stats.json

样本格式（OpenAI messages，assistant 段才计 loss）：
  {"id": "...", "category": "code|problem|datagen|project", "messages": [...]}
"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT
sys.path.insert(0, str(ROOT))

from seeds_code import SEEDS as CODE_SEEDS          # noqa: E402
from seeds_problem import SEEDS as PROBLEM_SEEDS    # noqa: E402
from seeds_datagen import SEEDS as DATAGEN_SEEDS    # noqa: E402
from seeds_project import SEEDS as PROJECT_SEEDS    # noqa: E402

SYSTEM = (
    "你是 CDC-AI，Code data creation 项目内置的编程助手，由 starryfast 与 CDC 团队训练。"
    "你擅长 C++ 数据生成器编写、算法题分析与造数据方案设计，回答只讲能落地的做法："
    "先给结论与代码，再补充关键原因；涉及工程细节时给出精确到函数/参数的做法，不写空话。"
)

ALL_SEEDS = (
    [("code", s) for s in CODE_SEEDS]
    + [("problem", s) for s in PROBLEM_SEEDS]
    + [("datagen", s) for s in DATAGEN_SEEDS]
    + [("project", s) for s in PROJECT_SEEDS]
)


def norm(rec: dict, category: str, idx: int) -> dict:
    """统一成 messages 结构，补 system，做基本清洗。"""
    if "messages" in rec:
        msgs = rec["messages"]
    else:
        msgs = [
            {"role": "user", "content": rec["q"].strip()},
            {"role": "assistant", "content": rec["a"].strip()},
        ]
    if not msgs or msgs[0]["role"] != "system":
        msgs = [{"role": "system", "content": SYSTEM}] + msgs
    for m in msgs:
        m["content"] = re.sub(r"\r\n", "\n", m["content"]).strip()
    return {
        "id": rec.get("id") or f"{category}_{idx:04d}",
        "category": rec.get("category", category),
        "messages": msgs,
    }


def check(rec: dict) -> list[str]:
    errs: list[str] = []
    msgs = rec["messages"]
    roles = [m["role"] for m in msgs]
    if roles[0] != "system":
        errs.append("首条不是 system")
    if "assistant" not in roles:
        errs.append("缺少 assistant")
    if roles[-1] != "assistant":
        errs.append("末条不是 assistant")
    for m in msgs:
        if not m["content"]:
            errs.append(f"空内容 role={m['role']}")
        if len(m["content"]) < 12:
            errs.append(f"内容过短 role={m['role']}")
    return errs


def main() -> int:
    seen_ids: set[str] = set()
    seen_q: set[str] = set()
    rows: list[dict] = []
    bad = 0

    for i, (cat, rec) in enumerate(ALL_SEEDS):
        item = norm(rec, cat, i)
        errs = check(item)
        if item["id"] in seen_ids:
            errs.append("id 重复")
        qkey = item["messages"][1]["content"] if len(item["messages"]) > 1 else ""
        if qkey and qkey in seen_q:
            errs.append("问题重复")
        if errs:
            bad += 1
            print(f"[SKIP] {item['id']}: {'; '.join(errs)}")
            continue
        seen_ids.add(item["id"])
        if qkey:
            seen_q.add(qkey)
        rows.append(item)

    random.seed(20261113)
    random.shuffle(rows)
    n_eval = max(8, int(len(rows) * 0.06))
    eval_rows = rows[:n_eval]
    train_rows = rows[n_eval:]

    for name, data in (("cdc_sft_train.jsonl", train_rows), ("cdc_sft_eval.jsonl", eval_rows)):
        p = OUT / name
        with p.open("w", encoding="utf-8", newline="\n") as f:
            for r in data:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"写出 {p.name}: {len(data)} 条")

    cat_cnt = Counter(r["category"] for r in rows)
    chars = sum(sum(len(m["content"]) for m in r["messages"]) for r in rows)
    stats = {
        "total": len(rows),
        "train": len(train_rows),
        "eval": len(eval_rows),
        "skipped": bad,
        "by_category": dict(cat_cnt),
        "approx_tokens": chars // 2,
        "avg_chars_per_sample": chars // max(1, len(rows)),
    }
    (OUT / "dataset_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
