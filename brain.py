import os
import numpy as np
from sklearn.decomposition import PCA
from dotenv import load_dotenv
load_dotenv()
import google.generativeai as genai
from core import Force
# Initialise Gemini – reads GOOGLE_API_KEY from .env
genai.configure(api_key=os.getenv("GOOGLE_API_KEY"))

class MPCBoltzmannBrain:
    def __init__(self, temperature=0.5):
        self.T = temperature

    def calculate_energies(self, forces, ctx_tags, query=None):
        energies = []
        q_vec = mock_embedding(query) if query else None
        
        if q_vec is not None:
            print("🔎 Query embedding (first 5 values):", q_vec[:5])

        for f in forces:
            # 1. Base Reward from Intent (Query)
            # Higher dot product = More relevant = Lower (Better) Energy
            reward = 0.0
            if q_vec is not None:
                description = f.name + " " + " ".join(f.tags)
                k_vec = mock_embedding(description)
                reward = np.dot(q_vec, k_vec) * 5.0 # Scale intent impact
            
            e = 0.0 - reward # Start with negative reward
            
            # 2. Field Logic (Regime Penalties)
            # If market is crashing and we have a short force, give it a massive reward
            if "crash" in ctx_tags or "bear_trend" in ctx_tags:
                if "short" in f.tags:
                    e -= 20.0
                if "momentum" in f.tags:
                    e += 30.0
                    
            # If market is bullish, favor momentum
            if "bull_trend" in ctx_tags:
                if "momentum" in f.tags:
                    e -= 15.0
                if "short" in f.tags:
                    e += 25.0

            # 🚨 NEW: Systemic Risk Override
            if "sector_decay" in ctx_tags:
                if "momentum" in f.tags:
                    e += 10.0
                if "defensive" in f.tags or "cash" in f.tags:
                    e -= 5.0

            if "systemic_risk" in ctx_tags:
                if "short" in f.tags:
                    e -= 40.0
                if "momentum" in f.tags:
                    e += 100.0
            if "cash_preference" in ctx_tags:
                if "cash" in f.tags:
                    e -= 5.0   # lower energy for any cash‑related force
            energies.append(e)
        return np.array(energies)

    def get_weights(self, energies):
        exp_e = np.exp(-energies / self.T)
        return exp_e / np.sum(exp_e)

# Initialise Gemini – reads GOOGLE_API_KEY from .env
genai.configure(api_key=os.getenv("GOOGLE_API_KEY"))

# Simple in-memory cache to reduce API calls
_embedding_cache = {}

def gemini_embedding(text: str) -> np.ndarray:
    """
    Obtain a vector from Google Gemini (model text-embedding-004).
    Handles the various response formats the SDK may return.
    Includes Retry Logic (3x) and Caching.
    Returns a NumPy array of length 768.
    """
    import time
    
    # 1. Check Cache
    if text in _embedding_cache:
        return _embedding_cache[text]

    retries = 3
    backoff = 1.0 # Start with 1 second

    for attempt in range(retries):
        try:
            response = genai.embed_content(
                model="text-embedding-004",
                content=text,
                task_type="retrieval_query"
            )
            # ---------- Normalise response handling ----------
            embedding_vals = None
            # 1️⃣ If the response is a dict
            if isinstance(response, dict):
                # a) { "embedding": { "values": [...] } }
                emb = response.get("embedding")
                if isinstance(emb, dict):
                    embedding_vals = emb.get("values")
                # b) { "embedding": [...] }  (some SDK versions)
                elif isinstance(emb, list):
                    embedding_vals = emb
            # 2️⃣ If the response is a list (e.g., [ { "embedding": {...} } ])
            elif isinstance(response, list) and response:
                first = response[0]
                if isinstance(first, dict):
                    emb = first.get("embedding")
                    if isinstance(emb, dict):
                        embedding_vals = emb.get("values")
                    elif isinstance(emb, list):
                        embedding_vals = emb
                else:
                    # Assume the list itself is the vector
                    embedding_vals = first
            # 3️⃣ If the response is an object with .embedding.values attribute
            else:
                embedding_vals = getattr(getattr(response, "embedding", None), "values", None)
            
            # ---------- Validate ----------
            if embedding_vals is None:
                raise ValueError("Embedding values not found in Gemini response")
            
            # Convert
            result = np.array(embedding_vals, dtype=float)
            
            # Cache Success
            _embedding_cache[text] = result
            return result
            
        except Exception as e:
            # Determine if this is a transient error (e.g., 504, 503, 429)
            error_msg = str(e)
            is_transient = "504" in error_msg or "503" in error_msg or "Deadline Exceeded" in error_msg or "429" in error_msg
            
            if is_transient and attempt < retries - 1:
                wait_time = backoff * (2 ** attempt)
                print(f"⚠️ Gemini API timeout ({error_msg}). Retrying in {wait_time}s...")
                time.sleep(wait_time)
                continue
            else:
                # Log final failure
                print(f"❌ Gemini embedding error (Final): {e}")
                # Return a zero vector of the expected size (768) so the service stays alive
                # If we have a zero vector, the dot product will be 0, meaning 'neutral' attention
                return np.zeros(768)
    
    return np.zeros(768)

# Aliasing for system compatibility
mock_embedding = gemini_embedding

def softmax(x):
    e_x = np.exp(x - np.max(x))
    return e_x / e_x.sum()

class AgentBrain:
    def __init__(self):
        self.pca = PCA(n_components=3)

    def analyze_dynamics(self, forces: list[Force]):
        """Step 1: Run PCA on the 'V' (Value Space)"""
        # Stack returns: shape (N_forces, Time_steps)
        if not forces:
            return np.array([])
        data = np.array([f.returns_history for f in forces])
        embeddings = self.pca.fit_transform(data)
        return embeddings # These are the "Index" coordinates

    def compute_attention(self, query_text: str, forces: list[Force], active_regime_tags: set[str]):
        """Step 2: Calculate Q * K (Attention) with Regime Masking"""
        q_vec = mock_embedding(query_text)
        scores = []

        print(f"\n--- 🧠 BRAIN: Contextual Masking ---")
        print(f"Active Regime Tags: {active_regime_tags}")

        for f in forces:
            # --- The Field Logic (Masking) ---
            mask_multiplier = 1.0
            
            # Example Constraint: Don't use Momentum in Chop
            if "momentum" in f.tags and "chop" in active_regime_tags:
                mask_multiplier = 0.1 # Soft Mask
                
            # Example Constraint: Don't use Aggressive in High Vol
            if "aggressive" in f.tags and "high_vol" in active_regime_tags:
                mask_multiplier = 0.0 # Hard Mask

            # 3. 🚨 NEW RULE: The "Don't Catch a Falling Knife" Patch 🚨
            if "bear_trend" in active_regime_tags:
                if "momentum" in f.tags or "long" in f.tags:
                    print(f"   🚫 Blocking {f.name} due to Bear Trend")
                    mask_multiplier = 0.0 # Hard Block
                elif "short" in f.tags or "hedge" in f.tags:
                    mask_multiplier = 2.0 # Boost Short strategies

            # Apply the mask
            # Force has no key_description, so we use its name or tags
            description = f.name + " " + " ".join(f.tags)
            k_vec = mock_embedding(description)
            scores.append(np.dot(q_vec, k_vec) * mask_multiplier)

        # Softmax to get probabilities (weights)
        weights = softmax(np.array(scores))
        return weights
