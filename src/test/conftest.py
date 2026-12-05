import os
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from werkzeug.security import generate_password_hash

SCHEMA = Path(__file__).resolve().parents[2] / 'init.sql'
ADMIN_URL = os.environ.get('TEST_DATABASE_URL', 'postgresql://tennis:tennis@localhost:5432/tennis')
TEST_DB = 'tennis_test'
PASSWORD = 'password123'
PASSWORD_HASH = generate_password_hash(PASSWORD)
MANAGER_ID = '100000001'
PLAYER_ID = '100000002'


@pytest.fixture(scope='session')
def database_url():
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)')
        admin.execute(f'CREATE DATABASE {TEST_DB}')
    url = make_conninfo(ADMIN_URL, dbname=TEST_DB)
    with psycopg.connect(url) as conn:
        conn.execute(SCHEMA.read_text())
    yield url
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)')


@pytest.fixture(scope='session')
def app(database_url):
    os.environ['DATABASE_URL'] = database_url
    os.environ['COOKIE_SECURE'] = '0'
    os.environ['SECRET_KEY'] = 'test-secret'
    from main import app
    app.config['TESTING'] = True
    return app


@pytest.fixture
def db(app, database_url):
    import auth
    auth.failed_logins.clear()
    with psycopg.connect(database_url, row_factory=dict_row, autocommit=True) as conn:
        conn.execute('TRUNCATE elo_history, matches, queue, courts, game_sessions, players RESTART IDENTITY CASCADE')
        yield conn


@pytest.fixture
def client(app, db):
    return app.test_client()


@pytest.fixture
def make_player(db):
    def make(student_id, name='Player', elo=200, manager=False, class_year=2):
        db.execute(
            'INSERT INTO players (student_id, name, class_year, elo, password, is_manager) '
            'VALUES (%s, %s, %s, %s, %s, %s)',
            (student_id, name, class_year, elo, PASSWORD_HASH, manager),
        )
        return student_id
    return make


@pytest.fixture
def make_session(db):
    def make(title='Evening', active=True):
        return db.execute(
            "INSERT INTO game_sessions (title, start_time, end_time, is_active) "
            "VALUES (%s, '18:00', '20:00', %s) RETURNING session_id",
            (title, active),
        ).fetchone()['session_id']
    return make


@pytest.fixture
def make_court(db):
    def make(name='Court 1'):
        return db.execute(
            'INSERT INTO courts (court_name) VALUES (%s) RETURNING court_id', (name,)
        ).fetchone()['court_id']
    return make


def log_in(client, student_id):
    response = client.post('/api/login', json={'student_id': student_id, 'password': PASSWORD})
    assert response.status_code == 200, response.get_json()
    return client


@pytest.fixture
def manager(app, make_player):
    make_player(MANAGER_ID, 'Manager', manager=True)
    return log_in(app.test_client(), MANAGER_ID)


@pytest.fixture
def player(app, make_player):
    make_player(PLAYER_ID, 'Player')
    return log_in(app.test_client(), PLAYER_ID)
