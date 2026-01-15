import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
# Replace 'brain_module' with the actual filename where MPCBoltzmannBrain is defined
from brain_mpc import MPCBoltzmannBrain
import sys
import os

# Add the current directory to the search path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))


# If you also have Force classes in another file, import them too:
from forces import LongForce, ShortForce, CashForce

# --- 1. CORE STRUCTURES ---
class Portfolio:
    def __init__(self, cash):
        self.cash = cash
        self.positions = {"BTC": 0.0, "ETH": 0.0}
        self.total_value = cash

    def update(self, prices):
        pos_val = sum(self.positions[k] * prices[k] for k in self.positions)
        self.total_value = self.cash + pos_val

# --- 2. THE PREDICTIVE BOLTZMANN BRAIN ---
class MPCBrain:
    def __init__(self, horizon=5, temp=0.5):
        self.H = horizon
        self.T = temp

    def get_energies(self, forces, regime_tags, query_score=1.0):
        energies = []
        for f in forces:
            # Base Energy (Lower is better)
            e = -query_score
            # Constraint Penalties
            if "bear_trend" in regime_tags and "momentum" in f.tags: e += 10.0
            if "high_vol" in regime_tags and "aggressive" in f.tags: e += 15.0
            if "short" in f.tags and "bull_trend" in regime_tags: e += 10.0
            energies.append(e)
        return np.array(energies)

    def get_weights(self, energies):
        exp_e = np.exp(-energies / self.T)
        return exp_e / np.sum(exp_e)

# --- 3. THE FRICTION-AWARE EXECUTOR ---
class MPCExecutor:
    def __init__(self, fee_rate=0.002, min_gain=0.001):
        self.fee_rate = fee_rate
        self.min_gain = min_gain

    def rebalance(self, portfolio, forces, target_w, prices):
        current_val = portfolio.total_value
        # Calculate Target USD per asset
        target_usd = {"BTC": 0.0, "ETH": 0.0}
        for i, f in enumerate(forces):
            for asset, alloc_w in f.allocation.weights.items():
                target_usd[asset] += (target_w[i] * current_val * alloc_w)

        # Execute only if net benefit > friction
        for asset, t_usd in target_usd.items():
            c_usd = portfolio.positions[asset] * prices[asset]
            diff = t_usd - c_usd
            if abs(diff) > (current_val * self.min_gain):
                fee = abs(diff) * self.fee_rate
                portfolio.cash -= (diff + fee)
                portfolio.positions[asset] += (diff / prices[asset])

# --- 4. DATA GENERATOR & BLACK SWAN INJECTION ---
def get_market_scenario():
    days = 365
    prices, regimes = [], []
    p = 50000.0
    
    for t in range(days):
        # NORMAL REGIMES
        if t < 200: tag, drift, vol = {"bull_trend", "low_vol"}, 0.001, 0.01
        else: tag, drift, vol = {"chop", "mid_vol"}, 0.0, 0.01
            
        # THE BLACK SWAN (Day 200)
        if t == 200:
            p *= 0.60 # -40% Crash
            tag = {"bear_trend", "high_vol", "black_swan"}
        else:
            p *= (1 + np.random.normal(drift, vol))
            
        prices.append({"BTC": p, "ETH": p/15, "USDT": 1.0})
        regimes.append(tag)
    return prices, regimes

# --- 5. EXECUTION LOOP ---
# file: agent_system/main.py

"""import matplotlib.pyplot as plt
import os

# 1. Internal Imports (Ensure these files exist in your folder)
from core import Portfolio
from factory import generate_synthetic_forces
from brain import MPCBoltzmannBrain
from execution import MPCExecutor

def run_backtest():
    portfolio = Portfolio(100000.0)
    forces = generate_synthetic_forces(10)
    brain = MPCBoltzmannBrain(temperature=0.5)
    executor = MPCExecutor(fee_rate=0.002)
    history = []
    btc_price = 50000.0

    for t in range(365):
        # 1. Market Simulation
        if t == 200: # BLACK SWAN
            btc_price *= 0.60
            ctx_tags = {"bear_trend", "high_vol", "black_swan"}
        elif t < 200:
            btc_price *= (1 + np.random.normal(0.001, 0.01))
            ctx_tags = {"bull_trend", "low_vol"}
        else:
            btc_price *= (1 + np.random.normal(0, 0.015))
            ctx_tags = {"chop", "mid_vol"}

        prices = {"BTC": btc_price, "ETH": btc_price/15, "USDT": 1.0}
        portfolio.update(prices)

        # 2. Agent Logic (Synchronized names)
        energies = brain.calculate_energies(forces, ctx_tags)
        target_weights = brain.get_weights(energies)
        executor.rebalance(portfolio, forces, target_weights, prices)

        history.append(portfolio.total_value)"""

# Import your specific classifier class
from perception_tuned import RegimeClassifierTuned

def run_backtest_mvp(df, brain, forces):
    classifier = RegimeClassifierTuned()
    
    # --- FIX 1: Move this OUTSIDE the loop ---
    price_history = []
    
    for t in range(len(df)):
        # price_history = [] <--- REMOVE OR COMMENT THIS OUT
        
        # 1. Get New Price
        btc_price = df.iloc[t]['close']
        
        # 2. Update Perception Memory (Append, don't overwrite)
        price_history.append(btc_price)
        
        # 3. Create a DataFrame for the classifier
        # Note: We use the cumulative history here
        df_history = pd.DataFrame(price_history, columns=['close'])
            
        # 4. PERCEIVE THE FIELD
        ctx_tags = classifier.get_current_regime(df_history)
        
        # 5. AGENT DECISION
        energies = brain.calculate_energies(forces, ctx_tags)

    # after the loop, before plotting
    rets = pd.Series(price_history).pct_change()
    black_swan_idx = int(rets.idxmin()) if rets.idxmin() == rets.idxmin() else None  # handle NaN
    plt.plot(price_history, label="BTC Price")
    if black_swan_idx is not None:
        plt.axvline(x=black_swan_idx, color='r', linestyle='--', label="Largest Drop")

    # --- FIX 2: Plot the full history list ---
    plt.figure(figsize=(10, 6))
    plt.plot(price_history, label="BTC Price")
    plt.axvline(x=200, color='r', linestyle='--', label="Black Swan")
    plt.title("Backtest Price History")
    plt.legend()
    plt.show()
# --- Bottom of main_orchestartor.py ---

if __name__ == "__main__":
    # Add the current directory to the search path
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))

    # Initialize the Tools (The "Hardware")
    classifier = RegimeClassifierTuned(fast_window=10, slow_window=50)
    my_forces = [LongForce(), ShortForce(), CashForce()]
    # in main_orchestartor.py (inside if __name__ == "__main__":)

    brain = MPCBoltzmannBrain(
        temperature=0.5,
        cash_bear_energy=1.0,weight_smoothing_alpha=0.15,
        rebalance_threshold=0.05,
        rebalance_interval_seconds=3600
    )

    # Example forces and tags (replace with your real ones)
    forces = [LongForce(), ShortForce(), CashForce()]
    regime_tags = {"bear_trend"}

    energies = brain.calculate_energies(forces, regime_tags)
    weights = brain.allocate_weights(energies, regime_tags=regime_tags)
    target = brain.get_boltzmann_weights(energies)
    actual = brain.allocate_weights(energies, regime_tags=regime_tags)
    # store both for plotting/analysis
    print("Energies:", energies)
    print("Weights:", weights)
    brain.reset_allocation_state()
    # 2. FETCH DATA FIRST (The "Fuel")
    # If loading from CSV:
    try:
        df = pd.read_csv("/Users/robotjang/agent_system/data/BTC-USD_2021-01-01_2026-01-01.csv")
    except FileNotFoundError:
        print("❌ Error: CSV file not found. Check path!")
        df = None

    if df is not None:
        # Create portfolio and brain
        portfolio = Portfolio(100000.0)
        brain = MPCBoltzmannBrain(
            temperature=0.5,
            cash_bear_energy=1.0,
            weight_smoothing_alpha=0.15,      # optional smoothing (0..1)
            rebalance_threshold=0.05,         # optional threshold: 5% max diff
            rebalance_interval_seconds=3600   # optional schedule: at least hourly
        )

        # Heartbeat helpers bound to live objects
        def get_pv():
            # Portfolio.value() does not exist; use total_value
            return portfolio.total_value

        def get_conn():
            # Replace with exchange.ping() if you have an exchange object
            return "OK"

        def get_tags():
            # Return the current set/list of regime tags
            return classifier.get_current_regime(df)

        # Start heartbeat (writes to mpc_heartbeat.log every 30 minutes)
        brain.start_heartbeat(
            log_file="mpc_heartbeat.log",
            get_portfolio_value=get_pv,
            get_connectivity_status=get_conn,
            get_current_tags=get_tags,
            interval_seconds=1800
        )

        try:
            # Example single-shot decision
            regime_tags = classifier.get_current_regime(df)
            energies = [f.get_energy(regime_tags) for f in my_forces]

            # Instead of computing weights directly, call:
            weights = brain.allocate_weights(energies, regime_tags=regime_tags)
            print(f"Brain Weights: {weights}")
            brain.reset_allocation_state()
            # Or run the longer backtest visualization
            run_backtest_mvp(df, brain, my_forces)

        finally:
            # Stop heartbeat on shutdown to flush logs and close file handler
            brain.stop_heartbeat()

