import pytest
from fastapi.testclient import TestClient

from app import main, summary

TRANSCRIPT = ('Sara: The client wants the launch moved to March.\n'
              'Ali: Then we need 3 more testers for the beta.\n'
              'Sara: Agreed, the budget allows it.\n'
              'Ali: I will send the report by Friday.')


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB_PATH', tmp_path / 'summary.db')
    return TestClient(main.app)


def fake_model(points, overview, calls=None):
    async def ask(client, url, model, system, payload, schema):
        if calls is not None:
            calls.append((schema.__name__, payload))
        if schema is summary.Points:
            return summary.Points.model_validate({'points': points})
        return summary.Overview.model_validate({'overview': overview})
    return ask


def test_summary_keeps_only_points_supported_by_their_cited_turns(client, monkeypatch):
    meeting = client.post('/api/meetings', json={'title': 'Launch', 'transcript': TRANSCRIPT}).json()
    calls = []
    monkeypatch.setattr(summary, 'ask', fake_model([
        {'text': 'The client wants the launch moved to March.', 'source_ids': [1]},
        {'text': 'Three more testers are needed for the beta; the budget allows it.', 'source_ids': [2, 3]},
        {'text': 'Ali needs 5 more testers for the beta.', 'source_ids': [2]},            # wrong number
        {'text': 'Omar approved the launch move.', 'source_ids': [1]},                     # invented name
        {'text': 'There was a review of marketing spending.', 'source_ids': [3]},          # not in the turn
        {'text': 'The launch moves to March.', 'source_ids': [99]},                        # unknown turn
    ], 'The client asked to move the launch to March, so the team needs more beta testers.', calls), raising=True)
    result = client.post(f"/api/meetings/{meeting['id']}/summary")
    assert result.status_code == 200, result.text
    saved = result.json()['summary']
    assert [p['source_ids'] for p in saved['points']] == [[1], [2, 3]]
    assert {d['reason'] for d in saved['dropped']} == {'number_not_in_cited_turns', 'name_not_in_cited_turns',
                                                        'not_supported_by_cited_turns', 'cites_turn_outside_this_part'}
    assert saved['overview'].startswith('The client asked') and 'some_points_dropped' in saved['warnings']
    # Persisted, and the overview only saw the kept points.
    assert client.get(f"/api/meetings/{meeting['id']}").json()['summary'] == saved
    assert calls[-1] == ('Overview', [p['text'] for p in saved['points']])


def test_overview_with_unsupported_detail_is_removed(client, monkeypatch):
    meeting = client.post('/api/meetings', json={'title': 'Launch', 'transcript': TRANSCRIPT}).json()
    monkeypatch.setattr(summary, 'ask', fake_model([{'text': 'The client wants the launch moved to March.', 'source_ids': [1]}],
                                                   'The client, led by Omar, moved the launch to 14 March.'))
    saved = client.post(f"/api/meetings/{meeting['id']}/summary").json()['summary']
    assert saved['overview'] is None and 'overview_removed_unsupported_detail' in saved['warnings']
    assert len(saved['points']) == 1


def test_nothing_is_saved_when_no_point_is_grounded_or_the_model_is_down(client, monkeypatch):
    meeting = client.post('/api/meetings', json={'title': 'Launch', 'transcript': TRANSCRIPT}).json()
    monkeypatch.setattr(summary, 'ask', fake_model([{'text': 'Quarterly revenue doubled.', 'source_ids': [1]}], 'x' * 20))
    assert client.post(f"/api/meetings/{meeting['id']}/summary").status_code == 502

    async def down(*args):
        import httpx
        raise httpx.ConnectError('offline')
    monkeypatch.setattr(summary, 'ask', down)
    assert client.post(f"/api/meetings/{meeting['id']}/summary").status_code == 503
    assert 'summary' not in client.get(f"/api/meetings/{meeting['id']}").json()


def test_urdu_meeting_is_summarised_from_its_stored_translation(client, monkeypatch):
    meeting = client.post('/api/meetings', json={'title': 'Urdu', 'input_language': 'roman-ur',
                                                 'transcript': 'Sara: Launch March tak move karna hai.'}).json()
    stored = main.get_meeting(meeting['id'])
    stored['dialogue_analysis'] = {'predictions': [], 'language_processing': {'translations': [
        {'source_id': 1, 'english': 'The launch has to move to March.'}]}}
    main.save(stored)
    calls = []
    monkeypatch.setattr(summary, 'ask', fake_model([{'text': 'The launch has to move to March.', 'source_ids': [1]}],
                                                   'The launch has to move to March.', calls))
    saved = client.post(f"/api/meetings/{meeting['id']}/summary").json()['summary']
    assert calls[0][1][0]['text'] == 'The launch has to move to March.'
    assert 'summarised_from_machine_translation' in saved['warnings']
