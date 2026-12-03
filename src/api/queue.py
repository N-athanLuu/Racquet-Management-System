"""Session queues. Players join and leave their own place; managers can add or remove anyone.

Named queues.py (not queue.py) because `queue` is a Python standard library module.
"""

from flask import Blueprint, jsonify, session
from psycopg.rows import dict_row

from auth import login_required
from db import get_conn
from ranking import bracket_for, rank_name
from validation import json_body

bp = Blueprint('queues', __name__, url_prefix='/api/sessions')

# matches.py takes players from the front of the queue in this same order.
QUEUE_ORDER = 'joined_at, queue_id'


def is_manager(conn, student_id):
    return conn.execute(
        'SELECT 1 FROM players WHERE student_id = %s AND is_manager', (student_id,)
    ).fetchone() is not None


@bp.get('/<int:session_id>/queue')
@login_required
def get_queue(session_id):
    with get_conn() as conn:
        conn.row_factory = dict_row
        if not conn.execute('SELECT 1 FROM game_sessions WHERE session_id = %s', (session_id,)).fetchone():
            return jsonify(error='Session not found.'), 404
        rows = conn.execute(
            f'''
            SELECT q.student_id, p.name, p.elo, q.joined_at
            FROM queue q
            JOIN players p USING (student_id)
            WHERE q.session_id = %s
            ORDER BY {QUEUE_ORDER}
            ''',
            (session_id,),
        ).fetchall()
    return jsonify(queue=[
        {'position': position, **row, 'rank': rank_name(bracket_for(row['elo']))}
        for position, row in enumerate(rows, start=1)
    ])


@bp.post('/<int:session_id>/queue')
@login_required
def join_queue(session_id):
    me = session['student_id']
    student_id = json_body().get('student_id', me)
    if not isinstance(student_id, str):
        return jsonify(error='student_id must be text.'), 400
    with get_conn() as conn:
        conn.row_factory = dict_row
        if student_id != me and not is_manager(conn, me):
            return jsonify(error='Only managers can add other players to a queue.'), 403
        game = conn.execute(
            'SELECT is_active, elo_bracket FROM game_sessions WHERE session_id = %s FOR SHARE',
            (session_id,),
        ).fetchone()
        if not game:
            return jsonify(error='Session not found.'), 404
        if not game['is_active']:
            return jsonify(error='This session is not active.'), 409
        player = conn.execute('SELECT elo FROM players WHERE student_id = %s', (student_id,)).fetchone()
        if not player:
            return jsonify(error='Player not found.'), 404
        if game['elo_bracket'] is not None and bracket_for(player['elo']) != game['elo_bracket']:
            return jsonify(error=f'This session is for {rank_name(game["elo_bracket"])} players.'), 409
        in_match = conn.execute(
            'SELECT 1 FROM matches WHERE ended_at IS NULL AND %s IN (player1_id, player2_id)',
            (student_id,),
        ).fetchone()
        if in_match:
            return jsonify(error='This player is in a match right now.'), 409
        if conn.execute('SELECT 1 FROM queue WHERE student_id = %s', (student_id,)).fetchone():
            return jsonify(error='This player is already in a queue.'), 409
        conn.execute(
            'INSERT INTO queue (session_id, student_id) VALUES (%s, %s) ON CONFLICT DO NOTHING',
            (session_id, student_id),
        )
    return jsonify(message='Joined the queue.'), 201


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
            'DELETE FROM queue WHERE session_id = %s AND student_id = %s RETURNING queue_id',
            (session_id, student_id),
        ).fetchone()
    if not deleted:
        return jsonify(error='That player is not in this queue.'), 404
    return jsonify(message='Left the queue.')
