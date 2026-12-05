import pytest

from conftest import PASSWORD, PLAYER_ID

P1 = '200000001'
P2 = '200000002'
P3 = '200000003'
P4 = '200000004'

todo = pytest.mark.xfail(strict=True, reason='Not implemented yet. Remove this marker once it passes.')


@pytest.fixture
def players(make_player):
    for student_id in (P1, P2, P3, P4):
        make_player(student_id)


def start_match(manager, session_id, court_id, player1, player2):
    return manager.post('/api/matches', json={
        'session_id': session_id, 'court_id': court_id, 'player1_id': player1, 'player2_id': player2,
    })


@todo
def test_player_can_only_wait_in_one_queue(player, make_session):
    first, second = make_session('A'), make_session('B')
    assert player.post(f'/api/sessions/{first}/queue', json={}).status_code == 201
    assert player.post(f'/api/sessions/{second}/queue', json={}).status_code == 409


@todo
def test_player_in_a_match_cannot_join_a_queue(manager, players, make_session, make_court):
    session_id = make_session()
    assert start_match(manager, session_id, make_court(), P1, P2).status_code == 201
    assert manager.post(f'/api/sessions/{session_id}/queue', json={'student_id': P1}).status_code == 409


@todo
def test_court_cannot_host_two_matches_at_once(manager, players, make_session, make_court):
    session_id, court_id = make_session(), make_court()
    assert start_match(manager, session_id, court_id, P1, P2).status_code == 201
    assert start_match(manager, session_id, court_id, P3, P4).status_code == 409


@todo
def test_player_cannot_play_two_matches_at_once(manager, players, make_session, make_court):
    session_id = make_session()
    assert start_match(manager, session_id, make_court('A'), P1, P2).status_code == 201
    assert start_match(manager, session_id, make_court('B'), P1, P3).status_code == 409


@todo
def test_ending_a_session_clears_its_queue(manager, player, make_session):
    session_id = make_session()
    player.post(f'/api/sessions/{session_id}/queue', json={})
    assert manager.patch(f'/api/sessions/{session_id}', json={'is_active': False}).status_code == 200
    assert manager.get(f'/api/sessions/{session_id}/queue').get_json()['queue'] == []


@todo
def test_player_changes_own_password(app, player):
    new_password = 'brand-new-password'
    wrong = player.patch('/api/players/me/password', json={'current_password': 'nope-nope', 'new_password': new_password})
    assert wrong.status_code == 403
    response = player.patch('/api/players/me/password', json={'current_password': PASSWORD, 'new_password': new_password})
    assert response.status_code == 200
    fresh = app.test_client()
    assert fresh.post('/api/login', json={'student_id': PLAYER_ID, 'password': PASSWORD}).status_code == 401
    assert fresh.post('/api/login', json={'student_id': PLAYER_ID, 'password': new_password}).status_code == 200
