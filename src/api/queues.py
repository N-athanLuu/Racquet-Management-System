from flask import Blueprint, jsonify, session

from api.validation import json_body
from auth import is_manager, login_required
from db import get_conn

bp = Blueprint('queues', __name__, url_prefix='/api/sessions')


@bp.get('/<int:session_id>/queue')
def get_queue(session_id):
    with get_conn() as conn:
        if not conn.execute('SELECT 1 FROM game_sessions WHERE session_id = %s', (session_id,)).fetchone():
            return jsonify(error='Session not found.'), 404
        rows = conn.execute(
            '''
            SELECT q.queue_id, q.student_id, p.name, p.elo, q.joined_at
            FROM queue q
            JOIN players p USING (student_id)
            WHERE q.session_id = %s
            ORDER BY q.joined_at, q.queue_id
            ''',
            (session_id,),
        ).fetchall()
    return jsonify(queue=[{'position': position, **row} for position, row in enumerate(rows, start=1)])


@bp.post('/<int:session_id>/queue')
@login_required
def join_queue(session_id):
    me = session['student_id']
    student_id = json_body().get('student_id', me)
    if not isinstance(student_id, str):
        return jsonify(error='student_id must be text.'), 400
    with get_conn() as conn:
        if student_id != me and not is_manager(conn, me):
            return jsonify(error='Only managers can add other players to a queue.'), 403
        game = conn.execute(
            'SELECT is_active FROM game_sessions WHERE session_id = %s', (session_id,)
        ).fetchone()
        if not game:
            return jsonify(error='Session not found.'), 404
        if not game['is_active']:
            return jsonify(error='This session is not active.'), 409
        entry = conn.execute(
            'INSERT INTO queue (session_id, student_id) VALUES (%s, %s) '
            'RETURNING queue_id, session_id, student_id, joined_at',
            (session_id, student_id),
        ).fetchone()
    return jsonify(entry=entry), 201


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
