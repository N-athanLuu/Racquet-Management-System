"""Player profiles: leaderboard position, rank, name, and class year"""

from flask import Blueprint, jsonify, session
from psycopg.rows import dict_row

from auth import login_required
from db import get_conn
from ranking import rank_info

bp = Blueprint('profiles', __name__, url_prefix='/api/players')

RECENT_HISTORY = 10

@bp.get('/me')
@login_required
def my_profile():
    return get_profile(session['student_id'])

@bp.get('/<student_id>')
@login_required
def get_profile(student_id):
    with get_conn() as conn:
        conn.row_factory = dict_row
        player = conn.execute(
            '''
            SELECT p.student_id, p.name, p.class_year,
            p.elo, p.total_games,
                l.rank AS leaderboard_position,
                (SELECT COUNT(*) FROM matches m WHERE m.winner_id = p.student_id) AS wins
            FROM players p
            JOIN leaderboard l USING (student_id)
            WHERE p.student_id = %s
            ''',
            (student_id,),
        ).fetchone()
        if not player:
            return jsonify(error='Player not found.'), 404
        history = conn.execute(
            '''
            SELECT match_id, old_elo, new_elo, elo_change,
            created_at
            FROM elo_history
            WHERE student_id = %s
            ORDER BY created_at DESC, history_id DESC
            LIMIT %s
            ''',
            (student_id, RECENT_HISTORY),
        ).fetchall()
    return jsonify(
        player = {
            **player,
            **rank_info(player['elo']),
            'losses': player['total_games'] - player['wins'],
        },
        recent_elo=history,
    )