#!/usr/bin/env python3
"""
S4-E2E-026 · 場景數據構造器。

用法：
    python scripts/seed.py --scenario loop4
    python scripts/seed.py --scenario loop4 --reset

`--scenario loop4` 依工單「前置數據」段落構造：

  企業 A（org_active / site_active）· 會員 M1（互動會員）
    - 完成認證 1 次
    - 發布需求 1 條
    - 報名活動 2 場（其中 1 場簽到）
    - 管家提問 3 次（其中 1 次轉人工）

  企業 B（org_browse / site_browse）· 會員 M2（只瀏覽）
    - 只瀏覽頁面，無其他操作
    - 所在企業當月無其他互動

所有互動 source=mini。數據全部虛構，不含任何真實個人或企業信息。
互動時間全部落在「當月」（以 seed 執行當天所在月份計），
以便月活躍指標按當月統計。
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

# 允許以 `python scripts/seed.py` 直接執行
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.orm import Session  # noqa: E402

from app.db import SessionLocal, build_engine  # noqa: E402
from app.models import (  # noqa: E402
    Activity,
    ActivityCheckin,
    ActivitySignup,
    Base,
    ButlerQuestion,
    Demand,
    Member,
    MemberCertification,
    MemberInteraction,
    Org,
)

SCENARIO_LOOP4 = "loop4"

#: 期望值（寫入測試用；測試檔會用同一組數字斷言）
EXPECTED_COUNTS = {
    "certified_member_count": 1,
    "demand_count": 1,
    "activity_signup_count": 2,
    "activity_checkin_count": 1,
    "butler_question_count": 3,
    "escalated_count": 1,
}


def _month_start(days_ago: int = 5) -> datetime:
    """當月內、距今 days_ago 日的 UTC 時間（確保落在當月）。"""
    now = datetime.now(timezone.utc)
    day = max(1, now.day - days_ago)
    return now.replace(day=day, hour=10, minute=0, second=0, microsecond=0)


def seed_loop4(session: Session) -> dict:
    """構造 loop4 場景。回傳各物件 id 方便後續斷言。"""
    now = datetime.now(timezone.utc)
    period = now.strftime("%Y-%m")

    org_a_id, site_a_id = uuid.uuid4(), uuid.uuid4()
    org_b_id, site_b_id = uuid.uuid4(), uuid.uuid4()

    org_a = Org(
        id=org_a_id, org_id=org_a_id, site_id=site_a_id,
        name="星海智能製造（虛構）", status="active", scenario_tag="loop4_active",
    )
    org_b = Org(
        id=org_b_id, org_id=org_b_id, site_id=site_b_id,
        name="遠山商貿（虛構）", status="active", scenario_tag="loop4_browse_only",
    )
    session.add_all([org_a, org_b])

    m1 = Member(
        id=uuid.uuid4(), org_id=org_a_id, site_id=site_a_id,
        name="林示例", phone="13800000001", status="active",
        level="gold", scenario_tag="loop4_interactive_member",
    )
    m2 = Member(
        id=uuid.uuid4(), org_id=org_b_id, site_id=site_b_id,
        name="周示例", phone="13800000002", status="active",
        level="normal", scenario_tag="loop4_browse_only_member",
    )
    session.add_all([m1, m2])
    session.flush()

    interactions: list[MemberInteraction] = []

    def add_interaction(member, itype, content, occurred_at, *, ref_id=None,
                        escalated=False):
        row = MemberInteraction(
            id=uuid.uuid4(), org_id=member.org_id, site_id=member.site_id,
            member_id=member.id, interaction_type=itype, source="mini",
            content=content, ref_id=ref_id, escalated=escalated,
            occurred_at=occurred_at, created_by="seed",
        )
        interactions.append(row)
        session.add(row)
        return row

    # ── 企業 A / 會員 M1 ───────────────────────────────────────────────
    cert = MemberCertification(
        id=uuid.uuid4(), org_id=org_a_id, site_id=site_a_id, member_id=m1.id,
        certification_type="company", status="approved", created_by="seed",
    )
    session.add(cert)
    add_interaction(m1, "certification", "企業資質認證通過",
                    _month_start(12), ref_id=cert.id)

    demand = Demand(
        id=uuid.uuid4(), org_id=org_a_id, site_id=site_a_id, member_id=m1.id,
        title="尋找精密結構件供應商", amount_cents=12000000, status="open",
        created_by="seed",
    )
    session.add(demand)
    add_interaction(m1, "demand_publish", "發布需求：尋找精密結構件供應商",
                    _month_start(11), ref_id=demand.id)

    act1 = Activity(
        id=uuid.uuid4(), org_id=org_a_id, site_id=site_a_id,
        title="產業對接會 · 秋季場", status="open", created_by="seed",
    )
    act2 = Activity(
        id=uuid.uuid4(), org_id=org_a_id, site_id=site_a_id,
        title="供需見面會 · 專場", status="open", created_by="seed",
    )
    session.add_all([act1, act2])
    session.flush()

    for act in (act1, act2):
        signup = ActivitySignup(
            id=uuid.uuid4(), org_id=org_a_id, site_id=site_a_id,
            activity_id=act.id, member_id=m1.id, created_by="seed",
        )
        session.add(signup)
        add_interaction(m1, "activity_signup", f"報名活動：{act.title}",
                        _month_start(10), ref_id=act.id)

    checkin = ActivityCheckin(
        id=uuid.uuid4(), org_id=org_a_id, site_id=site_a_id,
        activity_id=act1.id, member_id=m1.id, created_by="seed",
    )
    session.add(checkin)
    add_interaction(m1, "activity_checkin", f"簽到：{act1.title}",
                    _month_start(9), ref_id=act1.id)

    questions = [
        ("想了解活動報名後的場地安排", False),
        ("請協助對接同類產業的上下游資源", True),
        ("需求發布後多久會有推薦供應商？", False),
    ]
    for i, (q, esc) in enumerate(questions):
        bq = ButlerQuestion(
            id=uuid.uuid4(), org_id=org_a_id, site_id=site_a_id, member_id=m1.id,
            question=q, escalated=esc, created_by="seed",
        )
        session.add(bq)
        add_interaction(m1, "butler_question", q, _month_start(8 - i),
                        ref_id=bq.id, escalated=esc)

    # ── 企業 B / 會員 M2（只瀏覽）──────────────────────────────────────
    for i, page in enumerate(("企業首頁", "場地列表", "活動詳情")):
        add_interaction(m2, "page_view", f"瀏覽頁面：{page}",
                        _month_start(7 - i))

    session.flush()

    return {
        "period": period,
        "org_active": {
            "org_id": str(org_a_id), "site_id": str(site_a_id),
            "name": org_a.name, "member_id": str(m1.id), "member_name": m1.name,
        },
        "org_browse_only": {
            "org_id": str(org_b_id), "site_id": str(site_b_id),
            "name": org_b.name, "member_id": str(m2.id), "member_name": m2.name,
        },
        "expected_counts": EXPECTED_COUNTS,
        "expected_metric": {"numerator": 1, "denominator": 2, "value": 0.5},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="S4-E2E-026 場景數據構造")
    parser.add_argument("--scenario", required=True, choices=[SCENARIO_LOOP4])
    parser.add_argument("--reset", action="store_true", help="先清空所有表再構造")
    parser.add_argument("--out", default="", help="把構造結果寫成 JSON 檔")
    args = parser.parse_args()

    engine = build_engine()
    if args.reset:
        Base.metadata.drop_all(engine)
        print("[seed] 已清空全部表")
    Base.metadata.create_all(engine)
    print("[seed] 表結構已就緒")

    with SessionLocal() as session:
        result = seed_loop4(session)
        session.commit()

    print(f"[seed] scenario={args.scenario} 構造完成")
    for org_key, org in result.items():
        if isinstance(org, dict) and "org_id" in org:
            print(f"[seed]   {org_key}: {org['name']}  org={org['org_id']}  member={org['member_id']}")
    print(f"[seed] period={result['period']}  expected_counts={result['expected_counts']}")

    if args.out:
        import json

        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"[seed] 已寫出 {args.out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
