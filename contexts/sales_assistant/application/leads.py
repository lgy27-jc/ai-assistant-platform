"""销售后台用例保留方案，未接入接口。调用方负责验证销售与管理员身份。"""

from contexts.sales_assistant.domain.models import HistoryMessage, LeadView, TouchView
from contexts.sales_assistant.domain.ports import SalesLeadRepository


class LeadService:
    def __init__(self, repository: SalesLeadRepository):
        self.repository = repository

    def detail(
        self, lead_id: str, actor_id: str, *, admin: bool = False
    ) -> tuple[LeadView, tuple[TouchView, ...], tuple[HistoryMessage, ...]]:
        return (
            self.repository.get_lead(lead_id, actor_id, admin=admin),
            self.repository.touches(lead_id, actor_id, admin=admin),
            self.repository.lead_history(lead_id, actor_id, admin=admin),
        )

    def close(self, lead_id: str, actor_id: str, *, admin: bool = False) -> None:
        self.repository.close_lead(lead_id, actor_id, admin=admin)

    def transfer(
        self, lead_id: str, assignee_id: str, actor_id: str, *, admin: bool = False
    ) -> None:
        self.repository.transfer(lead_id, assignee_id, actor_id, admin=admin)
