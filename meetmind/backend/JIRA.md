# Jira tickets

An approved commitment can become a **Jira Cloud task**. It follows the same path as email: draft, approval of the exact content, then execution exactly once.

## How it works

1. **An admin connects the site** under **Admin → Jira** with:
   - the site address (`https://<team>.atlassian.net`);
   - an Atlassian account email;
   - an **API token**;
   - the default **project key**.

   MeetMind checks the token (`/rest/api/3/myself`) and the project before saving. The token is encrypted at rest and never returned.
   Then, under **Projects organizers can use → Change projects**, the admin ticks the Jira projects MeetMind may use (listed from the site) and picks the default. Each key is checked against Jira before saving.
2. **The organizer picks the meeting's project.** On the meeting's **People** tab, the organizer chooses one of the admin's projects. Meetings without a choice use the default. Other people see the choice but cannot change it. Every change is audited (`jira_projects_updated`, `meeting_jira_project_set`).
3. **Match users by email.** Each active MeetMind user is mapped to the Jira account with the same email, but only when exactly one account matches. Unmatched users stay unassigned. A person can re-run the match at any time.
4. **Draft a ticket**, either from a follow-up in the meeting workflow (tick *Jira ticket*) or from **Follow-up drafts** (choose *Jira ticket*).
   - Ollama writes the summary and description (`draft_ticket → validate_ticket` LangGraph nodes).
   - **The project and the assignee are fixed when the draft is created.** The project is the meeting's project (or the default); the assignee is the Jira account of the item's human-linked owner. People choose both; the model never does.
   - These fields are part of the approved content hash, so changing the owner invalidates the draft. Changing the meeting's project applies to new drafts only.
   - If the meeting's project was removed from the admin's list, drafting is refused until the organizer picks another project.
5. **Approval** follows the policy. The policy must contain `allow channel jira`, otherwise approval is blocked. An optional `allow jira_project KEY` rule (one per project) further limits which projects tickets may use. The approver is normally the item owner.
6. **Execution** happens from the workflow or with **Create issue now**:
   - MeetMind creates the issue (`POST /rest/api/3/issue`, issue type *Task*, description in Atlassian Document Format) and stores the issue key and link.
   - A repeated request returns the same issue; no second issue is created.
   - Temporary errors (429 and 5xx) are retried up to 3 times. Other errors are reported with Jira's message.
   - If the site changed, or the draft's project is no longer in the admin's list, nothing is created and the draft must be re-drafted.

## API

| Route | Who |
|---|---|
| `GET /api/integrations/jira` | Signed-in users (status and user mapping; no secrets) |
| `POST /api/integrations/jira` | Admin: `{base_url, email, api_token, project_key}` (the default project) |
| `GET /api/integrations/jira/available-projects` | Admin: every project the connected account can see |
| `PUT /api/integrations/jira/projects` | Admin: `{project_keys: [...], default_key}` |
| `GET /api/meetings/{id}/jira-project` | Anyone who can view the meeting: choice, project in use, options |
| `PUT /api/meetings/{id}/jira-project` | Meeting organizer: `{project_key}` from the admin's list, or `null` for the default |
| `POST /api/integrations/jira/sync-users` | Admin |
| `DELETE /api/integrations/jira` | Admin |
| `POST /api/meetings/{id}/artifacts` with `"channel": "jira"` | Meeting organizer or item owner |

## Setup for a live check

1. Create a free Jira Cloud site and a project (for example key `MEET`).
2. Create an API token at <https://id.atlassian.com/manage-profile/security/api-tokens>.
3. Add `allow channel jira` to `policies/followup.policy`.
4. Connect under **Admin → Jira**, then press **Match users by email**.

## Tests

`tests/test_jira.py` simulates Jira Cloud. It covers:
- admin-only connection, site validation and a wrong token or project;
- the encrypted token;
- mapping users only when exactly one account matches;
- a ticket requiring a connected site and having no email recipients;
- an owner-approved ticket created once with the linked assignee and the right description format;
- the policy channel rule;
- a refused issue and a site that changed after approval;
- a Jira follow-up through the meeting workflow.

## Live check (27 November 2026)

Run against the team's Jira Cloud site (team-managed project, key `KAN`) with the backend on `127.0.0.1:8000`, local Ollama `llama3.2:latest` and the default policy (`allow channel jira`).

- **Connect:** `/rest/api/3/myself` and the project check passed. The stored secret does not contain the token in plain text.
- **Match users by email:** the MeetMind account with the same email as the Atlassian account was mapped to its Jira account.
- **Ticket:** a meeting commitment was approved and linked to that owner. A Jira draft was generated by Ollama, approved by the owner, and created as `KAN-4`.
- **Checked in Jira:** the issue is a *Task* in *To Do*, assigned to the owner, and its summary and description match the approved draft.
- **Exactly once:** a second "create" returned the same `KAN-4`, and a JQL search found only one matching issue.

Limits of this check:
- The commitment was added directly, because extraction needs the BERT checkpoint, which is not stored in Git. Without extraction there was no meeting reference date, so "Friday" was not resolved and the issue has no due date. In the normal path (extraction, or a reviewer entering a date) `duedate` is sent. The project's *Task* create screen includes `duedate` and `assignee`.
- A user is only matched when their MeetMind email is the same as their Atlassian email. Users with different emails stay unassigned.

## Due date from extraction (29 November 2026)

The live check above had no due date because the commitment was added by hand. Two follow-ups:

- **Fix.** Review used to resolve a deadline only for items that came from extraction. An item added by hand now uses the meeting's own date as its reference, so "by Friday" is resolved when it is reviewed. If the meeting has no date, the deadline stays unresolved, as before. Tests: `test_review.py` (item without extraction) and `test_jira.py` (the reviewed date becomes `duedate`).
- **Check with real extraction** (`python -m scripts.check_jira_due_date --output …`): real accounts, real BERT, spaCy and Ollama extraction and Ollama ticket drafting on a temporary database. Jira Cloud was replaced by a local recorder, so this is **not a live Jira run**. Result in `reports/jira-due-date-2026-11-29/result.json`. "Sara: Yes, I will send the client summary to Ayesha by Friday." in a meeting on Sunday 29 November 2026 was extracted with deadline "by Friday" → `2026-12-04`. After the owner approved the draft, the issue sent to Jira had `duedate: 2026-12-04`, the linked owner as assignee and the summary "Send client summary to Ayesha". A repeated create returned the same `MEET-1`.

To confirm on the real site, repeat the live check with an extracted commitment: upload a short transcript with a dated promise, run extraction, approve and link the owner, then draft, approve and create the Jira ticket. The issue should show the due date.
