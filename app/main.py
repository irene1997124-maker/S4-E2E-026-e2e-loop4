"""
S4-E2E-026 · FastAPI 應用入口。

三個接口：
  1. GET /api/v1/orgs/{org_id}/sites/{site_id}/mini-interactions
     —— 中台 · 企業詳情頁「小程序互動」卡片
  2. GET /api/v1/members/{member_id}/profile
     —— 會員畫像接口
  3. GET /api/v1/dashboard/metrics/monthly-active-member-orgs
     —— 駕駛艙指標接口（月活躍會員企業佔比）

依賴工單（以接口樁 / mock 先行）：
  - S3-MINI  小程序 v1        → 小程序端事件由 `member_interaction` 承接
  - S2-CRM   CRM 核心對象     → 會員對象欄位以 `member` 承接
  - S3-DASH  管理駕駛艙       → 指標口徑由本單 `services.monthly_active_member_orgs` 對接
  - S3-TRK   埋點與採集       → 互動明細由 `member_interaction` 承接
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy.orm import Session

from .db import get_session
from .models import Member, Org
from .schemas import (
    InteractionCount,
    MemberProfile,
    MiniInteractionCard,
    MonthlyActiveMemberOrgMetric,
)
from .services import (
    _interaction_rows,
    all_sources_are_mini,
    member_profile_counts,
    monthly_active_member_orgs,
    org_interaction_counts,
    org_names,
    to_rows,
)

app = FastAPI(
    title="會員空間平台 · 中台（閉環四：小程序行為回流）",
    version="1.0.0",
    description=(
        "S4-E2E-026 端到端聯調與回歸測試用的中台最小可運行切片："
        "小程序行為回流 → 企業詳情頁「小程序互動」卡片 / 會員畫像 / 月活躍會員企業佔比。"
    ),
)


def _current_period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


@app.get("/api/v1/orgs/{org_id}/sites/{site_id}/mini-interactions", response_model=MiniInteractionCard)
def get_mini_interactions(
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    period: str = Query(default="", description="統計月份 YYYY-MM，預設為當月"),
    session: Session = Depends(get_session),
) -> MiniInteractionCard:
    """中台 · 企業詳情頁「小程序互動」卡片：6 項計數 + 互動明細。"""
    period = period or _current_period()

    org = session.get(Org, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail=f"org {org_id} 不存在")
    if org.site_id != site_id:
        raise HTTPException(
            status_code=404, detail=f"org {org_id} 不屬於 site {site_id}"
        )

    counts = org_interaction_counts(session, org_id, period)
    rows = _interaction_rows(session, org_id=org_id, period=period)
    return MiniInteractionCard(
        org_id=org_id,
        site_id=site_id,
        org_name=org.name,
        period=period,
        counts=counts,
        all_source_mini=all_sources_are_mini(session, org_id, period),
        interaction_rows=to_rows(rows),
    )


@app.get("/api/v1/members/{member_id}/profile", response_model=MemberProfile)
def get_member_profile(
    member_id: uuid.UUID,
    period: str = Query(default="", description="統計月份 YYYY-MM，預設為當月"),
    session: Session = Depends(get_session),
) -> MemberProfile:
    """會員畫像接口：該會員當月的有效互動次數與 6 項計數。"""
    period = period or _current_period()

    member = session.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail=f"member {member_id} 不存在")

    counts, effective = member_profile_counts(session, member_id, period)
    last = effective[-1].occurred_at if effective else None
    return MemberProfile(
        member_id=member.id,
        org_id=member.org_id,
        site_id=member.site_id,
        name=member.name,
        level=member.level,
        effective_interaction_count=len(effective),
        counts=counts,
        last_effective_interaction_at=last,
        breakdown=to_rows(effective),
    )


@app.get(
    "/api/v1/dashboard/metrics/monthly-active-member-orgs",
    response_model=MonthlyActiveMemberOrgMetric,
)
def get_monthly_active_member_orgs(
    period: str = Query(default="", description="統計月份 YYYY-MM，預設為當月"),
    session: Session = Depends(get_session),
) -> MonthlyActiveMemberOrgMetric:
    """駕駛艙指標：月活躍會員企業佔比。只瀏覽的會員所在企業不計入分子。"""
    period = period or _current_period()

    numerator, denominator, active_ids, inactive_ids = monthly_active_member_orgs(
        session, period
    )
    value = (numerator / denominator) if denominator else 0.0
    return MonthlyActiveMemberOrgMetric(
        period=period,
        numerator=numerator,
        denominator=denominator,
        value=value,
        active_org_ids=active_ids,
        inactive_org_ids=inactive_ids,
    )


@app.get("/healthz")
def healthz() -> dict:
    """健康檢查。"""
    return {"status": "ok", "service": "member-space-midplatform", "scenario": "loop4"}


@app.get("/api/v1/debug/orgs")
def debug_orgs(session: Session = Depends(get_session)) -> dict:
    """
    調試用：列出企業及其互動類型分佈。

    方便在沒有 UI 的情況下核對 seed 數據與計數口徑。
    """
    from sqlalchemy import func

    from .models import MemberInteraction

    stmt = (
        func.count()
        .select_from(MemberInteraction)
        .where(MemberInteraction.deleted_at.is_(None))
        .group_by(
            MemberInteraction.org_id,
            MemberInteraction.interaction_type,
            MemberInteraction.source,
        )
    )
    rows = session.execute(stmt).all()
    names = org_names(session, list({r[0] for r in rows}))
    return {
        "distribution": [
            {
                "org_id": str(r[0]),
                "org_name": names.get(r[0], "?"),
                "interaction_type": r[1],
                "source": r[2],
                "count": r[3],
            }
            for r in rows
        ]
    }
