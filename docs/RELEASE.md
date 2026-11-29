# CDC-AI v1 发布说明

> 发布日期：2026-11-13
> 基座：Qwen3.5-2B（Apache-2.0）
> 方法：QLoRA 4bit / 16.82M 可训练参数 / 纯 CPU 训练

---

## 一句话

把 Qwen3.5-2B 掰成 CDC 专用工程师：**问它造数据的事，它给具体做法，不给空话。**

---

## 训练了什么

95 条手写样本，四类均衡：

| 类别 | 条数 | 训练目标 |
| --- | --- | --- |
| `code` | 26 | C++ / Win32 / PHP / JS 的可运行代码 |
| `problem` | 26 | 算法题分析：约束反推复杂度 → 算法 → 边界 → 造数据 |
| `datagen` | 25 | 造数据方法论：分档、定向 hack、自检 |
| `project` | 18 | CDC 项目工程细节与 18 条红线 |

数据全部来自 CDC 项目两年的真实工程沉淀，无外部语料、无模板扩写。

---

## 训练配置

```yaml
base:         Qwen3.5-2B
quant:        4bit NF4 + double quant
lora:         r=16 / alpha=32 / dropout=0.05
targets:      q,k,v,o,gate,up,down + in_proj_qkv,z,a,b + out_proj（12 个）
excluded:     visual / mtp / lm_head
max_length:   512
batch:        1 × grad_accum 2
lr:           2e-4
epochs:       1
checkpoint:   开
```

---

## 训练环境

| 项 | 配置 |
| --- | --- |
| CPU | Intel i9-13900H（14C/20T） |
| 内存 | 16 GB |
| GPU | Intel Iris Xe（**未使用**，torch 为 +cpu 构建） |
| 系统 | Windows 10 |
| 单样本 fwd+bwd | 84~94s（L=512） |
| 内存峰值 | 7.2 GB |

> 这不是「推荐配置」，是「最低可用配置」。有 GPU 的话同一套脚本 10 分钟跑完。

---

## 怎么用

```bash
git clone <repo>
cd cdc-ai

# 1. 下模型
modelscope download --model Qwen/Qwen3.5-2B --local_dir models/Qwen3.5-2B

# 2. 装环境
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple

# 3. 重建数据
cd data && python build_dataset.py && cd ..

# 4. 训练
python scripts/train_qlora.py --config configs/qlora_cdc.yaml

# 5. 推理
python scripts/infer.py --bench
```

---

## 实测效果

<!-- RELEASE_BENCH -->

---

## 已知局限

1. **95 条数据覆盖的是高频问题**，长尾题型会答偏。
2. **2B 上限真实存在**，多步算法推导仍会错。
3. **序列压到 512**，长回答的尾部学习不充分。
4. **单轮训练**，多轮对话能力等同基座。
5. **可能过度套模板**：简单问题也会用「结论 + 表格 + 代码块」的结构回答。

---

## 后续计划

| 优先级 | 内容 |
| --- | --- |
| 高 | 扩充到 300+ 条，补长推导与错误诊断样本 |
| 高 | 加多轮对话样本 |
| 中 | 用真实用户提问（反馈表单脱敏）替换部分自造题 |
| 中 | 在有 GPU 的机器上跑 3 epoch + max_length 2048 |
| 低 | 导出 GGUF，方便本地 llama.cpp 部署 |

---

## 致谢

- Qwen 团队开源 Qwen3.5-2B
- HuggingFace transformers / peft / accelerate
- ModelScope 提供国内镜像

---

## 相关链接

- 团队官网：https://www.mjhcsp.xyz
- CDC 官网：https://cdcgw.mjhcsp.xyz
- 代码仓库：https://gitcode.com/starryfast
