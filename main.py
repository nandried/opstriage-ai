import json
import os
import re
import time
from typing import List
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

load_dotenv()

app = FastAPI(title="OpsTriage AI — Forward Deployed Demo")
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# Load Runbooks into memory for fast retrieval
with open("data/runbooks.md", "r", encoding="utf-8") as f:
    RUNBOOKS_TEXT = f.read()


# 1. Strict Structured Output Schema (Guarantees reliable JSON for UI/APIs)
class TriageResult(BaseModel):
    severity: str = Field(description="P1 (Critical), P2 (High), P3 (Low), or OUT_OF_SCOPE")
    affected_system: str = Field(description="e.g., Payments Gateway, SAP ERP, Auth Portal, or Unknown")
    matched_runbook_id: str = Field(description="Exact RUNBOOK-XX ID from context, or NONE if no match")
    root_cause_summary: str = Field(description="1-2 sentence technical diagnosis grounded ONLY in the runbook")
    recommended_steps: List[str] = Field(description="Actionable steps from the runbook")
    confidence_score: float = Field(description="0.0 to 1.0 confidence that the runbook solves this issue")
    needs_human_review: bool = Field(description="True if confidence < 0.75 or issue is not covered by runbooks")
    customer_reply_draft: str = Field(description="Polite, jargon-free status update ready for customer approval")


class IncidentRequest(BaseModel):
    raw_payload: str
    source: str = "Manual Input"


# 2. Data Privacy Guardrail: Redact PII before external LLM inference
def scrub_pii(text: str) -> str:
    text = re.sub(r'[\w\.-]+@[\w\.-]+\.\w+', '[REDACTED_EMAIL]', text)
    text = re.sub(r'(\+?\d[\d\s\-]{7,}\d)', '[REDACTED_PHONE]', text)
    return text


# 3. Core AI Triage Pipeline
from google.genai.errors import ClientError, ServerError

# Models to try in order if one hits a 503 traffic spike
FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
]

def run_triage_pipeline(raw_payload: str, source: str) -> dict:
    start_time = time.time()
    cleaned_input = scrub_pii(raw_payload)

    prompt = f"""
    You are an enterprise Forward Deployed AI Triage Engine.
    Analyze the incoming incident below using ONLY the provided Company Runbooks.
    
    RULES:
    - Never invent resolution steps not present in the runbooks.
    - If the incident is unrelated to the runbooks (e.g., office facilities, Wi-Fi), set severity to 'OUT_OF_SCOPE', matched_runbook_id to 'NONE', confidence_score below 0.3, and needs_human_review to true.
    - Keep customer_reply_draft clear and non-technical.

    COMPANY RUNBOOKS:
    {RUNBOOKS_TEXT}

    INCOMING INCIDENT (Source: {source}):
    {cleaned_input}
    """

    response = None
    used_model = None
    last_error = None

    for model_name in FALLBACK_MODELS:
        for attempt in range(2):  # Try each model up to 2 times
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=TriageResult,
                        temperature=0.1,
                    ),
                )
                used_model = model_name
                break
            except (ServerError, ClientError) as e:
                last_error = e
                time.sleep(1.5)  # Brief backoff before retry
        if response:
            break

    if not response:
        raise last_error

    latency_ms = round((time.time() - start_time) * 1000)
    parsed = json.loads(response.text)

    return {
        "scrubbed_input": cleaned_input,
        "latency_ms": latency_ms,
        "model_used": used_model,
        "triage": parsed,
    }

@app.get("/api/samples")
def get_samples():
    with open("data/sample_incidents.json", "r", encoding="utf-8") as f:
        return json.load(f)


@app.post("/api/triage")
def triage_incident(req: IncidentRequest):
    return run_triage_pipeline(req.raw_payload, req.source)


@app.get("/api/eval-results")
def get_eval_results():
    if os.path.exists("evals/latest_report.json"):
        with open("evals/latest_report.json", "r", encoding="utf-8") as f:
            return json.load(f)
    return {"status": "Not run yet. Run python run_evals.py first."}


# Serve the Web UI
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def serve_ui():
    return FileResponse("static/index.html")