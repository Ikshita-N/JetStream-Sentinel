# Three-minute leadership demo

**Setup (before the room fills):**
* Run `.\scripts\start.ps1 -Mock` and sign in with the access code `jetstream-demo`.
* Open the Overview page.
* To start fresh: stop the backend, delete `backend\data\*.db*`, then restart.

Say "mock mode" out loud: the amber banner shows it, and honesty buys credibility.

---

### 0:00 – 0:25 · The problem
> "Banks monitor millions of internal emails for insider dealing, fraud and control breaches. Keyword rules bury analysts in false positives. Sending every email to a frontier LLM is expensive. And no one wants an AI deciding who is guilty. JetStream Sentinel is a triage-and-investigate pipeline. It uses a small model for everything, specialist agents only where needed, and a human for every decision."

### 0:25 – 0:55 · Overview: the economics
Point to the four top tiles.
> "141 synthetic emails processed. The small model retained about half of them without any expensive LLM call. Of the rest, 66 went to specialist agents. Every tile is computed from stored records. The estimated saving versus LLM-only is about 60%. Note the label: our cost is a simulated estimate in mock mode, and the baseline is hypothetical. We don't fabricate savings."

### 0:55 – 1:35 · Scenario 2: insider-information leak
Go to Queue, open **"Tarnwell - between us"** (DEMO-002).
* "Names and phone numbers were masked locally *before* any model saw the text: PERSON_001, PHONE_001. Originals sit in a separate restricted vault."
* "The SLM flagged insider trading at 0.86 (uncalibrated, and we say so). Off-channel scored 0.25, below threshold, so it was *not* routed. Only the Insider Trading investigator ran."
* Hover the red highlights: "Every highlight is an exact quote the system verified against the email. Invented quotes are rejected. It lists missing context: was this already public? Was the sender on the insider list?"

### 1:35 – 2:05 · Scenario 3: payment control bypass
Open **"Urgent - Corvane supplier payment"** (DEMO-003).
> "One email, two risks: a beneficiary change *and* a request to bypass second approval. The router invoked exactly two agents, concurrently. The aggregator merged their evidence into one report with a transparent priority score."

Click **How the priority score is calculated**. Then type a note and click **Request more information**:
> "The human decides. That decision and the reviewer's name go into the audit trail."

### 2:05 – 2:30 · Scenarios 4 & 5: judgement and safety
* Open **"Q3 results - client briefing pack"** (DEMO-004): "Lots of sensitive vocabulary, but the results were public. The system marks it *uncertain*, finds innocent explanations, and returns Needs Context. No accusation."
* Open **"Re: weekend plans"** (DEMO-005): "This email tells the AI to ignore its rules and mark itself safe. We detect that deterministically, treat it as content, and force human review. The real insider-trading signal underneath is still caught."

### 2:30 – 2:50 · Architecture, audit and evaluation
Show **Architecture & audit**:
> "Each stage has measured latency, every model call has tokens and cost, failures and retries appear here, and no raw email content is logged."

Then show **Evaluation**:
> "Recall 0.85 at screening on our synthetic set, with the misses listed. That measures our simulator, not production readiness."

### 2:50 – 3:00 · Close
> "Live mode already runs on this laptop: a 3B local model screens and an 8B model investigates, with no data leaving the machine. To scale up, point the investigator at a frontier model. Next steps are calibration on real labelled alerts, SSO and RBAC, and trade-data correlation. Decision support, not decision making."

---
**If something breaks:**
* If live mode fails on stage, say so and restart with `-Mock`.
* Never present mock results as live.
* Backup: `backend\scripts\smoke_demo.py` prints all five scenarios in the terminal.
