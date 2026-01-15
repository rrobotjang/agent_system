# file: agent_system/commercial_dashboard.py
import gradio as gr
import requests
import json
import pandas as pd
import time
import os

# Configuration: Points to our FastAPI Microservice
# On Hugging Face (Unified), this will be 'http://localhost:7860/api'
API_BASE = os.getenv("API_BASE", "http://localhost:8001")
if os.getenv("SPACE_ID") or os.getenv("UNIFIED_MODE") == "1": 
    # If on HF OR running unified app.py locally
    API_BASE = "http://localhost:7860/api"

def get_sector_health():
    try:
        r = requests.get(f"{API_BASE}/pulse/sync", timeout=45) 
        if r.status_code != 200:
            return f"### 🔴 API Error ({r.status_code})\n{r.text[:200]}", {}
        data = r.json()
        health = data.get("sector_health", {})
        
        status = health.get("status", "Unknown")
        avg_delta = health.get("average_delta", 0.0)
        bulls = health.get("bull_count", 0)
        bears = health.get("bear_count", 0)
        
        # Color coding for health status
        if "healthy" in status.lower():
            status_color = "🟢 Healthy"
        elif "error" in status.lower():
            status_color = f"🔴 {status}"
        else:
            status_color = f"🟡 {status}"
        
        health_summary = (
            f"### Market Vitality: {status_color}\n"
            f"**Sector Breadth:** {bulls} Bulls / {bears} Bears\n"
            f"**Avg Momentum (Delta):** {avg_delta:.4f}%"
        )
        return health_summary, health
    except Exception as e:
        return f"### 🔴 Service Offline\nConnection failed to {API_BASE}: {e}", {}
def get_live_portfolio():
    """Fetches real holdings from the API."""
    try:
        r = requests.get(f"{API_BASE}/portfolio", timeout=15)
        if r.status_code != 200:
            return f"### 🔴 Portfolio Error ({r.status_code})\n{r.text[:200]}", []
        data = r.json()
        if "error" in data:
            return f"### ⚠️ FAILED\n{data['error']}", []
        
        df = pd.DataFrame(data["positions"])
        total = data["total_value"]
        return f"### 💰 Total Equity: ${total:,.2f}", df
    except Exception as e:
        return f"### ⚠️ ERROR\n{e}", []

def run_boltzmann_allocation(query, forces_json, regime_tags_str):
    try:
        forces = json.loads(forces_json)
        regime_tags = [t.strip() for t in regime_tags_str.split(",") if t.strip()]
        
        payload = {
            "query": query,
            "forces": forces,
            "regime_tags": regime_tags
        }
        
        r = requests.post(f"{API_BASE}/allocate/boltzmann", json=payload, timeout=30)
        if r.status_code != 200:
            return f"### 🔴 Allocation Error ({r.status_code})\n{r.text[:200]}", None
            
        res = r.json()
        weights = res.get("weights", [])
        energies = res.get("energies", [])
        context = res.get("applied_context", [])
        
        # Format as Dataframe for the UI
        df_data = []
        for i, f in enumerate(forces):
            df_data.append({
                "Force": f["name"],
                "Energy (Friction)": round(energies[i], 2),
                "Allocation Weight %": round(weights[i] * 100, 2)
            })
        
        df = pd.DataFrame(df_data).sort_values(by="Allocation Weight %", ascending=False)
        context_str = " | ".join(context)
        
        return f"### ✅ Brain Decision Matrix\n**Applied Context:** {context_str}", df
    except Exception as e:
        return f"### ❌ Error\n{str(e)}", None

# Default Mock Data for Subscribers
DEFAULT_FORCES = [
    {"id": "long_1", "name": "LONG_BTC", "tags": ["momentum", "long"], "returns_history": [0.01, 0.02, -0.01]},
    {"id": "short_1", "name": "SHORT_BTC", "tags": ["defensive", "short"], "returns_history": [-0.02, -0.01, 0.03]},
    {"id": "cash_1", "name": "CASH_SAFE", "tags": ["safe", "cash"], "returns_history": [0, 0, 0]}
]

with gr.Blocks() as demo:
    gr.Markdown("""
    # 🧠 MPC BOLTZMANN BRAIN
    ### *Commercial Quantitative Intelligence Terminal*
    """)
    
    with gr.Row():
        with gr.Column(scale=1):
            health_md = gr.Markdown("Click 'Refresh Market Pulse' to fetch status.")
            refresh_btn = gr.Button("🔄 Refresh Market Pulse", variant="primary")
        
        with gr.Column(scale=2):
            gr.Markdown("### 📡 Global Perception Stats")
            pulse_json = gr.JSON(label="Sector Health Data")

    gr.Markdown("---")
    
    with gr.Row():
        with gr.Column():
             gr.Markdown("### 🛠️ Configuration")
             query_input = gr.Textbox(label="Agent Query / Intent", placeholder="e.g. Focus on maximum stability", value="Optimized risk-adjusted growth")
             tags_input = gr.Textbox(label="Active Regime Tags (Comma Separated)", value="bull_trend")
             forces_input = gr.Code(label="Subscriber Forces (JSON)", value=json.dumps(DEFAULT_FORCES, indent=2), language="json")
             allocate_btn = gr.Button("⚡ Run Adaptive Allocation", variant="secondary")
             
        with gr.Column():
             res_md = gr.Markdown("### 📂 Brain Decision Logic\nCalculated weights will appear here.")
             res_df = gr.Dataframe(label="Allocation Matrix")

    gr.Markdown("---")
    with gr.Row():
        with gr.Column():
            gr.Markdown("### 💼 Live Portfolio (Alpaca Paper)")
            portfolio_md = gr.Markdown("Fetching positions...")
            portfolio_df = gr.Dataframe(label="Current Holdings")
            refresh_port_btn = gr.Button("🔄 Refresh Portfolio")

    # Wire up Events
    refresh_btn.click(get_sector_health, outputs=[health_md, pulse_json])
    allocate_btn.click(run_boltzmann_allocation, inputs=[query_input, forces_input, tags_input], outputs=[res_md, res_df])
    refresh_port_btn.click(get_live_portfolio, outputs=[portfolio_md, portfolio_df])

    # Initial load
    demo.load(get_sector_health, outputs=[health_md, pulse_json])
    demo.load(get_live_portfolio, outputs=[portfolio_md, portfolio_df])

if __name__ == "__main__":
    demo.launch(server_port=7860, theme=gr.themes.Soft(),share=True)
