# 依赖基础镜像：只装 Python 依赖，与应用代码解耦。
# CD 用 requirements.txt 的内容哈希作为 tag；代码改动不改变哈希时直接复用本镜像，
# 避免每次部署都在慢速网络下重装依赖（2G 国内服务器拉取 PyPI CDN 极慢）。
FROM python:3.10-slim

ARG TORCH_WHEEL=https://mirrors.aliyun.com/pytorch-wheels/cpu/torch-2.14.1%2Bcpu-cp310-cp310-manylinux_2_28_x86_64.whl
ARG PIP_INDEX=https://mirrors.aliyun.com/pypi/simple

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_TIMEOUT=20 \
    PIP_RETRIES=10 \
    HF_HOME=/data/hf

WORKDIR /app

COPY requirements.txt ./
# 2 核 2G 部署：先装纯 CPU 版 torch（无 CUDA 依赖），再装其余依赖。
# 优先用构建上下文预置的 wheels/*.whl（服务器 curl 下载更稳），否则回退 TORCH_WHEEL URL。
# 第一条命令不能加通用 PyPI 源，否则 pip 会选到带 nvidia-* 的 CUDA 版。
COPY wheels/ /tmp/wheels/
RUN WHEEL=$(ls /tmp/wheels/*.whl 2>/dev/null | head -1); \
    if [ -n "$WHEEL" ]; then \
      pip install --no-cache-dir "$WHEEL"; \
    else \
      pip install --no-cache-dir "${TORCH_WHEEL}"; \
    fi \
    && pip install --no-cache-dir -r requirements.txt --index-url "${PIP_INDEX}" \
    && rm -rf /tmp/wheels
