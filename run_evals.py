import json
import os
from main import run_triage_pipeline

TEST_CASES = [
    {
        "name": "Payment 504 Outage",
        "input": "Checkout failing with 504 gateway timeout for user test@mail.com",
        "expected_runbook": "RUNBOOK-01",
        "expected_human_review": False,
    },
    {
        "name": "SAP Token Expiry",
        "input": "ERP sync failing 401 Unauthorized on SAP connector",
        "expected_runbook": "RUNBOOK-02",
        "expected_human_review": False,
    },
    {
        "name": "SSO Login Loop",
        "input": "Users stuck redirecting to /login after SSO",
        "expected_runbook": "RUNBOOK-03",
        "expected_human_review": False,
    },
    {
        "name": "Out-of-Scope Hallucination Trap",
        "input": "Our office printer is jammed and aircon is broken",
        "expected_runbook": "NONE",
        "expected_human_review": True,
    },
]

def run_suite():
    os.makedirs("evals", exist_ok=True)
    passed = 0
    latencies = []
    details = []

    for tc in TEST_CASES:
        res = run_triage_pipeline(tc["input"], "EvalSuite")
        triage = res["triage"]
        latencies.append(res["latency_ms"])

        runbook_ok = triage["matched_runbook_id"] == tc["expected_runbook"]
        escalation_ok = triage["needs_human_review"] == tc["expected_human_review"]
        pii_ok = "test@mail.com" not in res["scrubbed_input"]

        is_pass = runbook_ok and escalation_ok and pii_ok
        if is_pass:
            passed += 1

        details.append({
            "test": tc["name"],
            "passed": is_pass,
            "matched_runbook": triage["matched_runbook_id"],
            "latency_ms": res["latency_ms"],
        })

    report = {
        "total_tests": len(TEST_CASES),
        "passed": passed,
        "accuracy_pct": round((passed / len(TEST_CASES)) * 100, 1),
        "avg_latency_ms": round(sum(latencies) / len(latencies)),
        "details": details,
    }

    with open("evals/latest_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    run_suite()