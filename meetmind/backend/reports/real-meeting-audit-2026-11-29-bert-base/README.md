# Real-meeting audit with BERT-base — 29 November 2026

Re-run of the [10 October audit](../real-meeting-audit-2026-10-10/README.md), which used the tiny 2-layer pilot model. This run uses the **selected BERT-base checkpoint** (weights `5a70014d…`, temperature calibration T = 1.228 applied), the same five AMI meetings, and the current app code.

The five meetings are the first meeting of each of five validation sessions (ES2005a, IS1005a, IS1007a, TS3006a, TS3010a), chosen without looking at results. They are a subset of the validation split, which was already used to select the model. So this is an **integration and error audit, not new independent evidence**. The held-out test result remains [`../bert-base-test-v1`](../bert-base-test-v1/README.md) (macro F1 0.527). The test split was not loaded.

## What was checked

1. **Through the app.** Each full meeting was uploaded through the real ingestion API on a temporary database and classified through the real `/classify` endpoint. All five passed the functional checks: one prediction per transcript turn, transcript text and evidence unchanged, results saved and reloaded identically, JSON export, and every possible action and every truncated input flagged for review. No commitments were created by classification.
2. **Accuracy.** The app now splits long turns into sentences, so it produced 1,730 turns for the 1,625 AMI gold dialogue acts, and the rows no longer line up one to one. Accuracy is therefore measured by running **the same in-app classifier** (same weights, context and calibration) on the gold act boundaries. Each case records this in `metrics_scope`.

## Results (1,625 gold dialogue acts)

| | Tiny pilot (10 Oct) | **BERT-base (29 Nov)** |
|---|---:|---:|
| Accuracy | 55.4% | **63.1%** |
| Macro F1 | 0.407 | **0.551** |
| Weighted F1 | 0.560 | **0.632** |
| Offer F1 (24) | 0.328 | **0.462** |
| Suggest F1 (151) | 0.410 | **0.566** |
| Elicit offer/suggestion F1 (17) | 0.256 | **0.308** |

| AMI meeting | Gold acts | App turns | Accuracy |
|---|---:|---:|---:|
| ES2005a | 140 | 145 | 66.4% |
| IS1005a | 263 | 281 | 62.4% |
| IS1007a | 348 | 363 | 58.9% |
| TS3006a | 655 | 700 | 66.0% |
| TS3010a | 219 | 241 | 60.3% |

Analysis took 109 s in total on this laptop's CPU for 1,730 turns (local observation, not a guarantee).

## Errors still worth knowing

- 599 of 1,625 labels are wrong. 142 of the wrong labels had a score of at least 0.7, and **108 were not flagged for review**. A high score or the lack of a review flag does not prove a label is right.
- Most frequent confusions: Assess → Backchannel (75), Inform → Suggest (64), Inform → Assess (33), Suggest → Inform (32), Assess → Inform (23).
- Rare action-related classes (Offer, Elicit offer/suggestion) stay weak because they have few examples. This is why BERT is only a signal for extraction: every extracted commitment is still reviewed by a person.

## Reproduce

From `meetmind/backend`, with `BERT_MODEL_PATH` set to the BERT-base checkpoint and the prepared AMI data available:

```powershell
.\.venv-nlp\Scripts\python.exe -m scripts.audit_bert_meetings --output runs/real-meeting-audit-new --data <path to data/ami-da-v1>
```

`summary.json` is the full `audit.json` from this run (aggregate metrics, per-case error lists by annotation id, no transcript text). The script now acts as a local organizer on its temporary database, because the API requires sign-in since the audit was first written.

AI-assisted (Claude Code). AMI annotations v1.6.2, CC BY 4.0.
