# AI Assistant Platform

基于 FastAPI + 领域分层（DDD）的 AI 助手平台骨架。

## 目录结构

- `api/`：应用入口、路由、异常处理与响应处理
- `shared/`：公共能力（配置、LLM、Embedding、数据库、记忆、响应、可观测性、工具注册表）
- `contexts/`：业务上下文，按 `domain / application / infrastructure / interface` 分层
- `tests/`：按领域镜像的测试目录
- `alembic/`：数据库迁移（Day 2 后填充）
- `.importlinter`：分层与上下文隔离约束

## 本地运行

```bash
pip install -r requirements.txt
uvicorn api.main:app --reload
curl http://127.0.0.1:8000/health
```

## 检查架构约束

```bash
lint-imports
```

## conda创建新的虚拟环境assistant，切换到该虚拟环境
conda create -n assistant python=3.10
conda activate assistant

## 临时指定清华镜像源,按照依赖
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple