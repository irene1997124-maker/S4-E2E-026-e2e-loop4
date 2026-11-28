"""S4-E2E-026 · 初始遷移：會員空間平台閉環四所需全部表。

Revision ID: 0001_loop4
Revises:
Create Date: 2026-11-29
"""

from __future__ import annotations

import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_loop4"
down_revision = None
branch_labels = None
depends_on = None

PG_UUID = postgresql.UUID(as_uuid=True)


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _now():
    return sa.func.now()


def upgrade() -> None:
    # ── org ────────────────────────────────────────────────────────────
    op.create_table(
        "org",
        sa.Column("id", PG_UUID, primary_key=True, default=_uuid),
        sa.Column("org_id", PG_UUID, nullable=False),
        sa.Column("site_id", PG_UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("scenario_tag", sa.String(32), nullable=True),
    )
    op.create_index("ix_org_org_id", "org", ["org_id"])
    op.create_index("ix_org_site_id", "org", ["site_id"])
    op.create_index("ix_org_deleted_at", "org", ["deleted_at"])

    # ── member ─────────────────────────────────────────────────────────
    op.create_table(
        "member",
        sa.Column("id", PG_UUID, primary_key=True, default=_uuid),
        sa.Column("org_id", PG_UUID, nullable=False),
        sa.Column("site_id", PG_UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("level", sa.String(32), nullable=False, server_default="normal"),
        sa.Column("scenario_tag", sa.String(32), nullable=True),
    )
    op.create_index("ix_member_org_id", "member", ["org_id"])
    op.create_index("ix_member_site_id", "member", ["site_id"])
    op.create_index("ix_member_deleted_at", "member", ["deleted_at"])

    # ── member_interaction ─────────────────────────────────────────────
    op.create_table(
        "member_interaction",
        sa.Column("id", PG_UUID, primary_key=True, default=_uuid),
        sa.Column("org_id", PG_UUID, nullable=False),
        sa.Column("site_id", PG_UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("member_id", PG_UUID, nullable=False),
        sa.Column("interaction_type", sa.String(32), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("content", sa.Text, nullable=True),
        sa.Column("ref_id", PG_UUID, nullable=True),
        sa.Column("escalated", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_member_interaction_org_id", "member_interaction", ["org_id"])
    op.create_index("ix_member_interaction_site_id", "member_interaction", ["site_id"])
    op.create_index("ix_member_interaction_deleted_at", "member_interaction", ["deleted_at"])
    op.create_index("ix_member_interaction_member_id", "member_interaction", ["member_id"])
    op.create_index("ix_member_interaction_interaction_type", "member_interaction", ["interaction_type"])
    op.create_index("ix_member_interaction_source", "member_interaction", ["source"])
    op.create_index("ix_member_interaction_ref_id", "member_interaction", ["ref_id"])
    op.create_index("ix_member_interaction_occurred_at", "member_interaction", ["occurred_at"])
    op.create_index("ix_member_interaction_org_type_src", "member_interaction",
                    ["org_id", "interaction_type", "source"])
    op.create_index("ix_member_interaction_org_time", "member_interaction",
                    ["org_id", "occurred_at"])

    # ── 業務事實表 ─────────────────────────────────────────────────────
    op.create_table(
        "member_certification",
        sa.Column("id", PG_UUID, primary_key=True, default=_uuid),
        sa.Column("org_id", PG_UUID, nullable=False),
        sa.Column("site_id", PG_UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("member_id", PG_UUID, nullable=False),
        sa.Column("certification_type", sa.String(32), nullable=False, server_default="company"),
        sa.Column("status", sa.String(32), nullable=False, server_default="approved"),
    )
    op.create_index("ix_member_certification_member_id", "member_certification", ["member_id"])

    op.create_table(
        "demand",
        sa.Column("id", PG_UUID, primary_key=True, default=_uuid),
        sa.Column("org_id", PG_UUID, nullable=False),
        sa.Column("site_id", PG_UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("member_id", PG_UUID, nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("amount_cents", sa.Integer, nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
    )
    op.create_index("ix_demand_member_id", "demand", ["member_id"])

    op.create_table(
        "activity",
        sa.Column("id", PG_UUID, primary_key=True, default=_uuid),
        sa.Column("org_id", PG_UUID, nullable=False),
        sa.Column("site_id", PG_UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
    )

    op.create_table(
        "activity_signup",
        sa.Column("id", PG_UUID, primary_key=True, default=_uuid),
        sa.Column("org_id", PG_UUID, nullable=False),
        sa.Column("site_id", PG_UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activity_id", PG_UUID, nullable=False),
        sa.Column("member_id", PG_UUID, nullable=False),
    )
    op.create_index("ix_activity_signup_member_id", "activity_signup", ["member_id"])

    op.create_table(
        "activity_checkin",
        sa.Column("id", PG_UUID, primary_key=True, default=_uuid),
        sa.Column("org_id", PG_UUID, nullable=False),
        sa.Column("site_id", PG_UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activity_id", PG_UUID, nullable=False),
        sa.Column("member_id", PG_UUID, nullable=False),
    )
    op.create_index("ix_activity_checkin_member_id", "activity_checkin", ["member_id"])

    op.create_table(
        "butler_question",
        sa.Column("id", PG_UUID, primary_key=True, default=_uuid),
        sa.Column("org_id", PG_UUID, nullable=False),
        sa.Column("site_id", PG_UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=_now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("member_id", PG_UUID, nullable=False),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("escalated", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_butler_question_member_id", "butler_question", ["member_id"])


def downgrade() -> None:
    for t in (
        "butler_question",
        "activity_checkin",
        "activity_signup",
        "activity",
        "demand",
        "member_certification",
        "member_interaction",
        "member",
        "org",
    ):
        op.drop_table(t)
