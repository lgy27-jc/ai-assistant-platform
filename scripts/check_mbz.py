"""码帮主学院课程目录连通性检查（组长维护）。

用法：
    python -m scripts.check_mbz            # 按 .env 凭据决定已购/公共目录
    python -m scripts.check_mbz --public   # 强制免登录公共目录，不登录

说明：单次进程内只登录一次，token 与课程快照缓存 30 分钟；
不要让多个进程同时跑真实登录，以免触发账号风控。
"""

from __future__ import annotations

import sys

from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import get_settings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    settings = get_settings()
    if "--public" in args:
        from composition.course_catalog import PublicMbzCourseCatalog

        catalog = PublicMbzCourseCatalog(settings)
        mode = "public"
    elif (
        settings.mbz_token
        or (settings.mbz_member_mobile and settings.mbz_member_password)
    ):
        from composition.purchased_catalog import PurchasedMbzCourseCatalog

        catalog = PurchasedMbzCourseCatalog(settings)
        mode = "purchased"
    else:
        from composition.course_catalog import PublicMbzCourseCatalog

        catalog = PublicMbzCourseCatalog(settings)
        mode = "public (no credentials)"

    print(f"mode={mode} base={settings.mbz_base_url}")
    try:
        courses = list(catalog.list_purchased_courses())
        videos = list(catalog.list_purchased_videos())
    except ExternalServiceError as exc:
        print(f"[失败] {exc}")
        return 1

    print(
        f"[成功] courses={len(courses)} videos={len(videos)} "
        f"with_summary={sum(bool(v.summary) for v in videos)} "
        f"with_content={sum(bool(v.content_md) for v in videos)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
