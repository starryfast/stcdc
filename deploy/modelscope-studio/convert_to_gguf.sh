#!/usr/bin/env bash
# 把合并后的 safetensors 模型转成 llama.cpp 能用的 GGUF，并量化到 Q4_K_M。
#
# 为什么必须转：
#   2 核 CPU 上，PyTorch 跑这个模型每 token 要好几秒，一条回答几分钟出不来。
#   llama.cpp 用 C++ 手写 kernel + SIMD，同样的 CPU 能快 5~20 倍。
#
# 在 ModelScope 创空间的终端里执行（那边能访问 GitHub）。
set -euo pipefail

MODEL_DIR="${1:-CDCAI-Qwen3.5-2B-v1}"
OUT_NAME="${2:-cdcai}"
WORK="${WORK:-/mnt/workspace/llama-cpp-build}"

echo "==> 模型目录: $MODEL_DIR"
echo "==> 输出名:   $OUT_NAME"
echo "==> 工作目录: $WORK"

command -v python3 >/dev/null || { echo "缺少 python3"; exit 1; }
command -v git >/dev/null || { echo "缺少 git"; exit 1; }

mkdir -p "$WORK"
cd "$WORK"

# ---------- 1. 拉 llama.cpp ----------
if [ ! -d llama.cpp ]; then
    echo "==> 克隆 llama.cpp"
    # 先试官方源，不通就换 gitee 镜像
    git clone --depth 1 https://github.com/ggml-org/llama.cpp.git || \
    git clone --depth 1 https://gitee.com/mirrors_ggml/llama.cpp.git || {
        echo "两个源都失败。手动上传 llama.cpp 源码到 $WORK/llama.cpp 后重跑本脚本。"
        exit 1
    }
else
    echo "==> 复用已有的 llama.cpp"
fi

cd llama.cpp

# ---------- 2. 转换依赖 ----------
echo "==> 安装转换依赖"
pip install -q -r requirements.txt

# ---------- 3. 转 f16 GGUF ----------
F16="$WORK/${OUT_NAME}-f16.gguf"
if [ -f "$F16" ]; then
    echo "==> f16 GGUF 已存在，跳过转换"
else
    echo "==> 转换 f16（大模型要几分钟到十几分钟）"
    python3 convert_hf_to_gguf.py "$OLDPWD/$MODEL_DIR" \
        --outfile "$F16" \
        --outtype f16
fi
ls -lh "$F16"

# ---------- 4. 编译 llama-quantize ----------
if [ ! -x build/bin/llama-quantize ]; then
    echo "==> 编译 llama-quantize（2 核大约 5~10 分钟）"
    cmake -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF
    cmake --build build --config Release --target llama-quantize -j "$(nproc)"
fi

# ---------- 5. 量化 ----------
Q4="$WORK/${OUT_NAME}-q4_k_m.gguf"
if [ -f "$Q4" ]; then
    echo "==> Q4_K_M 已存在，跳过量化"
else
    echo "==> 量化到 Q4_K_M"
    ./build/bin/llama-quantize "$F16" "$Q4" Q4_K_M
fi

echo
echo "==== 完成 ===="
ls -lh "$F16" "$Q4"
echo
echo "把 $Q4 放到 app.py 能找到的位置："
echo "  export CDC_GGUF=$Q4"
echo "或者直接改 app.py 里的 GGUF_PATH 默认值。"
echo
echo "f16 中间文件占 4.5 GB，确认 Q4 能用后可以删掉：rm $F16"
