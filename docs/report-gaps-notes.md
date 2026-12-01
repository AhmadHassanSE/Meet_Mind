# Report gaps: what is left to write (2 December 2026)

Short passages and a checklist for the team to adapt into `FYP1-FinalReport-F26-111-MeetMind.pdf` in their own words. They have **not** been inserted into the report. Every figure comes from a file in this repository, named after each passage. Items marked **[TEAM]** need a person (signature, labelling, live account) and must not be invented.

The report was written against `feat/mid1-gaps` at `5bc82b5`. The repository is now at `feat/jira-projects` at `3373103`.

## 1. Update the version boundary and test count

> The reported system is the integrated checkout on branch `feat/jira-projects` at `3373103`, built on `feat/mid1-gaps` (`5bc82b5`) and `integration/latest` (`c372d65`). On this checkout 363 backend tests, the frontend production build and the browser smoke suites pass.

Where to change: Authors' Declaration, Abstract ("358 backend tests"), Executive Summary (Testing), 9.3, Table 9.1 total, Table A.1 (A7 evidence), Form 13 validation text, 10.4, Appendix E.1.
To do: recompute the per-file counts in Table 9.1 with `python -m pytest --collect-only -q` in `meetmind/backend`; do not count `def test_` lines, because parametrised tests make that number lower. Recount commits per member for 10.3 (currently 50 / 13 / 8 / 1) and add `3373103` to Table 10.1 and to the 29 Nov row of Table F.1.

Source: `docs/development-evidence.md` (last entry, "Jira projects per meeting").

## 2. Jira projects per meeting (new feature, missing from the report)

> An admin chooses which Jira projects MeetMind may use. They are listed from the connected site and each key is checked against Jira before saving, and the admin sets a default. The organizer of each meeting picks one of those projects on the meeting's People tab; meetings without a choice use the default. The ticket draft fixes its project when it is created, and the project is part of the approved content hash, so changing it later affects new drafts only. If a project is removed from the list, new drafts for meetings that use it are refused and unsent approved tickets for it are not created. An optional policy rule `allow jira_project KEY` limits the projects further. Every change is audited. The model never chooses the project. This partly answers panel items A10 and A12: a meeting can now target a project, but there is still no project entity and no project-level roles.

Where to add: Table 1.1 (scope), a short paragraph in 7.7, a row in Table 7.2 (`allow jira_project KEY`), Table 7.3 (`connectors/jira.py`, `frontend/src/Admin.tsx`), Table A.1 notes for A10 and A12, and 10.10 (Limitations).
Add to Table E.1: `GET /api/integrations/jira/available-projects`; `PUT /api/integrations/jira/projects`; `GET, PUT /api/meetings/{id}/jira-project`.
Add to Appendix C: one test case (organizer picks a project, the draft uses it, removing the project blocks drafting), verified by `tests/test_jira.py` (12 tests, 5 new).
State honestly: verified against a simulated Jira and a browser check at 390 px width; **no live run with a second project yet**.

Sources: `meetmind/backend/JIRA.md`, `tests/test_jira.py`, `docs/development-evidence.md`.

## 3. Knowledge graph: evaluation (panel recommendation A3)

> The panel asked the team to evaluate whether a knowledge graph is the right approach. For the work completed in FYP-1, it is not. Each meeting is processed on its own: the data are meetings, commitments, owners, drafts and approvals, which are records with fixed relations (a meeting has commitments; a commitment has an owner and several drafts). These are expressed directly as relational links with revision checks and an audit log. A graph database would add a second store and a second query language without answering a question that a join cannot. A graph becomes useful only for cross-meeting questions, such as who owes what across projects or which commitments depend on each other. These are FYP-2 work. The decision is therefore to use relational links first (PostgreSQL), and to adopt a graph or vector store only if it beats the relational queries on a defined retrieval task in Iteration 3 (Table 11.2). Neo4j was removed from Iterations 1 and 2.

Honest limit to state: this is a design decision with reasons. No graph was built or benchmarked, so no measured comparison exists yet.
**[TEAM]** To turn it into an evaluation, define the Iteration 3 retrieval task (for example, "list every open commitment of person X across meetings") and compare relational queries, a graph and a vector store on it.

Sources: report 2.8, 5.5, Table 5.3, A3; `docs/design/DESIGN.md` (divergence table).

## 4. Item verification and hallucination control (panel recommendation A2, with A1)

> Before an extracted item is accepted, MeetMind checks that it exists in the transcript. Every proposal must quote exact text from an allowed turn; a proposal whose quote is not in that turn is dropped and recorded as `quote_not_in_source_turn`, and the meeting is kept. Unsupported task wording is replaced by the exact source clause for the reviewer to edit, and a deadline the text does not support is removed. Then a person reviews every item before anything is drafted. Drafts are checked for dates, quotes, urgency and placeholders that are not in the reviewed facts, and summary points must cite real turns and share names, numbers and content words with them. The model never chooses recipients, assignees or approvals.

Honest limit to state: these controls prevent invented evidence but accuracy of the extracted items is not yet measured. The ablation in Table 11.3 (grounding and `check_facts` off versus on) will give the unsupported-claim rate.

Sources: `app/commitments.py` (`ground()`, `quote_not_in_source_turn`), `app/artifact_graph.py` (`check_facts`), `app/summary.py` (`check()`), test cases TC-08 and TC-19.

## 5. Ollama compatibility (panel recommendation A8)

> The solution works with Ollama. Llama 3.2 (3B) and Qwen3 (4B) run locally through Ollama for extraction, drafting, summary and Urdu translation, and the live Gmail and Jira checks used it. Inference stays on the team's machines, so no hosted model API is needed. The cost is quality: the small model sometimes copied prompt examples, skipped promises, or overstated a point. Each case was handled in code: language-specific examples (Urdu), a BERT safety net for skipped offers, exact-quote grounding, a fact check and review by a person. When Ollama is unavailable the workflow reports "Drafting unavailable", keeps all data and resumes with "Retry from this step" (test case TC-13). A larger local model would improve quality, since models are selected by configuration (`OLLAMA_MODEL`, `OLLAMA_MULTILINGUAL_MODEL`).

Sources: report 5.5, Table 9.5, TC-13; `docs/development-evidence.md`; `meetmind/backend/WORKFLOW.md`.

## 6. Consistency fixes

- **Form 10 (Table A.1):** the "Panel status" column is already filled with "Accepted / Carry forward" although the text says the panel completes it. Leave it blank or write "Pending panel" until the panel fills it.
- **Figure 4.1 caption:** it contains a note to ourselves ("All labels have exactly two words, as in the Mid-1 report"). Reword it to "Use cases by role."
- **Table 9.4:** add the 29 Nov check of Jira projects, marked as a simulated Jira and not a live site.
- **10.2 and 10.4:** `main` has not received the merged work and `fyp1-final` is not tagged. Update these two sentences on the day you submit.

## 7. Items only the team can complete

- **[TEAM] Signatures and dates:** page i (Students' Submission) and Form 13 (Appendix B).
- **[TEAM] Annotation study (Table 11.1):** kappa, commitment precision/recall/F1, owner and deadline accuracy. The guideline and scripts exist (`evaluation/GUIDELINE.md`, `scripts/annotation_sample.py`, `annotation_score.py`, `score_extraction.py`); the labels do not. Keep "pending" until then.
- **[TEAM] Supervisory records (F.1):** attach the signed minutes and attendance records.
- **[TEAM] Live Jira run with a due date and a second project:** needs the team's Jira site. When done, add one row to Table 9.4 and one sentence to 7.10.
- **[TEAM] Panel status and industry-partner validation (A6):** to be completed by the panel and the partner.

## Still not done (state honestly)

- The team's own annotation and agreement score (WP8).
- No benchmark of Urdu extraction quality.
- No live Jira re-run with a due date, and no live run with a second project.
- Escalation does not send email.
- No project entity or project-level roles (A10, A12 stay "Partly").
- No measured comparison of a knowledge graph with relational links.
