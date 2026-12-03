"""Game sessions. Anyone logged in can view them; only managers can change them."""

from datetime import date, time

from flask import Blueprint, jsonify, request
from psycopg.rows import dict_row

from auth import login_required, manager_required
from db import get_conn
from ranking import MAX_BRACKET
from validation import json_body, to_int

bp = Blueprint('sessions', __name__, url_prefix='/api/sessions')

SESSION_COLUMNS = '''
    s.session_id, s.title, s.session_date, s.start_time, s.end_time, s.elo_bracket, s.is_active,
    (SELECT COUNT(*) FROM queue q WHERE q.session_id = s.session_id) AS queue_size
'''


def read_fields(data, partial):
    """Validate the editable fields in a request body.

    Returns (fields, error). With partial=True (editing), missing fields are skipped.
    Otherwise (creating), title, start_time and end_time are required.
    """
    fields = {}
    if 'title' in data or not partial:
        title = data.get('title')
        if not isinstance(title, str) or not title.strip() or len(title.strip()) > 100:
            return None, 'Title is required (up to 100 characters).'
        fields['title'] = title.strip()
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
            fields['elo_bracket'] = None  # open to every rank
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


def has_unfinished_matches(conn, session_id):
    return conn.execute(
        'SELECT 1 FROM matches WHERE session_id = %s AND ended_at IS NULL LIMIT 1',
        (session_id,),
    ).fetchone() is not None


@bp.get('')
@login_required
def list_sessions():
    conditions, params = [], []
    if request.args.get('active') == 'true':
        conditions.append('s.is_active')
    if request.args.get('date'):
        try:
            params.append(date.fromisoformat(request.args['date']))
        except ValueError:
            return jsonify(error='Date must look like 2026-12-02.'), 400
        conditions.append('s.session_date = %s')
    where = 'WHERE ' + ' AND '.join(conditions) if conditions else ''
    with get_conn() as conn:
        conn.row_factory = dict_row
        rows = conn.execute(
            f'SELECT {SESSION_COLUMNS} FROM game_sessions s {where} '
            'ORDER BY s.session_date DESC, s.start_time DESC LIMIT 100',
            params,
        ).fetchall()
    return jsonify(sessions=rows)


@bp.get('/<int:session_id>')
@login_required
def get_session(session_id):
    with get_conn() as conn:
        conn.row_factory = dict_row
        row = conn.execute(
            f'SELECT {SESSION_COLUMNS} FROM game_sessions s WHERE s.session_id = %s',
            (session_id,),
        ).fetchone()
    if not row:
        return jsonify(error='Session not found.'), 404
    return jsonify(session=row)


@bp.post('')
@manager_required
def create_session():
    fields, error = read_fields(json_body(), partial=False)
    if error:
        return jsonify(error=error), 400
    if fields['end_time'] <= fields['start_time']:
        return jsonify(error='End time must be after start time.'), 400
    fields.setdefault('session_date', None)  # None -> today, in the SQL below
    fields.setdefault('elo_bracket', None)   # None -> open to every rank
    fields.setdefault('is_active', False)
    with get_conn() as conn:
        conn.row_factory = dict_row
        session_id = conn.execute(
            '''
            INSERT INTO game_sessions (title, session_date, start_time, end_time, elo_bracket, is_active)
            VALUES (%(title)s, COALESCE(%(session_date)s, CURRENT_DATE), %(start_time)s, %(end_time)s,
                    %(elo_bracket)s, %(is_active)s)
            RETURNING session_id
            ''',
            fields,
        ).fetchone()['session_id']
        row = conn.execute(
            f'SELECT {SESSION_COLUMNS} FROM game_sessions s WHERE s.session_id = %s',
            (session_id,),
        ).fetchone()
    return jsonify(session=row), 201


@bp.patch('/<int:session_id>')
@manager_required
def update_session(session_id):
    fields, error = read_fields(json_body(), partial=True)
    if error:
        return jsonify(error=error), 400
    if not fields:
        return jsonify(error='Nothing to change.'), 400
    with get_conn() as conn:
        conn.row_factory = dict_row
        current = conn.execute(
            'SELECT title, session_date, start_time, end_time, elo_bracket, is_active '
            'FROM game_sessions WHERE session_id = %s FOR UPDATE',
            (session_id,),
        ).fetchone()
        if not current:
            return jsonify(error='Session not found.'), 404
        updated = {**current, **fields, 'session_id': session_id}
        if updated['end_time'] <= updated['start_time']:
            return jsonify(error='End time must be after start time.'), 400
        ending = current['is_active'] and not updated['is_active']
        if ending and has_unfinished_matches(conn, session_id):
            return jsonify(error='Finish or cancel this session\'s matches before ending it.'), 409
        conn.execute(
            '''
            UPDATE game_sessions
            SET title = %(title)s, session_date = %(session_date)s, start_time = %(start_time)s,
                end_time = %(end_time)s, elo_bracket = %(elo_bracket)s, is_active = %(is_active)s
            WHERE session_id = %(session_id)s
            ''',
            updated,
        )
        if ending:
            # A finished session frees its courts and empties its queue.
            conn.execute('UPDATE courts SET active_session_id = NULL WHERE active_session_id = %s', (session_id,))
            conn.execute('DELETE FROM queue WHERE session_id = %s', (session_id,))
        row = conn.execute(
            f'SELECT {SESSION_COLUMNS} FROM game_sessions s WHERE s.session_id = %s',
            (session_id,),
        ).fetchone()
    return jsonify(session=row)


@bp.delete('/<int:session_id>')
@manager_required
def delete_session(session_id):
    with get_conn() as conn:
        found = conn.execute(
            'SELECT 1 FROM game_sessions WHERE session_id = %s FOR UPDATE', (session_id,)
        ).fetchone()
        if not found:
            return jsonify(error='Session not found.'), 404
        if has_unfinished_matches(conn, session_id):
            return jsonify(error='Finish or cancel this session\'s matches before deleting it.'), 409
        # The schema frees its courts, deletes its queue and keeps its matches (session_id -> NULL).
        conn.execute('DELETE FROM game_sessions WHERE session_id = %s', (session_id,))
    return jsonify(message='Session deleted.')
