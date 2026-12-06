# Leaderboard: players ranked by elo (view: leaderboard)
from flask import Blueprint, jsonify, request

from api.ranking import rank_info
from db import get_conn

bp = Blueprint('leaderboard', __name__, url_prefix='/api/leaderboard')

DEFAULT_LIMIT = 50
MAX_LIMIT = 100
SORT_COLUMNS = {'elo': 'p.elo', 'rank': 'p.elo', 'class_year': 'p.class_year'}


# SELECT: players with wins and losses (?search= by name with LIKE, ?sort= elo, rank or class_year, ?order= asc or desc)
@bp.get('')
def get_leaderboard():
    limit = request.args.get('limit', DEFAULT_LIMIT, type=int)
    limit = max(1, min(limit, MAX_LIMIT))
    search = request.args.get('search', '').strip()
    pattern = search if '%' in search or '_' in search else f'%{search}%'
    sort = request.args.get('sort', 'elo')
    if sort not in SORT_COLUMNS:
        return jsonify(error='Sort must be one of: ' + ', '.join(SORT_COLUMNS)), 400
    direction = 'ASC' if request.args.get('order') == 'asc' else 'DESC'
    with get_conn() as conn:
        rows = conn.execute(
            f'''
            SELECT l.rank AS leaderboard_position, p.student_id, p.name,
                   p.class_year, p.elo, p.total_games,
                   (SELECT COUNT(*) FROM elo_history h
                    WHERE h.student_id = p.student_id AND h.elo_change > 0) AS wins
            FROM leaderboard l
            JOIN players p USING (student_id)
            WHERE p.name LIKE %s
            ORDER BY {SORT_COLUMNS[sort]} {direction}, p.name
            LIMIT %s
            ''',
            (pattern, limit),
        ).fetchall()
    return jsonify(players=[
        {**row, **rank_info(row['elo']), 'losses': row['total_games'] - row['wins']} for row in rows
    ])
