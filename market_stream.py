# file: agent_system/market_stream.py
import asyncio
import numpy as np
import torch
import time
import json
import logging
from collections import deque

logger = logging.getLogger("MarketStream")
logging.basicConfig(level=logging.INFO)

class MarketStream:
    """
    The 'Eyes' of the Soul.
    Maintains a sliding window of market data (Tensors) and feeds them to the Perception layer.
    """
    def __init__(self, assets, history_len=168, use_mock=True):
        self.assets = assets
        self.history_len = history_len
        self.use_mock = use_mock
        self.running = False
        
        # The Retinal Buffer: [NumAssets, HistoryLen]
        # We use deques for O(1) appends
        self.buffers = {asset: deque(maxlen=history_len) for asset in assets}
        
        # Initialize with dummy historical data so the brain isn't blind at start
        for asset in assets:
            # Simulate a random walk start
            price = 100.0
            for _ in range(history_len):
                price += np.random.randn()
                self.buffers[asset].append(price)

    async def start(self, callback):
        """Starts the event loop."""
        self.running = True
        logger.info(f"👀 Vision Module Started. Watching {len(self.assets)} assets.")
        
        if self.use_mock:
            await self._run_mock_stream(callback)
        else:
            await self._run_websocket_stream(callback)

    async def _run_mock_stream(self, callback):
        """Simulates high-frequency ticks."""
        while self.running:
            # Simulate a generic market tick
            # In a real scenario, this would be an async iterator from a websocket
            await asyncio.sleep(0.1) # 100ms latency (10 ticks/sec)
            
            # 1. Receive 'Visual' Input (Price Tick)
            current_prices = {}
            for asset in self.assets:
                last_price = self.buffers[asset][-1]
                # Random Walk Simulation
                new_price = last_price + (np.random.randn() * 0.5)
                self.buffers[asset].append(new_price)
                current_prices[asset] = new_price
            
            # 2. Formulate Tensor (The 'Image')
            # Normalize: Log Returns instead of Raw Prices (Stationary Data)
            tensor_data = []
            for asset in self.assets:
                prices = np.array(list(self.buffers[asset]))
                # Log returns: ln(p_t / p_{t-1}) -> ln(p_t) - ln(p_{t-1})
                # Add epsilon to prevent log(0)
                log_prices = np.log(prices + 1e-9)
                returns = np.diff(log_prices)
                
                # Pad the first element to keep length consistent with history_len
                # We replicate the first return or just use 0
                returns = np.insert(returns, 0, 0.0)
                
                # Scale by 100 so the network sees values like 1.5 instead of 0.015
                tensor_data.append(returns * 100.0)
            
            market_tensor = torch.tensor(tensor_data, dtype=torch.float32)
            
            # 3. Fire Nerve Signal (Callback to Brain)
            await callback(market_tensor, current_prices)

    async def _run_websocket_stream(self, callback):
        # Placeholder for real ccxt.pro or Alpaca stream
        pass

    def stop(self):
        self.running = False
        logger.info("Vision Module input closed.")
