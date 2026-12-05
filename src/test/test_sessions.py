NEW_SESSION = {'title': 'Friday Ladder', 'session_date': '2026-12-04', 'start_time': '18:00', 'end_time': '20:30'}


def test_create_session_returns_iso_dates_and_times(manager):
    response = manager.post('/api/sessions', json={**NEW_SESSION, 'elo_bracket': 1, 'is_active': True})
    assert response.status_code == 201
    session = response.get_json()['session']
    assert session['title'] == 'Friday Ladder'
    assert session['session_date'] == '2026-12-04'
    assert session['start_time'] == '18:00:00'
    assert session['end_time'] == '20:30:00'
    assert session['elo_bracket'] == 1
    assert session['is_active'] is True


def database_today(db):
    return db.execute('SELECT CURRENT_DATE AS today').fetchone()['today'].isoformat()


def test_create_session_defaults(manager, db):
    body = {key: NEW_SESSION[key] for key in ('title', 'start_time', 'end_time')}
    session = manager.post('/api/sessions', json=body).get_json()['session']
    assert session['session_date'] == database_today(db)
    assert session['elo_bracket'] is None
    assert session['is_active'] is False


def test_create_session_permissions(client, player):
    assert client.post('/api/sessions', json=NEW_SESSION).status_code == 401
    assert player.post('/api/sessions', json=NEW_SESSION).status_code == 403


def test_create_session_validation(manager):
    assert manager.post('/api/sessions', json={**NEW_SESSION, 'title': ''}).status_code == 400
    assert manager.post('/api/sessions', json={**NEW_SESSION, 'start_time': '6pm'}).status_code == 400
    assert manager.post('/api/sessions', json={**NEW_SESSION, 'session_date': '12/04/2026'}).status_code == 400
    assert manager.post('/api/sessions', json={**NEW_SESSION, 'end_time': '17:00'}).status_code == 400
    assert manager.post('/api/sessions', json={**NEW_SESSION, 'elo_bracket': 9}).status_code == 400
    assert manager.post('/api/sessions', json={**NEW_SESSION, 'is_active': 'yes'}).status_code == 400


def test_list_and_get_sessions_are_public(client, make_session):
    active = make_session('Active', active=True)
    make_session('Closed', active=False)
    sessions = client.get('/api/sessions').get_json()['sessions']
    assert {s['title'] for s in sessions} == {'Active', 'Closed'}
    active_only = client.get('/api/sessions?active=true').get_json()['sessions']
    assert [s['session_id'] for s in active_only] == [active]
    assert client.get(f'/api/sessions/{active}').get_json()['session']['title'] == 'Active'
    assert client.get('/api/sessions/9999').status_code == 404


def test_list_sessions_by_date(client, db, make_session):
    make_session('Today')
    assert len(client.get(f'/api/sessions?date={database_today(db)}').get_json()['sessions']) == 1
    assert client.get('/api/sessions?date=2000-01-01').get_json()['sessions'] == []
    assert client.get('/api/sessions?date=tomorrow').status_code == 400


def test_update_session(manager, make_session):
    session_id = make_session(active=False)
    response = manager.patch(f'/api/sessions/{session_id}', json={'title': 'Renamed', 'is_active': True})
    assert response.status_code == 200
    assert response.get_json()['session']['title'] == 'Renamed'
    assert response.get_json()['session']['is_active'] is True


def test_update_session_checks_times_against_stored_values(manager, make_session):
    session_id = make_session()
    assert manager.patch(f'/api/sessions/{session_id}', json={'end_time': '17:00'}).status_code == 400


def test_update_session_errors(manager, player, make_session):
    session_id = make_session()
    assert manager.patch(f'/api/sessions/{session_id}', json={}).status_code == 400
    assert manager.patch('/api/sessions/9999', json={'title': 'X'}).status_code == 404
    assert player.patch(f'/api/sessions/{session_id}', json={'title': 'X'}).status_code == 403


def test_delete_session(manager, player, client, make_session):
    session_id = make_session()
    assert player.delete(f'/api/sessions/{session_id}').status_code == 403
    assert manager.delete(f'/api/sessions/{session_id}').status_code == 200
    assert client.get(f'/api/sessions/{session_id}').status_code == 404
    assert manager.delete(f'/api/sessions/{session_id}').status_code == 404
