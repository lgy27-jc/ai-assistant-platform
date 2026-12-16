"""通用 CRUD 引擎。

特点：
- 使用原项目模型提供的表元数据，但只操作**数据库中实际存在的列**
  （原模型可能领先于本地库，例如 practice_answer.rubric_result）；
- 字段名在 API 中使用 camelCase，列名使用 snake_case；
- 时间统一按 UTC 存储、按 +08:00 输出；
- 删除主记录前做关联检查，有引用时拒绝删除。
"""

from __future__ import annotations

import getpass
import json
import math
import uuid
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Integer,
    asc,
    delete,
    desc,
    func,
    insert,
    or_,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import existing_columns, table_exists
from app.errors import bad_request, conflict, not_found
from app.models import TABLES
from app.resources import NOW, RESOURCE_MAP, UNSET, Field, Resource

CHINA_TZ = timezone(timedelta(hours=8))

PAGE_SIZE_DEFAULT = 20
PAGE_SIZE_MAX = 100


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_resource(key: str) -> Resource:
    resource = RESOURCE_MAP.get(key)
    if resource is None:
        raise not_found(f"未知资源：{key}")
    return resource


def _table(resource: Resource):
    table = TABLES.get(resource.table)
    if table is None:
        raise not_found(f"数据表不存在：{resource.table}")
    return table


def _column_exists(resource: Resource, column: str) -> bool:
    return column in existing_columns(resource.table) and column in _table(resource).c


def _selectable_fields(resource: Resource) -> list[Field]:
    return [item for item in resource.fields if _column_exists(resource, item.column)]


def resolve_field_value(resource: Resource, key: str) -> Field | None:
    field = resource.get_field(key)
    if field is None or not _column_exists(resource, field.column):
        return None
    return field


# ---------------------------------------------------------------------------
# 值转换
# ---------------------------------------------------------------------------


def serialize_value(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(CHINA_TZ).isoformat(timespec="seconds")
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return value


def parse_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError as exc:
            raise bad_request(f"时间格式不正确：{value}") from exc
    if parsed.tzinfo is None:
        # 管理端用户默认在东八区；前端实际会发送带 Z 的 ISO 时间
        parsed = parsed.replace(tzinfo=CHINA_TZ)
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def parse_json(value: Any, label: str) -> Any:
    if value is None:
        return None
    if isinstance(value, (dict, list, int, float, bool)):
        return value
    text = str(value).strip()
    if text == "":
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise bad_request(f"{label} 不是合法的 JSON：{exc.msg}") from exc


def parse_boolean(value: Any) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "on"}:
        return True
    if text in {"false", "0", "no", "off"}:
        return False
    raise bad_request(f"布尔值格式不正确：{value}")


def parse_number(value: Any, label: str, integer: bool) -> int | float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise bad_request(f"{label} 必须是数字") from exc
    if integer:
        if number != int(number):
            raise bad_request(f"{label} 必须是整数")
        return int(number)
    return number


def _column_is_integer(resource: Resource, column: str) -> bool:
    return isinstance(_table(resource).c[column].type, Integer)


def parse_field(resource: Resource, field: Field, value: Any) -> Any:
    column = field.column
    if field.type == "json":
        return parse_json(value, field.label)
    if field.type == "datetime":
        return parse_datetime(value)
    if field.type == "switch":
        return parse_boolean(value)
    if field.type == "number":
        return parse_number(value, field.label, _column_is_integer(resource, column))
    if value is None:
        return None
    return str(value)


def _default_value(default: Any) -> Any:
    if default is NOW:
        return utcnow()
    if callable(default):
        return default()
    return default


def build_values(
    resource: Resource,
    payload: dict[str, Any],
    *,
    creating: bool,
) -> dict[str, Any]:
    table = _table(resource)
    values: dict[str, Any] = {}

    for field in resource.fields:
        if field.hidden or field.readonly:
            continue
        if not _column_exists(resource, field.column):
            continue
        if creating:
            raw = payload.get(field.key, _MISSING)
            if raw is _MISSING:
                if field.default is not UNSET:
                    values[field.column] = _default_value(field.default)
                continue
            values[field.column] = parse_field(resource, field, raw)
        else:
            if field.key not in payload:
                continue
            values[field.column] = parse_field(resource, field, payload[field.key])

    # 主键：创建时缺省则自动生成
    pk_field = resource.get_field(resource.pk_field)
    if creating and pk_field is not None:
        current = values.get(resource.pk_column)
        if current is None or str(current).strip() == "":
            values[resource.pk_column] = generate_id(resource.id_prefix)
        else:
            values[resource.pk_column] = str(current).strip()

    # 必填与 NOT NULL 校验
    for field in resource.fields:
        if field.hidden or not _column_exists(resource, field.column):
            continue
        column = table.c[field.column]
        if field.column not in values:
            if creating and (field.required or not column.nullable):
                raise bad_request(f"「{field.label}」不能为空")
            continue
        value = values[field.column]
        if field.required and value in (None, ""):
            raise bad_request(f"「{field.label}」不能为空")
        if not column.nullable and value is None:
            raise bad_request(f"「{field.label}」不能为空")

    return values


class _Missing:
    pass


_MISSING = _Missing()


def generate_id(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"


# ---------------------------------------------------------------------------
# 查询 / 序列化
# ---------------------------------------------------------------------------


def serialize_row(resource: Resource, row: Any) -> dict[str, Any]:
    mapping = row._mapping
    data: dict[str, Any] = {}
    for field in resource.fields:
        if not _column_exists(resource, field.column):
            continue
        value = mapping.get(field.column)
        data[field.key] = serialize_value(value)
    return data


def get_row(session: Session, resource: Resource, pk_value: str) -> dict[str, Any]:
    table = _table(resource)
    fields = [item for item in _selectable_fields(resource) if item.column != resource.pk_column]
    pk_column = table.c[resource.pk_column]
    columns = [pk_column, *[table.c[item.column] for item in fields]]
    row = session.execute(select(*columns).where(pk_column == pk_value)).first()
    if row is None:
        raise not_found(f"「{resource.title}」记录不存在")
    return serialize_row(resource, row)


def _coerce_filter_value(field_type: str, value: str) -> Any:
    if field_type == "boolean":
        return 1 if parse_boolean(value) else 0
    return value


def _build_filter_clauses(resource: Resource, table: Any, params: dict[str, Any]) -> list[Any]:
    clauses: list[Any] = []

    for flt in resource.filters:
        raw = params.get(flt.key)
        if raw is None or str(raw).strip() == "":
            continue
        text = str(raw).strip()
        if flt.type == "text":
            columns: Iterable[str] = flt.columns or ((flt.column,) if flt.column else ())
            like_clauses = [
                table.c[column].like(f"%{text}%")
                for column in columns
                if _column_exists(resource, column)
            ]
            if like_clauses:
                clauses.append(or_(*like_clauses))
        else:
            if not flt.column or not _column_exists(resource, flt.column):
                continue
            clauses.append(table.c[flt.column] == _coerce_filter_value(flt.type, text))
    return clauses


def _build_order_clauses(resource: Resource, table: Any) -> list[Any]:
    order_clauses: list[Any] = []
    for column_name, direction in resource.order_by:
        if not _column_exists(resource, column_name):
            continue
        column = table.c[column_name]
        order_clauses.append(desc(column) if direction.lower() == "desc" else asc(column))
    if _column_exists(resource, resource.pk_column) and all(
        clause.element.name != resource.pk_column for clause in order_clauses if hasattr(clause, "element")
    ):
        order_clauses.append(asc(table.c[resource.pk_column]))
    return order_clauses


def list_rows(
    session: Session,
    resource: Resource,
    params: dict[str, Any],
    *,
    page: int = 1,
    page_size: int = PAGE_SIZE_DEFAULT,
) -> dict[str, Any]:
    table = _table(resource)
    where = _build_filter_clauses(resource, table, params)

    total_stmt = select(func.count()).select_from(table)
    if where:
        total_stmt = total_stmt.where(*where)
    total = int(session.execute(total_stmt).scalar_one())

    order_clauses = _build_order_clauses(resource, table)
    columns = [table.c[item.column] for item in _selectable_fields(resource)]
    stmt = select(*columns)
    if where:
        stmt = stmt.where(*where)
    if order_clauses:
        stmt = stmt.order_by(*order_clauses)
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)

    rows = session.execute(stmt).all()
    return {
        "items": [serialize_row(resource, row) for row in rows],
        "total": total,
        "page": page,
        "pageSize": page_size,
    }


def list_grouped_rows(
    session: Session,
    resource: Resource,
    params: dict[str, Any],
    *,
    page: int = 1,
    page_size: int = PAGE_SIZE_DEFAULT,
) -> dict[str, Any]:
    """按 ``resource.group_by`` 分组合并：同一取值的记录合并为一组返回。"""

    if not resource.group_by:
        return list_rows(session, resource, params, page=page, page_size=page_size)

    group_field = resource.get_field(resource.group_by)
    if group_field is None or not _column_exists(resource, group_field.column):
        return list_rows(session, resource, params, page=page, page_size=page_size)

    table = _table(resource)
    group_column = table.c[group_field.column]
    where = _build_filter_clauses(resource, table, params)

    total_stmt = select(func.count(func.distinct(group_column))).select_from(table)
    if where:
        total_stmt = total_stmt.where(*where)
    total = int(session.execute(total_stmt).scalar_one())

    group_stmt = select(group_column)
    if where:
        group_stmt = group_stmt.where(*where)
    group_stmt = group_stmt.group_by(group_column)
    group_order: list[Any] = []
    for column_name, direction in resource.order_by:
        if not _column_exists(resource, column_name):
            continue
        column = table.c[column_name]
        if direction.lower() == "desc":
            group_order.append(desc(func.max(column)))
        else:
            group_order.append(asc(func.min(column)))
        break
    group_order.append(asc(group_column))
    group_stmt = (
        group_stmt.order_by(*group_order)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    group_values = [row[0] for row in session.execute(group_stmt).all()]

    if not group_values:
        return {
            "items": [],
            "total": total,
            "page": page,
            "pageSize": page_size,
            "groupBy": resource.group_by,
        }

    columns = [table.c[item.column] for item in _selectable_fields(resource)]
    rows_stmt = select(*columns).where(group_column.in_(group_values))
    if where:
        rows_stmt = rows_stmt.where(*where)
    rows_stmt = rows_stmt.order_by(*_build_order_clauses(resource, table))
    rows = session.execute(rows_stmt).all()

    # 组内“最近时间”取第一个时间排序列的最大值
    latest_field = None
    for column_name, _direction in resource.order_by:
        candidate = next(
            (item for item in resource.fields if item.column == column_name and item.type == "datetime"),
            None,
        )
        if candidate is not None:
            latest_field = candidate
            break
    if latest_field is None:
        latest_field = next((item for item in resource.fields if item.type == "datetime"), None)

    grouped_rows: dict[Any, list[Any]] = {value: [] for value in group_values}
    for row in rows:
        value = row._mapping.get(group_column.name)
        if value in grouped_rows:
            grouped_rows[value].append(row)

    items: list[dict[str, Any]] = []
    for value in group_values:
        members = grouped_rows.get(value, [])
        serialized = [serialize_row(resource, row) for row in members]
        latest_at = None
        if latest_field is not None:
            raw_values = [
                row._mapping.get(latest_field.column) for row in members
            ]
            candidates = [item for item in raw_values if item is not None]
            if candidates:
                try:
                    latest_at = serialize_value(max(candidates))
                except TypeError:
                    latest_at = serialize_value(candidates[0])
        items.append(
            {
                "groupValue": serialize_value(value),
                "count": len(serialized),
                "latestAt": latest_at,
                "items": serialized,
            }
        )
    return {
        "items": items,
        "total": total,
        "page": page,
        "pageSize": page_size,
        "groupBy": resource.group_by,
    }


def lookup_rows(
    session: Session,
    resource: Resource,
    *,
    keyword: str = "",
    limit: int = 200,
) -> list[dict[str, str]]:
    table = _table(resource)
    value_column = table.c[resource.pk_column]

    label_columns = []
    for key in resource.lookup_fields:
        field = resource.get_field(key)
        if field and _column_exists(resource, field.column):
            label_columns.append(table.c[field.column])
    if not label_columns:
        label_columns = [value_column]

    columns = [value_column, *label_columns]
    # 去重（value 列可能与 label 列重复）
    seen_columns = set()
    unique_columns = []
    for column in columns:
        if column.name not in seen_columns:
            seen_columns.add(column.name)
            unique_columns.append(column)

    stmt = select(*unique_columns)
    if keyword:
        stmt = stmt.where(
            or_(*[column.like(f"%{keyword}%") for column in label_columns])
        )
    stmt = stmt.order_by(asc(label_columns[0])).limit(max(1, min(limit, 500)))

    results: list[dict[str, str]] = []
    for row in session.execute(stmt).all():
        mapping = row._mapping
        value = str(mapping.get(resource.pk_column) or "")
        parts = []
        for column in label_columns:
            item = mapping.get(column.name)
            if item is not None and str(item) != "":
                parts.append(str(item))
        label = " · ".join(dict.fromkeys(parts)) or value
        results.append({"value": value, "label": label})
    return results


# ---------------------------------------------------------------------------
# 写入
# ---------------------------------------------------------------------------


def _validate_answer_invariants(
    table: Any,
    values: dict[str, Any],
    existing: dict[str, Any] | None = None,
) -> None:
    """遵守原项目批改口径：manual（待人工批改）的作答不能带非空分数。"""

    status = values.get("grading_status")
    if status is None and existing is not None:
        status = existing.get("grading_status")
    if status is None:
        status = "auto"

    if "score" in values:
        score = values.get("score")
    elif existing is not None:
        score = existing.get("score")
    else:
        score = None

    if status == "manual" and score is not None:
        raise bad_request("待人工批改（manual）的作答分数必须为空，请使用「补评」流程")


def create_row(session: Session, resource: Resource, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise bad_request("请求体必须是 JSON 对象")
    table = _table(resource)
    values = build_values(resource, payload, creating=True)
    if resource.key == "practice_answers":
        _validate_answer_invariants(table, values)
    pk_value = str(values.get(resource.pk_column) or "")

    exists = session.execute(
        select(func.count())
        .select_from(table)
        .where(table.c[resource.pk_column] == pk_value)
    ).scalar_one()
    if exists:
        raise conflict(f"「{resource.pk_field}」已存在：{pk_value}")

    try:
        session.execute(insert(table).values(**values))
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise bad_request(f"保存失败：{_integrity_message(exc)}") from exc
    return get_row(session, resource, pk_value)


def update_row(
    session: Session,
    resource: Resource,
    pk_value: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise bad_request("请求体必须是 JSON 对象")
    table = _table(resource)
    get_row(session, resource, pk_value)  # 存在性校验

    values = build_values(resource, payload, creating=False)
    values.pop(resource.pk_column, None)  # 主键不允许修改
    if resource.key == "practice_answers":
        existing = session.execute(
            select(table.c.grading_status, table.c.score).where(
                table.c[resource.pk_column] == pk_value
            )
        ).mappings().first()
        _validate_answer_invariants(table, values, dict(existing) if existing else None)
    if resource.touch_field and resource.touch_field in table.c:
        values[resource.touch_field] = utcnow()

    if values:
        try:
            session.execute(
                update(table)
                .where(table.c[resource.pk_column] == pk_value)
                .values(**values)
            )
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise bad_request(f"保存失败：{_integrity_message(exc)}") from exc
    return get_row(session, resource, pk_value)


def _integrity_message(exc: IntegrityError) -> str:
    text = str(getattr(exc, "orig", exc))
    if "UNIQUE" in text.upper():
        return "存在重复的唯一值"
    if "NOT NULL" in text.upper():
        return "必填字段为空"
    return text.splitlines()[0][:200]


def _json_contains(raw: Any, target: str) -> bool:
    if raw is None:
        return False
    value = raw
    if isinstance(raw, (str, bytes)):
        try:
            value = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return False
    if isinstance(value, (list, tuple)):
        return any(str(item) == target for item in value)
    return False


def reference_violations(session: Session, resource: Resource, pk_value: str) -> list[str]:
    violations: list[str] = []
    for ref in resource.refs:
        table = TABLES.get(ref.table)
        if table is None or ref.column not in table.c:
            continue
        column = table.c[ref.column]
        if ref.json_list:
            count = 0
            for raw in session.execute(select(column)).scalars():
                if _json_contains(raw, pk_value):
                    count += 1
        else:
            count = int(
                session.execute(
                    select(func.count()).select_from(table).where(column == pk_value)
                ).scalar_one()
            )
        if count:
            violations.append(f"{ref.label} {count} 条")
    return violations


def delete_row(session: Session, resource: Resource, pk_value: str) -> dict[str, Any]:
    table = _table(resource)
    get_row(session, resource, pk_value)
    violations = reference_violations(session, resource, pk_value)
    if violations:
        raise conflict(
            "存在关联数据，无法删除："
            + "、".join(violations)
            + "。请先处理这些关联数据后再删除。"
        )
    session.execute(delete(table).where(table.c[resource.pk_column] == pk_value))
    session.commit()
    return {"id": pk_value, "deleted": True}


# ---------------------------------------------------------------------------
# 人工补评（与原项目 scripts/regrade.py 口径一致）
# ---------------------------------------------------------------------------


def _subjective_is_correct(score: float, points: float) -> bool:
    return Decimal(str(score)) >= Decimal(str(points)) * Decimal("0.60")


def _summarize_answers(session: Session, practice_id: str) -> tuple[float, float, int]:
    table = _table(RESOURCE_MAP["practice_answers"])
    rows = session.execute(
        select(table.c.score, table.c.max_score, table.c.is_correct).where(
            table.c.practice_id == practice_id
        )
    ).all()
    total_score = round(sum(float(row.score or 0.0) for row in rows), 2)
    full_score = round(sum(float(row.max_score or 0.0) for row in rows), 2)
    correct_count = sum(1 for row in rows if bool(row.is_correct))
    return total_score, full_score, correct_count


def _regrade_result(
    session: Session,
    review_mapping: Any,
    *,
    status: str,
) -> dict[str, Any]:
    answer_id = str(review_mapping["answer_id"])
    answer = get_row(session, RESOURCE_MAP["practice_answers"], answer_id)
    practice = get_row(
        session, RESOURCE_MAP["practice_sessions"], str(review_mapping["practice_id"])
    )
    review = get_row(session, RESOURCE_MAP["practice_reviews"], str(review_mapping["review_id"]))
    return {
        "status": status,
        "operationId": str(review_mapping["operation_id"]),
        "reviewId": str(review_mapping["review_id"]),
        "score": float(review_mapping["score_after"]),
        "totalScore": practice.get("totalScore"),
        "correctCount": practice.get("correctCount"),
        "answer": answer,
        "practice": practice,
        "review": review,
    }


def regrade_answer(
    session: Session,
    answer_id: str,
    *,
    score: Any,
    reviewer: str,
    reason: str,
    operation_id: str | None = None,
    host_user: str | None = None,
) -> dict[str, Any]:
    """把「待评（manual + 空分）」的作答补成有效成绩。

    与平台 ``scripts/regrade.py`` 保持同一口径：改分、会话汇总、审计记录在同一
    事务内提交；``operationId`` 唯一，重放返回 duplicate 而不重复改分。
    """

    if not table_exists("practice_review"):
        raise bad_request("当前数据库缺少 practice_review 表，请先在原项目执行 alembic upgrade head")

    reviewer = (reviewer or "").strip()
    reason = (reason or "").strip()
    if not reviewer or not reason:
        raise bad_request("reviewer 与 reason 必填")

    try:
        value = float(score)
    except (TypeError, ValueError) as exc:
        raise bad_request("score 必须是数字") from exc
    if not math.isfinite(value):
        raise bad_request("score 必须是有限数字")

    operation_id = (operation_id or "").strip() or uuid.uuid4().hex
    answer_table = _table(RESOURCE_MAP["practice_answers"])
    session_table = _table(RESOURCE_MAP["practice_sessions"])
    review_table = _table(RESOURCE_MAP["practice_reviews"])

    existing = session.execute(
        select(review_table).where(review_table.c.operation_id == operation_id)
    ).mappings().first()
    if existing is not None:
        if existing["answer_id"] != answer_id:
            raise conflict("operationId 已被其他补评占用，拒绝复用到不同题目")
        return _regrade_result(session, existing, status="duplicate")

    answer = session.execute(
        select(answer_table).where(answer_table.c.answer_id == answer_id)
    ).mappings().first()
    if answer is None:
        raise not_found("作答记录不存在")

    practice_id = str(answer["practice_id"])
    practice = session.execute(
        select(session_table).where(session_table.c.practice_id == practice_id)
    ).mappings().first()
    if practice is None:
        raise bad_request("练习不存在")
    if practice["status"] != "submitted":
        raise bad_request("该练习尚未交卷，不能补评")
    if answer["grading_status"] != "manual" or answer["score"] is not None:
        raise bad_request("该题不是待评状态，拒绝覆盖已有成绩")

    max_score = float(answer["max_score"] or 0.0)
    if max_score <= 0:
        raise bad_request("题目满分缺失或非法")
    if not 0 <= value <= max_score:
        raise bad_request(f"score 必须在 0 到 {max_score} 之间")

    rounded = round(value, 2)
    is_correct = _subjective_is_correct(rounded, max_score)
    review_id = f"rv_{uuid.uuid4().hex}"
    reviewed_at = utcnow()

    try:
        session.execute(
            update(answer_table)
            .where(answer_table.c.answer_id == answer_id)
            .values(score=rounded, is_correct=is_correct, grading_status="auto")
        )
        total_score, full_score, correct_count = _summarize_answers(session, practice_id)
        practice_values: dict[str, Any] = {
            "total_score": total_score,
            "correct_count": correct_count,
        }
        if practice["full_score"] is None:
            practice_values["full_score"] = full_score
        session.execute(
            update(session_table)
            .where(session_table.c.practice_id == practice_id)
            .values(**practice_values)
        )
        session.execute(
            insert(review_table).values(
                review_id=review_id,
                operation_id=operation_id,
                answer_id=answer_id,
                practice_id=practice_id,
                question_id=str(answer["question_id"]),
                reviewer=reviewer,
                host_user=(host_user or getpass.getuser() or "admin")[:64],
                score_before=None,
                score_after=rounded,
                status_before="manual",
                status_after="auto",
                reason=reason,
                reviewed_at=reviewed_at,
            )
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        existing = session.execute(
            select(review_table).where(review_table.c.operation_id == operation_id)
        ).mappings().first()
        if existing is None:
            raise bad_request(f"补评失败：{_integrity_message(exc)}") from exc
        if existing["answer_id"] != answer_id:
            raise conflict("operationId 已被其他补评占用，拒绝复用到不同题目") from exc
        return _regrade_result(session, existing, status="duplicate")

    return _regrade_result(
        session,
        {"answer_id": answer_id, "practice_id": practice_id, "review_id": review_id,
         "operation_id": operation_id, "score_after": rounded},
        status="regraded",
    )


# ---------------------------------------------------------------------------
# 概览
# ---------------------------------------------------------------------------


def overview(session: Session) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for key, resource in RESOURCE_MAP.items():
        table = TABLES.get(resource.table)
        if table is None:
            counts[key] = 0
            continue
        try:
            counts[key] = int(
                session.execute(select(func.count()).select_from(table)).scalar_one()
            )
        except Exception:  # noqa: BLE001 - 概览不能因单表异常整体失败
            counts[key] = 0

    recent_leads = list_rows(session, RESOURCE_MAP["leads"], {}, page=1, page_size=5)["items"]
    recent_sessions = list_rows(
        session, RESOURCE_MAP["practice_sessions"], {}, page=1, page_size=5
    )["items"]
    return {
        "counts": counts,
        "recentLeads": recent_leads,
        "recentSessions": recent_sessions,
    }
