FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/data/hf

WORKDIR /app

COPY requirements.txt ./
# 2 核 2G 部署：先装 CPU 版 torch，避免 sentence-transformers 拉入约 3GB 的 CUDA 依赖。
# PyTorch 作主索引取 +cpu wheel，PyPI 作额外索引提供通用构建依赖（如 flit_core）。
RUN pip install --no-cache-dir "torch==2.14.1+cpu" \
      --index-url https://download.pytorch.org/whl/cpu \
      --extra-index-url https://pypi.org/simple \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).read()"

# 2 核 2G 服务器只开 1 个 worker；SQLite + Alembic 迁移在启动前执行。
CMD ["sh", "-c", "alembic upgrade head && uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1"]
