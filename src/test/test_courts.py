def test_create_court(manager):
    response = manager.post('/api/courts', json={'court_name': 'Court 1'})
    assert response.status_code == 201
    court = response.get_json()['court']
    assert court['court_name'] == 'Court 1'
    assert court['active_session_id'] is None


def test_create_court_for_a_session(manager, make_session):
    session_id = make_session()
    court = manager.post('/api/courts', json={'court_name': 'Court 1', 'active_session_id': session_id}).get_json()['court']
    assert court['active_session_id'] == session_id


def test_create_court_errors(manager, client, player):
    assert manager.post('/api/courts', json={'court_name': ''}).status_code == 400
    assert manager.post('/api/courts', json={'court_name': 'A', 'active_session_id': 'x'}).status_code == 400
    assert manager.post('/api/courts', json={'court_name': 'A', 'active_session_id': 9999}).status_code == 409
    assert client.post('/api/courts', json={'court_name': 'A'}).status_code == 401
    assert player.post('/api/courts', json={'court_name': 'A'}).status_code == 403


def test_duplicate_court_name(manager):
    assert manager.post('/api/courts', json={'court_name': 'Court 1'}).status_code == 201
    assert manager.post('/api/courts', json={'court_name': 'Court 1'}).status_code == 409


def test_list_and_get_courts_are_public(client, make_court):
    make_court('Court B')
    court_a = make_court('Court A')
    courts = client.get('/api/courts').get_json()['courts']
    assert [c['court_name'] for c in courts] == ['Court A', 'Court B']
    assert client.get(f'/api/courts/{court_a}').get_json()['court']['court_name'] == 'Court A'
    assert client.get('/api/courts/9999').status_code == 404


def test_update_court(manager, make_court, make_session):
    court_id = make_court()
    session_id = make_session()
    response = manager.patch(f'/api/courts/{court_id}', json={'court_name': 'Center', 'active_session_id': session_id})
    assert response.status_code == 200
    assert response.get_json()['court']['court_name'] == 'Center'
    assert response.get_json()['court']['active_session_id'] == session_id
    cleared = manager.patch(f'/api/courts/{court_id}', json={'active_session_id': None}).get_json()['court']
    assert cleared['active_session_id'] is None


def test_update_court_errors(manager, player, make_court):
    court_id = make_court()
    assert manager.patch(f'/api/courts/{court_id}', json={}).status_code == 400
    assert manager.patch('/api/courts/9999', json={'court_name': 'X'}).status_code == 404
    assert player.patch(f'/api/courts/{court_id}', json={'court_name': 'X'}).status_code == 403


def test_delete_court(manager, player, make_court):
    court_id = make_court()
    assert player.delete(f'/api/courts/{court_id}').status_code == 403
    assert manager.delete(f'/api/courts/{court_id}').status_code == 200
    assert manager.delete(f'/api/courts/{court_id}').status_code == 404
