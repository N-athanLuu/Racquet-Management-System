"""Leaderboard: every player ordered by elo."""

from flask import Blueprint, jsonify, request
from psycopg.rows import dict_row

from auth import login_required
from db import get_conn
from ranking import rank_info

bp = Blueprint('leaderboard', __name__, url_prefix = '/api/leaderboard')

DEFAULT_LIMIT = 50
MAX_LIMIT = 100

@bp.get('')
@login_required
def get_leaderboard():
    limit = request.args.get('limit', DEFAULT_LIMIT, type=int)
    limit = max(1, min(limit, MAX_LIMIT))
    with get_conn() as conn:
        conn.row_factory = dict_row
        rows = conn.execute(
            '''
            SELECT l.rank, p.student_id, p.name,
            p.class_year, p.elo, p.total_games
            FROM leaderboard l
            JOIN players p USING (student_id)
            ORDER BY l.rank, p.name
            LIMIT %s
            ''',
            (limit,),
        ).fetchall()
    return jsonify(players=[{**row, **rank_info(row['elo'])} for row in rows])