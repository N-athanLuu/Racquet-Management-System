# Queues: view, join, change, leave (tables: queue, game_sessions, players, courts)
from flask import Blueprint, jsonify, session

from api.matches import in_active_match
from api.ranking import bracket_for, rank_name
from api.validation import json_body, to_int
from auth import is_manager, login_required
from db import get_conn

bp = Blueprint('queues', __name__, url_prefix='/api/sessions')

FORMATS = ['singles', 'doubles']


# check format, court and partner
def read_choices(conn, data, game, student_id):
    fields = {}
    if 'format' in data:
        if data['format'] not in FORMATS:
            return None, 'Format must be singles or doubles.'
        fields['format'] = data['format']
    if 'court_id' in data:
        if data['court_id'] in (None, ''):
            fields['court_id'] = None
        else:
            court_id = to_int(data['court_id'])
            court = conn.execute('SELECT sport FROM courts WHERE court_id = %s', (court_id,)).fetchone()
            if court_id is None or not court:
                return None, 'Court not found.'
            if court['sport'] != game['sport']:
                return None, f"Pick a {game['sport'].lower()} court for this session."
            fields['court_id'] = court_id
    if 'partner_id' in data:
        partner_id = data['partner_id']
        if partner_id in (None, ''):
            fields['partner_id'] = None
        else:
            if not isinstance(partner_id, str) or partner_id == student_id:
                return None, 'Pick a different player as your partner.'
            if not conn.execute('SELECT 1 FROM players WHERE student_id = %s', (partner_id,)).fetchone():
                return None, 'Partner not found.'
            fields['partner_id'] = partner_id
    return fields, None


# SELECT: one session's queue, in join order
@bp.get('/<int:session_id>/queue')
def get_queue(session_id):
    with get_conn() as conn:
        if not conn.execute('SELECT 1 FROM game_sessions WHERE session_id = %s', (session_id,)).fetchone():
            return jsonify(error='Session not found.'), 404
        rows = conn.execute(
            '''
            SELECT q.queue_id, q.student_id, p.name, p.elo, q.format,
                   q.court_id, c.court_name, q.partner_id, partner.name AS partner_name, q.joined_at
            FROM queue q
            JOIN players p ON p.student_id = q.student_id
            LEFT JOIN courts c ON c.court_id = q.court_id
            LEFT JOIN players partner ON partner.student_id = q.partner_id
            WHERE q.session_id = %s
            ORDER BY q.joined_at, q.queue_id
            ''',
            (session_id,),
        ).fetchall()
    return jsonify(queue=[{'position': position, **row} for position, row in enumerate(rows, start=1)])


# INSERT: join a queue (active session, one queue at a time, not in a match, right rank)
@bp.post('/<int:session_id>/queue')
@login_required
def join_queue(session_id):
    me = session['student_id']
    data = json_body()
    student_id = data.get('student_id', me)
    if not isinstance(student_id, str):
        return jsonify(error='student_id must be text.'), 400
    with get_conn() as conn:
        if student_id != me and not is_manager(conn, me):
            return jsonify(error='Only managers can add other players to a queue.'), 403
        game = conn.execute(
            'SELECT is_active, elo_bracket, sport FROM game_sessions WHERE session_id = %s', (session_id,)
        ).fetchone()
        if not game:
            return jsonify(error='Session not found.'), 404
        if not game['is_active']:
            return jsonify(error='This session is not active.'), 409
        if conn.execute('SELECT 1 FROM queue WHERE student_id = %s', (student_id,)).fetchone():
            return jsonify(error='This player is already in a queue.'), 409
        if in_active_match(conn, student_id):
            return jsonify(error='This player is in a match right now.'), 409
        player = conn.execute('SELECT elo FROM players WHERE student_id = %s', (student_id,)).fetchone()
        bracket = game['elo_bracket']
        if player and bracket != 0 and bracket_for(player['elo']) + 1 != bracket:
            return jsonify(error=f'This session is for {rank_name(bracket - 1)} players only.'), 403
        fields, error = read_choices(conn, data, game, student_id)
        if error:
            return jsonify(error=error), 400
        fields = {'format': 'singles', 'court_id': None, 'partner_id': None, **fields}
        conn.execute(
            'INSERT INTO queue (session_id, student_id, format, court_id, partner_id) '
            'VALUES (%(session_id)s, %(student_id)s, %(format)s, %(court_id)s, %(partner_id)s)',
            {**fields, 'session_id': session_id, 'student_id': student_id},
        )
        entry = conn.execute(
            'SELECT queue_id, session_id, student_id, format, court_id, partner_id, joined_at FROM queue '
            'WHERE session_id = %s AND student_id = %s',
            (session_id, student_id),
        ).fetchone()
    return jsonify(entry=entry), 201


# UPDATE: change format, court or partner
@bp.patch('/<int:session_id>/queue/<student_id>')
@login_required
def update_queue_entry(session_id, student_id):
    me = session['student_id']
    if student_id == 'me':
        student_id = me
    data = json_body()
    with get_conn() as conn:
        if student_id != me and not is_manager(conn, me):
            return jsonify(error='You can only change your own queue entry.'), 403
        game = conn.execute('SELECT sport FROM game_sessions WHERE session_id = %s', (session_id,)).fetchone()
        if not game:
            return jsonify(error='Session not found.'), 404
        fields, error = read_choices(conn, data, game, student_id)
        if error:
            return jsonify(error=error), 400
        if not fields:
            return jsonify(error='Nothing to change.'), 400
        assignments = ', '.join(f'{column} = %({column})s' for column in fields)
        conn.execute(
            f'UPDATE queue SET {assignments} WHERE session_id = %(session_id)s AND student_id = %(student_id)s',
            {**fields, 'session_id': session_id, 'student_id': student_id},
        )
        entry = conn.execute(
            'SELECT queue_id, session_id, student_id, format, court_id, partner_id, joined_at FROM queue '
            'WHERE session_id = %s AND student_id = %s',
            (session_id, student_id),
        ).fetchone()
    if not entry:
        return jsonify(error='That player is not in this queue.'), 404
    return jsonify(entry=entry)


# DELETE: leave a queue, or remove a player (managers)
@bp.delete('/<int:session_id>/queue/<student_id>')
@login_required
def leave_queue(session_id, student_id):
    me = session['student_id']
    if student_id == 'me':
        student_id = me
    with get_conn() as conn:
        if student_id != me and not is_manager(conn, me):
            return jsonify(error='You can only remove yourself from a queue.'), 403
        deleted = conn.execute(
            'DELETE FROM queue WHERE session_id = %s AND student_id = %s', (session_id, student_id)
        ).rowcount
    if deleted == 0:
        return jsonify(error='That player is not in this queue.'), 404
    return jsonify(message='Left the queue.')
