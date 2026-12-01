# OpsTriage AI — System Architecture & Engineering Design

> **Live Demo (Singapore Region):** `https://opstriage-ai.onrender.com` *(allow ~50s cold start on free tier)*  
> **Operations & Handover Guide:** See [`RUNBOOK.md`](./RUNBOOK.md)

## 1. Executive Summary
**OpsTriage AI** is a stateless, zero-cost enterprise incident triage service designed to ingest unstructured operational tickets, redact Personally Identifiable Information (PII) prior to external LLM inference, ground resolutions against approved internal runbooks, and enforce strict schema validation with deterministic fallback routing.

* **Primary Region:** Singapore (`Southeast Asia` — Render Singapore / GCP `asia-southeast1`)
* **Inference Engine:** Google Gemini (`gemini-3.5-flash-lite` primary, multi-model fallback chain)
* **Baseline Eval Performance:** `100.0%` accuracy (`4/4` golden test cases) at `~1,263 ms` mean end-to-end latency

---

## 2. System Architecture & Data Flow

```text
+-------------------+       HTTPS / JSON        +---------------------------------------------+
|  Incident Source  | ------------------------> |           FastAPI Ingress (main.py)          |
| (Web UI / Webhook)|                           +---------------------------------------------+
+-------------------+                                                  |
                                                                       v
                                                +---------------------------------------------+
                                                |     1. Deterministic PII Scrubbing Layer    |
                                                |  Masks emails, phone numbers, and IPs into  |
                                                |  [REDACTED_*] tokens before external egress |
                                                +---------------------------------------------+
                                                                       |
                                                                       v
+-------------------+       Read-Only           +---------------------------------------------+
|  Knowledge Base   | ------------------------> |     2. Prompt & Runbook Grounding Engine    |
| (Approved Runbooks|                           |  Injects approved SOPs + strict anti-       |
|  RUNBOOK-01..03)  |                           |  hallucination system instructions          |
+-------------------+                           +---------------------------------------------+
                                                                       |
                                                                       v
                                                +---------------------------------------------+
                                                |     3. Resilient LLM Inference Router       |
                                                |  Primary: gemini-3.5-flash-lite             |
                                                |  Fallback: 2.5-flash-lite -> 3.6 -> 3.7     |
                                                |  Handles 503 UNAVAILABLE & 429 rate limits  |
                                                +---------------------------------------------+
                                                                       |
                                                                       v
                                                +---------------------------------------------+
                                                |     4. Pydantic Structured Output Gate      |
                                                |  Enforces schema, severity enum, runbook    |
                                                |  citation, & needs_human_review flag        |
                                                +---------------------------------------------+
                                                                       |
                                                                       v
                                                +---------------------------------------------+
                                                |  JSON Response + Redacted Audit Payload     |
                                                +---------------------------------------------+
```

---

## 3. Core Architectural Decisions

| Component | Design Choice | Engineering Rationale |
| :--- | :--- | :--- |
| **Pre-Egress PII Boundary** | Regex-based deterministic scrubbing (`[REDACTED_EMAIL]`, `[REDACTED_PHONE]`, `[REDACTED_IP]`) inside FastAPI before calling `google-genai` | Ensures raw customer and employee identifiers never leave the regional compute boundary to external model endpoints, supporting PDPA/GDPR compliance posture. |
| **Model Routing & Failover** | Ordered fallback list starting with `gemini-3.5-flash-lite`, stepping down on `ServerError` (`503`) or `ClientError` (`429`) with single-attempt fast failover | Benchmarked `flash-lite` vs. larger Flash variants under peak free-tier load; `flash-lite` delivers sub-1.5s latency without queue starvation while preserving automatic resilience during demand spikes. |
| **Hallucination Guardrails** | Closed-world runbook grounding + explicit `NONE` classification + `needs_human_review: true` flag | Prevents fabricated remediation steps when an incident (e.g., local office Wi-Fi failure) falls outside approved production SOPs. |
| **Structured Contract** | Pydantic `BaseModel` schema passed to Gemini `response_schema` | Guarantees deterministic JSON keys (`severity`, `category`, `matched_runbook_id`, `remediation_steps`, `needs_human_review`) for downstream ticketing webhooks (Jira/PagerDuty/ServiceNow). |
| **Stateless Containerization** | `python:3.11-slim` Docker image binding dynamically to `${PORT:-8080}` | Enables $0 scale-to-zero deployment across Render (Singapore, 512 MB RAM / 0.1 CPU) and Google Cloud Run (`asia-southeast1`) with zero external database dependencies. |

---

## 4. Security & Data Residency Controls
1. **Regional Compute Isolation:** Deployed in Singapore (`Southeast Asia`) to keep application processing, PII scrubbing, and HTTP termination within SEA data residency boundaries.
2. **Secret Management:** `GEMINI_API_KEY` is injected exclusively via runtime environment variables (`os.getenv`), excluded from source control and Docker build contexts via `.gitignore` and `.dockerignore`.
3. **Zero Persistent PII Storage:** Requests are processed strictly in memory without writing raw ticket payloads to disk or logs.

---

## 5. Automated Evaluation Harness (`run_evals.py`)
Every release is gated against a deterministic golden dataset covering:
* **True-Positive Runbook Routing:** Payment gateway `504` timeouts (`RUNBOOK-01`), SAP token expiration (`RUNBOOK-02`), and SSO authentication loops (`RUNBOOK-03`).
* **Adversarial Out-of-Scope Trap:** Non-production facility tickets (`INC-104`) verified to return `matched_runbook: NONE` and escalate to human review rather than hallucinating steps.
* **Telemetry Output:** Writes `evals/latest_report.json`, surfaced directly in the web UI health badge.