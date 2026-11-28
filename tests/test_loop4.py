"""
S4-E2E-026 · 端到端用例：小程序行為回流 → 會員畫像 / 月活核對。

對應工單驗收標準：
  1. 6 項計數與構造數據完全一致
  2. 只瀏覽的對照企業不計入月活躍
  3. 卡片截圖中能看到 6 項計數（由 test_card_html_contains_six_counts  +
     scripts/capture_card.py 的 Playwright 截圖共同保證）

框架：pytest + httpx（工單指定）。
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.cards import COUNT_LABELS, render_mini_interaction_card  # noqa: E402

#: 與 seed.py 構造的數據一一對應的期望值
EXPECTED_COUNTS = {
    "certified_member_count": 1,
    "demand_count": 1,
    "activity_signup_count": 2,
    "activity_checkin_count": 1,
    "butler_question_count": 3,
    "escalated_count": 1,
}


# ---------------------------------------------------------------------------
# AC1 · 6 項計數與構造數據完全一致
# ---------------------------------------------------------------------------

def test_mini_interaction_card_counts_match_constructed_data(client, scenario, period):
    """企業詳情頁「小程序互動」卡片的 6 項計數 = seed 構造的數據。"""
    org = scenario["org_active"]
    r = client.get(
        f"/api/v1/orgs/{org['org_id']}/sites/{org['site_id']}/mini-interactions",
        params={"period": period},
    )
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["counts"]["certified_member_count"] == EXPECTED_COUNTS["certified_member_count"]
    assert body["counts"]["demand_count"] == EXPECTED_COUNTS["demand_count"]
    assert body["counts"]["activity_signup_count"] == EXPECTED_COUNTS["activity_signup_count"]
    assert body["counts"]["activity_checkin_count"] == EXPECTED_COUNTS["activity_checkin_count"]
    assert body["counts"]["butler_question_count"] == EXPECTED_COUNTS["butler_question_count"]
    assert body["counts"]["escalated_count"] == EXPECTED_COUNTS["escalated_count"]

    # 6 項一項都不少
    assert set(body["counts"]) == set(EXPECTED_COUNTS)


def test_every_interaction_source_is_mini(client, scenario, period):
    """每條互動 source=mini。"""
    org = scenario["org_active"]
    r = client.get(
        f"/api/v1/orgs/{org['org_id']}/sites/{org['site_id']}/mini-interactions",
        params={"period": period},
    )
    assert r.status_code == 200
    body = r.json()

    rows = body["interaction_rows"]
    assert rows, "互動明細不應為空"
    assert all(row["source"] == "mini" for row in rows), rows
    assert body["all_source_mini"] is True

    # 明細筆數 = 1 認證 + 1 需求 + 2 報名 + 1 簽到 + 3 提問 = 8
    assert len(rows) == 8


def test_member_profile_reflects_interactions(client, scenario, period):
    """會員畫像接口反映同一批互動。"""
    org = scenario["org_active"]
    r = client.get(
        f"/api/v1/members/{org['member_id']}/profile", params={"period": period}
    )
    assert r.status_code == 200, r.text
    body = r.json()

    # 有效互動 = 認證 + 需求 + 報名 + 簽到 + 提問 = 8（純瀏覽不計入）
    assert body["effective_interaction_count"] == 8
    assert body["counts"]["butler_question_count"] == EXPECTED_COUNTS["butler_question_count"]
    assert body["counts"]["escalated_count"] == EXPECTED_COUNTS["escalated_count"]
    assert body["last_effective_interaction_at"] is not None


def test_browse_only_member_has_no_effective_interaction(client, scenario, period):
    """只瀏覽的會員有效互動次數為 0，但其瀏覽行為仍有記錄。"""
    org = scenario["org_browse_only"]
    r = client.get(
        f"/api/v1/members/{org['member_id']}/profile", params={"period": period}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["effective_interaction_count"] == 0
    assert body["counts"]["certified_member_count"] == 0
    assert body["counts"]["demand_count"] == 0
    assert body["counts"]["activity_signup_count"] == 0
    assert body["counts"]["activity_checkin_count"] == 0
    assert body["counts"]["butler_question_count"] == 0
    assert body["counts"]["escalated_count"] == 0
    # 沒有有效互動 → 沒有最後有效互動時間
    assert body["last_effective_interaction_at"] is None
    assert body["breakdown"] == []


def test_browse_only_org_card_shows_zero_counts(client, scenario, period):
    """只瀏覽企業的「小程序互動」卡片：6 項計數全部為 0（截圖上亦可肉眼核對）。"""
    org = scenario["org_browse_only"]
    r = client.get(
        f"/api/v1/orgs/{org['org_id']}/sites/{org['site_id']}/mini-interactions",
        params={"period": period},
    )
    assert r.status_code == 200, r.text
    body = r.json()

    for key in EXPECTED_COUNTS:
        assert body["counts"][key] == 0, f"{key} 應為 0，實際 {body['counts'][key]}"
    # 純瀏覽互動仍然有記錄（source=mini）
    assert len(body["interaction_rows"]) == 3
    assert all(row["interaction_type"] == "page_view" for row in body["interaction_rows"])


# ---------------------------------------------------------------------------
# AC2 · 只瀏覽的對照企業不計入月活躍
# ---------------------------------------------------------------------------

def test_monthly_active_metric_counts_only_effective_orgs(client, scenario, period):
    """月活躍會員企業佔比：分子含互動企業，不含只瀏覽企業。"""
    r = client.get(
        "/api/v1/dashboard/metrics/monthly-active-member-orgs",
        params={"period": period},
    )
    assert r.status_code == 200, r.text
    body = r.json()

    active_org = scenario["org_active"]["org_id"]
    browse_org = scenario["org_browse_only"]["org_id"]

    assert body["numerator"] == 1
    assert body["denominator"] == 2
    assert body["value"] == pytest.approx(0.5)

    assert active_org in [str(x) for x in body["active_org_ids"]]
    assert browse_org in [str(x) for x in body["inactive_org_ids"]]
    assert browse_org not in [str(x) for x in body["active_org_ids"]]


def test_metric_definition_states_effective_interaction_rule(client, period):
    """指標接口自帶口徑說明（有效互動定義）。"""
    r = client.get(
        "/api/v1/dashboard/metrics/monthly-active-member-orgs",
        params={"period": period},
    )
    body = r.json()
    d = body["definition"]
    for kw in ("認證", "發布需求", "報名活動", "簽到", "管家提問", "純瀏覽"):
        assert kw in d, d


# ---------------------------------------------------------------------------
# AC3 · 卡片截圖中能看到 6 項計數
# ---------------------------------------------------------------------------

def test_card_html_contains_six_counts(client, scenario, period):
    """渲染出來的卡片 HTML 必須同時包含 6 項計數及其數值。"""
    org = scenario["org_active"]
    r = client.get(
        f"/api/v1/orgs/{org['org_id']}/sites/{org['site_id']}/mini-interactions",
        params={"period": period},
    )
    body = r.json()

    html = render_mini_interaction_card(
        org_name=body["org_name"],
        period=body["period"],
        counts=body["counts"],
        all_source_mini=body["all_source_mini"],
        interaction_rows=[
            {
                "interaction_type": row["interaction_type"],
                "source": row["source"],
                "occurred_at": row["occurred_at"],
                "escalated": row["escalated"],
            }
            for row in body["interaction_rows"]
        ],
        org_id=body["org_id"],
        site_id=body["site_id"],
    )

    for key, label in COUNT_LABELS:
        assert key in html, f"卡片缺少計數項 {key}"
        assert label in html, f"卡片缺少計數名 {label}"
        assert f'data-count-key="{key}"' in html

    # 期望值出現在卡片上
    for key, value in EXPECTED_COUNTS.items():
        assert f'>{value}</div>' in html, f"卡片未顯示 {key} = {value}"


@pytest.mark.parametrize(
    "org_key",
    ["org_active", "org_browse_only"],
)
def test_both_org_cards_render(client, scenario, period, org_key):
    """兩家企業的卡片都要能渲染（對照企業卡片用於肉眼核對不計入）。"""
    org = scenario[org_key]
    r = client.get(
        f"/api/v1/orgs/{org['org_id']}/sites/{org['site_id']}/mini-interactions",
        params={"period": period},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    html = render_mini_interaction_card(
        org_name=body["org_name"],
        period=body["period"],
        counts=body["counts"],
        all_source_mini=body["all_source_mini"],
    )
    assert "小程序互動" in html
    for key, _label in COUNT_LABELS:
        assert f'data-count-key="{key}"' in html
