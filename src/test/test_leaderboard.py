def test_leaderboard_is_public_and_ordered_by_elo(client, make_player):
    make_player('100000001', 'Low', elo=200)
    make_player('100000002', 'High', elo=420)
    make_player('100000003', 'Mid', elo=300)
    response = client.get('/api/leaderboard')
    assert response.status_code == 200
    players = response.get_json()['players']
    assert [p['name'] for p in players] == ['High', 'Mid', 'Low']
    assert [p['leaderboard_position'] for p in players] == [1, 2, 3]
    assert players[0]['rank'] == 'Gold'


def test_leaderboard_ties_share_a_position(client, make_player):
    make_player('100000001', 'Bea', elo=300)
    make_player('100000002', 'Al', elo=300)
    players = client.get('/api/leaderboard').get_json()['players']
    assert [p['name'] for p in players] == ['Al', 'Bea']
    assert [p['leaderboard_position'] for p in players] == [1, 1]


def test_leaderboard_limit(client, make_player):
    for n in range(5):
        make_player(f'10000000{n}', f'P{n}', elo=200 + n)
    assert len(client.get('/api/leaderboard?limit=2').get_json()['players']) == 2
    assert len(client.get('/api/leaderboard?limit=0').get_json()['players']) == 1
