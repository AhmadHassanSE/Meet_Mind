# Mid-1 report: ready-to-adapt text (29 November 2026)

Short passages for the team to adapt into the Mid-1 report in their own words. They have **not** been inserted into the report. Every figure comes from a file in this repository, named after each passage.

## BERT result against the 0.73 target (Iteration 1)

> The project set a target of macro F1 ≥ 0.73 across the 15 AMI dialogue-act classes. This target was not reached. The selected BERT-base model scored macro F1 0.529 on validation, which was used to choose it, and 0.527 on the held-out test split, evaluated once (accuracy 0.663). On the same test rows, a keyword-rule baseline scored 0.261 and TF-IDF with logistic regression 0.326. The shortfall comes mainly from rare classes: macro F1 weights all 15 classes equally, and classes such as be.neg (26 test examples) score low while frequent classes such as Inform reach F1 0.767. MeetMind therefore uses BERT only as a signal. Commitments are proposed by the local language model, grounded in exact transcript text, and approved by a person, and BERT scores are calibrated (expected calibration error 0.106 → 0.043 on test) so that uncertain labels are flagged for review.

Sources: `meetmind/backend/BERT.md` (target status), `reports/bert-base-test-v1`, `reports/bert-base-calibration-v1`.

## BERT on full meetings

> To check BERT inside the application, five complete AMI meetings were uploaded and classified through the real API. All functional checks passed. Measured on their 1,625 gold dialogue acts, BERT-base reached accuracy 63.1% and macro F1 0.551, against 55.4% and 0.407 for the earlier pilot model. These meetings belong to the validation split, so this is an integration check, not independent evidence; 108 wrong labels were not flagged for review, which is why every extracted item is still reviewed by a person.

Source: `reports/real-meeting-audit-2026-11-29-bert-base`.

## Meeting summary (scope 2.1)

> Each meeting can be summarised by the local model. The model returns key points that must cite the transcript turns they rely on. A point is discarded if it cites an unknown turn, mentions a name or number that is not in those turns, or shares too few content words with them. The short overview may only use details from the kept points. Action items are not summarised by the model; the summary page lists the commitments a person has approved. Each point links to its place in the transcript.

Source: `meetmind/backend/app/summary.py`, `tests/test_summary.py`, `frontend/scripts/smoke-summary-ui.cjs` (real model).

## Coreference for owners (Iteration 1 NLP)

> When a commitment's owner is a pronoun, MeetMind proposes a person only if exactly one person fits: for "you", someone named earlier in the turn, the next speaker who accepts, or the other participant in a two-person meeting; for "he/she/they", the only person named in the turn or the two before it. Gender is never used, because a name does not reveal a person's pronouns. Ambiguous cases stay unassigned, and every resolved owner is flagged for review. With the local 3B model, extraction rarely proposes commitments stated on someone else's behalf, so the "you" rules are the ones that matter in practice.

Source: `meetmind/backend/COMMITMENTS.md`, `tests/test_commitments.py`.

## Urdu and Roman Urdu names

> English named-entity recognition is not valid for Urdu, so names in Urdu and Roman Urdu meetings come from rules: meeting speaker names found in the text and names marked by honorifics or titles (Ali bhai, Sana sahiba, احمد صاحب, Dr. Bilal). A detected name that opens a request becomes the owner; a name later in the sentence is treated as a recipient. This is not a trained model and has not been benchmarked; every Urdu item is reviewed.

Source: `meetmind/backend/app/urdu.py`, `tests/test_languages.py`.

## Confidential meetings and 24-hour escalation (scope 4.3)

> Organizers can mark a meeting confidential. Its participants keep access, but an admin who is not part of it must record a reason to open it; access lasts one hour and is audited. Follow-up drafts that their owner has not decided within 24 hours are escalated: the meeting's organizer may then approve or reject them as well. The escalation and any approval made through it are recorded. Notification is in-app; no email is sent.

Source: `meetmind/backend/AUTH.md`, `tests/test_escalation_confidential.py`.

## Jira due dates

> The live Jira check created issue KAN-4 without a due date, because that commitment had been added by hand and the review step could not resolve "Friday". Review now resolves such deadlines from the meeting date. A follow-up check with real extraction and drafting, against a local stand-in for Jira, sent duedate 2026-12-04 for "by Friday" in a meeting on 29 November 2026.

Source: `meetmind/backend/JIRA.md`, `reports/jira-due-date-2026-11-29`.

## Still not done (state honestly)

- The team's own annotation and agreement score (WP8): the guideline and scripts exist, labels do not.
- No benchmark of Urdu extraction quality.
- No live Jira re-run with a due date (the check above used a local stand-in).
- Escalation does not send email.
