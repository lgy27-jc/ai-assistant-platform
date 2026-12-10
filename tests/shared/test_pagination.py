"""分页约定：page/pageSize + {items,total,page,pageSize}。"""

from sqlalchemy import select

from shared.infrastructure.db.models.business import Lead
from shared.infrastructure.web.pagination import (
    PageQuery,
    paginate_items,
    paginate_query,
)


def test_page_query_offset_limit():
    query = PageQuery(page=3, pageSize=10)
    assert query.offset == 20
    assert query.limit == 10


def test_paginate_items_keeps_envelope():
    page = paginate_items(list(range(1, 8)), page=2, page_size=3)
    assert page.items == [4, 5, 6]
    assert page.total == 7
    assert page.page == 2


def test_paginate_query(db_session):
    for index in range(5):
        db_session.add(Lead(leadId=f"l{index}", source="sales"))
    db_session.commit()

    rows, total = paginate_query(
        db_session, select(Lead).order_by(Lead.leadId), page=2, page_size=2
    )
    assert total == 5
    assert [row.leadId for row in rows] == ["l2", "l3"]
