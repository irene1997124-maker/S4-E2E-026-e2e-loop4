"""
S4-E2E-026 · 會員空間平台 · 閉環四：小程序行為回流後的會員畫像與月活核對

數據模型（SQLAlchemy 2.0 declarative）。

統一技術約定（工單原文）：
  - 業務表統一含 id(UUID)、org_id、site_id、created_at、created_by、
    updated_at、deleted_at（軟刪除）
  - 金額一律以「分」存整數
  - 配置與密鑰只從環境變數讀取
  - 不得引入向境外發送數據的第三方 SDK

本單只做「小程序行為回流 → 會員畫像 / 月活核對」這條閉環，
涉及的互動事實以 `member_interaction` 一張明細表為準，
其餘業務表只保留讀取計數所需的最小欄位。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# 主題：有效互動的判定口徑
# ---------------------------------------------------------------------------

#: 有效互動類型（工單明確列舉：認證、發布、報名、簽到、提問，不含純瀏覽）
EFFECTIVE_INTERACTION_TYPES = frozenset(
    {"certification", "demand_publish", "activity_signup", "activity_checkin", "butler_question"}
)

#: 非有效互動類型：純瀏覽（會員只做過這類操作 → 所在企業不計入月活躍分子）
NON_EFFECTIVE_INTERACTION_TYPES = frozenset({"page_view", "browse"})

#: 全部互動類型
ALL_INTERACTION_TYPES = EFFECTIVE_INTERACTION_TYPES | NON_EFFECTIVE_INTERACTION_TYPES

#: 來源：只有小程序來源的互動計入本單核對
MINI_SOURCE = "mini"


class Mixin:
    """統一字段 mixin：id / org_id / site_id / 建立更新人 / 軟刪除。"""

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=_uuid
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), nullable=False, index=True
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, server_default=func.now()
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_now,
        onupdate=_now,
        server_default=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, index=True
    )


class Org(Mixin, Base):
    """會員企業（空間）。月活躍統計的企業粒度。"""

    __tablename__ = "org"

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    #: 是否為本場景構造的對照企業（只瀏覽會員所在企業）
    scenario_tag: Mapped[str | None] = mapped_column(String(32), nullable=True)


class Member(Mixin, Base):
    """會員（企業下的會員）。"""

    __tablename__ = "member"

    org: Mapped[Org] = relationship(lazy="joined")
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    #: 會員等級等畫像維度
    level: Mapped[str] = mapped_column(String(32), nullable=False, default="normal")
    scenario_tag: Mapped[str | None] = mapped_column(String(32), nullable=True)


class MemberInteraction(Mixin, Base):
    """
    小程序行為回流明細。

    這是本單的核心事實表：一次小程序端操作 = 一行。
    `interaction_type` 決定該次操作算唔算「有效互動」。
    `source` 必須為 `mini` 才計入本單核對（其他來源，如官網或後台，不計）。
    """

    __tablename__ = "member_interaction"

    member_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("member.id"), nullable=False, index=True
    )
    interaction_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    #: 交互內容摘要（虛構文案）
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: 關聯業務對象（需求 ID / 活動 ID 等），純瀏覽時為空
    ref_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), nullable=True, index=True
    )
    #: 是否轉人工（僅 butler_question 有意義）
    escalated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: 互動發生時間（月活按此月份歸屬）
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_member_interaction_org_type_src", "org_id", "interaction_type", "source"),
        Index("ix_member_interaction_org_time", "org_id", "occurred_at"),
    )

    @property
    def is_effective(self) -> bool:
        """有效互動 = 認證 / 發布 / 報名 / 簽到 / 提問，且來源為小程序。"""
        return (
            self.interaction_type in EFFECTIVE_INTERACTION_TYPES
            and self.source == MINI_SOURCE
            and self.deleted_at is None
        )


class Demand(Mixin, Base):
    """需求（發布）。對接點：S3-MATCH-001 `supply_demand` 模型。"""

    __tablename__ = "demand"

    member_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("member.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    #: 金額一律以「分」存整數
    amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")


class Activity(Mixin, Base):
    """活動（報名 / 簽到的對象）。"""

    __tablename__ = "activity"

    title: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")


class ActivitySignup(Mixin, Base):
    """活動報名記錄。"""

    __tablename__ = "activity_signup"

    activity_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("activity.id"), nullable=False, index=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("member.id"), nullable=False, index=True
    )


class ActivityCheckin(Mixin, Base):
    """活動簽到記錄。"""

    __tablename__ = "activity_checkin"

    activity_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("activity.id"), nullable=False, index=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("member.id"), nullable=False, index=True
    )


class ButlerQuestion(Mixin, Base):
    """管家提問（含轉人工標記）。"""

    __tablename__ = "butler_question"

    member_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("member.id"), nullable=False, index=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    escalated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MemberCertification(Mixin, Base):
    """會員認證記錄。"""

    __tablename__ = "member_certification"

    member_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("member.id"), nullable=False, index=True
    )
    certification_type: Mapped[str] = mapped_column(String(32), nullable=False, default="company")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="approved")
