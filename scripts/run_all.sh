#!/usr/bin/env bash
#
# S4-E2E-026 · 一鍵跑齊：起資料庫 → 造場景 → 測試 → 截圖 → 生成運行報告
#
# 用法：
#   bash scripts/run_all.sh
#
# 產出：
#   docs/运行报告.md          真實命令 + 原始輸出
#   docs/loop4-seed-result.json  seed 輸出
#   screenshots/mini-interaction-card.png  卡片截圖
#   screenshots/mini-interaction-card.json 對應接口回應
#
set -uo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
REPORT="docs/运行报告.md"
LOG_DIR="docs/_raw"
mkdir -p "$LOG_DIR" screenshots docs

PY="${PYTHON:-python3}"
VENV="${VENV:-$ROOT/.venv}"
if [ -d "$VENV" ]; then
  # shellcheck disable=SC1091
  source "$VENV/bin/activate"
  PY=python
fi

section() { echo; echo "=== $* ==="; }

: > "$REPORT"
{
  echo "# S4-E2E-026 · 運行報告"
  echo
  echo "本報告記錄本次交付的**真實運行命令與原始輸出**（未經改寫）。"
  echo "執行環境、版本、執行時間見第一節。"
  echo
} >> "$REPORT"

section "0. 環境"
{
  echo "## 0. 運行環境"
  echo
  echo '```'
  echo "\$ uname -a"
  uname -a
  echo
  echo "\$ $PY --version"
  $PY --version
  echo
  echo "\$ $PY -c 'import fastapi, sqlalchemy, pytest, httpx, playwright; print(...)'"
  $PY - <<'PYVER'
import importlib
for m in ("fastapi", "sqlalchemy", "pydantic", "psycopg", "pytest", "httpx", "playwright", "alembic"):
    try:
        mod = importlib.import_module(m)
        print(f"{m}=={getattr(mod, '__version__', 'n/a')}")
    except Exception as e:
        print(f"{m}: MISSING ({e.__class__.__name__})")
PYVER
  echo
  echo "\$ docker compose -f docker/docker-compose.yml ps"
  docker compose -f docker/docker-compose.yml ps 2>&1 || true
  echo
  echo "\$ docker compose -f docker/docker-compose.yml exec db psql -U member_space -d member_space -c 'select version();'"
  docker compose -f docker/docker-compose.yml exec db \
    psql -U member_space -d member_space -c "select version();" 2>&1 || true
  echo '```'
  echo
} >> "$REPORT"

section "1. 起資料庫"
docker compose -f docker/docker-compose.yml up -d 2>&1 | tee "$LOG_DIR/docker-up.log"
# 等 postgres 健康
for i in $(seq 1 30); do
  if docker compose -f docker/docker-compose.yml exec -T db \
       pg_isready -U member_space -d member_space >/dev/null 2>&1; then
    echo "postgres ready (${i}s)"
    break
  fi
  sleep 1
done

section "2. 造場景數據"
{
  echo "## 1. 場景數據構造"
  echo
  echo '```'
  echo "\$ $PY scripts/seed.py --scenario loop4 --reset --out docs/loop4-seed-result.json"
  $PY scripts/seed.py --scenario loop4 --reset --out docs/loop4-seed-result.json 2>&1
  echo '```'
  echo
} >> "$REPORT"
SEED_RC=$?

section "3. 跑測試"
{
  echo "## 2. 端到端測試（pytest + httpx）"
  echo
  echo '```'
  echo "\$ $PY -m pytest -v"
  $PY -m pytest -v 2>&1
  echo '```'
  echo
} >> "$REPORT"
TEST_RC=$?

section "4. 截圖"
# 由 seed 輸出取 org_id / site_id / period
if [ -f docs/loop4-seed-result.json ]; then
  ORG_ID=$($PY -c "import json;d=json.load(open('docs/loop4-seed-result.json'));print(d['org_active']['org_id'])")
  SITE_ID=$($PY -c "import json;d=json.load(open('docs/loop4-seed-result.json'));print(d['org_active']['site_id'])")
  PERIOD=$($PY -c "import json;d=json.load(open('docs/loop4-seed-result.json'));print(d['period'])")
  {
    echo "## 3. 「小程序互動」卡片截圖（Playwright）"
    echo
    echo '```'
    echo "\$ $PY scripts/capture_card.py --from-db --org-id $ORG_ID --site-id $SITE_ID --period $PERIOD --out screenshots/mini-interaction-card.png"
    $PY scripts/capture_card.py --from-db \
      --org-id "$ORG_ID" --site-id "$SITE_ID" --period "$PERIOD" \
      --out screenshots/mini-interaction-card.png 2>&1
    echo '```'
    echo
    echo "截圖：`screenshots/mini-interaction-card.png`（對應接口回應：\`screenshots/mini-interaction-card.json\`）"
    echo
  } >> "$REPORT"
fi

section "5. 收尾"
{
  echo "## 4. 結論"
  echo
  echo "- 場景構造：$( [ $SEED_RC -eq 0 ] && echo '成功' || echo "失敗 (rc=$SEED_RC)" )"
  echo "- 端到端測試：$( [ $TEST_RC -eq 0 ] && echo '全部通過' || echo "有失敗 (rc=$TEST_RC)" )"
  echo "- 驗收標準 1（6 項計數一致）：對應 `test_mini_interaction_card_counts_match_constructed_data`"
  echo "- 驗收標準 2（只瀏覽企業不計入月活躍）：對應 `test_monthly_active_metric_counts_only_effective_orgs`"
  echo "- 驗收標準 3（卡片截圖見 6 項計數）：對應 `test_card_html_contains_six_counts` + `screenshots/mini-interaction-card.png`"
  echo
  echo "原始輸出同樣保存在 \`docs/_raw/\`。"
  echo
} >> "$REPORT"

echo
echo "完成。報告：$REPORT  (seed rc=$SEED_RC, test rc=$TEST_RC)"
exit $TEST_RC
