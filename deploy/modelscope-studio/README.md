---
domain:
- NLP
- Agent
tags:
- Qwen3.5
- QLoRA
- 测试数据生成
- 算法题
license: Apache License 2.0
---

# CDC-AI · Qwen3.5-2B QLoRA

CDC（Code data creation）团队训练的助手，专注两件事：

1. **测试数据生成** —— 针对 C++ 竞赛题构造能卡掉错误做法的数据
2. **题目与工程问题分析** —— 复杂度判断、边界条件、Windows 工程踩坑

基座是 Qwen3.5-2B，用 QLoRA 在团队的工程笔记上微调，
可训练参数 16.82 M（占全模型 0.75%）。

## 配置

| 项 | 值 |
| --- | --- |
| SDK | Gradio |
| 硬件 | CPU 基础版（2 核 16 GB，免费档） |
| 端口 | 7860 |
| 启动文件 | `app.py` |

## 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `CDC_GGUF` | `cdcai-q4_k_m.gguf` | GGUF 文件路径，不存在就回退 transformers |
| `CDC_MODEL_DIR` | `CDCAI-Qwen3.5-2B-v1` | safetensors 目录（兜底后端用） |
| `CDC_THREADS` | `4` | CPU 线程数，2 核机器建议 2~4 |
| `CDC_CTX` | `4096` | 上下文长度 |
| `CDC_MODEL_ID` | `cdcai-qwen3.5-2b-v1` | API 里的模型名 |

## 提供的接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/healthz` | 健康检查，返回当前后端 |
| GET | `/v1/models` | 模型列表（OpenAI 格式） |
| POST | `/v1/chat/completions` | 对话，支持 stream=True |
| POST | `/api/generate` | 简化接口 |

## 项目主页

- 训练代码与数据：https://gitcode.com/starryfast
- 团队官网：https://www.mjhcsp.xyz

## 说明

这版模型只训练了 74 步，`lora_B` 平均范数 0.2170，
等效权重改动约为原模型的 0.5%~0.9%。它能带出团队术语和回答口吻，
但知识量不会明显超过基座。适合体验和验证链路，不适合当生产服务。
