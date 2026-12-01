# RUNBOOK-01: Payment Gateway Timeout (HTTP 504)
- **Symptoms:** Checkout API returns 504 Gateway Timeout or Stripe/FPX webhook delays > 10s.
- **Root Cause:** Connection pool exhaustion on `payments-worker` in `ap-southeast-1`.
- **Resolution Steps:**
  1. Check active DB connections via `SELECT count(*) FROM pg_stat_activity;`.
  2. Restart `payments-worker` deployment with zero-downtime rollout.
  3. Replay failed webhook events from the Dead Letter Queue (DLQ).
- **Escalation:** Page Payments On-Call if error rate stays > 2% after 5 minutes.

# RUNBOOK-02: SAP ERP Inventory Sync Lag
- **Symptoms:** Stock levels in storefront lag behind SAP warehouse updates by > 30 mins.
- **Root Cause:** Expired OAuth token on the SAP middleware connector or malformed SKU IDs.
- **Resolution Steps:**
  1. Inspect `erp-sync-service` logs for `401 Unauthorized` or `INVALID_SKU`.
  2. Rotate the SAP service token in Secret Manager.
  3. Trigger manual delta sync for affected warehouse IDs.
- **Escalation:** Contact Enterprise ERP Integration Lead (do NOT restart SAP core).

# RUNBOOK-03: Customer Portal Login Loop
- **Symptoms:** Users redirected repeatedly to `/login` after SSO authentication.
- **Root Cause:** Clock skew on auth nodes or stale session cookies after domain migration.
- **Resolution Steps:**
  1. Verify NTP sync across auth containers.
  2. Instruct affected tenant admins to clear `auth_session_v2` cookies or force-invalidate tokens via Admin CLI.
- **Escalation:** Escalate to Identity & Security team if affecting > 1 enterprise tenant.