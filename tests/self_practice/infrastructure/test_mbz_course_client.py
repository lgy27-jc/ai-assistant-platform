"""外部课程接口 JSON 解析测试（courseDocument / summary / duration 秒）。"""

from __future__ import annotations

from contexts.self_practice.infrastructure.mbz_course_client import MbzCourseClient

COURSE_JSON = {
    "success": True,
    "code": 20000,
    "message": "成功",
    "data": {
        "videoList": [
            {
                "id": "2038618646899777537",
                "docTitle": "05_Transformer（第1部分）",
                "docUrl": "https://example.com/05.pdf",
                "courseDocument": (
                    "seq2seq（sequence-to-sequence，序列到序列）是一种常见的深度学习模型架构。\n"
                    "编码器把输入序列压缩为上下文向量，解码器再生成输出序列。"
                ),
                "summary": "本课程介绍 seq2seq 的基本原理、结构组成及其与 Transformer 的关系。",
                "courseId": "1947866074820304898",
                "chapterId": "1949536597392482305",
                "title": "1、seq2seq模型架构",
                "videoSourceId": "00c3c17e2c4171f1b4d56632b68f0102",
                "videoOriginalName": "1、seq2seq模型架构.mp4",
                "sort": 1,
                "duration": 431.019,
            },
            {
                "id": "2038618714734256130",
                "docTitle": None,
                "docUrl": None,
                "courseDocument": "Transformer 由 Encoder 和 Decoder 两部分组成。",
                "summary": "本课程介绍 Transformer 的基本架构与输入处理流程。",
                "courseId": "1947866074820304898",
                "chapterId": "1949536597392482305",
                "title": "2、Transformer训练原理(获取输入流程)",
                "videoSourceId": "e0a82f872c4171f180a46733a68f0102",
                "videoOriginalName": "2、Transformer训练原理(获取输入流程).mp4",
                "sort": 2,
                "duration": 624.811,
            },
        ]
    },
}


class FakeHttp:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.calls: list[tuple[str, dict]] = []

    def post_json(self, path: str, *, json_body: dict, headers: dict | None = None):
        self.calls.append((path, json_body))
        return self.payload


def _client() -> MbzCourseClient:
    return MbzCourseClient(
        token="test-token",
        page_size=8,
        http=FakeHttp(COURSE_JSON),
    )


def test_list_purchased_videos_maps_interface_json():
    videos = list(_client().list_purchased_videos())

    assert len(videos) == 2
    first = videos[0]
    assert first.video_id == "2038618646899777537"
    assert first.course_id == "1947866074820304898"
    assert first.chapter_id == "1949536597392482305"
    assert first.title == "1、seq2seq模型架构"
    assert first.duration_seconds == 431  # 431.019 秒，四舍五入到整秒
    assert first.sort_order == 1
    assert first.content_md.startswith("seq2seq")
    assert "seq2seq" in first.summary

    second = videos[1]
    assert second.duration_seconds == 625  # 624.811 秒
    assert second.title == "2、Transformer训练原理(获取输入流程)"


def test_list_purchased_courses_aggregates_video_rows():
    courses = list(_client().list_purchased_courses())

    assert len(courses) == 1
    course = courses[0]
    assert course.course_id == "1947866074820304898"
    assert course.video_count == 2
    assert course.chapter_count == 1
    assert course.duration_seconds == 1056  # 431.019 + 624.811 四舍五入
