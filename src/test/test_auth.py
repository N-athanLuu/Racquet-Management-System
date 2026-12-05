from conftest import PASSWORD, PLAYER_ID

NEW_ID = '123456789'


def signup(client, **overrides):
    body = {'student_id': NEW_ID, 'name': 'New Player', 'class_year': 1, 'password': PASSWORD, **overrides}
    return client.post('/api/signup', json=body)


def test_signup_creates_player_with_hashed_password(client, db):
    response = signup(client)
    assert response.status_code == 201
    row = db.execute('SELECT name, class_year, elo, is_manager, password FROM players WHERE student_id = %s', (NEW_ID,)).fetchone()
    assert row['name'] == 'New Player'
    assert row['class_year'] == 1
    assert row['elo'] == 200
    assert row['is_manager'] is False
    assert row['password'] != PASSWORD


def test_signup_cannot_make_a_manager(client, db):
    signup(client, is_manager=True)
    assert db.execute('SELECT is_manager FROM players WHERE student_id = %s', (NEW_ID,)).fetchone()['is_manager'] is False


def test_signup_duplicate_student_id(client):
    assert signup(client).status_code == 201
    assert signup(client).status_code == 409


def test_signup_class_year_is_optional(client):
    assert signup(client, class_year=None).status_code == 201


def test_signup_validation(client):
    assert signup(client, student_id='12345').status_code == 400
    assert signup(client, student_id='12345678a').status_code == 400
    assert signup(client, name='  ').status_code == 400
    assert signup(client, password='short').status_code == 400
    assert signup(client, class_year='senior').status_code == 400
    assert client.post('/api/signup', json={}).status_code == 400


def test_login_and_session(client, make_player):
    make_player(PLAYER_ID, 'Player')
    assert client.get('/api/session').status_code == 401
    response = client.post('/api/login', json={'student_id': PLAYER_ID, 'password': PASSWORD})
    assert response.status_code == 200
    user = response.get_json()['user']
    assert user['student_id'] == PLAYER_ID
    assert 'password' not in user
    session = client.get('/api/session')
    assert session.status_code == 200
    assert session.get_json()['user'] == {'student_id': PLAYER_ID, 'name': 'Player', 'class_year': 2, 'is_manager': False}


def test_login_wrong_password(client, make_player):
    make_player(PLAYER_ID)
    response = client.post('/api/login', json={'student_id': PLAYER_ID, 'password': 'wrong-password'})
    assert response.status_code == 401


def test_login_unknown_student(client):
    response = client.post('/api/login', json={'student_id': '999999999', 'password': PASSWORD})
    assert response.status_code == 401


def test_login_requires_fields(client):
    assert client.post('/api/login', json={'student_id': PLAYER_ID}).status_code == 400


def test_logout_clears_session(player):
    assert player.post('/api/logout', json={}).status_code == 200
    assert player.get('/api/session').status_code == 401


def test_login_rate_limit(client, make_player):
    make_player(PLAYER_ID)
    for _ in range(5):
        assert client.post('/api/login', json={'student_id': PLAYER_ID, 'password': 'wrong-password'}).status_code == 401
    response = client.post('/api/login', json={'student_id': PLAYER_ID, 'password': PASSWORD})
    assert response.status_code == 429


def test_post_requires_json(client):
    assert client.post('/api/login', data='student_id=1').status_code == 415


def test_foreign_origin_is_rejected(client):
    response = client.post('/api/login', json={}, headers={'Origin': 'https://evil.example'})
    assert response.status_code == 403
