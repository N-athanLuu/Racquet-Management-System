# Test cases for the app and the sample data, (cmd: docker compose exec -w /app/src web python -m tests.test_app)
from api.ranking import elo_after_match
from db import get_conn
from main import app

client = app.test_client()
passed = 0
failed = 0


# print PASS or FAIL for one test case
def check(name, result):
    global passed, failed
    if result:
        passed += 1
        print('PASS', name)
    else:
        failed += 1
        print('FAIL', name)


with get_conn() as conn:
    for table in ('players', 'schedule', 'courts', 'game_sessions', 'matches', 'elo_history'):
        count = conn.execute(f'SELECT COUNT(*) AS total FROM {table}').fetchone()['total']
        check(f'sample data: {table} has at least 15 rows ({count})', count >= 15)

players = client.get('/api/leaderboard').get_json()['players']
elos = [player['elo'] for player in players]
check('leaderboard is ordered from highest elo to lowest', elos == sorted(elos, reverse=True))

names = [player['name'] for player in client.get('/api/leaderboard?search=Al%').get_json()['players']]
check('leaderboard search "Al%" finds Alex Tran', names == ['Alex Tran'])

login = client.post('/api/login', json={'student_id': '900000001', 'password': 'racquet123'})
check('demo player can log in with the right password', login.status_code == 200)
client.post('/api/logout', json={})

wrong = client.post('/api/login', json={'student_id': '900000001', 'password': 'wrong-password'})
check('wrong password is rejected', wrong.status_code == 401)

signup = client.post('/api/signup', json={'student_id': '12345', 'name': 'Test', 'password': 'password1'})
check('sign up with a 5-digit student ID is rejected', signup.status_code == 400)

join = client.post('/api/sessions/1/queue', json={})
check('joining a queue without logging in is rejected', join.status_code == 401)

check('elo rule: a win adds 20', elo_after_match(300, won=True) == 320)
check('elo rule: a loss never goes below 200', elo_after_match(200, won=False) == 200)

print(f'\n{passed} passed, {failed} failed')
