"""售前咨询 SQLite 表。沿用已部署的表名以保留历史记录。

单独维护元数据，避免更改共享模型、启动建表或生产 Alembic 的表集。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from shared.infrastructure.db.base import utcnow

DEMO_REP_IDS = ("sales_demo_a", "sales_demo_b")


class DemoBase(DeclarativeBase):
    pass


class SalesWindow(DemoBase):
    __tablename__ = "sales_demo_window"

    conversation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer, default=0)
    focus: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class SalesTurn(DemoBase):
    # 复合主键约束同一窗口的消息重发。
    __tablename__ = "sales_demo_turn"

    conversation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    client_message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    request_digest: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict[str, Any]] = mapped_column(JSON)


class SalesContact(DemoBase):
    __tablename__ = "sales_demo_contact"

    kind: Mapped[str] = mapped_column(String(12), primary_key=True)
    value: Mapped[str] = mapped_column(String(64), primary_key=True)
    lead_id: Mapped[str] = mapped_column(String(64), index=True)


class LeadTouch(DemoBase):
    __tablename__ = "sales_demo_lead_touch"
    __table_args__ = (Index("ix_sales_demo_touch_lead_time", "lead_id", "created_at"),)

    conversation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    client_message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    lead_id: Mapped[str] = mapped_column(String(64))
    direction_id: Mapped[str | None] = mapped_column(String(64))
    job_id: Mapped[str | None] = mapped_column(String(64))
    direction: Mapped[str | None] = mapped_column(String(64))
    job: Mapped[str | None] = mapped_column(String(64))
    course_id: Mapped[str | None] = mapped_column(String(64))
    remark: Mapped[str | None] = mapped_column(Text)
    wechat_conflict_lead_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SalesRep(DemoBase):
    __tablename__ = "sales_demo_rep"

    rep_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    position: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    available: Mapped[bool] = mapped_column(Boolean, default=True)


class SalesCursor(DemoBase):
    __tablename__ = "sales_demo_cursor"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_rep_id: Mapped[str | None] = mapped_column(String(64))


class SalesAssignment(DemoBase):
    __tablename__ = "sales_demo_assignment"

    lead_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    rep_id: Mapped[str | None] = mapped_column(String(64), index=True)


class SalesLeadEvent(DemoBase):
    __tablename__ = "sales_demo_lead_event"
    __table_args__ = (Index("ix_sales_demo_event_lead_time", "lead_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(20))
    from_rep_id: Mapped[str | None] = mapped_column(String(64))
    to_rep_id: Mapped[str | None] = mapped_column(String(64))
    actor_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
