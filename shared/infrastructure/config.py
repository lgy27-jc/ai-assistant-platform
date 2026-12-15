"""集中配置：所有跨领域运行参数从这里读取。

环境变量名与字段名一致（大小写不敏感），例如 `DATABASE_URL`、`LLM_API_KEY`。
企业级基线：**默认使用真实 DeepSeek**（`DEEPSEEK_API_KEY` 必须配置），不做自动降级；
`FakeLLMAdapter` 只允许在自动化测试中显式注入。
`EMBEDDING_PROVIDER=local` 为企业级 BGE-M3；没有模型时可用 `fake` 仅做链路联调。
"""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- 应用 ----
    app_name: str = "码帮智 · 教育智能体平台"
    app_version: str = "1.1.0"
    environment: str = "dev"
    debug: bool = False

    # ---- 数据库（默认 SQLite，上线改 DATABASE_URL 为 MySQL URL）----
    database_url: str = "sqlite:///./ai_assistant.db"
    db_echo: bool = False

    # ---- LLM ----
    # 企业级：deepseek（默认，必须有 DEEPSEEK_API_KEY）；fake 仅测试用
    llm_provider: str = "deepseek"
    deepseek_api_base: str = "https://api.deepseek.com"
    deepseek_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_temperature: float = 0.2
    llm_timeout: float = 60.0
    llm_max_retries: int = 1

    # ---- Embedding ----
    # local = BGE-M3（首次运行需下载模型）；fake 仅供链路联调/单测
    embedding_provider: str = "local"
    embedding_model: str = "BAAI/bge-m3"
    embedding_device: str = "cpu"
    embedding_float16: bool = False

    # ---- 向量检索 ----
    milvus_uri: str = "./milvus.db"
    teaching_collection: str = "teaching_assistant_chunks"
    faq_collection: str = "sales_faq"
    retrieval_top_k: int = 5
    retrieval_score_threshold: float = 0.5
    # 两个上下文阈值不同（架构明确要求），未显式传参时用全局值
    teaching_score_threshold: float = 0.5
    # 绝对阈值之上再按最高分比例筛选；仅助教使用，换语料/embedding 需重测
    teaching_relative_score_floor: float = 0.84
    faq_score_threshold: float = 0.5
    # 服务启动即在后台预热助教模型（把首次加载从「第一问」挪到启动时）。
    # 默认关闭：测试/部署/只看接口的启动不该无条件占约 0.75GB 内存；
    # 本地想「服务一起来模型就在加载」就在 .env 里设 TEACHING_WARMUP_ON_STARTUP=true
    teaching_warmup_on_startup: bool = False

    # ---- 业务规则（需求 9.1.3 / FR-040 / FR-024）----
    practice_daily_limit: int = 2
    chapter_exam_daily_limit: int = 1
    weak_point_threshold: float = 0.6
    weak_point_max: int = 3
    # 并发提交锁 lease：超过该时长可回收 submit_started_at；不自动重试活跃请求
    submit_lock_timeout_seconds: int = 600
    grading_rubric_pilot: bool = False

    @model_validator(mode="after")
    def require_isolated_grading_pilot(self) -> "Settings":
        if self.grading_rubric_pilot and (
            self.environment != "dev" or self.database_url not in {"sqlite://", "sqlite:///:memory:"}
        ):
            raise ValueError("批改试运行只允许使用开发环境的 SQLite 内存库")
        return self

    # ---- 固定 100 分制（组长统一策略，见 shared/common/util/scoring.py）----
    total_score: float = 100.0
    score_weight_indefinite: float = 0.4
    score_weight_essay: float = 0.4
    score_weight_code: float = 0.1
    score_weight_scenario: float = 0.1


    # ---- 内容与上传 ----
    docs_dir: str = "data/docs"
    upload_dir: str = "data/uploads"
    max_upload_mb: int = 20

    # ---- 外部系统 ----
    # 既有课程系统地址：留空时公共目录适配器回落到 https://www.mbz-edu.cn
    course_api_base_url: str = ""
    course_api_timeout: float = 10.0
    course_api_retries: int = 1
    # 未配置 MBZ 凭据时是否注入免登录公共目录（已购语义仍走组员客户端）
    mbz_public_catalog_enabled: bool = True
    mbz_public_catalog_cache_minutes: int = 30
    # 已购课程登录凭据（只在服务端 env/.env 使用，禁止下发到前端）
    mbz_base_url: str = "https://www.mbz-edu.cn"
    mbz_member_mobile: str = ""
    mbz_member_password: str = ""
    mbz_token: str = ""
    mbz_token_header: str = "token"
    mbz_page_size: int = 8
    mbz_token_ttl_minutes: int = 30
    vip_report_url: str = ""

    # ---- Web ----
    # 逗号分隔或 *；默认放开本地前端（Vite 5173）
    cors_origins: str = "*"
    domain_auto_mount: bool = True

    @property
    def score_weights(self) -> dict[str, float]:
        """题型权重，传给 `allocate_points_for_types`。"""
        return {
            "indefinite": self.score_weight_indefinite,
            "essay": self.score_weight_essay,
            "code": self.score_weight_code,
            "scenario": self.score_weight_scenario,
        }

    @property
    def cors_origin_list(self) -> list[str]:
        """把 CORS_ORIGINS 解析成列表：`*` 或 `a,b` 或 JSON 数组均可。"""
        raw = (self.cors_origins or "").strip()
        if not raw:
            return []
        if raw.startswith("["):
            import json

            try:
                value = json.loads(raw)
            except ValueError:
                return [raw]
            return [str(item) for item in value] if isinstance(value, list) else [raw]
        return [item.strip() for item in raw.split(",") if item.strip()]

    @property
    def is_dev(self) -> bool:
        return self.environment.strip().lower() in {"dev", "local", "test"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回进程内唯一的 Settings；测试中用 `get_settings.cache_clear()` 重置。"""
    return Settings()
