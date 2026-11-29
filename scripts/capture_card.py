#!/usr/bin/env python3
"""
S4-E2E-026 · 「小程序互動」卡片截圖（Playwright）。

對應驗收標準第 3 條：卡片截圖中能看到 6 項計數。

用法：
    # 先起服務（另一個終端）
    uvicorn app.main:app --port 8099
    # 再截圖
    python scripts/capture_card.py --base-url http://127.0.0.1:8099 \
        --org-id <ORG_ID> --site-id <SITE_ID> --period 2026-11 \
        --out screenshots/mini-interaction-card.png

亦可以唔起服務，直接由本地資料庫讀數據渲染：
    python scripts/capture_card.py --from-db --org-id <ORG_ID> --site-id <SITE_ID> \
        --out screenshots/mini-interaction-card.png
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _fetch_via_api(base_url: str, org_id: str, site_id: str, period: str) -> dict:
    import httpx

    r = httpx.get(
        f"{base_url}/api/v1/orgs/{org_id}/sites/{site_id}/mini-interactions",
        params={"period": period},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def _fetch_via_db(org_id: str, site_id: str, period: str) -> dict:
    from app.db import SessionLocal
    from app.models import Org
    from app.services import (
        _interaction_rows,
        all_sources_are_mini,
        org_interaction_counts,
        to_rows,
    )

    with SessionLocal() as session:
        org = session.get(Org, org_id)
        if org is None:
            raise SystemExit(f"org {org_id} 不存在")
        counts = org_interaction_counts(session, org_id, period)
        rows = _interaction_rows(session, org_id=org_id, period=period)
        return {
            "org_id": str(org_id),
            "site_id": str(site_id),
            "org_name": org.name,
            "period": period,
            "counts": counts.as_dict,
            "all_source_mini": all_sources_are_mini(session, org_id, period),
            "interaction_rows": [r.model_dump() for r in to_rows(rows)],
        }


def main() -> int:
    p = argparse.ArgumentParser(description="截圖：小程序互動卡片")
    p.add_argument("--base-url", default="http://127.0.0.1:8099")
    p.add_argument("--org-id", required=True)
    p.add_argument("--site-id", required=True)
    p.add_argument("--period", default="")
    p.add_argument("--out", default="screenshots/mini-interaction-card.png")
    p.add_argument("--from-db", action="store_true", help="不起服務，直接讀本地資料庫")
    args = p.parse_args()

    period = args.period
    if args.from_db:
        from datetime import datetime, timezone

        period = period or datetime.now(timezone.utc).strftime("%Y-%m")
        data = _fetch_via_db(args.org_id, args.site_id, period)
    else:
        if not period:
            from datetime import datetime, timezone

            period = datetime.now(timezone.utc).strftime("%Y-%m")
        data = _fetch_via_api(args.base_url, args.org_id, args.site_id, period)

    from app.cards import render_mini_interaction_card

    html = render_mini_interaction_card(
        org_name=data["org_name"],
        period=data["period"],
        counts=data["counts"],
        all_source_mini=data["all_source_mini"],
        interaction_rows=data.get("interaction_rows"),
        org_id=data["org_id"],
        site_id=data["site_id"],
    )

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    tmp_html = os.path.join(os.path.dirname(args.out) or ".", "_card.html")
    with open(tmp_html, "w", encoding="utf-8") as f:
        f.write(html)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 808, "height": 900}, device_scale_factor=2)
        page.goto("file://" + os.path.abspath(tmp_html))
        page.wait_for_timeout(300)
        card = page.locator(".card")
        card.screenshot(path=args.out)
        browser.close()

    with open(args.out.replace(".png", ".json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)

    print(f"[capture] 已截圖 → {args.out}")
    print(f"[capture] 6 項計數 = {json.dumps(data['counts'], ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
