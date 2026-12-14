# 应用镜像：依赖固化在 ai-assistant-base:<requirements-hash>（由 deploy/base.Dockerfile 构建）。
# 本层只 COPY 应用代码，代码改动后构建是秒级的；CD 会传入正确的 BASE_IMAGE。
ARG BASE_IMAGE=ai-assistant-base:local
FROM ${BASE_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/data/hf

WORKDIR /app

COPY . .

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).read()"

# 2 核 2G 服务器只开 1 个 worker；SQLite + Alembic 迁移在启动前执行。
CMD ["sh", "-c", "alembic upgrade head && uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1"]
