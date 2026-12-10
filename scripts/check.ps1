# 一键检查：pytest + import-linter + ruff（缺失的会给出安装提示）
# 用法： .\scripts\check.ps1            全量
#        .\scripts\check.ps1 tests/shared 只跑部分
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

Write-Host "== pytest ==" -ForegroundColor Cyan
python -m pytest @args

Write-Host "== import-linter ==" -ForegroundColor Cyan
$lint = Get-Command lint-imports -ErrorAction SilentlyContinue
if ($lint) {
    lint-imports
} else {
    Write-Warning "import-linter not installed: python -m pip install -r requirements.txt"
}

Write-Host "== ruff ==" -ForegroundColor Cyan
$ruff = Get-Command ruff -ErrorAction SilentlyContinue
if ($ruff) {
    ruff check .
} else {
    Write-Warning "ruff not installed (optional): python -m pip install ruff"
}