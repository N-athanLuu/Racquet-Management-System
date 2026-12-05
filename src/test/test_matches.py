import pytest

P1 = '200000001'
P2 = '200000002'


@pytest.fixture
def setup(make_player, make_session, make_court):
    make_player(P1, 'Ana', elo=300)
    make_player(P2, 'Ben', elo=300)
    return {'session_id': make_session(), 'court_id': make_court()}


def create_match(client, setup, player1=P1, player2=P2):
    return client.post('/api/matches', json={**setup, 'player1_id': player1, 'player2_id': player2})


def test_create_match(manager, setup):
    response = create_match(manager, setup)
    assert response.status_code == 201
    match = response.get_json()['match']
    assert match['player1_name'] == 'Ana'
    assert match['player2_name'] == 'Ben'
    assert match['court_name'] == 'Court 1'
    assert match['status'] == 'in_progress'
    assert match['winner_id'] is None
    assert match['ended_at'] is None


def test_create_match_removes_players_from_queue(manager, setup, db):
    for student_id in (P1, P2):
        db.execute('INSERT INTO queue (session_id, student_id) VALUES (%s, %s)', (setup['session_id'], student_id))
    create_match(manager, setup)
    assert db.execute('SELECT COUNT(*) AS n FROM queue').fetchone()['n'] == 0


def test_create_match_errors(manager, player, client, setup):
    assert create_match(manager, setup, P1, P1).status_code == 400
    assert create_match(manager, setup, P1, '999999999').status_code == 409
    assert create_match(manager, {**setup, 'court_id': 9999}).status_code == 409
    assert create_match(manager, {**setup, 'court_id': None}).status_code == 400
    assert manager.post('/api/matches', json=setup).status_code == 400
    assert create_match(player, setup).status_code == 403
    assert create_match(client, setup).status_code == 401


def test_list_and_get_matches_are_public(client, manager, setup, make_session):
    first = create_match(manager, setup).get_json()['match']['match_id']
    other_session = make_session('Other')
    create_match(manager, {**setup, 'session_id': other_session})
    manager.patch(f'/api/matches/{first}', json={'winner_id': P1})
    assert len(client.get('/api/matches').get_json()['matches']) == 2
    by_session = client.get(f"/api/matches?session_id={setup['session_id']}").get_json()['matches']
    assert [m['match_id'] for m in by_session] == [first]
    active = client.get('/api/matches?active=true').get_json()['matches']
    assert [m['session_id'] for m in active] == [other_session]
    assert client.get('/api/matches?session_id=abc').status_code == 400
    assert client.get(f'/api/matches/{first}').get_json()['match']['status'] == 'finished'
    assert client.get('/api/matches/9999').status_code == 404


def test_finish_match_updates_elo(manager, client, setup, db):
    match_id = create_match(manager, setup).get_json()['match']['match_id']
    response = manager.patch(f'/api/matches/{match_id}', json={'winner_id': P1})
    assert response.status_code == 200
    body = response.get_json()
    assert body['match']['status'] == 'finished'
    assert body['match']['winner_id'] == P1
    assert body['match']['ended_at'] is not None
    assert body['players'] == [
        {'student_id': P1, 'old_elo': 300, 'new_elo': 320, 'elo_change': 20},
        {'student_id': P2, 'old_elo': 300, 'new_elo': 280, 'elo_change': -20},
    ]
    players = {row['student_id']: row for row in db.execute('SELECT student_id, elo, total_games FROM players')}
    assert players[P1]['elo'] == 320
    assert players[P2]['elo'] == 280
    assert players[P1]['total_games'] == players[P2]['total_games'] == 1
    assert client.get(f'/api/players/{P1}').get_json()['player']['wins'] == 1
    history = client.get(f'/api/players/{P2}/elo').get_json()['elo_history']
    assert [(h['match_id'], h['new_elo']) for h in history] == [(match_id, 280)]


def test_loser_at_starting_elo_stays_there(manager, setup, db):
    db.execute('UPDATE players SET elo = 200 WHERE student_id = %s', (P2,))
    match_id = create_match(manager, setup).get_json()['match']['match_id']
    results = {p['student_id']: p for p in manager.patch(f'/api/matches/{match_id}', json={'winner_id': P1}).get_json()['players']}
    assert results[P2]['new_elo'] == 200
    assert results[P2]['elo_change'] == 0


def test_finish_match_errors(manager, player, setup):
    match_id = create_match(manager, setup).get_json()['match']['match_id']
    assert manager.patch(f'/api/matches/{match_id}', json={}).status_code == 400
    assert manager.patch(f'/api/matches/{match_id}', json={'winner_id': '999999999'}).status_code == 400
    assert player.patch(f'/api/matches/{match_id}', json={'winner_id': P1}).status_code == 403
    assert manager.patch('/api/matches/9999', json={'winner_id': P1}).status_code == 404
    assert manager.patch(f'/api/matches/{match_id}', json={'winner_id': P1}).status_code == 200
    assert manager.patch(f'/api/matches/{match_id}', json={'winner_id': P2}).status_code == 409


def test_delete_match(manager, player, setup):
    match_id = create_match(manager, setup).get_json()['match']['match_id']
    assert player.delete(f'/api/matches/{match_id}').status_code == 403
    assert manager.delete(f'/api/matches/{match_id}').status_code == 200
    assert manager.delete(f'/api/matches/{match_id}').status_code == 404
