"""
S4-E2E-026 · 業務查詢層。

把「小程序行為回流 → 會員畫像 / 月活核對」這條閉環的計算集中喺呢度，
接口層只做組裝，方便單元測試直接驗證口徑。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import (
    EFFECTIVE_INTERACTION_TYPES,
    MINI_SOURCE,
    MemberInteraction,
)
from .schemas import InteractionCount, InteractionRow

#: 6 項計數 ↔ 互動類型的對應關係
_COUNT_BY_TYPE: dict[str, str] = {
    "certified_member_count": "certification",
    "demand_count": "demand_publish",
    "activity_signup_count": "activity_signup",
    "activity_checkin_count": "activity_checkin",
    "butler_question_count": "butler_question",
}


def month_bounds(period: str) -> tuple[datetime, datetime]:
    """把 "YYYY-MM" 轉成該月 [起, 終) 的 UTC 時間區間。"""
    year, month = (int(x) for x in period.split("-"))
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(year, month + 1, 1, tzinfo=timezone.utc)
    return start, end


def _interaction_rows(
    session: Session,
    *,
    org_id: uuid.UUID | None = None,
    member_id: uuid.UUID | None = None,
    period: str | None = None,
    effective_only: bool = False,
) -> list[MemberInteraction]:
    """撈取（可選）過濾後的互動明細，軟刪除一律排除。"""
    stmt = select(MemberInteraction).where(MemberInteraction.deleted_at.is_(None))
    if org_id is not None:
        stmt = stmt.where(MemberInteraction.org_id == org_id)
    if member_id is not None:
        stmt = stmt.where(MemberInteraction.member_id == member_id)
    if period:
        start, end = month_bounds(period)
        stmt = stmt.where(
            MemberInteraction.occurred_at >= start,
            MemberInteraction.occurred_at < end,
        )
    if effective_only:
        stmt = stmt.where(
            MemberInteraction.interaction_type.in_(EFFECTIVE_INTERACTION_TYPES),
            MemberInteraction.source == MINI_SOURCE,
        )
    stmt = stmt.order_by(MemberInteraction.occurred_at.asc(), MemberInteraction.id.asc())
    return list(session.execute(stmt).scalars())


def count_interactions(rows: list[MemberInteraction]) -> InteractionCount:
    """
    由互動明細算出 6 項計數。

    認證聯繫人數 = 完成認證的「會員」數（同一會員重複認證只計 1 次）；
    轉人工數 = 提問中 escalated=True 的次數。
    """
    values = {k: 0 for k in _COUNT_BY_TYPE}
    certified_members: set[uuid.UUID] = set()
    escalated = 0

    for row in rows:
        if row.deleted_at is not None:
            continue
        if row.source != MINI_SOURCE:
            continue
        t = row.interaction_type
        if t == "certification":
            certified_members.add(row.member_id)
        elif t == "demand_publish":
            values["demand_count"] += 1
        elif t == "activity_signup":
            values["activity_signup_count"] += 1
        elif t == "activity_checkin":
            values["activity_checkin_count"] += 1
        elif t == "butler_question":
            values["butler_question_count"] += 1
            if row.escalated:
                escalated += 1

    values["certified_member_count"] = len(certified_members)
    return InteractionCount(escalated_count=escalated, **values)


def org_interaction_counts(
    session: Session, org_id: uuid.UUID, period: str
) -> InteractionCount:
    """某企業某月的 6 項計數（只計 source=mini）。"""
    rows = _interaction_rows(session, org_id=org_id, period=period)
    return count_interactions(rows)


def all_sources_are_mini(
    session: Session, org_id: uuid.UUID, period: str
) -> bool:
    """該企業當月所有互動是否皆為 source=mini。"""
    rows = _interaction_rows(session, org_id=org_id, period=period)
    return all(r.source == MINI_SOURCE for r in rows)


def member_profile_counts(
    session: Session, member_id: uuid.UUID, period: str
) -> tuple[InteractionCount, list[MemberInteraction]]:
    """某會員某月的 6 項計數 + 有效互動明細。"""
    rows = _interaction_rows(session, member_id=member_id, period=period)
    counts = count_interactions(rows)
    effective = [r for r in rows if r.interaction_type in EFFECTIVE_INTERACTION_TYPES
                  and r.source == MINI_SOURCE]
    return counts, effective


def monthly_active_member_orgs(
    session: Session, period: str
) -> tuple[int, int, list[uuid.UUID], list[uuid.UUID]]:
    """
    月活躍會員企業佔比。

    回傳 (分子, 分母, 活躍企業 id 列表, 不活躍企業 id 列表)

    - 分母 = 當月有會員互動（**含純瀏覽**）的會員企業數
    - 分子 = 當月有 ≥1 次**有效互動**（認證/發布/報名/簽到/提問，且 source=mini）的會員企業數
    - 只瀏覽的會員 → 計入分母、**不計入分子**
    """
    rows = _interaction_rows(session, period=period)

    interacted_orgs: set[uuid.UUID] = set()
    effective_orgs: set[uuid.UUID] = set()
    for r in rows:
        interacted_orgs.add(r.org_id)
        if r.interaction_type in EFFECTIVE_INTERACTION_TYPES and r.source == MINI_SOURCE:
            effective_orgs.add(r.org_id)

    active = sorted(effective_orgs, key=str)
    inactive = sorted(interacted_orgs - effective_orgs, key=str)
    return len(active), len(interacted_orgs), active, inactive


def to_rows(rows: list[MemberInteraction]) -> list[InteractionRow]:
    """互動明細 → API 行模型。"""
    return [
        InteractionRow(
            interaction_type=r.interaction_type,
            source=r.source,
            occurred_at=r.occurred_at,
            content=r.content,
            escalated=r.escalated,
        )
        for r in rows
    ]


def org_names(session: Session, org_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """批次取企業名（避免 N+1）。"""
    if not org_ids:
        return {}
    from .models import Org

    stmt = select(Org.id, Org.name).where(Org.id.in_(org_ids))
    return {row[0]: row[1] for row in session.execute(stmt)}
