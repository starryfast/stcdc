# 让模型能被 API 调用

## 先说结论：GitCode 做不了这件事

GitCode 是**代码托管平台**，它只做三件事：存文件、管版本、发 Release 附件。
它没有 GPU、没有推理运行时、不会执行你的模型。

「把模型传到 GitCode，别人就能调 API」——这条路不存在。上传完，模型只是一堆
躺在仓库里的字节，谁也不会去运行它。

GitCode 在这一环里能做的，只有**存部署代码**和**存模型文件**，仅此而已。

---

## 三条能真正提供 API 的路

| 方案 | 成本 | 速度 | 适合 |
| --- | --- | --- | --- |
| **ModelScope 创空间** | 免费（CPU 2 核 16 GB） | 5~15 token/s | **个人项目、演示、低频调用** |
| 自己的 VPS + Docker | 已有 VPS 就免费 | 看 CPU，和上面差不多 | 有服务器、想要独立域名 |
| 租 GPU 云服务器 | 约 2~5 元/小时 | 50~100 token/s | 要给别人长期用 |

下面重点讲第一条，因为它不花钱，而且国内访问快。

---

## ModelScope 创空间：完整步骤

### 它给什么

- CPU：2 核，16 GB 内存，**不限时长、完全免费**
- 存储：代码目录持久化
- 端口：对外暴露 7860
- 网络：**能访问 GitHub**（这一点很关键，你本机连不上）

### 为什么必须先转 GGUF

你的机器（以及很多人的机器）没有 GPU。2B 模型在 CPU 上用 PyTorch 跑，
每生成一个 token 要好几秒，一条 200 字的回答要等好几分钟 —— 这种 API 没人会用。

llama.cpp 是 C++ 写的推理引擎，同样的 CPU 快 5~20 倍。它只吃 GGUF 格式。

```
safetensors（4.34 GB）→ f16 GGUF（4.5 GB）→ Q4_K_M GGUF（约 1.3 GB）
```

转成 Q4 之后，模型只要 1.3 GB 内存，2 核 CPU 上能跑到 5~15 token/s，
一句话几秒钟出结果 —— 这才叫能用。

### 第 1 步：准备文件

需要上传到创空间的文件：

```
modelscope-studio/
├── app.py                 服务代码（Gradio 界面 + OpenAI 兼容 API）
├── requirements.txt       依赖
├── convert_to_gguf.sh     GGUF 转换脚本
└── README.md              创空间配置说明
```

模型文件（`CDCAI-Qwen3.5-2B-v1/`，4.34 GB）**不用上传**，创空间里从你的
GitCode 仓库或 ModelScope 模型库拉取更快。

### 第 2 步：创建创空间

1. 打开 https://modelscope.cn/studios
2. 点「新建创空间」
3. 填写：
   - 空间名称：`cdc-ai`
   - 可见性：公开
   - **SDK 类型：Gradio**
   - **硬件：CPU 基础版（2 核 16 GB）** ← 免费的那档
4. 创建

### 第 3 步：上传代码

创空间的代码目录有三个入口，任选：

```bash
# 方式 A：git 推送（推荐）
git clone https://www.modelscope.cn/studios/<你的用户名>/cdc-ai.git
cp -r modelscope-studio/* cdc-ai/
cd cdc-ai && git add . && git commit -m "init" && git push

# 方式 B：创空间网页的文件管理，直接拖文件上去
```

### 第 4 步：在创空间终端里转 GGUF

创空间提供 Web 终端（JupyterLab 或 Terminal 标签页）。打开后执行：

```bash
# 先把模型拉下来（从你的 GitCode 仓库，或者 ModelScope 模型库）
git lfs install
git clone https://gitcode.com/starryfast/CDCAI-full-model.git

# 转 GGUF + 量化（第一次大约 15~30 分钟，之后有缓存就快了）
bash convert_to_gguf.sh CDCAI-Qwen3.5-2B-v1 cdcai
```

**放在持久化目录**（`/mnt/workspace/`），否则创空间重启后要重转一次：

```bash
mkdir -p /mnt/workspace/models
mv /mnt/workspace/llama-cpp-build/cdcai-q4_k_m.gguf /mnt/workspace/models/
```

然后在 `app.py` 开头改一行：

```python
GGUF_PATH = Path(os.environ.get("CDC_GGUF", "/mnt/workspace/models/cdcai-q4_k_m.gguf"))
```

### 第 5 步：启动

创空间会自动执行 `app.py`。启动后访问页面上给的链接，能看到聊天界面。

---

## API 怎么用

服务同时开了 Gradio 网页和 OpenAI 兼容接口。假设地址是
`https://<你的用户名>-cdc-ai.ms.show`：

### curl

```bash
curl -X POST https://<你的用户名>-cdc-ai.ms.show/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "cdcai-qwen3.5-2b-v1",
    "messages": [{"role": "user", "content": "怎么造数据卡掉 O(n^2) 的暴力？"}],
    "max_tokens": 256
  }'
```

### Python（OpenAI SDK 直接能用）

```python
from openai import OpenAI

client = OpenAI(
    base_url="https://<你的用户名>-cdc-ai.ms.show/v1",
    api_key="not-needed",          # 创空间公开访问，不校验 key
)

resp = client.chat.completions.create(
    model="cdcai-qwen3.5-2b-v1",
    messages=[{"role": "user", "content": "Inno Setup 卸载卡在 42% 怎么查？"}],
    max_tokens=256,
)
print(resp.choices[0].message.content)
```

### 流式

```python
stream = client.chat.completions.create(
    model="cdcai-qwen3.5-2b-v1",
    messages=[{"role": "user", "content": "写个随机树的生成器"}],
    stream=True,
)
for chunk in stream:
    piece = chunk.choices[0].delta.content
    if piece:
        print(piece, end="", flush=True)
```

### 其他接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/healthz` | 健康检查，返回当前后端和 GGUF 状态 |
| GET | `/v1/models` | 列出模型（OpenAI 格式） |
| POST | `/v1/chat/completions` | 对话，支持 stream |
| POST | `/api/generate` | 简化版，只要 `prompt` 和 `max_tokens` |

---

## 有 VPS 的话，这个更简单

不想折腾创空间，用 Docker 一行起服务：

```bash
# 1. 把 GGUF 传上去（1.3 GB）
scp cdcai-q4_k_m.gguf root@你的VPS:/opt/models/

# 2. 起 llama.cpp 官方服务
docker run -d --name cdcai \
  -v /opt/models:/models \
  -p 8080:8080 \
  ghcr.io/ggml-org/llama.cpp:server \
  -m /models/cdcai-q4_k_m.gguf \
  --host 0.0.0.0 --port 8080 \
  -c 4096 -t 4 --jinja

# 3. 测试
curl http://你的VPS:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"你好"}],"max_tokens":64}'
```

`llama-server` 原生就是 OpenAI 兼容的，不需要额外写代码。
再配个 Nginx 反代 + 域名，就是完整的公网 API。

你的 VPS 在国外的话，拉 `ghcr.io` 镜像没问题；国内 VPS 可能需要配镜像加速。

---

## 必须提前接受的三个现实

**1. 这个模型还很弱**

74 步训练，`lora_B` 范数 0.2170，等效权重改动 0.5%~0.9%。
它能带出 CDC 项目的术语和口吻，但回答质量不会明显超过基座。
提供 API 给人用，别人试几句就会发现「好像跟原版 Qwen 差不多」。

想真正能用，得继续训练到 `lora_B` 在 0.4 以上，或者换 GPU 跑更多步。

**2. CPU 推理速度是天花板**

2 核 CPU + Q4 量化，实测量级 5~15 token/s。一条 200 字的回答要 15~40 秒。
这个速度做演示可以，做产品不行。

**3. 免费创空间会休眠**

ModelScope 创空间长时间无人访问会挂起，第一个请求要等它唤醒（几十秒）。
对低频使用者无所谓，对要稳定性的场景不合适。

---

## 如果你想省掉 GGUF 这一步

有个取巧办法：**ModelScope 上直接找现成的 Qwen3.5-2B GGUF**，用 llama.cpp
的 LoRA 加载功能叠加你的 adapter，跳过转换。

```bash
llama-server -m Qwen3.5-2B-Q4_K_M.gguf \
  --lora cdcai-lora.gguf \
  -c 4096 --jinja
```

但 adapter 要先转成 GGUF LoRA 格式（`convert_lora_to_gguf.py`），
绕一圈还是得装 llama.cpp。除非社区已经有现成的，否则不省事。

---

## 目录里有什么

| 文件 | 说明 |
| --- | --- |
| `app.py` | 服务主程序，Gradio 界面 + OpenAI 兼容 API，后端可切换 |
| `requirements.txt` | 依赖清单 |
| `convert_to_gguf.sh` | 一键转换 + 量化脚本（在创空间执行） |
| `README.md` | 本文档 |

`app.py` 的后端逻辑：有 GGUF 就用 llama.cpp，没有就回退 transformers。
所以哪怕转换失败，服务也能起来，只是慢。

---

生成时间：2026-11-14
