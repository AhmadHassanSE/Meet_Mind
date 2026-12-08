import json
from datetime import datetime, timedelta, timezone

import pytest

from app import main
from test_auth import CSRF, account, app_db, assign, draft, meeting_with_item, team  # noqa: F401

pytestmark = pytest.mark.real_auth


def organizer_team(team):
    """Bilal organizes (and is not an admin); Sara owns the item."""
    admin, _ = team['admin']
    bilal, bilal_user = team['bilal']
    assert admin.patch(f"/api/admin/users/{bilal_user['id']}", json={'role': 'organizer'}).status_code == 200
    meeting_id = meeting_with_item(bilal)
    assign(bilal, meeting_id, team['sara'][1]['id'])
    return meeting_id


def backdate(draft_id, hours):
    """Pretend the draft has waited ``hours`` for its owner."""
    with main.connect() as c:
        record = json.loads(c.execute('SELECT payload FROM artifacts WHERE id=?', (draft_id,)).fetchone()['payload'])
        old = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        for entry in record['history']:
            entry['at'] = old
        c.execute('UPDATE artifacts SET payload=? WHERE id=?', (json.dumps(record), draft_id))


def test_undecided_draft_escalates_to_the_organizer_after_24_hours(team):
    admin, _ = team['admin']
    sara, sara_user = team['sara']
    bilal, bilal_user = team['bilal']
    meeting_id = organizer_team(team)
    record = draft(bilal, meeting_id).json()
    # Before escalation only the owner decides.
    assert bilal.post(f"/api/artifacts/{record['id']}/review", json={'revision': 1, 'decision': 'approved'}).status_code == 403
    assert bilal.get('/api/artifacts?awaiting_me=true').json() == []
    backdate(record['id'], 23)
    assert bilal.get('/api/artifacts?awaiting_me=true').json() == []
    backdate(record['id'], 25)
    [waiting] = bilal.get('/api/artifacts?awaiting_me=true').json()
    assert waiting['id'] == record['id'] and waiting['rights']['can_decide']
    assert waiting['escalation']['owner_id'] == sara_user['id'] and waiting['escalation']['organizer_ids'] == [bilal_user['id']]
    assert waiting['history'][-1]['action'] == 'escalated_to_organizer'
    # The owner can still decide, and the escalation is audited once.
    assert [d['id'] for d in sara.get('/api/artifacts?awaiting_me=true').json()] == [record['id']]
    escalations = [a for a in admin.get('/api/admin/audit').json() if a['action'] == 'draft_escalated']
    assert len(escalations) == 1 and escalations[0]['target'] == record['id']
    approved = bilal.post(f"/api/artifacts/{record['id']}/review", json={'revision': waiting['revision'], 'decision': 'approved'}).json()
    assert approved['approval_valid'] and approved['approval']['approved_by'] == bilal_user['id']
    assert approved['approval']['approvers'][0]['via_escalation'] and not approved['approval']['admin_override']


def test_editing_restarts_the_waiting_period_and_unowned_drafts_never_escalate(team, monkeypatch):
    sara, _ = team['sara']
    bilal, _ = team['bilal']
    meeting_id = organizer_team(team)
    record = draft(bilal, meeting_id).json()
    backdate(record['id'], 30)
    escalated = bilal.get('/api/artifacts/' + record['id']).json()
    assert not escalated.get('escalation')  # reading one draft does not escalate; lists and decisions do
    escalated = bilal.get('/api/artifacts?awaiting_me=true').json()[0]
    edited = sara.patch(f"/api/artifacts/{record['id']}", json={
        'revision': escalated['revision'], 'to': escalated['to'], 'subject': 'Updated', 'body': escalated['body']}).json()
    assert 'escalation' not in edited
    assert not bilal.get('/api/artifacts/' + record['id']).json()['rights']['can_decide']
    assert bilal.get('/api/artifacts?awaiting_me=true').json() == []
    # MEETMIND_ESCALATION_HOURS=0 switches escalation off.
    backdate(record['id'], 30)
    monkeypatch.setenv('MEETMIND_ESCALATION_HOURS', '0')
    assert bilal.get('/api/artifacts?awaiting_me=true').json() == []


def test_confidential_meeting_needs_a_recorded_reason_for_admins(team):
    admin, admin_user = team['admin']
    sara, _ = team['sara']
    bilal, _ = team['bilal']
    meeting_id = organizer_team(team)
    record = draft(bilal, meeting_id).json()
    assert sara.patch(f'/api/meetings/{meeting_id}/confidential', json={'confidential': True}).status_code == 403
    marked = bilal.patch(f'/api/meetings/{meeting_id}/confidential', json={'confidential': True}).json()
    assert marked['confidential'] and marked['access']['confidential']
    # Participants keep access; the admin no longer sees it anywhere.
    assert sara.get(f'/api/meetings/{meeting_id}').status_code == 200
    assert admin.get(f'/api/meetings/{meeting_id}').status_code == 404
    assert meeting_id not in [m['id'] for m in admin.get('/api/meetings').json()]
    assert record['id'] not in [d['id'] for d in admin.get('/api/artifacts').json()]
    assert admin.get(f"/api/artifacts/{record['id']}").status_code == 404
    assert admin.get(f'/api/meetings/{meeting_id}/workflow').status_code == 404
    # The admin list still shows that it exists, so it can be reassigned or opened.
    [listed] = [m for m in admin.get('/api/admin/meetings').json() if m['id'] == meeting_id]
    assert listed['confidential'] and listed['access_until'] is None
    assert admin.post(f'/api/admin/meetings/{meeting_id}/access', json={'reason': 'short'}).status_code == 422
    assert bilal.post(f'/api/admin/meetings/{meeting_id}/access', json={'reason': 'I need to check this meeting'}).status_code == 403
    opened = admin.post(f'/api/admin/meetings/{meeting_id}/access', json={'reason': 'Investigating a complaint about this follow-up'})
    assert opened.status_code == 200
    seen = admin.get(f'/api/meetings/{meeting_id}').json()
    assert seen['access']['role'] == 'admin' and seen['access']['confidential_access_until'] == opened.json()['access_until']
    assert record['id'] in [d['id'] for d in admin.get('/api/artifacts').json()]
    actions = [(a['action'], a['target']) for a in admin.get('/api/admin/audit').json()]
    assert ('confidential_meeting_opened', meeting_id) in actions and ('meeting_marked_confidential', meeting_id) in actions
    # Access expires.
    with main.connect() as c:
        c.execute("UPDATE confidential_access SET expires_at='2000-01-01T00:00:00+00:00'")
    assert admin.get(f'/api/meetings/{meeting_id}').status_code == 404
    # Removing the flag restores normal admin visibility; a fresh flag needs a new reason.
    bilal.patch(f'/api/meetings/{meeting_id}/confidential', json={'confidential': False})
    assert admin.get(f'/api/meetings/{meeting_id}').status_code == 200
    plain = admin.post(f'/api/admin/meetings/{meeting_id}/access', json={'reason': 'Investigating a complaint again'})
    assert plain.status_code == 409


def test_admin_who_organizes_a_confidential_meeting_keeps_access(team):
    admin, _ = team['admin']
    meeting_id = meeting_with_item(admin)
    assert admin.patch(f'/api/meetings/{meeting_id}/confidential', json={'confidential': True}).status_code == 200
    assert admin.get(f'/api/meetings/{meeting_id}').json()['access']['role'] == 'organizer'
