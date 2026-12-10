"""固定 100 分制分配：题型权重、缺题型重分配、四舍五入。"""

import pytest

from shared.common.util.scoring import allocate_points, allocate_points_for_types


def test_chapter_exam_20_5_1_1_is_exactly_100():
    types = ["indefinite"] * 20 + ["essay"] * 5 + ["code"] + ["scenario"]
    points = allocate_points_for_types(types)

    assert len(points) == 27
    assert sum(points) == pytest.approx(100.0)
    assert points[:20] == [2.0] * 20
    assert points[20:25] == [8.0] * 5
    assert points[25] == 10.0
    assert points[26] == 10.0


def test_missing_code_redistributes_weight_to_present_types():
    types = ["indefinite"] * 20 + ["essay"] * 5 + ["scenario"]
    points = allocate_points_for_types(types)

    assert sum(points) == pytest.approx(100.0)
    assert sum(points[:20]) == pytest.approx(44.44, abs=0.02)
    assert sum(points[20:25]) == pytest.approx(44.44, abs=0.02)
    assert points[25] == pytest.approx(11.12, abs=0.02)


def test_variable_practice_counts_sum_to_100():
    types = ["indefinite"] * 12 + ["essay"] * 4 + ["code"] + ["scenario"]
    points = allocate_points_for_types(types)

    assert sum(points) == pytest.approx(100.0)
    assert sum(points[:12]) == pytest.approx(40.0)
    assert sum(points[12:16]) == pytest.approx(40.0)
    assert points[16] == 10.0 and points[17] == 10.0


def test_allocate_points_groups_by_type_and_order_is_stable():
    allocated = allocate_points({"essay": 2, "indefinite": 2}, total=100)
    assert sum(map(sum, allocated.values())) == pytest.approx(100.0)
    assert len(allocated["essay"]) == 2
    assert len(allocated["indefinite"]) == 2
    assert allocated["essay"][0] == allocated["essay"][1]
    assert allocated["indefinite"][0] == allocated["indefinite"][1]


def test_unknown_type_is_rejected():
    with pytest.raises(ValueError, match="未知题型"):
        allocate_points({"multi_choice": 1})


def test_empty_returns_empty():
    assert allocate_points_for_types([]) == []
