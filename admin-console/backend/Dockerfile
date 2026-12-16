# Admin backend image: reuses the main dependency base image (already has fastapi,
# sqlalchemy, pydantic-settings). Adds the main project's shared ORM models and the
# admin backend, and points it at the shared SQLite volume.
ARG BASE_IMAGE=ai-assistant-base:local
FROM ${BASE_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ADMIN_PROJECT_ROOT=/app \
    ADMIN_DATABASE_URL=sqlite:////data/ai_assistant.db

WORKDIR /app

# shared/ ORM models from the main project (read-only reference by admin backend)
COPY shared ./shared
COPY contracts ./contracts

COPY admin-console/backend ./admin-console/backend

WORKDIR /app/admin-console/backend

EXPOSE 8100

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8100 --workers 1"]
