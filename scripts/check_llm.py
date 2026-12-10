"""真实 DeepSeek 连通性检查：`python -m scripts.check_llm`。

企业级基线要求真实模型可用；本脚本在提交前或部署后跑一次，
验证 `DEEPSEEK_API_KEY / DEEPSEEK_API_BASE / LLM_MODEL` 配置正确。
"""

import sys

from shared.common.exception import LLMUnavailableError
from shared.infrastructure.config import get_settings
from shared.infrastructure.llm.factory import get_llm


def main() -> int:
    settings = get_settings()
    key_state = "已配置" if settings.deepseek_api_key else "未配置"
    print(
        f"provider={settings.llm_provider} model={settings.llm_model} "
        f"base={settings.deepseek_api_base} key={key_state}"
    )
    try:
        llm = get_llm(settings)
    except LLMUnavailableError as exc:
        print(f"[失败] {exc}")
        return 1

    try:
        result = llm.chat("只回复两个字：正常", temperature=0.0)
    except Exception as exc:  # noqa: BLE001 - 命令行工具需要打印原始错误
        print(f"[调用失败] {type(exc).__name__}: {exc}")
        return 1

    print(f"[成功] {result.content.strip()[:80]} tokens={result.total_tokens}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
