"""Check the Jira path from real extraction to the issue payload, including the due date.

Runs on a temporary database with real accounts, real BERT/spaCy/Ollama extraction and
real Ollama ticket drafting. Only Jira itself is replaced by a local recorder, so the
exact fields MeetMind would send to Jira Cloud are captured. Nothing leaves the machine.

    python -m scripts.check_jira_due_date --output runs/jira-due-date/result.json
"""
import argparse
import json
from pathlib import Path
import tempfile

import httpx
from fastapi.testclient import TestClient

from app import main

CSRF = {'X-Requested-With': 'meetmind'}
SITE = {'base_url': 'https://meetmind-check.atlassian.net', 'email': 'admin@example.invalid',
        'api_token': 'local-check-token', 'project_key': 'MEET'}
TRANSCRIPT = ('Ayesha: Thanks everyone. Sara, can you take the client summary?\n'
              'Sara: Yes, I will send the client summary to Ayesha by Friday.\n'
              'Ayesha: Great, thanks.')


class RecordingJira:
    """Answers the few Jira Cloud calls MeetMind makes and records created issues."""
    def __init__(self):
        self.issues = []

    def __call__(self, request):
        path = request.url.path
        if path == '/rest/api/3/myself':
            return httpx.Response(200, json={'displayName': 'MeetMind check'})
        if path == '/rest/api/3/project/MEET':
            return httpx.Response(200, json={'key': 'MEET'})
        if path == '/rest/api/3/user/search':
            found = request.url.params['query'] == 'sara@example.invalid'
            return httpx.Response(200, json=[{'accountId': 'acc-sara', 'displayName': 'Sara', 'accountType': 'atlassian'}] if found else [])
        if path == '/rest/api/3/issue':
            self.issues.append(json.loads(request.content)['fields'])
            return httpx.Response(201, json={'key': f'MEET-{len(self.issues)}'})
        return httpx.Response(404, json={})


def ok(response, status=200):
    assert response.status_code == status, f'{response.request.method} {response.request.url.path}: {response.status_code} {response.text}'
    return response.json() if response.content else None


def check(output):
    recorder = RecordingJira()
    previous = main.DB_PATH, main.jira.transport
    with tempfile.TemporaryDirectory(prefix='meetmind-jira-check-') as directory:
        main.DB_PATH = Path(directory) / 'check.db'
        main.jira.transport = httpx.MockTransport(recorder)
        try:
            with TestClient(main.app, headers=CSRF) as admin, TestClient(main.app, headers=CSRF) as sara:
                ok(admin.post('/api/auth/signup', json={'email': 'ayesha@example.invalid', 'name': 'Ayesha', 'password': 'local-check-password'}), 201)
                sara_user = ok(sara.post('/api/auth/signup', json={'email': 'sara@example.invalid', 'name': 'Sara', 'password': 'local-check-password'}), 201)
                meeting = ok(admin.post('/api/meetings', json={'title': 'Client sync', 'transcript': TRANSCRIPT}), 201)
                extracted = ok(admin.post(f"/api/meetings/{meeting['id']}/extract"))
                items = extracted['actions'] + extracted.get('action_candidates', [])
                item = next(i for i in items if 'summary' in i['task'].lower())
                found = {k: item.get(k) for k in ('task', 'owner', 'deadline', 'deadline_normalized', 'priority', 'kind')}
                reviewed = ok(admin.post(f"/api/meetings/{meeting['id']}/commitments/{item['id']}/review", json={
                    'revision': item['revision'], 'task': item['task'], 'owner': 'Sara', 'deadline': item.get('deadline'),
                    'decision': 'approved', 'note': ''}))
                item = next(i for i in reviewed['actions'] if i['id'] == item['id'])
                item = next(i for i in ok(admin.put(f"/api/meetings/{meeting['id']}/commitments/{item['id']}/assignee",
                    json={'revision': item['revision'], 'user_id': sara_user['id']}))['actions'] if i['id'] == item['id'])
                ok(admin.post('/api/integrations/jira', json=SITE))
                ok(admin.post('/api/integrations/jira/sync-users'))
                draft = ok(admin.post(f"/api/meetings/{meeting['id']}/artifacts", json={
                    'commitment_id': item['id'], 'commitment_revision': item['revision'], 'channel': 'jira',
                    'idempotency_key': 'jira-due-date-check-1'}), 201)
                ok(sara.post(f"/api/artifacts/{draft['id']}/review", json={'revision': draft['revision'], 'decision': 'approved'}))
                first = ok(sara.post(f"/api/artifacts/{draft['id']}/send"))['delivery']
                second = ok(sara.post(f"/api/artifacts/{draft['id']}/send"))['delivery']
        finally:
            main.DB_PATH, main.jira.transport = previous
    [fields] = recorder.issues
    result = {
        'meeting_created_at': meeting['created_at'], 'extracted': found,
        'reviewed_deadline_normalized': item.get('deadline_normalized'),
        'draft_steps': draft.get('graph_steps'), 'draft_summary': draft['subject'], 'draft_warnings': draft.get('warnings'),
        'jira_fields_sent': {k: fields[k] for k in ('summary', 'issuetype', 'project', 'assignee', 'duedate') if k in fields},
        'first_create': {k: first.get(k) for k in ('status', 'issue_key')},
        'repeat_create': {k: second.get(k) for k in ('status', 'issue_key')}, 'issues_created': len(recorder.issues),
        'checks': {'duedate_sent': fields.get('duedate') == item.get('deadline_normalized') is not None,
                   'assignee_is_linked_owner': fields.get('assignee') == {'accountId': 'acc-sara'},
                   'created_once': len(recorder.issues) == 1 and first.get('issue_key') == second.get('issue_key')},
        'scope': 'Real accounts, extraction (BERT, spaCy, Ollama) and drafting on a temporary database; '
                 'Jira Cloud replaced by a local recorder. Not a live Jira run.'}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(result, indent=2, ensure_ascii=False))
    assert all(result['checks'].values()), result['checks']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    check(parser.parse_args().output)
