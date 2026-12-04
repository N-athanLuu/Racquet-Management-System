"""Matches. Anyone logged in can view them; only managers can start, finish or cancel them."""

from flask import Blueprint, jsonify, request
from psycopg.rows import dict_row

from auth import login_required, manager_required
from db import get_conn
from queues import QUEUE_ORDER
from ranking import bracket_for, elo_after_match, rank_info, rank_name
from validation import json_body, to_int

bp = Blueprint('matches', __name__, url_prefix='/api/matches')

MATCH_SELECT = '''
    SELECT m.match_id, m.session_id, m.court_id, c.court_name,
           m.player1_id, p1.name AS player1_name,
           m.player2_id, p2.name AS player2_name,
           m.winner_id, m.started_at, m.ended_at,
           CASE WHEN m.ended_at IS NULL THEN 'in_progress'
                WHEN m.winner_id IS NULL THEN 'cancelled'
                ELSE 'finished' END AS status
    FROM matches m
    JOIN courts c ON c.court_id = m.court_id
    JOIN players p1 ON p1.student_id = m.player1_id
    JOIN players p2 ON p2.student_id = m.player2_id
'''


def fetch_match(conn, match_id):
    return conn.execute(MATCH_SELECT + ' WHERE m.match_id = %s', (match_id,)).fetchone()


def lock_unfinished_match(conn, match_id):
    """Lock a match row. Returns (match, error_response); error_response is None if it can be ended."""
    match = conn.execute(
        'SELECT player1_id, player2_id, ended_at FROM matches WHERE match_id = %s FOR UPDATE',
        (match_id,),
    ).fetchone()
    if not match:
        return None, (jsonify(error='Match not found.'), 404)
    if match['ended_at'] is not None:
        return None, (jsonify(error='This match is already over.'), 409)
    return match, None


@bp.get('')
@login_required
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
        conn.row_factory = dict_row
        rows = conn.execute(
            MATCH_SELECT + where + ' ORDER BY (m.ended_at IS NULL) DESC, m.started_at DESC LIMIT 100',
            params,
        ).fetchall()
    return jsonify(matches=rows)


@bp.post('')
@manager_required
def start_match():
    """Put the first two players in a session's queue on a free court."""
    data = json_body()
    session_id, court_id = to_int(data.get('session_id')), to_int(data.get('court_id'))
    if session_id is None or court_id is None:
        return jsonify(error='session_id and court_id are required.'), 400
    with get_conn() as conn:
        conn.row_factory = dict_row
        game = conn.execute(
            'SELECT is_active FROM game_sessions WHERE session_id = %s FOR SHARE', (session_id,)
        ).fetchone()
        if not game:
            return jsonify(error='Session not found.'), 404
        if not game['is_active']:
            return jsonify(error='This session is not active.'), 409
        # Locking the court stops two managers starting matches on it at the same time.
        court = conn.execute(
            'SELECT active_session_id FROM courts WHERE court_id = %s FOR UPDATE', (court_id,)
        ).fetchone()
        if not court:
            return jsonify(error='Court not found.'), 404
        if court['active_session_id'] not in (None, session_id):
            return jsonify(error='This court is assigned to a different session.'), 409
        if conn.execute(
            'SELECT 1 FROM matches WHERE court_id = %s AND ended_at IS NULL', (court_id,)
        ).fetchone():
            return jsonify(error='This court already has a match in progress.'), 409
        # SKIP LOCKED: if another manager is taking players at the same moment, take the next two.
        players = conn.execute(
            f'SELECT queue_id, student_id FROM queue WHERE session_id = %s '
            f'ORDER BY {QUEUE_ORDER} LIMIT 2 FOR UPDATE SKIP LOCKED',
            (session_id,),
        ).fetchall()
        if len(players) < 2:
            return jsonify(error='At least two players must be waiting in the queue.'), 409
        conn.execute('DELETE FROM queue WHERE queue_id = ANY(%s)', ([p['queue_id'] for p in players],))
        match_id = conn.execute(
            'INSERT INTO matches (session_id, court_id, player1_id, player2_id) '
            'VALUES (%s, %s, %s, %s) RETURNING match_id',
            (session_id, court_id, players[0]['student_id'], players[1]['student_id']),
        ).fetchone()['match_id']
        match = fetch_match(conn, match_id)
    return jsonify(match=match), 201


@bp.post('/<int:match_id>/result')
@manager_required
def report_result(match_id):
    winner_id = json_body().get('winner_id')
    if not isinstance(winner_id, str):
        return jsonify(error='winner_id is required.'), 400
    with get_conn() as conn:
        conn.row_factory = dict_row
        match, error = lock_unfinished_match(conn, match_id)
        if error:
            return error
        if winner_id not in (match['player1_id'], match['player2_id']):
            return jsonify(error='The winner must be one of the two players.'), 400
        # Lock both players in a fixed order so two results at once cannot deadlock.
        players = conn.execute(
            'SELECT student_id, elo FROM players WHERE student_id = ANY(%s) ORDER BY student_id FOR UPDATE',
            ([match['player1_id'], match['player2_id']],),
        ).fetchall()
        results = []
        for player in players:
            won = player['student_id'] == winner_id
            old_elo = player['elo']
            new_elo = elo_after_match(old_elo, won)
            conn.execute(
                'UPDATE players SET elo = %s, total_games = total_games + 1 WHERE student_id = %s',
                (new_elo, player['student_id']),
            )
            conn.execute(
                'INSERT INTO elo_history (student_id, match_id, old_elo, new_elo, elo_change) '
                'VALUES (%s, %s, %s, %s, %s)',
                (player['student_id'], match_id, old_elo, new_elo, new_elo - old_elo),
            )
            results.append({
                'student_id': player['student_id'],
                'won': won,
                'old_elo': old_elo,
                'elo_change': new_elo - old_elo,
                'old_rank': rank_name(bracket_for(old_elo)),
                **rank_info(new_elo),
            })
        conn.execute(
            'UPDATE matches SET winner_id = %s, ended_at = NOW() WHERE match_id = %s',
            (winner_id, match_id),
        )
        finished = fetch_match(conn, match_id)
    return jsonify(match=finished, players=results)


@bp.post('/<int:match_id>/cancel')
@manager_required
def cancel_match(match_id):
    """End a match with no winner (e.g. a no-show). Nobody's elo changes."""
    with get_conn() as conn:
        conn.row_factory = dict_row
        _, error = lock_unfinished_match(conn, match_id)
        if error:
            return error
        conn.execute('UPDATE matches SET ended_at = NOW() WHERE match_id = %s', (match_id,))
        match = fetch_match(conn, match_id)
    return jsonify(match=match)
