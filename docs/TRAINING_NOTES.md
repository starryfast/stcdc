# 训练笔记：在 16GB 笔记本上跑 Qwen3.5-2B QLoRA

> 记录实际踩到的坑与验证过程。每一条都对应一次失败。

## 环境基线

```
CPU      i9-13900H (14C/20T)
RAM      16 GB
GPU      Intel Iris Xe（torch 2.15.0+cpu，torch.xpu.is_available() == False）
OS       Windows 10
Python   3.13.14
torch    2.15.0+cpu
transformers 5.22.2
peft     0.21.2
bnb      0.50.2
```

---

## 坑 1：`apply_chat_template` 返回的不是 `list[int]`

**现象**：训练脚本正常启动，日志显示 `train=87`，但一步都不跑，collator 静默把所有样本判为无效。

**根因**：transformers 5.x 的 `apply_chat_template(tokenize=True)` 默认返回 **BatchEncoding（dict）**，不是 `list[int]`。

于是这段代码：

```python
full_ids   = tok.apply_chat_template(messages,      tokenize=True, ...)
prompt_ids = tok.apply_chat_template(messages[:-1], tokenize=True, ...)
if full_ids[: len(prompt_ids)] != prompt_ids:   # 比较的是 dict 的键，恒为 False
```

`list(full)` 得到的是 `['input_ids', 'attention_mask']`，两个键列表永远相等，前缀判断失效，走兜底分支也拿不到正确位置。更隐蔽的是 `tok.decode(list(full)[:30])` 会直接抛 `TypeError: 'str' object cannot be interpreted as an integer` —— 字符串键当然不是 token id。

**修法**：显式 `return_dict=False`。

```python
full_ids = tok.apply_chat_template(
    messages, tokenize=True, add_generation_prompt=False, return_dict=False
)
```

**为什么值得单独记**：这个 bug 不会报错，只会让训练「跑了几小时但什么都没学到」。必须有用例守着：

```bash
python scripts/test_collator.py
```

输出应类似：

```
[0] OK  total=1024 prompt=128 train=896 cond=(True,True,True,True)
     train_head: '**结论**：线段树 + 懒标记，`O((n+q) log n)`。树状'
```

`train_head` 是人眼验收点：如果打出来的是**问题**而不是**回答**，mask 就错了。

---

## 坑 2：bf16 在 CPU 上反传，慢到不可用

**现象**：`dtype=bfloat16` 加载后跑一次 fwd+bwd，10 分钟没有输出。

**原因**：Raptor Lake 没有 AMX，也没有 AVX512-BF16。PyTorch CPU 的 bf16 autograd 对多数算子会隐式转 fp32 再转回来，多出的拷贝把收益全吃掉。

**对比实测（前向，无梯度）**：

| 精度 | L=128 | L=512 |
| --- | --- | --- |
| fp32 | 4.27s | 11.40s |
| bf16 | 未跑完 | 未跑完 |

**结论**：CPU 训练用 fp32 计算。bf16 只适合「有 GPU」或「纯推理」场景。

---

## 坑 3：fp32 全精度模型 + L=512 反传直接 OOM

**现象**：

```
RuntimeError: [enforce fail at alloc_cpu.cpp:117]
data. DefaultCPUAllocator: not enough memory:
you tried to allocate 508559360 bytes.
```

508559360 / 4 / 512 = **248320**，正好是 Qwen3.5 的词表大小。

**根因**：logits 张量是 `[batch, seq, vocab]`。L=512、vocab=248320、fp32 时单个 logits 就是 **508 MB**，反传还要保存梯度和中间量。模型本身 fp32 占 8.5 GB，16 GB 内存根本不够。

**修法组合**：

| 手段 | 效果 |
| --- | --- |
| 4bit NF4 量化加载 | 模型 8.5 GB → 1.2 GB |
| gradient checkpointing | 不保存全部激活，反传时重算 |
| max_length 512 | logits 压到 508 MB |
| batch 1 | 无 padding 浪费，也无额外峰值 |

**关掉 checkpointing 会怎样**：省 30~40% 时间，但马上 OOM —— 同样的 508 MB 分配失败。**在这台机器上 ckpt 不是可选项，是必需项。**

---

## 坑 4：线性注意力层在 CPU 上没有 kernel

**日志**：

```
`causal_conv1d_fn` is falling back to its reference PyTorch implementation
because `causal_conv1d` is not installed. This is correct but much slower.

`chunk_gated_delta_rule` is falling back to its reference PyTorch implementation
because `flash-linear-attention` is not installed. This is correct but much slower.
```

Qwen3.5 的 24 层里有 **18 层是 Gated DeltaNet**（`linear_attention`），只有 6 层是全注意力。这两类 kernel 都只有 CUDA 实现，CPU 走纯 PyTorch 参考实现。

**实测结构**（`scripts/probe_step.py`）：

```
layers at model.language_model.layers: 24
layer0 type=Qwen3_5DecoderLayer
  linear_attn      Qwen3_5GatedDeltaNet      21.06M
  mlp              Qwen3_5MLP                37.75M
  input_layernorm  Qwen3_5RMSNorm             0.00M
  post_attention_layernorm Qwen3_5RMSNorm     0.00M
```

**装 `flash-linear-attention` 有用吗**：没用。它依赖 Triton，Triton 的 CPU 后端在 Windows 上不可用。`causal-conv1d` 同理，是 CUDA 扩展。

**实测前向成本**：

| 序列长度 | 耗时 | 边际成本 |
| --- | --- | --- |
| L=8 | 6.17s | 首次含预热 |
| L=32 | 2.76s | — |
| L=128 | 4.72s | 20 ms/token |
| L=512 | 11.40s | 18.6 ms/token |

L=8 的 6.17s 是首次调用的 kernel 初始化开销。真实边际成本约 **19 ms/token**，比同规模标准 Transformer 在 CPU 上慢 3~5 倍。

---

## 坑 5：`grad_accum=8` 让 95 条数据只更新 11 次

**问题**：87 条训练样本、batch 1、`grad_accum=8` → 每 epoch 只有 **11 次参数更新**。1 epoch 训练意味着模型只被调整 11 次，学不动。

**修正**：`grad_accum=2` → 44 次更新。总耗时不变（时间是「样本数 × 单样本耗时」，与累积步数无关），但学习信号密度翻 4 倍。

**通用规则**：小数据集 SFT 时，先算 `样本数 / (batch × grad_accum)`，**低于 30 就该降 accum**。参数更新次数太少，loss 曲线会呈现「每个点掉一大截」的锯齿状。

---

## 坑 6：pip 26 + 清华镜像 = 装不上

```
ERROR: Could not find a version that satisfies the requirement torch (from versions: none)
```

清华 PyPI 镜像返回 200，但 pip 26.1.2 解析不出任何版本。同样的包换阿里云立刻成功：

```bash
# 失败
pip install torch -i https://pypi.tuna.tsinghua.edu.cn/simple

# 成功
pip install torch -i https://mirrors.aliyun.com/pypi/simple
```

腾讯云 `mirrors.cloud.tencent.com/pypi/simple` 也可用。**这不是网络问题，是索引格式兼容问题。**

---

## 坑 7：模型下载的并发分片

ModelScope 单线程实测 9.7 MB/s，4.55 GB 要 8 分钟。改 8 段并发 Range 请求后压到 **5 分 21 秒**，完成后 `sha256sum` 与官方一致：

```
aa33250c4fc64891ddfaba3a314fd9542ea371843c387178b425fbcc5ed680b1
```

分片下载的关键是**合并后必须校验 sha256**。少一个字节的模型能加载、能前向、能出结果，只是答案是错的 —— 这是最难查的一类故障。

---

## 坑 8：守护脚本 trim 训练进程 = 负优化

**现象**：为了「边训练边优化内存」，写了个守护进程，在系统内存超过阈值时对训练进程调用
`SetProcessWorkingSetSize(h, -1, -1)`。结果单步耗时从 **69 秒飙到 748 秒**，ETA 从 100 分钟变成 18 小时。

**根因**：`SetProcessWorkingSetSize(-1,-1)` 会把进程的物理页标记为可换出。PyTorch 的 4.5 GB 权重
一旦被换到 pagefile，下一次前向就要**从磁盘重新读一遍**。这不是「释放内存」，是「把热数据踢出内存」。

实测数据：

| 状态 | 单步耗时 | 训练进程 RSS |
| --- | --- | --- |
| 正常 | 69 s | 7.8 GB |
| 被 trim 后第 1 步 | 748 s | 0.5 GB |
| 恢复中第 2 步 | 402 s | 7.7 GB |
| 恢复中第 3 步 | 312 s | 7.6 GB |

要 4~5 步、十几分钟才缓过来。而且期间系统内存并没真的变宽裕——只是把压力转移到了磁盘 IO。

**修法**：守护只做三件事——防休眠、监控、告警。**绝不碰训练进程的内存**。

```python
# 错：trim 训练进程
if vm.percent >= 90:
    trim_proc(train_proc)          # ← 单步 69s → 748s

# 对：只告警，让人决定关哪个程序
if vm.percent >= 99 and not warned:
    say("[warn] 内存接近上限，建议手动关闭浏览器；守护不会 trim 训练进程")
    warned = True
```

**什么时候 trim 才有意义**：进程已经结束、或者是一个长时间 idle 的 GUI 程序。
对正在跑矩阵乘法的训练进程，trim 是纯粹的反向优化。

**顺带一个 bug**：`find_train_proc()` 最初按「cmdline 含 `train_qlora`」匹配，
结果把 `python -c "...train_qlora..."` 这种查询命令也匹配上了，日志里 RSS 一直显示 0 MB，
trim 全打空。修法是**同时排除 `-c` 调用、并取内存占用最大的候选**：

```python
cands = [p for p in cands if " -c " not in cmd]
return max(cands, key=lambda p: p.info["memory_info"].rss)
```

```yaml
load_4bit: true          # nf4 + double quant
compute_dtype: float32
train_dtype: float32
lora_r: 16
lora_alpha: 32
max_length: 512
batch_size: 1
grad_accum: 2
epochs: 1
lr: 2.0e-4
grad_checkpoint: true
num_threads: 18
```

| 指标 | 实测 |
| --- | --- |
| 模型加载 | 12.7s（4bit，从本地 SSD） |
| 可训练参数 | 16.82M / 2230M = 0.7542% |
| 单样本 fwd+bwd（L=512，含 ckpt） | 84~94s |
| 首步 loss | 1.5648 |
| 第 2 步 loss | 1.0566 |
| 内存峰值 | 7.2 GB |

---

## 两轮训练的最终配置与实测

### v1：链路验证（30 步）

| 项 | 值 |
| --- | --- |
| 数据 | 60 条 fast 子集 |
| 序列长度 | 256 |
| 步数 / 耗时 | 30 步 / 34.4 min |
| 单步 | 68.9 s |
| `lora_B` 平均范数 | 0.1611 |

### v2：续训（44 步）

| 项 | 值 |
| --- | --- |
| 数据 | 87 条全量 |
| 序列长度 | 160（内存压力下的取舍） |
| 步数 / 耗时 | 44 步 / 93.8 min |
| 单步 | 89~123 s |
| `lora_B` 平均范数 | **0.2170（+34.7%）** |

### 序列长度对速度的影响（实测，同一台机器）

| max_length | 单步（2 样本） | 备注 |
| --- | --- | --- |
| 512 + ckpt | 218.8 s | logits 508 MB，内存临界 |
| 512 无 ckpt | — | **OOM**，卡在 508 MB 分配 |
| 256 + ckpt | 68.9 s | v1 用的配置 |
| 256 无 ckpt | — | 系统内存 96.9%，随时会崩 |
| 256 + ckpt（冷启动 + 续训） | 312~402 s | 内存吃紧时会掉到 1/5 速度 |
| 160 + ckpt | 89~123 s | v2 用的配置 |

**结论**：`max_length` 是唯一有效的速度旋钮，每降 40% 大约省 25~30% 时间；
关掉梯度检查点在这台机器上完全不可行，不是「快一点」而是「直接崩」。

---

## 如果换一台有 GPU 的机器

这套脚本不用改，只调配置：

```yaml
load_4bit: true
compute_dtype: bfloat16
train_dtype: bfloat16
max_length: 2048
batch_size: 8
grad_accum: 2
epochs: 3
lr: 1.0e-4
num_threads: 0
device: cuda
```

单卡 24GB 上，同一份数据预计 10~15 分钟跑完 3 epoch，比 CPU 快 **50 倍以上**。

真正的差别不在算力，在 `flash-linear-attention` 和 `causal_conv1d` 这两个 kernel 能不能用上 —— CPU 上它们永远缺位。
