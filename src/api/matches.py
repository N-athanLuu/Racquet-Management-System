# Matches: start, record the winner, update elo (tables: matches, players, elo_history, queue)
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
           m.player3_id, p3.name AS player3_name,
           m.player4_id, p4.name AS player4_name,
           m.winner_id, m.started_at, m.ended_at,
           CASE WHEN m.ended_at IS NULL THEN 'in_progress' ELSE 'finished' END AS status
    FROM matches m
    JOIN courts c ON c.court_id = m.court_id
    JOIN players p1 ON p1.student_id = m.player1_id
    JOIN players p2 ON p2.student_id = m.player2_id
    LEFT JOIN players p3 ON p3.student_id = m.player3_id
    LEFT JOIN players p4 ON p4.student_id = m.player4_id
'''


# SELECT: is this player in an unfinished match
def in_active_match(conn, student_id):
    return conn.execute(
        'SELECT 1 FROM matches WHERE ended_at IS NULL '
        'AND %s IN (player1_id, player2_id, player3_id, player4_id)', (student_id,)
    ).fetchone() is not None


def fetch_match(conn, match_id):
    return conn.execute(MATCH_SELECT + ' WHERE m.match_id = %s', (match_id,)).fetchone()


# SELECT: matches (filters: one session, unfinished only)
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


# SELECT: one match
@bp.get('/<int:match_id>')
def get_match(match_id):
    with get_conn() as conn:
        match = fetch_match(conn, match_id)
    if not match:
        return jsonify(error='Match not found.'), 404
    return jsonify(match=match)


# INSERT: start a match (managers), DELETE the players from queues
@bp.post('')
@manager_required
def create_match():
    data = json_body()
    session_id, court_id = to_int(data.get('session_id')), to_int(data.get('court_id'))
    player1_id, player2_id = data.get('player1_id'), data.get('player2_id')
    player3_id, player4_id = data.get('player3_id') or None, data.get('player4_id') or None
    if session_id is None or court_id is None:
        return jsonify(error='session_id and court_id are required.'), 400
    if not isinstance(player1_id, str) or not isinstance(player2_id, str):
        return jsonify(error='player1_id and player2_id are required.'), 400
    if (player3_id is None) != (player4_id is None):
        return jsonify(error='Doubles needs both player3_id and player4_id.'), 400
    players = [p for p in (player1_id, player2_id, player3_id, player4_id) if p is not None]
    if not all(isinstance(p, str) for p in players):
        return jsonify(error='Player IDs must be text.'), 400
    if len(set(players)) != len(players):
        return jsonify(error='Every player in a match must be different.'), 400
    with get_conn() as conn:
        court_busy = conn.execute(
            'SELECT 1 FROM matches WHERE court_id = %s AND ended_at IS NULL', (court_id,)
        ).fetchone()
        if court_busy:
            return jsonify(error='This court already has a match in progress.'), 409
        for student_id in players:
            if in_active_match(conn, student_id):
                return jsonify(error='One of these players is already in a match.'), 409
        match_id = conn.execute(
            'INSERT INTO matches (session_id, court_id, player1_id, player2_id, player3_id, player4_id) '
            'VALUES (%s, %s, %s, %s, %s, %s) RETURNING match_id',
            (session_id, court_id, player1_id, player2_id, player3_id, player4_id),
        ).fetchone()['match_id']
        for student_id in players:
            conn.execute('DELETE FROM queue WHERE student_id = %s', (student_id,))
        match = fetch_match(conn, match_id)
    return jsonify(match=match), 201


# UPDATE: record the winner (managers), UPDATE elo, INSERT elo_history
@bp.patch('/<int:match_id>')
@manager_required
def finish_match(match_id):
    winner_id = json_body().get('winner_id')
    if not isinstance(winner_id, str):
        return jsonify(error='winner_id is required.'), 400
    with get_conn() as conn:
        match = conn.execute(
            'SELECT player1_id, player2_id, player3_id, player4_id, ended_at '
            'FROM matches WHERE match_id = %s FOR UPDATE',
            (match_id,),
        ).fetchone()
        if not match:
            return jsonify(error='Match not found.'), 404
        if match['ended_at'] is not None:
            return jsonify(error='This match is already over.'), 409
        if winner_id not in (match['player1_id'], match['player2_id']):
            return jsonify(error='The winner must be player 1 or player 2 (their partner wins with them).'), 400
        side1 = [match['player1_id'], match['player3_id']]
        side2 = [match['player2_id'], match['player4_id']]
        winners = side1 if winner_id == match['player1_id'] else side2
        results = []
        for student_id in side1 + side2:
            if student_id is None:
                continue
            old_elo = conn.execute('SELECT elo FROM players WHERE student_id = %s', (student_id,)).fetchone()['elo']
            new_elo = elo_after_match(old_elo, won=student_id in winners)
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


# DELETE: remove a match (managers)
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
