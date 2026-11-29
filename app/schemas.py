"""
S4-E2E-026 · API 出入參數模型（Pydantic v2）。

三個接口契約見 docs/接口契约.md。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InteractionCount(BaseModel):
    """「小程序互動」卡片上的 6 項計數。"""

    model_config = ConfigDict(json_schema_extra={"example": {
        "certified_member_count": 1,
        "demand_count": 1,
        "activity_signup_count": 2,
        "activity_checkin_count": 1,
        "butler_question_count": 3,
        "escalated_count": 1,
    }})

    certified_member_count: int = Field(0, description="認證聯繫人數")
    demand_count: int = Field(0, description="需求數")
    activity_signup_count: int = Field(0, description="活動報名數")
    activity_checkin_count: int = Field(0, description="活動簽到數")
    butler_question_count: int = Field(0, description="管家提問數")
    escalated_count: int = Field(0, description="轉人工次數")

    @property
    def as_dict(self) -> dict[str, int]:
        return {
            "certified_member_count": self.certified_member_count,
            "demand_count": self.demand_count,
            "activity_signup_count": self.activity_signup_count,
            "activity_checkin_count": self.activity_checkin_count,
            "butler_question_count": self.butler_question_count,
            "escalated_count": self.escalated_count,
        }


class MiniInteractionCard(BaseModel):
    """中台 · 企業詳情頁「小程序互動」卡片。"""

    model_config = ConfigDict(json_schema_extra={"example": {
        "org_id": "…", "site_id": "…", "org_name": "…",
        "period": "2026-11", "counts": {...}, "all_source_mini": True,
    }})

    org_id: uuid.UUID
    site_id: uuid.UUID
    org_name: str
    period: str = Field(..., description="統計月份 YYYY-MM")
    counts: InteractionCount
    all_source_mini: bool = Field(
        ..., description="所有互動是否皆來自小程序（source=mini）"
    )
    interaction_rows: list[InteractionRow] = Field(default_factory=list)


class InteractionRow(BaseModel):
    """卡片下方列出的互動明細。"""

    interaction_type: str
    source: str
    occurred_at: datetime
    content: str | None = None
    escalated: bool = False


class MemberProfile(BaseModel):
    """會員畫像接口。"""

    model_config = ConfigDict(json_schema_extra={"example": {
        "member_id": "…", "org_id": "…", "name": "…",
        "effective_interaction_count": 8, "counts": {...},
        "last_effective_interaction_at": "2026-11-…",
    }})

    member_id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    name: str
    level: str
    effective_interaction_count: int = Field(..., description="有效互動次數")
    counts: InteractionCount
    last_effective_interaction_at: datetime | None = None
    breakdown: list[InteractionRow] = Field(default_factory=list)


class MonthlyActiveMemberOrgMetric(BaseModel):
    """駕駛艙指標接口：月活躍會員企業佔比。"""

    model_config = ConfigDict(json_schema_extra={"example": {
        "metric_code": "monthly_active_member_org_ratio",
        "period": "2026-11",
        "numerator": 1, "denominator": 2, "value": 0.5,
        "active_org_ids": ["…"], "inactive_org_ids": ["…"],
    }})

    metric_code: str = "monthly_active_member_org_ratio"
    period: str
    numerator: int = Field(..., description="當月有有效互動的會員企業數")
    denominator: int = Field(..., description="當月有會員互動（含純瀏覽）的會員企業數")
    value: float = Field(..., description="佔比 = 分子 / 分母")
    active_org_ids: list[uuid.UUID] = Field(default_factory=list)
    inactive_org_ids: list[uuid.UUID] = Field(default_factory=list)
    #: 口徑說明，隨接口一併回傳，避免前端二次解讀
    definition: str = (
        "有效互動 = 認證 / 發布需求 / 報名活動 / 簽到 / 管家提問，且 source=mini；"
        "純瀏覽（page_view / browse）不計入。分子 = 當月有 ≥1 次有效互動的會員企業數；"
        "分母 = 當月有會員互動（含純瀏覽）的會員企業數。"
    )
