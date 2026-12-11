"""按经过授权的表格快照校验结构化选择。"""

from collections.abc import Iterable

from contexts.sales_assistant.domain.models import ChoiceTable, ItemKind, TableRow
from contexts.sales_assistant.domain.rules import name_key
from shared.common.util import new_id


def choice_rows(
    table: ChoiceTable, *, item_id: str | None, number: int | None, name: str | None
) -> tuple[TableRow, ...]:
    if item_id is not None:
        return tuple(row for row in table.rows if row.itemId == item_id)
    if number is not None:
        return tuple(row for row in table.rows if row.number == number)
    if name:
        return tuple(row for row in table.rows if name_key(row.name) == name_key(name))
    return ()


def choice_table(
    kind: ItemKind,
    items: Iterable[tuple[str, str, str | None]],
    *,
    direction_id: str | None = None,
    job_id: str | None = None,
) -> ChoiceTable | None:
    rows = tuple(
        TableRow(number=i, itemId=key, name=name, description=description)
        for i, (key, name, description) in enumerate(items, 1)
    )
    if not rows:
        return None
    return ChoiceTable(
        tableId=new_id("table", length=24),
        kind=kind,
        rows=rows,
        directionId=direction_id,
        jobId=job_id,
    )
