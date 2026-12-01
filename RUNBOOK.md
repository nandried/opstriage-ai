# OpsTriage AI — Production Operations & Handover Runbook

## 1. Service Overview & Endpoints
* **Service Name:** `opstriage-ai`
* **Repository:** `github.com/nandried/opstriage-ai`
* **Production Host:** Render Web Service (`Singapore` region, Hobby Workspace / Free Instance: 0.1 CPU, 512 MB RAM, 750 free instance-hours/month, 5 GB bandwidth/month)
* **Runtime Stack:** Python 3.11, FastAPI, Uvicorn, Google GenAI SDK (`google-genai`)

### Key Routes
| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/` | Serves the interactive triage dashboard and latest evaluation metrics badge |
| `POST` | `/triage` | Accepts raw incident text, scrubs PII, runs LLM triage, and returns structured JSON |
| `GET` | `/docs` | Interactive OpenAPI / Swagger specification for webhook integration testing |

---

## 2. Deployment & Configuration

### Required Environment Variables
| Variable | Required | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | **Yes** | Google AI Studio API key (`AIzaSy...`). **Must be stored without surrounding quotation marks or trailing whitespace.** |
| `PORT` | Auto-injected | Listening port set automatically by Render (`10000`) or Cloud Run (`8080`). Defaults to `8080` locally. |

### Local Development Setup
```bash
# 1. Activate virtual environment
source .venv_opstriage/Scripts/activate      # Git Bash (Windows)
# .\.venv_opstriage\Scripts\Activate.ps1    # PowerShell (Windows)

# 2. Verify environment file (.env must contain GEMINI_API_KEY=AIzaSy...)
python run_evals.py

# 3. Start local server
python -m uvicorn main:app --reload
```

### Standard Production Release Workflow
Render is connected directly to `main` on GitHub:
1. Update runbooks or logic locally.
2. Run `python run_evals.py` and confirm `accuracy_pct == 100.0` in `evals/latest_report.json`.
3. Commit and push to `main`:
   ```bash
   git add .
   git commit -m "chore: update triage rules and refresh eval report"
   git push origin main
   ```
4. Render automatically builds the updated `Dockerfile` and rolls out the new container in Singapore.

---

## 3. Incident Response & Troubleshooting Playbook

### Issue 1: `400 INVALID_ARGUMENT — API_KEY_INVALID`
* **Symptom:** Triage requests fail immediately with HTTP 500/400 citing `API key not valid`.
* **Root Cause:** `GEMINI_API_KEY` in the cloud dashboard contains literal quotation marks (`"AIza..."`), trailing spaces, or was revoked.
* **Resolution:**
  1. Open **Render Dashboard → `opstriage-ai` → Environment**.
  2. Edit `GEMINI_API_KEY` and paste the raw key string with **no quotes or spaces**.
  3. Click **Save → Save and deploy** (restarts existing image in ~15 seconds without rebuilding).

### Issue 2: `503 UNAVAILABLE` or `429 RESOURCE_EXHAUSTED` Latency Spikes
* **Symptom:** Primary Gemini model experiences transient free-tier demand spikes or per-minute quota limits.
* **Automated Mitigation:** `run_triage_pipeline` automatically catches `ServerError` (`503`) and `ClientError` (`429`) and fails over across `FALLBACK_MODELS` (`gemini-3.5-flash-lite` → `gemini-2.5-flash-lite` → `gemini-3.6-flash` → `gemini-3.7-flash`).
* **Manual Action (if all models are saturated):**
  1. Run a 2-second probe to identify the lowest-latency model:
     ```bash
     python -c "from dotenv import load_dotenv; from google import genai; load_dotenv(); c = genai.Client(); print(c.models.generate_content(model='gemini-2.5-flash-lite', contents='OK').text)"
     ```
  2. Reorder `FALLBACK_MODELS` in `main.py` to place the healthy model first and push to `main`.

### Issue 3: Initial Request Takes 45–60 Seconds (Cold Start)
* **Symptom:** First HTTP request after >15 minutes of inactivity hangs for ~60 seconds before returning the dashboard.
* **Root Cause:** Render's $0 Free instance automatically spins down idle containers after 15 minutes of zero inbound traffic and takes ~1 minute to spin back up.
* **Resolution:** Expected behavior on the zero-cost tier. Send one warm-up `GET /` request 2 minutes prior to live demos or stakeholder walkthroughs.

### Issue 4: Adding a New Approved Runbook
1. Add the new SOP entry (e.g., `RUNBOOK-04`) to the runbook registry in `main.py`.
2. Add a corresponding test case to `run_evals.py` (plus a negative boundary check if needed).
3. Run `python run_evals.py` to verify `100.0%` pass rate and update `evals/latest_report.json`.
4. Push changes to `main`.