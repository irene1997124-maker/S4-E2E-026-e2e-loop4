"""
S4-E2E-026 · 「小程序互動」卡片 HTML 渲染。

用於 Playwright 截圖：驗收標準第 3 條要求「卡片截圖中能看到 6 項計數」，
所以呢度輸出嘅 HTML 必須把 6 項計數全部渲染出嚟。

樣式沿用 TDesign（工單統一技術約定：工作台前端 React + TypeScript + TDesign），
但本單只做靜態 HTML 切片，用嚟產生可核對的截圖。
"""

from __future__ import annotations

import html
from typing import Mapping

#: 6 項計數在卡片上的顯示順序與中文名
COUNT_LABELS: tuple[tuple[str, str], ...] = (
    ("certified_member_count", "認證聯繫人"),
    ("demand_count", "發布需求"),
    ("activity_signup_count", "活動報名"),
    ("activity_checkin_count", "活動簽到"),
    ("butler_question_count", "管家提問"),
    ("escalated_count", "轉人工"),
)

_CARD_CSS = """
:root {
  --td-brand-color-7: #0052d9;
  --td-brand-color-1: #f2f3ff;
  --td-brand-color-2: #d9e1ff;
  --td-text-color-primary: #000000;
  --td-text-color-secondary: rgba(0, 0, 0, 0.6);
  --td-bg-color-container: #ffffff;
  --td-bg-color-page: #f3f3f3;
  --td-border-color: #e7e7e7;
  --td-radius-default: 6px;
  --td-radius-large: 9px;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 24px;
  background: var(--td-bg-color-page);
  font-family: -apple-system, "PingFang SC", "Helvetica Neue", Arial, sans-serif;
  color: var(--td-text-color-primary);
}
.card {
  width: 760px;
  background: var(--td-bg-color-container);
  border-radius: var(--td-radius-large);
  border: 1px solid var(--td-border-color);
  padding: 24px;
}
.card__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 4px;
}
.card__title { font-size: 20px; font-weight: 600; line-height: 28px; }
.card__meta { font-size: 13px; color: var(--td-text-color-secondary); line-height: 20px; }
.card__sub {
  font-size: 13px; color: var(--td-text-color-secondary);
  line-height: 20px; margin-bottom: 20px;
}
.counts {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
}
.count {
  border: 1px solid var(--td-border-color);
  border-radius: var(--td-radius-default);
  padding: 16px;
  background: var(--td-bg-color-container);
}
.count__value {
  font-size: 28px; font-weight: 600; line-height: 36px;
  color: var(--td-brand-color-7);
  font-variant-numeric: tabular-nums;
}
.count__label { font-size: 13px; color: var(--td-text-color-secondary); line-height: 20px; }
.count__tag {
  display: inline-block; margin-left: 8px; padding: 0 6px;
  font-size: 11px; line-height: 18px; border-radius: 3px;
  background: var(--td-brand-color-1); color: var(--td-brand-color-7);
}
.counts__footer {
  margin-top: 16px; font-size: 12px; color: var(--td-text-color-secondary);
  line-height: 18px;
}
table.rows { width: 100%; border-collapse: collapse; margin-top: 16px; }
table.rows th, table.rows td {
  text-align: left; font-size: 12px; line-height: 20px;
  padding: 6px 8px; border-bottom: 1px solid var(--td-border-color);
}
table.rows th { color: var(--td-text-color-secondary); font-weight: 400; }
table.rows td.num { font-variant-numeric: tabular-nums; }
.badge {
  display: inline-block; padding: 0 6px; font-size: 11px; line-height: 18px;
  border-radius: 3px; background: var(--td-brand-color-2); color: var(--td-brand-color-7);
}
"""


def _fmt_ts(value) -> str:
    """把 ISO 時間戳格式化成易讀的 UTC 顯示（2026-11-16 10:00）。"""
    s = str(value)
    if s.endswith("+00:00"):
        s = s[:-6]
    if s.endswith("Z"):
        s = s[:-1]
    return s[:16]


def render_mini_interaction_card(
    *,
    org_name: str,
    period: str,
    counts: Mapping[str, int],
    all_source_mini: bool = True,
    interaction_rows: list[dict] | None = None,
    org_id: str = "",
    site_id: str = "",
) -> str:
    """
    渲染「小程序互動」卡片 HTML。

    6 項計數必定全部出現，卡片上同時列出互動明細（互動類型 / 來源 / 時間）。
    """
    items = []
    for key, label in COUNT_LABELS:
        value = int(counts.get(key, 0))
        items.append(
            '<div class="count" data-count-key="{key}">'
            '<div class="count__value">{value}</div>'
            '<div class="count__label">{label}</div>'
            "</div>".format(key=key, value=value, label=html.escape(label))
        )

    rows_html = ""
    if interaction_rows:
        body = []
        for r in interaction_rows:
            t = html.escape(str(r.get("interaction_type", "")))
            src = html.escape(str(r.get("source", "")))
            ts = html.escape(_fmt_ts(r.get("occurred_at", "")))
            esc = "是" if r.get("escalated") else "否"
            body.append(
                f"<tr><td>{t}</td><td><span class='badge'>{src}</span></td>"
                f"<td>{ts}</td><td class='num'>{esc}</td></tr>"
            )
        rows_html = (
            "<table class='rows'><thead><tr><th>互動類型</th><th>來源</th>"
            "<th>時間</th><th>轉人工</th></tr></thead><tbody>"
            + "".join(body)
            + "</tbody></table>"
        )

    src_tag = (
        '<span class="count__tag">全部 source=mini</span>'
        if all_source_mini
        else '<span class="count__tag">含非 mini 來源</span>'
    )

    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<title>小程序互動 · {html.escape(org_name)}</title>
<style>{_CARD_CSS}</style>
</head>
<body>
<div class="card" data-org-id="{html.escape(org_id)}" data-site-id="{html.escape(site_id)}">
  <div class="card__head">
    <div class="card__title">小程序互動</div>
    <div class="card__meta">{html.escape(period)}</div>
  </div>
  <div class="card__sub">{html.escape(org_name)}{src_tag}</div>
  <div class="counts">{''.join(items)}</div>
  <div class="counts__footer">
    有效互動 = 認證 / 發布需求 / 報名活動 / 簽到 / 管家提問，且 source=mini；純瀏覽不計入。
  </div>
  {rows_html}
</div>
</body>
</html>"""
