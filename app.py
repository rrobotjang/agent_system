# This is the secret sauce for Hugging Face:
# Mount the FastAPI (Brain) and Gradio (Dashboard) on the same server!
import os
os.environ["UNIFIED_MODE"] = "1"

import uvicorn
from fastapi import FastAPI
import gradio as gr
from main_service import app as fastapi_app, start_background_services
from commercial_dashboard import demo as gradio_demo
app = FastAPI()

# Mount existing Brain Service routes
app.mount("/api", fastapi_app)

@app.on_event("startup")
async def startup_event():
    await start_background_services()

@app.get("/health")
def health():
    return {"status": "ok", "components": ["fastapi", "gradio"]}

# Wrap the Gradio App
app = gr.mount_gradio_app(app, gradio_demo, path="/", 
                         allowed_paths=[os.getcwd()])

if __name__ == "__main__":
    # HF looks for an app running on port 7860
    uvicorn.run(app, host="0.0.0.0", port=7860)
