# Demo script (about 6.5 minutes)

The demo is live. Recordings are a backup only. Rehearse on the demo machine and time it: stay under 7 minutes.

## Before the demo (checklist)

- [ ] Branch checked out and tests green (363 backend tests, eight browser smoke suites).
- [ ] Ollama running with `llama3.2:latest`: `ollama list`.
- [ ] Backend on a **fresh demo database**:

  ```powershell
  $env:MEETMIND_DB='D:\FYP_MeetMind\demo\demo.db'
  $env:BERT_MODEL_PATH='D:\FYP_MeetMind\Meet_Mind\meetmind\backend\models\dialogue-bert-base-v1'
  $env:MEETMIND_SECRET_KEY='<fernet key>'
  $env:MEETMIND_GOOGLE_CLIENT_ID='…'; $env:MEETMIND_GOOGLE_CLIENT_SECRET='…'
  uv run --frozen --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000
  ```

  `calibration.json` from `reports/bert-base-calibration-v1` must be in the model folder.
- [ ] Policy file contains `allow channel jira`.
- [ ] Frontend: `npm.cmd run dev` → http://127.0.0.1:5173.
- [ ] **Ayesha** = admin and organizer (first sign-up), with Gmail (Account) and Jira (Admin → Jira) connected and *Match users by email* pressed. A Jira project is chosen for the meeting (People tab).
- [ ] **Sara** = member, signed in in a private window. Her address is an inbox the audience can see.
- [ ] Backup: `D:\FYP_MeetMind\demo\backup.db` (a completed run) and a screen recording.

### Demo transcript (paste or upload as TXT)

```
Ayesha: Okay, let's plan the release.
Sara: I will send the test report by Friday, don't worry.
Ali: We should book the demo room for Monday or Tuesday.
Ayesha: Sara, can you also update the Jira board tomorrow? It's urgent.
Sara: Sure.
Ali: Actually, cancel the budget review.
```

## Walkthrough: who says what

### 1. Problem and flow: Rana (0:00 – 0:45)
**Show:** the five-stage poster.
**Say:**
- "Meetings produce promises that get lost. MeetMind turns a meeting into commitments, then into emails and Jira tickets."
- "Models only propose. A person decides at every gate, and nothing is sent without approval of the exact text."
- "Everything runs locally: Whisper, BERT and Llama. Only approved follow-ups leave the machine."

### 2. Roles and upload: Azfaar (0:45 – 1:45)
**Show:** signed in as Ayesha, Admin page, then upload the transcript and press **Start workflow**.
**Say:**
- "Four roles: Admin oversees users and the audit log, Organizer runs meetings, the Owner approves their own items, Member is the default."
- "I upload this transcript and start the workflow. It is one LangGraph graph with saved checkpoints, so a restart does not lose progress. Watch the stage strip move."

### 3. What the models found: Sameer (1:45 – 3:00)
**Show:** BERT labels and review flags; the commitment list with evidence quotes.
**Say:**
- "BERT labels each turn with a dialogue act. On held-out data its macro F1 is 0.527. Our 0.73 target was not met, mainly because of rare classes, so BERT is only a calibrated hint."
- "Llama proposes the commitments, and every one carries the exact quote it came from."
- Point at four lines: "'Don't worry' is not treated as a cancellation. 'Monday or Tuesday' stays unresolved instead of guessing. 'Tomorrow' becomes a real date. 'Urgent' sets high priority."
- "'Sure' resolves to Sara only because exactly one person fits, and it is flagged for review."

### 4. Human review: Rana (3:00 – 4:00)
**Show:** approve Sara's report and the Jira-board item, set owner = Sara; try to approve the cancellation.
**Say:**
- "The organizer reviews every item. I approve Sara's report and link the owner account myself. The model never picks an owner."
- "The cancellation cannot be approved as a task."
- "Now I choose the follow-ups: an email, with the recipient confirmed by me, and a Jira ticket in this meeting's project. Create drafts."

### 5. Approval and delivery: Sameer (4:00 – 5:15)
**Show:** switch to Sara's window → My approvals → approve both; then the inbox and the Jira issue.
**Say:**
- "Only the owner can approve her items. The approval is bound to a hash of the exact content and the policy."
- "The workflow resumes and delivers. Here is the email in the inbox and here is the Jira issue, with the due date and assignee. Each is sent at most once, and every step is in the audit trail."

### 6. Safety check: Azfaar (5:15 – 5:45)
**Show:** edit an approved draft; the approval becomes outdated and Send is blocked.
**Say:**
- "If anyone edits the text after approval, the approval is invalidated and nothing can be sent until the owner approves again."

### 7. Status and next steps: all (5:45 – 6:30)
**Say (Rana):** "363 backend tests and eight browser smoke suites pass. Live Gmail and Jira sends were completed."
**Say (Sameer):** "Not yet done: the team-labelled extraction benchmark, Urdu extraction accuracy, and a user study."
**Say (Azfaar):** "Next in FYP-2: project model, organizational memory, risk prediction, analytics and deployment."

## If something fails live

- **Ollama slow or down:** the workflow shows "Drafting unavailable" with **Retry from this step**. Say "this is the failure handling", then continue with the backup database.
- **Gmail or Jira network issue:** delivery shows `failed` with the reason, and nothing is duplicated. Play the backup recording.

## Likely questions

- *Why not 0.73 macro F1?* 15 imbalanced classes (be.neg has 69 training examples). 0.527 on test was measured once and is close to validation (0.529), so selection did not overfit. BERT gives hints only; a person reviews every item.
- *Is confidence calibrated?* BERT probabilities are temperature-scaled on validation; test calibration error fell from 0.106 to 0.043.
- *What stops the model from sending email?* The model never sees recipients, the policy requires human approval bound to a content hash, and delivery reserves the draft and runs at most once.
- *Which code is AI-assisted?* Disclosed in Appendix B of the report and in commit trailers. Each owner explains and runs their module.
