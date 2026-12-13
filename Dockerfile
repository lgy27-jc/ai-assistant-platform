FROM python:3.10-slim

# 构建源可通过 build-arg 覆盖，默认指向国内镜像，便于 2G 服务器本地构建。
# TORCH_WHEEL 必须是纯 CPU wheel（阿里云镜像的 +cpu 版，约 188MB，无 CUDA 依赖）；
# 不能用通用 PyPI 的 torch，那会拉入 3GB+ 的 nvidia-* 依赖。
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
# 2 核 2G 部署：先装纯 CPU 版 torch（无 CUDA 依赖），再用通用源装其余依赖。
# 优先用构建上下文里预置的 wheels/torch-cpu.whl（服务器本地构建，避免慢速网络下载卡死）；
# 没有该文件时回退到 TORCH_WHEEL URL（CI 构建）。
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

COPY . .

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).read()"

# 2 核 2G 服务器只开 1 个 worker；SQLite + Alembic 迁移在启动前执行。
CMD ["sh", "-c", "alembic upgrade head && uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1"]
