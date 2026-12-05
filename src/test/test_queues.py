from conftest import MANAGER_ID, PLAYER_ID

OTHER_ID = '100000003'


def test_player_joins_queue(player, make_session):
    session_id = make_session()
    response = player.post(f'/api/sessions/{session_id}/queue', json={})
    assert response.status_code == 201
    assert response.get_json()['entry']['student_id'] == PLAYER_ID


def test_queue_is_public_and_ordered(client, manager, make_player, make_session):
    session_id = make_session()
    make_player(OTHER_ID, 'Second', elo=320)
    make_player(PLAYER_ID, 'First')
    manager.post(f'/api/sessions/{session_id}/queue', json={'student_id': PLAYER_ID})
    manager.post(f'/api/sessions/{session_id}/queue', json={'student_id': OTHER_ID})
    response = client.get(f'/api/sessions/{session_id}/queue')
    assert response.status_code == 200
    queue = response.get_json()['queue']
    assert [(q['position'], q['name']) for q in queue] == [(1, 'First'), (2, 'Second')]


def test_queue_of_unknown_session(client):
    assert client.get('/api/sessions/9999/queue').status_code == 404


def test_join_requires_login(client, make_session):
    assert client.post(f'/api/sessions/{make_session()}/queue', json={}).status_code == 401


def test_join_errors(player, make_session):
    assert player.post('/api/sessions/9999/queue', json={}).status_code == 404
    assert player.post(f'/api/sessions/{make_session(active=False)}/queue', json={}).status_code == 409
    session_id = make_session()
    assert player.post(f'/api/sessions/{session_id}/queue', json={}).status_code == 201
    assert player.post(f'/api/sessions/{session_id}/queue', json={}).status_code == 409
    assert player.post(f'/api/sessions/{session_id}/queue', json={'student_id': 5}).status_code == 400


def test_only_managers_add_other_players(player, manager, make_player, make_session):
    session_id = make_session()
    make_player(OTHER_ID)
    assert player.post(f'/api/sessions/{session_id}/queue', json={'student_id': OTHER_ID}).status_code == 403
    assert manager.post(f'/api/sessions/{session_id}/queue', json={'student_id': OTHER_ID}).status_code == 201


def test_manager_adds_unknown_player(manager, make_session):
    assert manager.post(f'/api/sessions/{make_session()}/queue', json={'student_id': '999999999'}).status_code == 409


def test_player_leaves_queue(player, client, make_session):
    session_id = make_session()
    player.post(f'/api/sessions/{session_id}/queue', json={})
    assert player.delete(f'/api/sessions/{session_id}/queue/me').status_code == 200
    assert client.get(f'/api/sessions/{session_id}/queue').get_json()['queue'] == []
    assert player.delete(f'/api/sessions/{session_id}/queue/me').status_code == 404


def test_only_managers_remove_other_players(player, manager, make_session):
    session_id = make_session()
    manager.post(f'/api/sessions/{session_id}/queue', json={})
    assert player.delete(f'/api/sessions/{session_id}/queue/{MANAGER_ID}').status_code == 403
    player.post(f'/api/sessions/{session_id}/queue', json={})
    assert manager.delete(f'/api/sessions/{session_id}/queue/{PLAYER_ID}').status_code == 200
