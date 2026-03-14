from backtesting import Strategy
from backtesting.lib import FractionalBacktest
import pandas as pd
import numpy as np
import sqlite3

# === 1. 讀取資料 ===
# 從 SQLite 數據庫中讀取 K 線資料

DB_PATH = "data/r.db"
TABLE_NAME = "kline_5m"
SYMBOL = "BTCUSDT"

# 建立數據庫連接
conn = sqlite3.connect(DB_PATH)
# 使用 SQL 查詢讀取指定 symbol 的數據，並按時間排序
df = pd.read_sql_query(
    f'SELECT open_time, open, high, low, close, volume '
    f'FROM "{TABLE_NAME}" WHERE symbol=? ORDER BY open_time',
    conn,
    params=(SYMBOL,) # 參數化查詢，防止 SQL 注入
)
conn.close() # 關閉連接

# --- 2. 資料前處理 ---
# 將原始數據轉換為 backtesting.py 要求的格式

# 將毫秒時間戳轉換為 pandas 可讀的 datetime 物件
df['open_time'] = pd.to_datetime(df['open_time'], unit='ms', utc=True)

# 將欄位名稱重命名為 backtesting.py 接受的標準名稱 (首字母大寫)
df = df.rename(columns={
    'open': 'Open',
    'high': 'High',
    'low': 'Low',
    'close': 'Close',
    'volume': 'Volume'
})
# 將 open_time 設為索引 (Index)
df = df.set_index('open_time')
# 刪除任何可能包含 NaN (空值) 的行，確保數據完整性
df = df.dropna()


# === 3. 技術指標計算函數 ===
# 這些函數將被策略的 self.I() 方法調用

def calc_adx_np(high, low, close, length=14):
    """
    計算 ADX (平均趨向指數) - 使用 NumPy 和 Pandas Rolling (SMA)
    """
    high = np.asarray(high)
    low = np.asarray(low)
    close = np.asarray(close)
    n = len(close)
    if n < length + 2:
        # 數據不足，返回全部 NaN
        return np.full(n, np.nan)

    # 1. 計算 TR (True Range)
    tr1 = high[1:] - low[1:]
    tr2 = np.abs(high[1:] - close[:-1])
    tr3 = np.abs(low[1:] - close[:-1])
    tr = np.maximum.reduce([tr1, tr2, tr3])
    # 2. 計算 ATR (Average True Range) - 注意：這裡使用 SMA (rolling)
    atr = pd.Series(tr).rolling(length).mean().to_numpy()

    # 3. 計算 DM (Directional Movement)
    up_move = high[1:] - high[:-1]
    down_move = low[:-1] - low[1:]
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0)

    # 4. 計算 DI (Directional Index) - 注意：這裡使用 SMA (rolling)
    plus_di = 100 * pd.Series(plus_dm).rolling(length).mean().to_numpy() / atr
    minus_di = 100 * pd.Series(minus_dm).rolling(length).mean().to_numpy() / atr

    # 5. 計算 DX 和 ADX - 注意：這裡使用 SMA (rolling)
    dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di)
    adx = pd.Series(dx).rolling(length).mean().to_numpy()
    
    # 補齊因計算(如 [1:])而遺失的第一個值，使其長度與原始數據一致
    adx_full = np.concatenate(([np.nan], adx))[:n]
    return adx_full


def calc_rsi(close, period=14):
    """
    計算 RSI (相對強弱指數) - 使用 Pandas Rolling (SMA)
    """
    close = pd.Series(close)
    delta = close.diff() # 計算價格變化
    
    # 分離漲 (gain) 和跌 (loss)
    gain = np.where(delta > 0, delta, 0)
    loss = np.where(delta < 0, -delta, 0)
    
    # 計算平均漲跌幅 - 注意：這裡使用 SMA (rolling)
    avg_gain = pd.Series(gain).rolling(period).mean()
    avg_loss = pd.Series(loss).rolling(period).mean()
    
    # 計算 RS (Relative Strength)
    rs = avg_gain / avg_loss
    # 計算 RSI
    rsi = 100 - (100 / (1 + rs))
    return rsi.to_numpy()


# === 4. 策略定義 ===
class BollingerADXRSI(Strategy):
    """
    這是一個均值回歸策略 (Mean Reversion)
    濾波條件：只在低波動 (Bandwidth) 和低趨勢 (ADX) 時才尋找交易機會
    進場條件：當價格觸及布林通道外軌，且 RSI 顯示超買/超賣
    出場條件：價格回到中軌 (停利)，或觸及固定百分比停損
    """
    
    # --- 策略參數 (可供 .optimize() 優化) ---
    
    # 布林通道 (Bollinger Bands) 參數
    bb_length = 13          # 計算布林通道的 K 棒週期 (例如 15 根 5m K 棒)
    bb_std = 2              # 布林通道的標準差倍數 (通常設為 2)
    
    # 交易管理參數
    stop_loss_pct = 0.01    # 固定停損百分比 (例如 0.02 = 2%)
    trade_fraction = 0.5    # 每次交易使用的資金比例 (例如 0.1 = 10%)
    
    # ADX (趨勢強度) 參數
    adx_length = 14         # ADX 指標的計算週期
    adx_threshold = 25      # ADX 趨勢過濾閾值。
                            # 策略邏輯：ADX > 25 (代表有趨勢)，則 *禁止* 交易

    # 布林帶寬度 (Bollinger Bandwidth) 參數
    bandwidth_threshold = 0.05 # 布林帶寬度閾值 (例如 0.05 = 5%)
                             # 策略邏輯：帶寬 > 5% (代表波動大)，則 *禁止* 交易
    
    # RSI (相對強弱) 參數
    rsi_period = 14         # RSI 指標的計算週期
    rsi_low = 30            # RSI 超賣線。RSI < 30 視為超賣，可做多
    rsi_high = 70           # RSI 超買線。RSI > 70 視為超買，可做空

    def init(self):
        """
        策略初始化函數。
        此函數在回測開始時僅運行一次，用於預先計算所有需要的技術指標。
        self.I() 函數會將指標計算結果註冊到策略中，效率很高。
        """
        # 獲取 OCHLV 數據
        close = self.data.Close
        high = self.data.High
        low = self.data.Low

        # --- 計算布林通道 ---
        # 中軌 (Moving Average)
        self.bb_mid = self.I(lambda x: pd.Series(x).rolling(self.bb_length).mean(), close)
        # 標準差
        self.bb_stdv = self.I(lambda x: pd.Series(x).rolling(self.bb_length).std(), close)
        # 上軌 (中軌 + N倍標準差)
        self.bb_upper = self.I(lambda mid, stdv: mid + self.bb_std * stdv, self.bb_mid, self.bb_stdv)
        # 下軌 (中軌 - N倍標準差)
        self.bb_lower = self.I(lambda mid, stdv: mid - self.bb_std * stdv, self.bb_mid, self.bb_stdv)
        # 布林帶寬度 ( (上軌-下軌) / 中軌 )
        self.bb_bandwidth = self.I(lambda up, low, mid: (up - low) / mid, self.bb_upper, self.bb_lower, self.bb_mid)

        # --- 計算 ADX 和 RSI ---
        self.adx = self.I(calc_adx_np, high, low, close, self.adx_length)
        self.rsi = self.I(calc_rsi, close, self.rsi_period)

    def next(self):
        """
        策略的主要邏輯函數。
        此函數會按順序在每一根 K 棒上運行一次。
        """
        # --- 獲取當前 K 棒的最新數據 ([-1] 代表當前) ---
        price = self.data.Close[-1]     # 當前收盤價
        high = self.data.High[-1]       # 當前最高價
        low = self.data.Low[-1]         # 當前最低價
        bb_mid = self.bb_mid[-1]        # 當前中軌值
        bb_upper = self.bb_upper[-1]    # 當前上軌值
        bb_lower = self.bb_lower[-1]    # 當前下軌值
        adx_val = self.adx[-1]          # 當前 ADX 值
        bandwidth = self.bb_bandwidth[-1] # 當前帶寬值
        rsi_val = self.rsi[-1]          # 當前 RSI 值

        # --- 1️⃣ 濾波條件 (Gatekeeper) ---
        # 這是均值回歸策略的核心：只在「盤整」時交易
        # 如果趨勢太強 (adx > 25) 或 波動太大 (bandwidth > 5%)，則直接 "return"，
        # 停止執行本 K 棒的後續所有邏輯 (即不進場也不出場)。
        if adx_val > self.adx_threshold or bandwidth < self.bandwidth_threshold:
            return

        # --- 2️⃣ 出場條件 ---
        # 檢查當前是否仍有持倉 (self.trades 是一個列表)
        # 使用 list(self.trades) 是為了允許在迭代過程中安全地 .close() 交易
        for trade in list(self.trades):
            if trade.is_long:
                # 多單出場條件：
                # 1. 停利：價格漲回中軌 (bb_mid)
                # 2. 停損：價格跌破進場價的 2% (stop_loss_pct)
                if price >= bb_upper or price <= trade.entry_price * (1 - self.stop_loss_pct):
                    trade.close()
            elif trade.is_short:
                # 空單出場條件：
                # 1. 停利：價格跌回中軌 (bb_mid)
                # 2. 停損：價格漲破進場價的 2% (stop_loss_pct)
                if price <= bb_lower or price >= trade.entry_price * (1 + self.stop_loss_pct):
                    trade.close()

        # --- 3️⃣ 進場條件 ---
        # 只有在當前沒有持倉 (self.position 為 False) 時，才檢查進場信號
        if not self.position:
            # 做多 (Buy) 條件：
            # 1. 價格觸及或跌破布林下軌 (low <= bb_lower)
            # 2. 且 RSI 進入超賣區 (rsi_val < 30)
            if low <= bb_lower and rsi_val < self.rsi_low:
                self.buy(size=self.trade_fraction) # 使用 10% 資金做多
            
            # 做空 (Sell) 條件：
            # 1. 價格觸及或漲破布林上軌 (high >= bb_upper)
            # 2. 且 RSI 進入超買區 (rsi_val > 70)
            elif high >= bb_upper and rsi_val > self.rsi_high:
                self.sell(size=self.trade_fraction) # 使用 10% 資金做空


# === 5. 回測執行 ===

print("=== 開始執行單次回測 ===")

# 初始化回測引擎
bt = FractionalBacktest(
    df,                     # K 線數據 (Pandas DataFrame)
    BollingerADXRSI,        # 要運行的策略類別
    cash=1_000_000,           # 初始資金
    commission=0.0002,      # 交易手續費 (例如 0.02% = 0.0002)
    trade_on_close=True,    # 設置為 True，使用 "收盤價" 進行交易
    finalize_trades=True    # 在回測結束時，強制平倉所有未平倉的交易
)

# 執行回測
stats = bt.run()

# 打印回測統計數據
print(stats)

# 生成並保存可視化圖表 (HTML 檔案)
bt.plot(filename="bollinger_adx_rsi.html")
print("\n回測圖表已儲存至 bollinger_adx_rsi.html")

# python
import sqlite3
conn = sqlite3.connect(DB_PATH)
print([r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")])
conn.close()