# file: agent_system/alpaca_sector_tensor.py
import torch
import ccxt
import os
import pandas as pd
import numpy as np
import time
from dotenv import load_dotenv

load_dotenv()

class AlpacaSectorAnalyzer:
    def __init__(self):
        load_dotenv()
        # Sanitize keys: remove whitespace and potential quotes from HF Secrets copy-paste
        api_key = os.getenv("ALPACA_API_KEY", "").strip().replace('"', '').replace("'", "")
        secret = os.getenv("ALPACA_SECRET", "").strip().replace('"', '').replace("'", "")
        
        config = {
            'apiKey': api_key,
            'secret': secret,
            'options': {'defaultType': 'spot'}
        }
        
        self.exchange = ccxt.alpaca(config)
        
        # Explicit paper trading detection and configuration
        if api_key.startswith("PK"):
            self.exchange.set_sandbox_mode(True)
            # Explicitly set the paper URL as requested by user
            self.exchange.urls['api']['rest'] = 'https://paper-api.alpaca.markets/v2'
            print(f">>> Sector Analyzer: Paper Trading Active @ {self.exchange.urls['api']['rest']}")

    def get_sector_pulse(self, limit_symbols=30):
        try:
            if not self.exchange.apiKey or not self.exchange.secret:
                return {"error": "Alpaca API Keys missing in .env"}
                
            markets = self.exchange.load_markets()
            symbols = [s for s in markets if markets[s].get('spot') is True and ("/USD" in s or "/USDT" in s)]
            symbols = sorted(symbols)[:limit_symbols] 
            
            data_matrix = []
            valid_symbols = []
            since = self.exchange.milliseconds() - (7 * 24 * 60 * 60 * 1000)

            for sym in symbols:
                try:
                    ohlcv = self.exchange.fetch_ohlcv(sym, timeframe='1h', since=since, limit=168)
                    if len(ohlcv) < 50: 
                        ohlcv = self.exchange.fetch_ohlcv(sym, timeframe='1d', limit=60)
                    if len(ohlcv) < 50: continue
                    
                    data_matrix.append([x[4] for x in ohlcv])
                    valid_symbols.append(sym)
                    time.sleep(0.1)
                except:
                    continue

            if not data_matrix:
                return {"error": "No data found"}

            price_tensor = torch.tensor(data_matrix, dtype=torch.float32)
            alpha_10, alpha_50 = 2.0/11, 2.0/51
            ema_10, ema_50 = price_tensor[:, 0].clone(), price_tensor[:, 0].clone()

            for t in range(1, price_tensor.shape[1]):
                cp = price_tensor[:, t]
                ema_10 = (cp * alpha_10) + (ema_10 * (1 - alpha_10))
                ema_50 = (cp * alpha_50) + (ema_50 * (1 - alpha_50))

            deltas = (ema_10 - ema_50) / ema_50
            results = []
            for i, sym in enumerate(valid_symbols):
                results.append({
                    "symbol": sym,
                    "price": float(price_tensor[i, -1]),
                    "delta_pct": float(deltas[i]) * 100,
                    "state": "BULL" if deltas[i] > 0 else "BEAR"
                })

            df = pd.DataFrame(results)
            return {
                "average_delta": float(df["delta_pct"].mean()),
                "bull_count": int((df["state"] == "BULL").sum()),
                "bear_count": int((df["state"] == "BEAR").sum()),
                "top_gainers": df.sort_values("delta_pct", ascending=False).head(5).to_dict(orient="records"),
                "top_losers": df.sort_values("delta_pct", ascending=True).head(5).to_dict(orient="records"),
                "timestamp": time.time()
            }
        except Exception as e:
            return {"error": str(e)}

def run_alpaca_sector_analysis():
    analyzer = AlpacaSectorAnalyzer()
    pulse = analyzer.get_sector_pulse()
    print(pulse)

if __name__ == "__main__":
    run_alpaca_sector_analysis()
