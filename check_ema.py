import yfinance as yf
import pandas as pd

def check_ema():
    symbol = "BTC-USD"
    df = yf.download(symbol, period="5d", interval="1h", progress=False)
    if df.empty:
        print("Failed to fetch data")
        return

    # Handle MultiIndex if necessary
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]

    fast_w = 10
    slow_w = 50

    ema_fast = df['close'].ewm(span=fast_w, adjust=False).mean()
    ema_slow = df['close'].ewm(span=slow_w, adjust=False).mean()

    current_price = df['close'].iloc[-1]
    current_fast = ema_fast.iloc[-1]
    current_slow = ema_slow.iloc[-1]

    print(f"Current Price: {current_price:.2f}")
    print(f"EMA 10 (Fast): {current_fast:.2f}")
    print(f"EMA 50 (Slow): {current_slow:.2f}")
    
    if current_fast > current_slow:
        print("Status: BULL TREND (Long favored)")
        delta = current_fast - current_slow
        print(f"Delta: {delta:.2f}")
    else:
        print("Status: BEAR TREND (Short/Cash favored)")
        delta = current_slow - current_fast
        print(f"Delta: {delta:.2f}")

if __name__ == "__main__":
    check_ema()
