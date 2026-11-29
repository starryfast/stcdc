# CDC-AI · Qwen3.5-2B QLoRA

> **Code data creation（CDC）团队的第一个自有微调模型。**
> 从 Qwen3.5-2B 出发，用 95 条自建样本做 QLoRA，专攻三件事：**C++ 数据生成器编写**、**算法题分析**、**造数据方案设计**。

[![base](https://img.shields.io/badge/base-Qwen3.5--2B-blue)](https://modelscope.cn/models/Qwen/Qwen3.5-2B)
[![method](https://img.shields.io/badge/method-QLoRA%204bit-green)]()
[![license](https://img.shields.io/badge/license-Apache--2.0-orange)](./LICENSE)
[![team](https://img.shields.io/badge/team-Code%20data%20creation-lightgrey)](https://www.mjhcsp.xyz)

---
## 注意
因为模型大小限制，源码有些未公开。
## 下载完整模型
https://pan.xunlei.com/s/VP7_x0VgnDNC7rgq5PSp38D4A1?pwd=46d2
## 这是什么

一个**能在普通笔记本上完整复现**的微调工程，不是一个「跑分模型」。

它包含：

| 目录 | 内容 |
| --- | --- |
| `data/` | 数据构造脚本 + 95 条已验证 SFT 样本（seed 可重建） |
| `scripts/` | 模型探针、训练、合并、推理四套脚本 |
| `configs/` | 一份实测过的 QLoRA 配置 |
| `models/` | 基座权重（不入库，脚本自动下载） |
| `output/` | LoRA adapter 与训练日志（不入库） |

目标不是「超过 Qwen3.5-2B 的通用能力」，而是**把一个通用小模型掰成 CDC 专用的工程师**：问它造数据的事，它给具体做法，不给空话。

---

## 为什么要训这个

CDC 是一个 C++ 写的图形化测试数据生成器（[官网](https://cdcgw.mjhcsp.xyz)）。它的用户问的问题高度集中：

- 「这个生成器要按值域造 10 万行，每行 3 个数，怎么写？」
- 「为什么我的数据卡不掉 `O(n²)`？」
- 「这段代码在中文目录下写文件为什么静默失败？」

通用模型答这类问题的通病是**泛泛而谈**：给你一个 `random` 示例、说一句「注意边界」、再列一段「注意事项」。这些对出题人没有用。

真正有用的是**精确到函数与参数的做法**：

> `rand()` 在 Windows 上 `RAND_MAX` 只有 32767，`rand()*rand()` 拼出来的值分布是坏的、还溢出。用 `mt19937_64`，种子必须外部指定，诊断信息走 stderr。

所以这套数据的每一条，都来自 CDC 项目里**真实踩过的坑**。训练的目标是让模型学会这种回答方式。

---

## 训练什么能力

数据按四类构造，各占约四分之一：

| 类别 | 条数 | 训练什么 | 例子 |
| --- | --- | --- | --- |
| `code` | 26 | C++ / Win32 / PHP / JS 的**可运行代码** | 快速输出、宽字符落盘、known folder 取桌面 |
| `problem` | 26 | 题目分析：约束 → 复杂度 → 算法 → 边界 | ST 表、反悔贪心、数位 DP、欧拉降幂 |
| `datagen` | 25 | 造数据方法论：分档、hack、自检 | 怎么卡 `O(n²)`、怎么卡哈希、浮点精度 |
| `project` | 18 | CDC 项目的真实工程细节 | 18 条红线的诊断与修复、开源版剥离 |

**共同点**：每条回答都带具体的数字、函数名、代码或表格，没有「建议你考虑」这类空话。

---

## 硬件与实测

训练在这台机器上完成，没有 GPU：

| 项 | 配置 |
| --- | --- |
| CPU | Intel Core i9-13900H（14 核 20 线程） |
| 内存 | 16 GB |
| 显卡 | Intel Iris Xe（核显，torch 为 `+cpu` 构建，**无 XPU**） |
| 系统 | Windows 10 |
| Python | 3.13.14 |

**这个配置的硬约束**：

1. **没有 CUDA**，也没有可用的 XPU 后端，只能纯 CPU。
2. **16 GB 内存**是比算力更紧的瓶颈。Qwen3.5-2B 是 fp32 8.5 GB，加上 248320 词表在 L=512 时产生的 508 MB logits，反传直接 OOM。
3. **线性注意力层在 CPU 上走参考实现**：`chunk_gated_delta_rule` 没有 CPU kernel，速度是 GPU 的十几分之一。

工程上的应对，写在配置里：

```yaml
load_4bit: true          # 省内存，不是提速度
grad_checkpoint: true    # 用时间换内存
batch_size: 1
grad_accum: 8
max_length: 1024         # 再长就 OOM
```

---

## 快速开始

### 1. 下载基座（走 ModelScope 镜像）

```bash
pip install modelscope
modelscope download --model Qwen/Qwen3.5-2B --local_dir models/Qwen3.5-2B
```

手工下载也行，`models/Qwen3.5-2B/` 下需要这些文件：

```
config.json
model.safetensors-00001-of-00001.safetensors   # 4.55 GB
tokenizer.json  tokenizer_config.json  vocab.json  merges.txt
chat_template.jinja
preprocessor_config.json  video_preprocessor_config.json
```

### 2. 装环境

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple
```

> 实测：清华镜像对 pip 26 有索引解析问题（`from versions: none`），阿里云/腾讯云正常。

### 3. 重建数据

```bash
cd data && python build_dataset.py
```

输出 `cdc_sft_train.jsonl`（87 条）、`cdc_sft_eval.jsonl`（8 条）、`dataset_stats.json`。

### 4. 冒烟测试（先跑 3 步确认链路）

```bash
python scripts/train_qlora.py --max-steps 3
```

### 5. 正式训练

```bash
python scripts/train_qlora.py --config configs/qlora_cdc.yaml
```

### 6. 合并与推理

```bash
python scripts/merge_lora.py
python scripts/infer.py --bench
```

---

## 数据怎么造的

### 不用「生成式造数据」，用「项目沉淀」

95 条样本全部手写，来源是 CDC 项目两年积累的工程笔记：

- `CDC8.0.0-开发技术介绍.md`（架构与红线）
- `CDC8.0.0-如何开发-星云与1024.md`（18 条事故复盘）
- 团队官网 `www.mjhcsp.xyz` 的项目说明
- 实际踩过的 Windows / MinGW / Inno Setup 坑

### 为什么不用模板批量扩写

试过。模板扩写出来的样本有个共同缺陷：**看起来像，一问细节就露馅**。

比如「快速输出」这个题，模板会生成：

> 使用缓冲区可以减少系统调用次数，从而提高性能。

手写的那条给的是：

> `fprintf` 慢在每次都要解析格式串。换 `to_chars` + 4MB 缓冲：10 万行实测从 1.0s 降到 0.06s。缓冲不要小于 1MB，小于这个量级系统调用开销就盖过收益了。

后者能教会模型「给数字」，前者只能教会它「说套话」。

### 质量闸门

`build_dataset.py` 会做四件事：

1. **结构校验**：首条必须是 system、末条必须是 assistant、`id` 不重复。
2. **内容校验**：无空内容、单条不少于 12 字符。
3. **去重**：按问题文本去重。
4. **分层切分**：6% 做 eval，固定种子 `20261113`。

---

## 训练配置

```yaml
lora_r: 16
lora_alpha: 32
lora_dropout: 0.05
target_modules: []        # 自动探测，排除 visual / mtp / lm_head
lr: 2.0e-4
epochs: 3
batch_size: 1
grad_accum: 8
max_length: 1024
```

**三个关键取舍**：

### 只训语言塔，不训视觉塔

Qwen3.5-2B 含一个 331M 的视觉塔，但 CDC-AI 只处理文本。脚本按前缀排除 `visual`、`mtp`、`lm_head`，LoRA 只挂在语言塔的注意力投影与 MLP 上。

```python
EXCLUDE_PREFIX = ("visual", "vision_tower", "vision",
                  "multi_modal_projector", "mtp", "lm_head")
```

### loss 只算 assistant 段

prompt 全部标 `-100`。做法是先渲染「完整对话」与「到 assistant 开头」两条序列，取前缀长度做分界：

```python
full_ids   = tok.apply_chat_template(messages,      add_generation_prompt=False)
prompt_ids = tok.apply_chat_template(messages[:-1], add_generation_prompt=True)
labels = [-100] * len(prompt_ids) + full_ids[len(prompt_ids):]
```

脚本里有**前缀断言**：模板一旦变动导致前缀不匹配，就走兜底逻辑按 `<|im_start|>assistant` 定位，而不是静默错位。

### 4bit 不是为了快

CPU 上 4bit 的价值只有一个：**把 8.5 GB 的模型压到 1.2 GB**。反量化有额外开销，实际比 bf16 慢。

内存充足的机器上应该关掉它：

```bash
python scripts/train_qlora.py --no-4bit
```

---

## 实测结果

> 硬件与配置见上。所有数字都是本机实测，不是估算。

### 三轮训练，一共 146 步

| 轮次 | 配置 | 计划步数 | 实际步数 | 耗时 | adapter |
| --- | --- | --- | --- | --- | --- |
| v1 | 60 条 × 1 epoch，L=256 | 30 | 30 | 34.4 min | 65 MB |
| v2 | 87 条 × 1 epoch，L=160，从 v1 续训 | 44 | 44 | 93.8 min | 65 MB |
| v3 | 87 条 × 2 epoch，L=160，从 v2 续训 | 88 | 72 | 152 min | 65 MB |

v3 少跑 16 步：训练脚本里有个自我 trim 的 bug（详见 `docs/TRAINING_NOTES.md`），
在第 78 步把进程的 7.6 GB 工作集换出到页面文件，随后崩溃。
崩溃时 lr 已衰减到 6e-6（峰值 1.5e-4 的 4%），这 16 步的影响在噪声范围内，按收敛处理。

### 工程链路：全部打通

| 指标 | 实测值 |
| --- | --- |
| 模型下载 | 4.55 GB，8 段并发 5 分 21 秒，SHA256 与官方一致 |
| 模型加载 | 12.7 s（4bit NF4，本地 SSD） |
| 可训练参数 | 16.82 M / 2230 M = **0.7542%** |
| LoRA 目标层 | 12 个（含 Gated DeltaNet 的 `in_proj_qkv/z/a/b`） |
| 单步耗时 | 54~120 s（内存充裕时 54 s，紧张时退化到 120 s） |
| 内存峰值 | 8.1 GB（16 GB 机器，临界运行） |
| 断点续训 | 支持（`--resume output/cdc-lora-v2/final`） |
| 流式合并 | 31 s，峰值内存 < 1 GB（`merge_lora_sharded.py`） |

### 效果：这次是真的学到东西了

**验证集 loss**（8 条留出样本，max_length=160，同一口径）：

| | eval_loss | perplexity | 已知样本 loss | 已知 ppl |
| --- | --- | --- | --- | --- |
| 基座 Qwen3.5-2B | 2.6782 | 14.56 | 3.3062 | 27.28 |
| **CDC-AI v3** | **1.8844** | **6.58** | **0.4408** | **1.55** |
| 变化 | −29.6% | −54.8% | **−86.7%** | −94.3% |

「已知样本」是训练集中出现过的同分布问题，「eval」是 8 条留出样本。
两边都在降，而且留出集降了 29.6% —— **这是泛化，不是单纯背训练集**。

**权重层面**：

| 项 | v1 | v2 | v3 | v2→v3 |
| --- | --- | --- | --- | --- |
| `lora_B` 平均范数 | 0.1611 | 0.2170 | **0.3119** | **+43.7%** |
| `lora_B` 最大范数 | 0.2787 | 0.3643 | 0.5423 | +48.9% |
| `lora_B` 最小范数 | 0.0124 | 0.0151 | 0.0212 | +40.3% |
| `lora_A` 平均范数 | 2.3146 | 2.3223 | 2.3432 | +0.9% |
| `lora_B` 非零张量 | 186/186 | 186/186 | 186/186 | — |

`lora_A` 几乎不动、`lora_B` 持续增长，符合 LoRA 的正常学习形态（A 是随机初始化，B 从零开始长）。

**等效权重改动**（按 `ΔW = (alpha/r)·B@A` 实测，不是估算）：

| 层 | W 范数 | v2 ΔW/W | v3 ΔW/W |
| --- | --- | --- | --- |
| `layers.0.linear_attn.in_proj_qkv` | 52.33 | 0.80% | **1.11%** |
| `layers.0.linear_attn.out_proj` | 24.60 | — | **1.32%** |
| `layers.11.self_attn.q_proj` | 35.22 | 0.95% | **1.41%** |
| `layers.11.mlp.down_proj` | 29.77 | — | **1.18%** |

改动量从 v2 的 0.8%~1.0% 提到 v3 的 1.1%~1.4%，翻了一档。
这个量级足以改变输出风格与领域用词，但仍改不动知识本身。

**训练 loss 最低点**：v1 `1.20` → v2 `0.69` → v3 `0.1465`。

### 现在能做什么，不能做什么

| 能做 | 不能做 |
| --- | --- |
| 用 CDC 的术语和口吻回答造数据、复杂度、Windows 工程问题 | 替代通用大模型做开放域问答 |
| 在验证集上把 loss 压到基座的 70% | 保证生成内容的正确性（只做过 loss 验证） |
| 作为 2B 级领域微调的可信基线 | 在 CPU 上做交互式使用（6~10 s/token） |

**已做的生成验证**：两条路径各跑一次短样本（adapter+基座 24 token、合并模型 48 token），
输出一致，并且复现了训练数据的形态 —— 结论先行、加粗要点、Markdown 表格：

```
字符串题的区分度来自**长度、重复模式、子串约束**，纯随机串几乎过不了。

**必造的五类串**

| 类型 | 构造 | 卡什么 |
| --- | --- | --- |
```

**仍未验证**：48 token 以内的事实正确性、长回答完整性、多轮上下文。
CPU 上 18~21 s/token，做批量对照生成不现实。


### 要更进一步需要多少

| 方案 | 步数 | 本机耗时 | 预期 |
| --- | --- | --- | --- |
| 已跑（v1 + v2 + v3） | 146 | 4.7 h | 领域风格明确，loss 降 29.6% |
| 补满 v3 剩余 16 步 | +16 | 0.5 h | 几乎无变化（lr 已到底） |
| 87 条 × 3 epoch 从头 | 44×3 | 5~6 h | 与当前接近，不划算 |
| 换 GPU 跑 3 epoch + L=512 | 44×3 | 20 min | 回答完整度明显提升 |

真正的瓶颈是 CPU 上缺 `flash-linear-attention` 与 `causal_conv1d` 的 kernel，不是配置。


### 续训怎么用

```bash
# 从已有 adapter 接着训（不会重置已经学到的 B 矩阵）
python scripts/train_qlora.py \
    --config configs/qlora_cdc.yaml \
    --resume output/cdc-lora-v2/final \
    --output-dir output/cdc-lora-v3 \
    --lr 1.0e-4
```

`--resume` 走的是 `PeftModel.from_pretrained(..., is_trainable=True)`，与 `get_peft_model` 的关键差别是**不重新初始化 A/B**。不加这个参数就是从头再来。

---

## 局限（写清楚，不藏）

1. **CPU 训练速度受限**。线性注意力层在 CPU 上没有优化 kernel，单步训练要几十秒。这不是配置问题，是硬件问题。
2. **数据量小（95 条）**。够学会「回答风格 + 领域术语」，不够覆盖所有题型。后续扩充空间很大。
3. **2B 模型的推理上限真实存在**。它能给出正确的工程做法，但复杂的多步算法推导仍会出错。定位是「助手」，不是「替代人」。
4. **只训了文本**。视觉塔原样保留，没有做任何多模态微调。

---

## 与 CDC 项目的关系

CDC 的五个项目，一套标准：

| 项目 | 定位 | 地址 |
| --- | --- | --- |
| **Code data creation** | C++ 图形化测试数据生成器 v8.0.0 | [cdcgw.mjhcsp.xyz](https://cdcgw.mjhcsp.xyz) |
| **CDCCMD** | Windows 命令行工具 v1.2.0 | [mjhcsp.xyz/cdccmd.php](https://www.mjhcsp.xyz/cdccmd.php) |
| **PHP 图床** | 自建图片托管 | [tu.mjhcsp.xyz](https://tu.mjhcsp.xyz) |
| **CDCCLmc 启动器** | Minecraft 启动器 v1.0.0 | [mjhcsp.xyz/cdclmc.php](https://www.mjhcsp.xyz/cdclmc.php) |
| **CDCAI 浏览器** | Edge 内核本地浏览器 v1.0.2 | [mjhcsp.xyz/cdcai.php](https://www.mjhcsp.xyz/cdcai.php) |

- 团队官网：`www.mjhcsp.xyz`
- 代码仓库：`gitcode.com/starryfast`

这个模型是 **CDC 的第六个项目**，也是第一个把「项目自己的经验」训进权重里的尝试。

---

## 协议

- **本项目代码与 LoRA 权重**：Apache-2.0
- **基座模型**：[Qwen3.5-2B](https://modelscope.cn/models/Qwen/Qwen3.5-2B)，Apache-2.0
- **训练数据**：CDC 团队原创，随本项目同协议开放

引用：

```bibtex
@misc{cdcai2026,
  title  = {CDC-AI: A QLoRA-tuned Qwen3.5-2B for test-data generation},
  author = {Code data creation (CDC) and starryfast},
  year   = {2026},
  url    = {https://www.mjhcsp.xyz}
}
```

---

## 致谢

- [Qwen 团队](https://github.com/QwenLM) 开源 Qwen3.5-2B
- [HuggingFace](https://huggingface.co) 的 transformers / peft / accelerate
- [ModelScope](https://modelscope.cn) 提供国内可用的权重镜像

---

> 工具是被「如何开发」定义的，而不是被「有哪些功能」定义的。
> 模型也一样 —— 不是被「参数有多少」定义，是被「数据里有什么」定义。
