# tw_institutional_stocker

台股三大法人持股比重追蹤（上市 + 上櫃），自動每日更新並發佈到 GitHub Pages。

[文件](docs) · [相依套件](requirements.txt) · [測試](tests)

## 新版重點

- 支援多個變化視窗：`WINDOWS = [5, 10, 20, 30]`
  - 產出：
    - `docs/data/top_three_inst_change_5_up.json` / `..._down.json`
    - `docs/data/top_three_inst_change_20_up.json` / ...
    - `docs/data/top_three_inst_change_10_up.json` / ...
    - `docs/data/top_three_inst_change_30_up.json` / ...
  - 前端可透過下拉選單切換視窗。

- 三大法人模型升級：
  - 外資：仍採官方 `foreign_ratio`。
  - 投信 / 自營商：支援「基準點校正」：
    - 準備 `data/inst_baseline.csv`，格式：
      ```csv
      date,code,trust_shares_base,dealer_shares_base
      2025-01-31,2330,100000000,20000000
      2025-01-31,0050,50000000,0
      ```
    - 模型在每檔股票內以日期排序，若遇到 baseline：
      - 設 `trust_shares_est = baseline_trust + sum(trust_net since baseline)`
      - 設 `dealer_shares_est = baseline_dealer + sum(dealer_net since baseline)`
    - 若完全沒有 baseline，則退化為純 cumsum 模型：
      - `trust_shares_est = cumsum(trust_net)`
      - `dealer_shares_est = cumsum(dealer_net)`

## 結構概覽

- `update_all.py`
  - 從 TWSE / TPEX 抓取：
    - 三大法人每日買賣超（上市 T86 + 上櫃 dailyTrade）
    - 外資持股統計（上市 MI_QFIIS + 上櫃 QFII）
  - 以 `inst_baseline.csv` 為基準點，搭配日淨買超推估投信 / 自營商持股。
  - 計算三大法人持股比重與多個視窗的變化值。
  - 匯出：
    - `docs/data/timeseries/{code}.json`
    - `docs/data/top_three_inst_change_{w}_up.json` / `..._down.json`

- `docs/`
  - 靜態前端（index.html + script.js + style.css）
  - 提供：
    - 隨輸入代碼動態載入該股三法人持股時序。
    - 以 5 / 10 / 20 / 30 日變化排序的排名表，可點擊列載入該股圖。
    - 市場過濾（全部 / TWSE / TPEX）與 log scale 切換。

- `.github/workflows/update.yml`
  - 每天 11:10 UTC（台北 19:10）由 GitHub Actions 執行 `python update_all.py`
  - 若 `data/` 或 `docs/data/` 有變動，會自動 commit + push 回 main 分支。

## 為什麼三項相加可能和合計差一張

買賣超排行 `top_three_inst_netbuy_{w}_{side}.json` 先用股數加總與排名，再將外資、投信、自營商及合計各自除以 1,000，以 Python `round` 取整張。恰好一半時取最接近的偶數。若要對帳，請用每列的 `shares` 物件，或把網頁顯示單位切換成「股」。外層欄位仍為張。

例如 2026-12-14 至 2026-12-18 的 0050，三項依序為 −37,580,677、15,480,266、−94,032,852 股，合計 −116,133,263 股。合計取整為 −116,133 張，分項先取整再加則為 −116,134 張。買賣超是期間流量，與持股比例推估分開計算。

## 核對資料日期

每日更新依[證交所開休市日曆](https://www.twse.com.tw/zh/trading/holiday.html)排除休市日與只辦交割的日期，保留春節前最後與春節後首個交易日。台北時間 15 時前以最近已結束的交易日為目標，避免延遲至凌晨的排程誤抓當天。上市或上櫃買賣超的目標日或最低筆數不符時，原有的日期與筆數檢查會阻止發布。

`docs/data/stock_three_inst_latest.json` 在驗證通過後由各檔時序重建。每筆的 `date` 是該檔最後一筆紀錄，不同股票可能不同日。投信、自營商及合計比重含推估值。重建快照不會補抓新行情。

快照的 `out_of_range` 陣列列出小於 0 或大於 100 的比例欄位名稱。持股基準點缺漏時，累計淨流量可能為負。資料保留原始推估，未截斷為 0 或 100。空陣列只代表比率落在範圍內，仍須核對資料來源與基準。時序檔沿用原本格式。

```python
import json
from pathlib import Path

rows = json.loads(Path("docs/data/stock_three_inst_latest.json").read_text(encoding="utf-8"))
for row in rows:
    if "three_inst_ratio" in row["out_of_range"]:
        print(row["code"], row["date"], row["three_inst_ratio"])
```

```bash
python build_stock_three_inst_latest.py
python -m unittest discover -s tests
```

## 本地開發

```bash
pip install -r requirements.txt
python update_all.py
```

執行完後，`docs/data/` 底下會長出 json 檔，直接用 `python -m http.server` 或 VSCode Live Server 打開 `docs/index.html` 即可預覽。

若要啟用「基準點校正」：
1. 從投信 / 自營商的財報或官方持股統計整理出某幾個日期的「實際持股股數」。
2. 填入 `data/inst_baseline.csv`。
3. 重新跑 `python update_all.py`。之後 GitHub Actions 自動更新也會沿用這些 baseline。
