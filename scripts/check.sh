#!/usr/bin/env bash
# 一键检查（macOS / Linux / WSL）
set -euo pipefail
export PYTHONUTF8=1

echo "== pytest =="
python -m pytest "$@"

echo "== import-linter =="
if command -v lint-imports >/dev/null 2>&1; then
  lint-imports
else
  echo "WARN: 未安装 import-linter，请 pip install -r requirements.txt" >&2
fi

echo "== ruff =="
if command -v ruff >/dev/null 2>&1; then
  ruff check .
else
  echo "WARN: 未安装 ruff（可选）" >&2
fi
