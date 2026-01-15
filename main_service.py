# file: agent_system/main_service.py
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import List, Dict, Set, Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
import numpy as np
import time
import asyncio
import torch
from brain import AgentBrain, MPCBoltzmannBrain
from core import Force, AssetAllocation
from alpaca_sector_tensor import AlpacaSectorAnalyzer
from soul_engine import SoulEngine
from market_stream import MarketStream

app = FastAPI(title="Soul Engine Microservice")

# Initialize Engine
agent_brain = AgentBrain()
mpc_brain = MPCBoltzmannBrain(temperature=0.5)
sector_analyzer = AlpacaSectorAnalyzer()

# Soul Engine Components (Unified Neural-Symbolic Architecture)
soul_engine = SoulEngine(temperature=0.5)
market_eyes = MarketStream(assets=["BTC", "ETH", "SOL", "DOT", "AVAX"], use_mock=True)
current_soul_state = {
    "weights": {},
    "fused_state": [],
    "attention_focus": {},
    "last_tick_price": {}
}

# Global Cache for Sector Health
global_pulse = {
    "average_delta": 0.0,
    "bull_count": 0,
    "bear_count": 0,
    "status": "loading",
    "last_updated": 0
}

class ForceInput(BaseModel):
    id: str
    name: str
    tags: List[str]
    returns_history: List[float]

class AllocationRequest(BaseModel):
    query: str
    forces: List[ForceInput]
    regime_tags: List[str]

async def start_background_services():
    import threading
    # Initial pulse update in background to prevent blocking startup
    threading.Thread(target=update_sector_pulse, daemon=True).start()
    
    # Start the Soul's Vision (MarketStream) in the Async Event Loop
    asyncio.create_task(run_soul_vision())

@app.on_event("startup")
async def startup_event():
    await start_background_services()

async def run_soul_vision():
    """Background Callback to link Eyes (Stream) -> Brain (SoulEngine)"""
    print("🧠 Soul Vision Launched: Connecting Neural Pathways...")
    await market_eyes.start(on_visual_input)

async def on_visual_input(tensor, current_prices):
    # This loop runs every ~100ms
    # 1. Process via Neural Engine
    # Default intent to 'Balanced', or we could pull this from a global variable set by the user
    # Ideally, we should have a 'Current Intent' endpoint.
    res = soul_engine(tensor, "Balanced growth with risk management")
    
    # 2. Update Global State (Thread-safe dict update)
    weights = res['weights']
    assets = market_eyes.assets
    
    # Pack for API
    weight_map = {assets[i]: float(weights[i]) for i in range(len(assets))}
    attn_map = {assets[i]: float(res['attention'][0][i]) for i in range(len(assets))}
    
    global current_soul_state
    current_soul_state = {
        "weights": weight_map,
        "attention_focus": attn_map,
        "last_tick_price": current_prices,
        "fused_vector_preview": res['fused_state'][0].tolist()[:5] # Just a peek
    }

@app.get("/soul/state")
async def get_soul_state():
    """Returns the live millisecond-level state of the Soul Engine."""
    return current_soul_state

@app.post("/allocate/soul")
async def allocate_soul(request: AllocationRequest):
    """
    Returns the CURRENT live weights from the Soul Engine.
    Unlike 'boltzmann', this doesn't calculate on demand; it snaps the current neural state.
    """
    # In a full version, we'd feed `request.query` into the engine dynamically.
    # For now, we return the stream's current state.
    return {
        "engine": "SoulEngine v1.0 (Neuro-Symbolic)",
        "live_weights": current_soul_state["weights"],
        "attention": current_soul_state["attention_focus"],
        "prices": current_soul_state["last_tick_price"]
    }

def update_sector_pulse():
    global global_pulse
    print("🔄 Updating Sector Pulse via Tensor Engine...")
    pulse = sector_analyzer.get_sector_pulse(limit_symbols=20)
    if "error" not in pulse:
        global_pulse.update(pulse)
        global_pulse["status"] = "healthy"
        global_pulse["last_updated"] = time.time()
    else:
        global_pulse["status"] = f"error: {pulse['error']}"

@app.get("/")
async def root():
    return {
        "message": "MPC Boltzmann Brain Service is Live",
        "sector_health": global_pulse
    }

@app.get("/pulse/refresh")
async def refresh_pulse(background_tasks: BackgroundTasks):
    background_tasks.add_task(update_sector_pulse)
    return {"message": "Sector pulse update triggered in background."}

@app.get("/pulse/sync")
def sync_pulse():
    """Synchronous update for dash refresh buttons"""
    update_sector_pulse()
    return {"message": "Update complete", "sector_health": global_pulse}

@app.get("/portfolio")
def get_portfolio():
    """Fetches real-time portfolio positions from the exchange."""
    try:
        from alpaca_sector_tensor import AlpacaSectorAnalyzer
        # Reuse existing analyzer config to get exchange connection
        analyzer = AlpacaSectorAnalyzer()
        exchange = analyzer.exchange
        
        # 1. Fetch Balances
        bal = exchange.fetch_balance()
        
        # 2. Structure for UI
        # Support both 'USD' (Alpaca) and 'USDT' (Crypto standard)
        cash_key = 'USD' if 'USD' in bal['total'] else 'USDT'
        
        # 3. Create List of Positions
        positions = []
        
        # A. Add Cash First
        cash_qty = bal['total'].get(cash_key, 0.0)
        positions.append({"Asset": "CASH", "Qty": cash_qty, "Price": 1.0})
        
        # B. Add all other non-zero assets
        for currency, qty in bal['total'].items():
            if currency == cash_key: continue
            if qty > 0.00001: # Filter dust
                # Try to get price
                try:
                    ticker = exchange.fetch_ticker(f"{currency}/USD")
                    price = ticker['last']
                except:
                    # Fallback for stablecoins or iffy symbols
                    price = 0.0
                
                positions.append({"Asset": currency, "Qty": qty, "Price": price})
        
        # Add Value column
        for p in positions:
            p["Value ($)"] = round(p["Qty"] * p["Price"], 2)
            
        return {"positions": positions, "total_value": sum(p["Value ($)"] for p in positions)}
    except Exception as e:
        return {"error": str(e)}

@app.post("/allocate/boltzmann")
async def allocate_boltzmann(request: AllocationRequest):
    """
    Calculates Boltzmann weights, now with Sector Breadth awareness.
    """
    # 1. Check if we should override based on systemic decay
    augmented_tags = set(request.regime_tags)
    
    # SYSTEMIC DECAY TRIGGER: Temporarily disabled (threshold -99) to force demonstrate multi-asset trading
    if global_pulse["average_delta"] < -99.9:
        augmented_tags.add("sector_decay")
        # If breadth is very low, force defensive
        if global_pulse["bull_count"] < 3:
            augmented_tags.add("systemic_risk")

    core_forces = []
    for f in request.forces:
        dummy_alloc = AssetAllocation(weights={})
        core_forces.append(Force(
            id=f.id,
            name=f.name,
            tags=set(f.tags),
            allocation=dummy_alloc,
            returns_history=np.array(f.returns_history)
        ))
        
    try:
        # Pass augmented tags AND the User Query to the Brain
        energies = mpc_brain.calculate_energies(core_forces, augmented_tags, query=request.query)
        weights = mpc_brain.get_weights(energies)
        
        return {
            "energies": energies.tolist(),
            "weights": weights.tolist(),
            "applied_context": list(augmented_tags),
            "sector_avg_delta": global_pulse["average_delta"]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# -------------------------------------------------
# DEBUG: expose the embedding that the Brain uses
# -------------------------------------------------
from fastapi import APIRouter
debug_router = APIRouter()

@debug_router.get("/debug/embedding")
def debug_embedding(query: str):
    """
    Returns the OpenAI embedding vector for the supplied query.
    Also returns a short preview of the vector (first 5 values) so you can see it in the browser / curl.
    """
    from brain import mock_embedding   # this is now an alias for real_embedding
    vec = mock_embedding(query)
    # Convert to plain Python list for JSON serialization
    return {
        "query": query,
        "vector_dim": len(vec),
        "vector_preview": vec[:5].tolist(),
        "vector_norm": float(np.linalg.norm(vec))
    }
# Register the router
app.include_router(debug_router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
