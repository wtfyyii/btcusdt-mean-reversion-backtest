# BTCUSDT Mean Reversion Backtest

這個專案使用 `backtesting.py` 對 BTCUSDT 的 5 分鐘 K 線資料進行均值回歸（Mean Reversion）策略回測。

策略核心結合三個技術分析概念：
- **布林通道（Bollinger Bands）**：判斷價格是否偏離均值
- **ADX（Average Directional Index）**：過濾強趨勢行情
- **RSI（Relative Strength Index）**：判斷超買 / 超賣

## 專案內容

```text
.
├── final_b_01.py          # 回測主程式版本 B
├── final_r_01.py          # 回測主程式版本 R
├── b01.txt                # 版本 B 的回測結果摘要
├── b02.txt                # 版本 R 的回測結果摘要
├── requirements.txt       # Python 套件需求
├── .gitignore             # Git 忽略規則
└── README.md              # 專案說明
```

## 策略邏輯

### 1. 資料來源
程式從 SQLite 資料庫讀取 BTCUSDT 5 分鐘 K 線資料：
- `data/b.db` 或 `data/r.db`
- 資料表：`kline_5m`
- 商品：`BTCUSDT`

### 2. 指標計算
- 布林通道中軌：移動平均
- 布林通道上下軌：中軌 ± 標準差倍數
- ADX：判斷趨勢強弱
- RSI：判斷市場是否超買或超賣

### 3. 進場條件
- **做多**：價格碰到下軌，且 RSI 低於超賣門檻
- **做空**：價格碰到上軌，且 RSI 高於超買門檻

### 4. 出場條件
- 達到布林通道目標位置時平倉
- 或觸發固定百分比停損時平倉

## 執行方式

### 1. 安裝套件

```bash
pip install -r requirements.txt
```

### 2. 準備資料庫
請先確認你有以下資料：
- `data/b.db` 或 `data/r.db`
- 資料表 `kline_5m`
- 欄位至少包含：
  - `open_time`
  - `open`
  - `high`
  - `low`
  - `close`
  - `volume`
  - `symbol`

### 3. 執行回測

```bash
python final_b_01.py
```
或
```bash
python final_r_01.py
```

## 回測結果（目前檔案內附）

### 版本 B（`b01.txt`）
- 回測期間：2020-01-01 ~ 2024-12-31
- 總報酬：22.37%
- 年化報酬：4.10%
- 最大回撤：-37.48%
- 交易次數：3008
- 勝率：58.58%

### 版本 R（`b02.txt`）
- 回測期間：2020-01-01 ~ 2023-12-31
- 總報酬：9.92%
- 年化報酬：2.37%
- 最大回撤：-37.48%
- 交易次數：2386
- 勝率：59.05%

## 已知差異與注意事項

1. `final_b_01.py` 與 `final_r_01.py` 使用的資料庫不同。
2. 兩支程式的帶寬（bandwidth）過濾條件方向不同，代表實際交易邏輯可能不同。
3. 如果要公開放到 GitHub，建議不要上傳大型原始資料庫檔案，可只保留程式與結果摘要。
4. `tempCodeRunnerFile.py` 看起來是編輯器暫存檔，建議不要放進正式專案。

## 建議後續整理

若你想讓這個專案更像一個完整作品，下一步可以加上：
- `images/`：放回測圖截圖
- `results/`：放 HTML 圖表或績效摘要
- `notebooks/`：放分析筆記
- `src/`：把指標函數與策略拆模組

## 技術環境
- Python
- pandas
- numpy
- sqlite3
- backtesting.py

