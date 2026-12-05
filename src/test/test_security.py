from urllib.parse import quote

import pytest

from conftest import MANAGER_ID, PASSWORD, PLAYER_ID

OTHER_ID = '100000009'

MANAGER_ONLY = [
    ('post', '/api/sessions', {'title': 'X', 'start_time': '18:00', 'end_time': '19:00'}),
    ('patch', '/api/sessions/1', {'title': 'X'}),
    ('delete', '/api/sessions/1', None),
    ('post', '/api/courts', {'court_name': 'X'}),
    ('patch', '/api/courts/1', {'court_name': 'X'}),
    ('delete', '/api/courts/1', None),
    ('post', '/api/matches', {'session_id': 1, 'court_id': 1, 'player1_id': PLAYER_ID, 'player2_id': OTHER_ID}),
    ('patch', '/api/matches/1', {'winner_id': PLAYER_ID}),
    ('delete', '/api/matches/1', None),
    ('delete', f'/api/players/{OTHER_ID}', None),
    ('patch', f'/api/players/{OTHER_ID}', {'name': 'X'}),
    ('post', '/api/sessions/1/queue', {'student_id': OTHER_ID}),
    ('delete', f'/api/sessions/1/queue/{OTHER_ID}', None),
]

PUBLIC_READS = [
    '/api/players',
    f'/api/players/{PLAYER_ID}',
    f'/api/players/{PLAYER_ID}/elo',
    '/api/leaderboard',
    '/api/sessions',
    '/api/courts',
    '/api/matches',
]


def send(client, method, url, body):
    return getattr(client, method)(url, json=body) if body is not None else getattr(client, method)(url)


@pytest.mark.parametrize('method, url, body', MANAGER_ONLY)
def test_anonymous_users_cannot_write(client, method, url, body):
    assert send(client, method, url, body).status_code == 401


@pytest.mark.parametrize('method, url, body', MANAGER_ONLY)
def test_regular_players_cannot_do_manager_actions(player, method, url, body):
    assert send(player, method, url, body).status_code == 403


@pytest.mark.parametrize('url', PUBLIC_READS)
def test_reads_are_public(client, make_player, url):
    make_player(PLAYER_ID)
    assert client.get(url).status_code == 200


def test_forbidden_delete_changes_nothing(player, make_player, db):
    make_player(OTHER_ID)
    player.delete(f'/api/players/{OTHER_ID}')
    assert db.execute('SELECT 1 FROM players WHERE student_id = %s', (OTHER_ID,)).fetchone() is not None


def test_player_cannot_promote_themselves(player, db):
    assert player.patch(f'/api/players/{PLAYER_ID}', json={'is_manager': True}).status_code == 400
    assert player.patch(f'/api/players/{PLAYER_ID}', json={'name': 'Me', 'is_manager': True}).status_code == 200
    assert db.execute('SELECT is_manager FROM players WHERE student_id = %s', (PLAYER_ID,)).fetchone()['is_manager'] is False
    assert player.post('/api/courts', json={'court_name': 'X'}).status_code == 403


def test_demoted_manager_loses_access_immediately(manager, db):
    assert manager.post('/api/courts', json={'court_name': 'A'}).status_code == 201
    db.execute('UPDATE players SET is_manager = FALSE WHERE student_id = %s', (MANAGER_ID,))
    assert manager.post('/api/courts', json={'court_name': 'B'}).status_code == 403


def test_deleted_player_session_stops_working(player, db):
    db.execute('DELETE FROM players WHERE student_id = %s', (PLAYER_ID,))
    assert player.get('/api/session').status_code == 401


def test_tampered_session_cookie_is_rejected(client, make_player):
    make_player(PLAYER_ID)
    client.set_cookie('session', 'eyJzdHVkZW50X2lkIjoiMTAwMDAwMDAyIn0.forged.signature')
    assert client.get('/api/session').status_code == 401
    assert client.post('/api/sessions/1/queue', json={}).status_code == 401


def test_session_cookie_flags(client, make_player):
    make_player(PLAYER_ID)
    response = client.post('/api/login', json={'student_id': PLAYER_ID, 'password': PASSWORD})
    cookie = next(h for h in response.headers.getlist('Set-Cookie') if h.startswith('session='))
    assert 'HttpOnly' in cookie
    assert 'SameSite=Strict' in cookie


def test_password_hash_is_never_returned(client, manager, make_player):
    make_player(PLAYER_ID)
    responses = [client.get(url) for url in PUBLIC_READS]
    responses += [manager.get('/api/session'), manager.get('/api/players/me')]
    responses.append(manager.patch(f'/api/players/{PLAYER_ID}', json={'name': 'X'}))
    responses.append(client.post('/api/login', json={'student_id': PLAYER_ID, 'password': PASSWORD}))
    for response in responses:
        text = response.get_data(as_text=True)
        assert '"password"' not in text
        assert 'scrypt:' not in text and 'pbkdf2:' not in text


def test_login_does_not_reveal_which_student_ids_exist(client, make_player):
    make_player(PLAYER_ID)
    wrong_password = client.post('/api/login', json={'student_id': PLAYER_ID, 'password': 'wrong-password'})
    unknown_student = client.post('/api/login', json={'student_id': '999999999', 'password': 'wrong-password'})
    assert wrong_password.status_code == unknown_student.status_code == 401
    assert wrong_password.get_json() == unknown_student.get_json()


def test_rate_limit_is_per_ip(client, make_player):
    make_player(PLAYER_ID)
    for _ in range(5):
        client.post('/api/login', json={'student_id': PLAYER_ID, 'password': 'wrong-password'})
    other_ip = client.post(
        '/api/login',
        json={'student_id': PLAYER_ID, 'password': PASSWORD},
        environ_base={'REMOTE_ADDR': '10.0.0.2'},
    )
    assert other_ip.status_code == 200


def test_sql_injection_in_ids_is_harmless(client, make_player, db):
    make_player(PLAYER_ID)
    injection = "' OR '1'='1"
    assert client.get(f'/api/players/{quote(injection)}').status_code == 404
    assert client.post('/api/login', json={'student_id': injection, 'password': injection}).status_code == 401
    assert client.get('/api/sessions', query_string={'date': "2026-01-01'; DROP TABLE players; --"}).status_code == 400
    assert db.execute('SELECT COUNT(*) AS n FROM players').fetchone()['n'] == 1


def test_database_errors_do_not_leak_details(manager):
    manager.post('/api/courts', json={'court_name': 'Court 1'})
    response = manager.post('/api/courts', json={'court_name': 'Court 1'})
    assert response.status_code == 409
    assert response.get_json() == {'error': 'Already exists.'}


def test_cross_site_writes_are_rejected(manager):
    response = manager.patch(f'/api/players/{MANAGER_ID}', json={'name': 'X'}, headers={'Origin': 'https://evil.example'})
    assert response.status_code == 403
    response = manager.post('/api/courts', json={'court_name': 'X'}, headers={'Origin': 'https://evil.example'})
    assert response.status_code == 403
