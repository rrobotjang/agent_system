import torch
import torch.nn as nn
import numpy as np
import os
import asyncio
from brain import mock_embedding

class PositionalEncoding(nn.Module):
    def __init__(self, d_model, max_len=500):
        super().__init__()
        pe = torch.zeros(max_len, d_model)
        position = torch.arange(0, max_len, dtype=torch.float).unsqueeze(1)
        div_term = torch.exp(torch.arange(0, d_model, 2).float() * (-np.log(10000.0) / d_model))
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term)
        self.register_buffer('pe', pe)

    def forward(self, x):
        # x: [SeqLen, Batch, Dim]
        return x + self.pe[:x.size(0), :].unsqueeze(1)

class MarketEncoder(nn.Module):
    """Processes multi-asset history using Transformers for temporal awareness."""
    def __init__(self, history_len=168, d_model=64, nhead=4, num_layers=2):
        super().__init__()
        self.d_model = d_model
        self.input_proj = nn.Linear(1, d_model) # Project each price point to d_model
        self.pos_encoder = PositionalEncoding(d_model, max_len=history_len)
        
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=nhead, dim_feedforward=128, dropout=0.1,
            batch_first=False # We are using [S, N, E]
        )
        self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)
        self.output_proj = nn.Linear(d_model, 128) # Map to latent_dim

    def forward(self, x):
        # x shape: [num_assets, history_len]
        num_assets, history_len = x.shape
        
        # Reshape for transformer: [history_len, num_assets, 1] (S, N, E)
        x = x.transpose(0, 1).unsqueeze(-1) 
        
        # 1. Project and add Positional Encoding
        x = self.input_proj(x) * (self.d_model ** 0.5)
        x = self.pos_encoder(x)
        
        # 2. Pass through Transformer
        encoded = self.transformer(x) # [history_len, num_assets, d_model]
        
        # 3. Aggregation (Take the last state)
        latent = encoded[-1, :, :] # [num_assets, d_model]
        
        return self.output_proj(latent) # [num_assets, 128]

class GatedFusionAttention(nn.Module):
    """Deeply fuses User Intent with Market State using Gated Cross-Attention."""
    def __init__(self, latent_dim=128, embedding_dim=768):
        super().__init__()
        self.query_proj = nn.Linear(embedding_dim, latent_dim)
        self.key_proj = nn.Linear(latent_dim, latent_dim)
        self.value_proj = nn.Linear(latent_dim, latent_dim)
        
        # Fusion Gate: Decides how much 'Will' (Intent) and 'Perception' (Market) to blend
        self.fusion_gate = nn.Sequential(
            nn.Linear(latent_dim * 2, latent_dim),
            nn.Sigmoid()
        )
        self.fusion_output = nn.Linear(latent_dim * 2, latent_dim)
        
        self.softmax = nn.Softmax(dim=-1)
        self.scale = latent_dim ** 0.5

    def forward(self, latent_state, intent_emb):
        # latent_state: [N, latent_dim]
        # intent_emb: [1, embedding_dim]
        
        Q = self.query_proj(intent_emb) # [1, latent_dim]
        K = self.key_proj(latent_state) # [N, latent_dim]
        V = self.value_proj(latent_state) # [N, latent_dim]
        
        # 1. Calculate Attention Weights (The "Focus")
        scores = torch.matmul(Q, K.transpose(0, 1)) / self.scale # [1, N]
        attention_weights = self.softmax(scores)
        
        # 2. Context Vector (The global semantic summary)
        context_vector = torch.matmul(attention_weights, V) # [1, latent_dim]
        
        # 3. Gated Fusion (Mixing intent context into each asset's feature)
        # Expand context to match N assets
        context_expanded = context_vector.expand(latent_state.size(0), -1)
        
        # Concatenate and calculate gate
        combined = torch.cat([latent_state, context_expanded], dim=-1)
        gate = self.fusion_gate(combined)
        
        # Blended output: f = gate * intent + (1-gate) * market
        fused_state = self.fusion_output(combined)
        final_state = (gate * fused_state) + ((1 - gate) * latent_state)
        
        return attention_weights, final_state

class SoulEngine(nn.Module):
    def __init__(self, temperature=0.5):
        super().__init__()
        self.T = temperature
        self.encoder = MarketEncoder()
        self.fusion = GatedFusionAttention()
        self.energy_head = nn.Linear(128, 1) # Outputs a raw energy score per fused asset

    def forward(self, price_tensor, intent_query):
        # 1. Get Intent Embedding from Gemini
        q_vec = mock_embedding(intent_query)
        
        # Guard against NaN inputs in embedding
        if np.isnan(q_vec).any():
            q_vec = np.zeros_like(q_vec)
            
        q_tensor = torch.tensor(q_vec, dtype=torch.float32).unsqueeze(0) # [1, 768]
        
        # 2. Encode Market State
        # Guard against NaNs in price tensor
        if torch.isnan(price_tensor).any():
            price_tensor = torch.nan_to_num(price_tensor, nan=0.0)
            
        # price_tensor: [N, 168]
        latent_state = self.encoder(price_tensor) # [N, 128]
        
        # 3. Deep Fusion: Align and modulate state with Intent
        attn_weights, fused_state = self.fusion(latent_state, q_tensor)
        
        # 4. Action Head (Boltzmann)
        # Use the fused_state (Market + Intent) to calculate Energy
        energies = self.energy_head(fused_state).squeeze(-1) # [N]
        
        # Steering: Bias towards the attended assets
        steered_energies = energies - (attn_weights.squeeze(0) * 10.0)
        
        # SAFETY: Handle potential logic errors or extreme values
        if torch.isnan(steered_energies).any() or torch.isinf(steered_energies).any():
            steered_energies = torch.nan_to_num(steered_energies, nan=0.0, posinf=100.0, neginf=-100.0)

        # Softmax for final weight probabilities
        weights = torch.softmax(-steered_energies / self.T, dim=-1)
        
        # Double Check Weights
        if torch.isnan(weights).any():
            # Fallback to uniform weights
            n = weights.size(0)
            weights = torch.ones(n) / n
        
        return {
            "weights": weights.detach().numpy(),
            "attention": attn_weights.detach().numpy(),
            "fused_state": fused_state.detach().numpy()
        }

if __name__ == "__main__":
    from market_stream import MarketStream
    
    async def run_vision_test():
        # Quick Test: Connect Eyes to Brain
        print("🧠 initializing Soul Engine...")
        brain = SoulEngine()
        
        print("👀 initializing Vision (MarketStream)...")
        assets = ["BTC", "ETH", "SOL", "DOT", "AVAX"]
        eyes = MarketStream(assets)
        
        async def on_visual_input(tensor, current_prices):
            # This is the "Consciousness Loop"
            # 1. Brain perceives the tensor
            result = brain(tensor, "Aggressive high volatility focus")
            
            # 2. Brain decides
            weights = result['weights']
            fused = result['fused_state']
            
            # Print status every ~10 ticks (simplified)
            if np.random.random() < 0.1:
                top_asset_idx = np.argmax(weights)
                top_asset = assets[top_asset_idx]
                print(f"🔥 TICK! Top Focus: {top_asset} ({weights[top_asset_idx]*100:.1f}%) | Price: {current_prices[top_asset]:.2f}")

        # Run for 3 seconds
        task = asyncio.create_task(eyes.start(on_visual_input))
        await asyncio.sleep(3)
        eyes.stop()
        await task

    # Run the async test
    asyncio.run(run_vision_test())
