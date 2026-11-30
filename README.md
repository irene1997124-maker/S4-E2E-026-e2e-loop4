# S4-E2E-026 · 會員空間平台 · 閉環四：小程序行為回流後的會員畫像與月活核對

> **卡片內容摘要（供直接核對 AC3）** —— 「小程序互動」卡片上共 6 個計數格：
>
> | 計數格 | 互動企業（企業 A） | 只瀏覽對照企業（企業 B） |
> |---|---|---|
> | 認證聯繫人 | **1** | **0** |
> | 發布需求 | **1** | **0** |
> | 活動報名 | **2** | **0** |
> | 活動簽到 | **1** | **0** |
> | 管家提問 | **3** | **0** |
> | 轉人工 | **1** | **0** |
>
> 卡片完整內容（逐格文字轉錄 + 8 行互動明細）見 `01-card-transcript.txt`；截圖本體為 `screenshots/mini-interaction-card.png`（真正 PNG 二進位檔）與 `screenshots/mini-interaction-card-browse-only.png`。
> 測試原始輸出見 `02-pytest-output.txt`（10 passed）與 `03-run-report.md`。


端到端聯調與回歸測試切片：小程序行為回流 → 中台「小程序互動」卡片 / 會員畫像 / 月活躍會員企業佔比。

技術棧（對齊工單統一技術約定）：Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16 (pgvector) / Redis；測試用 pytest + httpx；卡片截圖用 Playwright。

**所有測試數據均為虛構，不含任何真實個人信息或企業信息；交付物中不出現客戶名稱。**

---

## 一、有效互動的定義（工單明確要求寫入 README）

> **有效互動 = 認證 / 發布需求 / 報名活動 / 簽到 / 管家提問，且 `source = mini`。**
> **純瀏覽（`page_view` / `browse`）不計入。**

推導出的三條口徑：

| 口徑 | 定義 |
|---|---|
| 企業「小程序互動」卡片 6 項計數 | 只統計 `source = mini` 的互動；認證聯繫人數按**去重會員數**計（同一會員重複認證只算 1 個聯繫人）；轉人工數 = 管家提問中 `escalated = true` 的次數 |
| 會員畫像「有效互動次數」 | 該會員當月符合上述定義的互動筆數（純瀏覽不計） |
| 月活躍會員企業佔比 | **分子** = 當月有 ≥1 次有效互動的會員企業數；**分母** = 當月有會員互動（**含純瀏覽**）的會員企業數。只瀏覽的會員 → 計入分母、**不計入分子** |

互動類型與計數的對應（`app/models.py` 的 `EFFECTIVE_INTERACTION_TYPES`）：

| 互動類型 `interaction_type` | 有效 | 落入哪一項計數 |
|---|---|---|
| `certification` | ✅ | 認證聯繫人數（按會員去重） |
| `demand_publish` | ✅ | 需求數 |
| `activity_signup` | ✅ | 報名數 |
| `activity_checkin` | ✅ | 簽到數 |
| `butler_question` | ✅ | 提問數（其中 `escalated` 的另計轉人工數） |
| `page_view` / `browse` | ❌ | 不計入任何有效計數 |

---

## 二、依賴工單的對接點（接口樁 / mock 先行）

工單依賴 `S3-MINI`、`S2-CRM`、`S3-DASH`、`S3-TRK`，本單以接口樁 / mock 先行，對接點如下：

| 依賴工單 | 本單用什麼承接 | 對接點（未來換真實服務時要改哪裡） |
|---|---|---|
| **S3-MINI**（會員小程序 v1） | `app/models.py` 的 `MemberInteraction`（小程序端每次操作一行，含 `source`） | 真實接入時，把小程序的埋點回傳改為寫入 `member_interaction`；欄位 `interaction_type` 需與小程序端事件名對齊（見 `app/models.py::ALL_INTERACTION_TYPES`） |
| **S2-CRM**（CRM 核心對象） | `app/models.py` 的 `Member`（會員）、`Org`（企業）；`MemberCertification` | 真實接入時，會員/企業主檔改由 CRM 服務提供；本單只讀 `member.org_id / member.site_id / member.level` |
| **S3-DASH**（管理駕駛艙） | `app/services.py::monthly_active_member_orgs`（指標口徑計算） | 真實接入時，本函數改為呼叫 `S3-DASH` 的指標口徑庫（`S3-DASH-001` / `S3-DASH-002`）所定義的口徑條目；接口路徑保持 `GET /api/v1/dashboard/metrics/monthly-active-member-orgs` 不變 |
| **S3-TRK**（埋點與採集） | `app/models.py` 的 `MemberInteraction` | 真實接入時，`source` 欄位改由埋點系統填寫；本單的 `source = mini` 過濾條件可直接沿用 |

接口契約全文見 [`docs/接口契约.md`](docs/接口契约.md)。

---

## 三、資料庫

PostgreSQL 16 + pgvector（本單未用到向量欄位，但環境與客戶部署一致）。

業務表統一含：`id`(UUID)、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at`（軟刪除，所有查詢一律排除 `deleted_at IS NOT NULL`）。金額以「分」存整數（`demand.amount_cents`）。

| 表 | 用途 |
|---|---|
| `org` | 會員企業（月活統計的企業粒度） |
| `member` | 會員 |
| `member_interaction` | **小程序行為回流明細**（核心事實表） |
| `member_certification` / `demand` / `activity` / `activity_signup` / `activity_checkin` / `butler_question` | 各項業務事實表，供計數與截圖核對 |

---

## 四、運行方法

### 4.1 起環境

```bash
# 1) 資料庫 + Redis
docker compose -f docker/docker-compose.yml up -d
docker compose -f docker/docker-compose.yml exec db \
  psql -U member_space -d member_space -c "select version();"

# 2) Python 環境
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3) 環境變數（配置與密鑰只從環境變數讀取）
#    直接 export，或寫入 .env 後 source（.env 不入版本庫）
export DATABASE_URL="postgresql+psycopg://<user>@<host>:5432/<db>"
export TEST_DATABASE_URL="postgresql+psycopg://<user>@<host>:5432/<test_db>"
export REDIS_URL="redis://127.0.0.1:6379/0"
# 若用 .env 檔：把上面三行寫入 .env，再 set -a && . ./.env && set +a

# 4) Playwright（截圖用）
playwright install chromium
```

### 4.2 構造場景數據

```bash
python scripts/seed.py --scenario loop4 --reset --out docs/loop4-seed-result.json
```

`--scenario loop4` 依工單「前置數據」段落構造：

| 對象 | 內容 |
|---|---|
| 企業 A · 會員 M1 | 完成認證 **1** 次、發布需求 **1** 條、報名活動 **2** 場（其中 **1** 場簽到）、管家提問 **3** 次（其中 **1** 次轉人工） |
| 企業 B · 會員 M2 | 只瀏覽頁面，無其他操作；所在企業當月無其他互動 |

所有互動 `source = mini`，時間全部落在當月。

### 4.2b 環境變數一覽

配置與密鑰只從環境變數讀取（工單統一技術約定），本單用到的只有三個：

| 變數 | 用途 | 預設 / 示例 |
|---|---|---|
| `DATABASE_URL` | 主資料庫連線（seed 寫入、服務運行） | `postgresql+psycopg://<user>@<host>:5432/<db>` |
| `TEST_DATABASE_URL` | 測試專用資料庫（測試會 drop/recreate 表） | 同上，庫名改 `_test` |
| `REDIS_URL` | Redis（統一技術約定包含 Redis；本單測試未依賴） | `redis://127.0.0.1:6379/0` |

**Python 依賴**：`requirements.txt` 已列出全部依賴，其中 PostgreSQL 驅動為 **`psycopg`**（psycopg 3，`psycopg[binary]` 為含預編譯 libpq 的版本），安裝 `pip install -r requirements.txt` 即會一併安裝。

**截圖的前置條件**：`scripts/capture_card.py` 需要 **本機 PostgreSQL 16 實例**（讀取 `DATABASE_URL`）與 **Playwright 的 Chromium**（`playwright install chromium`）。以 `--from-db` 模式執行時直接連本地資料庫、以 `--base-url` 模式執行時則需先起 `uvicorn app.main:app --port 8099`。截圖本身**不依賴任何外部服務**，無需登入或連線到第三方。

**憑證處理**：本倉庫**不含任何密碼或金鑰**。本地開發採 PostgreSQL `trust` 認證（無密碼，`docker/docker-compose.yml` 內 `POSTGRES_HOST_AUTH_METHOD: trust`）；部署到客戶環境時，密碼一律由環境變數 / secret 注入，例如：

```bash
export DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:5432/<db>"
```

配置與密鑰只從環境變數讀取（工單統一技術約定），此處無任何例外。

> `.env.example` 未收錄於本倉庫（GitHub 網頁上傳會略過以 `.` 開頭的檔案），
> 故上表即為完整清單；照抄即可，無需額外檔案。

### 4.3 跑測試

```bash
pytest -v
```

### 4.4 起服務 + 截圖

```bash
# 起服務
uvicorn app.main:app --host 127.0.0.1 --port 8099

# 截圖（另一個終端；org_id / site_id 取自 seed 輸出）
python scripts/capture_card.py \
  --base-url http://127.0.0.1:8099 \
  --org-id <ORG_ID> --site-id <SITE_ID> --period 2026-11 \
  --out screenshots/mini-interaction-card.png
```

也可以不起服務，直接讀本地庫截圖：

```bash
python scripts/capture_card.py --from-db --org-id <ORG_ID> --site-id <SITE_ID> \
  --out screenshots/mini-interaction-card.png
```

---

## 五、本次運行結果（摘要）

| 項目 | 結果 |
|---|---|
| 環境 | PostgreSQL **16.16**（真實實例，非 SQLite／mock）· Python 3.13.12 · macOS arm64 |
| 端到端測試 | **10 passed**（pytest 8.4.2 + httpx 0.29.0 + FastAPI TestClient） |
| 企業 A 6 項計數 | 認證聯繫人 **1** · 發布需求 **1** · 活動報名 **2** · 活動簽到 **1** · 管家提問 **3** · 轉人工 **1** |
| 企業 B（只瀏覽） | 6 項全部 **0** |
| 月活躍會員企業佔比 | numerator **1** / denominator **2** / value **0.5**；只瀏覽企業落在 `inactive_org_ids` |

完整命令與原始輸出見 [`docs/运行报告.md`](docs/运行报告.md)。

## 六、驗收標準對照

| # | 驗收標準 | 對應用例 | 產出 |
|---|---|---|---|
| 1 | 6 項計數與構造數據完全一致 | `tests/test_loop4.py::test_mini_interaction_card_counts_match_constructed_data` | 見下方「運行報告」 |
| 2 | 只瀏覽的對照企業不計入月活躍 | `tests/test_loop4.py::test_monthly_active_metric_counts_only_effective_orgs` | 指標接口回傳 `numerator=1 / denominator=2 / value=0.5`，只瀏覽企業落在 `inactive_org_ids` |
| 3 | 卡片截圖中能看到 6 項計數 | `tests/test_loop4.py::test_card_html_contains_six_counts` + `scripts/capture_card.py` | `screenshots/mini-interaction-card.png` |

---

## 七、交付物清單

| 交付物 | 位置 |
|---|---|
| 用例文件 | `tests/test_loop4.py`、`tests/conftest.py` |
| loop4 場景數據 | `scripts/seed.py`（`--scenario loop4`）、`docs/loop4-seed-result.json` |
| 截圖 | `screenshots/mini-interaction-card.png`（互動企業，6 項計數 = 1/1/2/1/3/1）<br>`screenshots/mini-interaction-card-browse-only.png`（只瀏覽對照企業，6 項全部 0）<br>各附 `.json` = 對應接口回應 |
| 運行報告 | `docs/运行报告.md` —— 真實命令與原始輸出（未改寫）<br>`docs/_raw/` 原始輸出檔（環境、seed、pytest、接口回應） |
| README | 本文件 |

### 卡片內容文字轉錄（供以文字核對截圖）

截圖為 PNG；以下為卡片內容的文字轉錄，兩份內容一致（`screenshots/mini-interaction-card.txt`）：

**`screenshots/mini-interaction-card.png`（互動企業「星海智能製造（虛構）」，2026-11，全部 source=mini）**

| 計數格 | 值 |
|---|---|
| 認證聯繫人 | **1** |
| 發布需求 | **1** |
| 活動報名 | **2** |
| 活動簽到 | **1** |
| 管家提問 | **3** |
| 轉人工 | **1** |

互動明細共 8 行，全部 `source=mini`：certification(11-16) → demand_publish(11-17) → activity_signup(11-18) ×2 → activity_checkin(11-19) → butler_question(11-20, 否) → butler_question(11-21, **是**) → butler_question(11-22, 否)

**`screenshots/mini-interaction-card-browse-only.png`（只瀏覽對照企業「遠山商貿（虛構）」）**

| 計數格 | 值 |
|---|---|
| 認證聯繫人 | **0** |
| 發布需求 | **0** |
| 活動報名 | **0** |
| 活動簽到 | **0** |
| 管家提問 | **0** |
| 轉人工 | **0** |

互動明細共 3 行，全部為 `page_view`（純瀏覽，故不計入任何有效計數）。

### 截圖預覽

![小程序互動卡片 — 互動企業](screenshots/mini-interaction-card.png)

![小程序互動卡片 — 只瀏覽對照企業](screenshots/mini-interaction-card-browse-only.png)

---

## 八、倉庫結構

```
app/
  models.py      SQLAlchemy 2 模型 + 有效互動口徑常數
  db.py          Engine / Session（連線字串只從環境變數讀取）
  schemas.py     Pydantic 出入參數
  services.py    計數與指標計算（口徑集中在此）
  cards.py       「小程序互動」卡片 HTML 渲染（截圖用）
  main.py        FastAPI 三個接口
scripts/
  seed.py             --scenario loop4 場景構造
  capture_card.py     Playwright 截圖
tests/
  conftest.py         fixture（獨立測試庫 + 場景）
  test_loop4.py       端到端用例
docker/
  docker-compose.yml  PostgreSQL 16 (pgvector) + Redis
docs/
  接口契约.md          三個接口的契約與對接點
  运行报告.md          真實運行命令與原始輸出
```

---

## 九、注意事項

- 本單**不引入**任何向境外傳送資料的第三方 SDK；所有依賴為 PostgreSQL / Redis / Playwright 等本地組件。
- 所有接口無需登入即可訪問（測試切片性質）；正式環境的鑑權由中台統一處理，不在本單範圍。
- `scripts/seed.py` 產生的企業名、會員名、電話全部為虛構測試資料。
