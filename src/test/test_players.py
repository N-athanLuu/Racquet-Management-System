from conftest import MANAGER_ID, PLAYER_ID

OTHER_ID = '100000003'


def test_list_players_is_public(client, make_player):
    make_player(PLAYER_ID, 'Bea')
    make_player(OTHER_ID, 'Al', elo=320)
    response = client.get('/api/players')
    assert response.status_code == 200
    players = response.get_json()['players']
    assert [p['name'] for p in players] == ['Al', 'Bea']
    assert players[0]['rank'] == 'Silver'
    assert 'password' not in players[0]


def test_profile_is_public_and_shows_rank(client, make_player):
    make_player(PLAYER_ID, 'Bea', elo=250, class_year=3)
    make_player(OTHER_ID, 'Al', elo=320)
    response = client.get(f'/api/players/{PLAYER_ID}')
    assert response.status_code == 200
    profile = response.get_json()['player']
    assert profile['name'] == 'Bea'
    assert profile['class_year'] == 3
    assert profile['leaderboard_position'] == 2
    assert profile['rank'] == 'Bronze'
    assert profile['progress'] == 50
    assert profile['wins'] == 0
    assert profile['losses'] == 0


def test_profile_not_found(client):
    assert client.get('/api/players/999999999').status_code == 404


def test_my_profile_requires_login(client, player):
    assert client.get('/api/players/me').status_code == 401
    response = player.get('/api/players/me')
    assert response.status_code == 200
    assert response.get_json()['player']['student_id'] == PLAYER_ID


def test_elo_history(client, make_player, db):
    make_player(PLAYER_ID)
    db.execute(
        'INSERT INTO elo_history (student_id, old_elo, new_elo, elo_change) VALUES (%s, 200, 220, 20), (%s, 220, 240, 20)',
        (PLAYER_ID, PLAYER_ID),
    )
    response = client.get(f'/api/players/{PLAYER_ID}/elo')
    assert response.status_code == 200
    assert [row['new_elo'] for row in response.get_json()['elo_history']] == [240, 220]
    assert client.get('/api/players/999999999/elo').status_code == 404


def test_player_edits_own_profile(player):
    response = player.patch(f'/api/players/{PLAYER_ID}', json={'name': 'Renamed', 'class_year': 4})
    assert response.status_code == 200
    assert response.get_json()['player']['name'] == 'Renamed'
    assert response.get_json()['player']['class_year'] == 4


def test_player_cannot_edit_someone_else(player, make_player):
    make_player(OTHER_ID)
    assert player.patch(f'/api/players/{OTHER_ID}', json={'name': 'Hacked'}).status_code == 403


def test_player_cannot_change_own_elo(player):
    assert player.patch(f'/api/players/{PLAYER_ID}', json={'elo': 900}).status_code == 403


def test_manager_changes_elo(manager, make_player):
    make_player(PLAYER_ID)
    response = manager.patch(f'/api/players/{PLAYER_ID}', json={'elo': 410})
    assert response.status_code == 200
    assert response.get_json()['player']['rank'] == 'Gold'


def test_elo_cannot_go_below_starting_elo(manager, make_player):
    make_player(PLAYER_ID)
    assert manager.patch(f'/api/players/{PLAYER_ID}', json={'elo': 150}).status_code == 400


def test_is_manager_cannot_be_changed_through_the_api(manager, make_player, db):
    make_player(PLAYER_ID)
    assert manager.patch(f'/api/players/{PLAYER_ID}', json={'is_manager': True}).status_code == 400
    assert db.execute('SELECT is_manager FROM players WHERE student_id = %s', (PLAYER_ID,)).fetchone()['is_manager'] is False


def test_patch_validation(player):
    assert player.patch(f'/api/players/{PLAYER_ID}', json={}).status_code == 400
    assert player.patch(f'/api/players/{PLAYER_ID}', json={'name': ''}).status_code == 400
    assert player.patch(f'/api/players/{PLAYER_ID}', json={'class_year': 'x'}).status_code == 400


def test_patch_requires_login(client, make_player):
    make_player(PLAYER_ID)
    assert client.patch(f'/api/players/{PLAYER_ID}', json={'name': 'X'}).status_code == 401


def test_manager_patch_unknown_player(manager):
    assert manager.patch('/api/players/999999999', json={'name': 'X'}).status_code == 404


def test_delete_player(manager, player, client):
    assert player.delete(f'/api/players/{MANAGER_ID}').status_code == 403
    assert manager.delete(f'/api/players/{PLAYER_ID}').status_code == 200
    assert client.get(f'/api/players/{PLAYER_ID}').status_code == 404
    assert manager.delete(f'/api/players/{PLAYER_ID}').status_code == 404
