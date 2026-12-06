# Sessions: list, create, start, end, delete (tables: game_sessions, schedule, queue)
from datetime import date, time, timedelta

from flask import Blueprint, jsonify, request

from api.courts import SPORTS
from api.ranking import MAX_BRACKET
from api.validation import json_body, to_int
from auth import manager_required
from db import get_conn

bp = Blueprint('sessions', __name__, url_prefix='/api/sessions')

COLUMNS = 'session_id, title, sport, schedule_id, session_date, start_time, end_time, elo_bracket, is_active'


# INSERT: a session for every schedule slot in the next 7 days, if it is not there yet
def create_from_schedule(conn):
    today = conn.execute('SELECT CURRENT_DATE AS today').fetchone()['today']
    slots = conn.execute('SELECT schedule_id, sport, weekday, label, start_time, end_time FROM schedule').fetchall()
    rows = conn.execute(
        'SELECT schedule_id, session_date FROM game_sessions WHERE session_date >= CURRENT_DATE'
    ).fetchall()
    existing = [(row['schedule_id'], row['session_date']) for row in rows]
    for offset in range(7):
        day = today + timedelta(days=offset)
        weekday = (day.weekday() + 1) % 7
        for slot in slots:
            if slot['weekday'] == weekday and (slot['schedule_id'], day) not in existing:
                conn.execute(
                    'INSERT INTO game_sessions (title, sport, schedule_id, session_date, start_time, end_time) '
                    'VALUES (%s, %s, %s, %s, %s, %s)',
                    (slot['label'], slot['sport'], slot['schedule_id'], day, slot['start_time'], slot['end_time']),
                )


# check the session fields
def read_fields(data, partial):
    fields = {}
    if 'title' in data or not partial:
        title = data.get('title')
        if not isinstance(title, str) or not title.strip() or len(title.strip()) > 100:
            return None, 'Title is required (up to 100 characters).'
        fields['title'] = title.strip()
    if 'sport' in data:
        if data['sport'] not in SPORTS:
            return None, 'Sport must be Tennis, Pickleball or Badminton.'
        fields['sport'] = data['sport']
    if 'session_date' in data:
        try:
            fields['session_date'] = date.fromisoformat(data['session_date'])
        except (TypeError, ValueError):
            return None, 'Date must look like 2026-12-02.'
    for key in ('start_time', 'end_time'):
        if key in data or not partial:
            try:
                fields[key] = time.fromisoformat(data.get(key))
            except (TypeError, ValueError):
                return None, 'Start and end times must look like 18:30.'
    if 'elo_bracket' in data:
        if data['elo_bracket'] in (None, ''):
            fields['elo_bracket'] = None
        else:
            bracket = to_int(data['elo_bracket'])
            if bracket is None or not 0 <= bracket <= MAX_BRACKET:
                return None, f'Bracket must be empty (open to all) or 0 to {MAX_BRACKET}.'
            fields['elo_bracket'] = bracket
    if 'is_active' in data:
        if not isinstance(data['is_active'], bool):
            return None, 'is_active must be true or false.'
        fields['is_active'] = data['is_active']
    return fields, None


# SELECT: upcoming sessions (first UPDATE old ones to closed, INSERT the coming week from the schedule)
@bp.get('')
def list_sessions():
    conditions, params = [], []
    if request.args.get('active') == 'true':
        conditions.append('is_active')
    if request.args.get('date'):
        try:
            params.append(date.fromisoformat(request.args['date']))
        except ValueError:
            return jsonify(error='Date must look like 2026-12-02.'), 400
        conditions.append('session_date = %s')
    else:
        conditions.append('session_date >= CURRENT_DATE')
    where = ' WHERE ' + ' AND '.join(conditions)
    with get_conn() as conn:
        conn.execute(
            'DELETE FROM queue WHERE session_id IN '
            '(SELECT session_id FROM game_sessions WHERE is_active AND session_date < CURRENT_DATE)'
        )
        conn.execute('UPDATE game_sessions SET is_active = FALSE WHERE is_active AND session_date < CURRENT_DATE')
        create_from_schedule(conn)
        rows = conn.execute(
            f'SELECT {COLUMNS} FROM game_sessions{where} ORDER BY session_date, start_time LIMIT 100',
            params,
        ).fetchall()
    return jsonify(sessions=rows)


# SELECT: one session
@bp.get('/<int:session_id>')
def get_session(session_id):
    with get_conn() as conn:
        row = conn.execute(f'SELECT {COLUMNS} FROM game_sessions WHERE session_id = %s', (session_id,)).fetchone()
    if not row:
        return jsonify(error='Session not found.'), 404
    return jsonify(session=row)


# INSERT: create a session by hand (managers)
@bp.post('')
@manager_required
def create_session():
    fields, error = read_fields(json_body(), partial=False)
    if error:
        return jsonify(error=error), 400
    if fields['end_time'] <= fields['start_time']:
        return jsonify(error='End time must be after start time.'), 400
    fields = {'session_date': date.today(), 'elo_bracket': None, 'is_active': False, 'sport': 'Tennis', **fields}
    with get_conn() as conn:
        conn.execute(
            '''
            INSERT INTO game_sessions (title, sport, session_date, start_time, end_time, elo_bracket, is_active)
            VALUES (%(title)s, %(sport)s, %(session_date)s, %(start_time)s, %(end_time)s,
                    %(elo_bracket)s, %(is_active)s)
            ''',
            fields,
        )
        row = conn.execute(f'SELECT {COLUMNS} FROM game_sessions ORDER BY session_id DESC LIMIT 1').fetchone()
    return jsonify(session=row), 201


# UPDATE: edit, start or end a session (managers). ending it clears the queue
@bp.patch('/<int:session_id>')
@manager_required
def update_session(session_id):
    fields, error = read_fields(json_body(), partial=True)
    if error:
        return jsonify(error=error), 400
    if not fields:
        return jsonify(error='Nothing to change.'), 400
    with get_conn() as conn:
        current = conn.execute(
            'SELECT start_time, end_time FROM game_sessions WHERE session_id = %s', (session_id,)
        ).fetchone()
        if not current:
            return jsonify(error='Session not found.'), 404
        times = {**current, **fields}
        if times['end_time'] <= times['start_time']:
            return jsonify(error='End time must be after start time.'), 400
        assignments = ', '.join(f'{column} = %({column})s' for column in fields)
        conn.execute(
            f'UPDATE game_sessions SET {assignments} WHERE session_id = %(session_id)s',
            {**fields, 'session_id': session_id},
        )
        row = conn.execute(f'SELECT {COLUMNS} FROM game_sessions WHERE session_id = %s', (session_id,)).fetchone()
        if fields.get('is_active') is False:
            conn.execute('DELETE FROM queue WHERE session_id = %s', (session_id,))
    return jsonify(session=row)


# DELETE: remove a session and its queue (managers)
@bp.delete('/<int:session_id>')
@manager_required
def delete_session(session_id):
    with get_conn() as conn:
        deleted = conn.execute('DELETE FROM game_sessions WHERE session_id = %s', (session_id,)).rowcount
    if deleted == 0:
        return jsonify(error='Session not found.'), 404
    return jsonify(message='Session deleted.')
