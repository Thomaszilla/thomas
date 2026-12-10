# 桃園出發・直飛便宜機票追蹤

每 3 天台北時間早上 7 點多，GitHub Actions 自動查 34 個目的地未來 6 個月的直飛來回票價，存下歷史、更新網頁，有降價就寄 Email。

- 網頁：`https://thomaszilla.github.io/thomas/`（明細表）、`overview.html`（價格總覽：優惠排行＋熱度圖）
- 設定（目的地、停留天數、降價門檻）：`tracker/config.py`
- 資料：`data/history/*.json`（每個目的地每天最低價）、`data/latest.json`（網頁用）

## 資料來源
1. **Google Flights**（主要，透過 `faster-flights` 套件，非官方）
2. **Travelpayouts**（備援，選用）：Google 抓不到某個目的地時才用。到 travelpayouts.com 免費註冊，取得 API token 後存成 secret `TRAVELPAYOUTS_TOKEN`。

## 一次性設定
1. **Settings → Pages → Build and deployment → Source** 選 **GitHub Actions**
2. **Settings → Secrets and variables → Actions → New repository secret**，新增：
   - `GMAIL_USER`：你的 Gmail 地址
   - `GMAIL_APP_PASSWORD`：Gmail 應用程式密碼（Google 帳戶 → 安全性 → 兩步驟驗證開啟後 → 應用程式密碼，產生 16 碼）
   - `ALERT_TO`（選填）：收通知的信箱，預設寄給自己
3. **Actions → daily-prices → Run workflow** 手動跑第一次（全部約 1 小時）。想快速測試可在 only 欄位填 `tokyo`。

## 降價規則
今天最低價 ≤ 過去 30 天最低價 × 90% → 寄一封彙整信。傳統航空（星宇／長榮／華航／國泰）最低價也分開追蹤、分開判斷降價。
