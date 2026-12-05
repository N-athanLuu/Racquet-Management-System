from flask import Blueprint, jsonify, request

from api.ranking import elo_after_match
from api.validation import json_body, to_int
from auth import manager_required
from db import get_conn

bp = Blueprint('matches', __name__, url_prefix='/api/matches')

MATCH_SELECT = '''
    SELECT m.match_id, m.session_id, m.court_id, c.court_name,
           m.player1_id, p1.name AS player1_name,
           m.player2_id, p2.name AS player2_name,
           m.winner_id, m.started_at, m.ended_at,
           CASE WHEN m.ended_at IS NULL THEN 'in_progress' ELSE 'finished' END AS status
    FROM matches m
    JOIN courts c ON c.court_id = m.court_id
    JOIN players p1 ON p1.student_id = m.player1_id
    JOIN players p2 ON p2.student_id = m.player2_id
'''


def fetch_match(conn, match_id):
    return conn.execute(MATCH_SELECT + ' WHERE m.match_id = %s', (match_id,)).fetchone()


@bp.get('')
def list_matches():
    conditions, params = [], []
    if request.args.get('session_id'):
        session_id = to_int(request.args['session_id'])
        if session_id is None:
            return jsonify(error='session_id must be a number.'), 400
        conditions.append('m.session_id = %s')
        params.append(session_id)
    if request.args.get('active') == 'true':
        conditions.append('m.ended_at IS NULL')
    where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
    with get_conn() as conn:
        rows = conn.execute(
            MATCH_SELECT + where + ' ORDER BY (m.ended_at IS NULL) DESC, m.started_at DESC LIMIT 100',
            params,
        ).fetchall()
    return jsonify(matches=rows)


@bp.get('/<int:match_id>')
def get_match(match_id):
    with get_conn() as conn:
        match = fetch_match(conn, match_id)
    if not match:
        return jsonify(error='Match not found.'), 404
    return jsonify(match=match)


@bp.post('')
@manager_required
def create_match():
    data = json_body()
    session_id, court_id = to_int(data.get('session_id')), to_int(data.get('court_id'))
    player1_id, player2_id = data.get('player1_id'), data.get('player2_id')
    if session_id is None or court_id is None:
        return jsonify(error='session_id and court_id are required.'), 400
    if not isinstance(player1_id, str) or not isinstance(player2_id, str):
        return jsonify(error='player1_id and player2_id are required.'), 400
    if player1_id == player2_id:
        return jsonify(error='A match needs two different players.'), 400
    with get_conn() as conn:
        match_id = conn.execute(
            'INSERT INTO matches (session_id, court_id, player1_id, player2_id) '
            'VALUES (%s, %s, %s, %s) RETURNING match_id',
            (session_id, court_id, player1_id, player2_id),
        ).fetchone()['match_id']
        conn.execute(
            'DELETE FROM queue WHERE session_id = %s AND student_id IN (%s, %s)',
            (session_id, player1_id, player2_id),
        )
        match = fetch_match(conn, match_id)
    return jsonify(match=match), 201


@bp.patch('/<int:match_id>')
@manager_required
def finish_match(match_id):
    winner_id = json_body().get('winner_id')
    if not isinstance(winner_id, str):
        return jsonify(error='winner_id is required.'), 400
    with get_conn() as conn:
        match = conn.execute(
            'SELECT player1_id, player2_id, ended_at FROM matches WHERE match_id = %s FOR UPDATE',
            (match_id,),
        ).fetchone()
        if not match:
            return jsonify(error='Match not found.'), 404
        if match['ended_at'] is not None:
            return jsonify(error='This match is already over.'), 409
        if winner_id not in (match['player1_id'], match['player2_id']):
            return jsonify(error='The winner must be one of the two players.'), 400
        results = []
        for student_id in (match['player1_id'], match['player2_id']):
            old_elo = conn.execute('SELECT elo FROM players WHERE student_id = %s', (student_id,)).fetchone()['elo']
            new_elo = elo_after_match(old_elo, won=student_id == winner_id)
            conn.execute(
                'UPDATE players SET elo = %s, total_games = total_games + 1 WHERE student_id = %s',
                (new_elo, student_id),
            )
            change = {'student_id': student_id, 'old_elo': old_elo, 'new_elo': new_elo, 'elo_change': new_elo - old_elo}
            conn.execute(
                'INSERT INTO elo_history (student_id, match_id, old_elo, new_elo, elo_change) '
                'VALUES (%(student_id)s, %(match_id)s, %(old_elo)s, %(new_elo)s, %(elo_change)s)',
                {**change, 'match_id': match_id},
            )
            results.append(change)
        conn.execute(
            'UPDATE matches SET winner_id = %s, ended_at = NOW() WHERE match_id = %s',
            (winner_id, match_id),
        )
        finished = fetch_match(conn, match_id)
    return jsonify(match=finished, players=results)


@bp.delete('/<int:match_id>')
@manager_required
def delete_match(match_id):
    with get_conn() as conn:
        deleted = conn.execute(
            'DELETE FROM matches WHERE match_id = %s RETURNING match_id', (match_id,)
        ).fetchone()
    if not deleted:
        return jsonify(error='Match not found.'), 404
    return jsonify(message='Match deleted.')
