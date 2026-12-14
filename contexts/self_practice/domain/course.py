"""已购课程 / 课程视频的领域读模型与查询端口（ACL）。

需求 FR-010 / FR-036 都从「选择已购课程」开始，但课程与视频数据不在本平台，
来自既有课程系统。``getUsersCourseList`` 实际返回的是**视频列表**（``data.videoList``），
每条自带 ``courseId`` / ``chapterId`` / ``title`` / ``duration`` / ``summary`` /
``courseDocument``；课程标题需另有课程接口提供，因此 ``PurchasedCourse.title``
允许为空字符串。

本模块只定义契约；HTTP 调用在 ``infrastructure/mbz_course_client.py``，
application 不接触网络。``duration``（秒，带小数）统一换算成整秒的
``duration_seconds``，供前端做「45–120 分钟」校验（FR-011 由前端校验，后端不重复校验）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PurchasedCourse:
    """一门已购课程（由视频列表按 ``courseId`` 聚合，或由课程接口直接给出）。"""

    course_id: str
    title: str = ""
    cover: str = ""
    description: str = ""
    # 聚合信息；外部接口未提供时为 0，前端按「未知」处理
    video_count: int = 0
    duration_seconds: int = 0
    chapter_count: int = 0


@dataclass(frozen=True)
class PurchasedVideo:
    """一条课程视频（含出题所需的摘要与课件正文）。"""

    video_id: str
    course_id: str = ""
    chapter_id: str = ""
    title: str = ""
    duration_seconds: int = 0
    summary: str = ""
    # 外部接口的 courseDocument 即教研预置的视频课件正文（FR-012 的入参来源）
    content_md: str = ""
    sort_order: int = 0


class CourseCatalogPort(Protocol):
    """已购课程 / 视频的查询端口（外部课程系统的防腐层）。

    约定：真实已购目录应声明 ``purchase_authoritative = True``；公共目录等
    非已购来源不能作为出题/考试的准入依据。未声明的适配器由 application
    按类名排除公共目录，其余视为已购来源。
    """

    def list_purchased_courses(self) -> Sequence[PurchasedCourse]:
        """返回当前账号的已购课程；外部异常抛 ``ExternalServiceError``。"""
        ...

    def list_purchased_videos(self) -> Sequence[PurchasedVideo]:
        """返回当前账号下全部课程视频（含摘要与课件正文）。"""
        ...
