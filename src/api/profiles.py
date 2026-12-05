from flask import Blueprint, jsonify, session

from api.ranking import rank_info
from api.validation import json_body, to_int
from auth import is_manager, login_required, manager_required
from db import get_conn

bp = Blueprint('players', __name__, url_prefix='/api/players')


@bp.get('')
def list_players():
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT student_id, name, class_year, elo, total_games FROM players ORDER BY name'
        ).fetchall()
    return jsonify(players=[{**row, **rank_info(row['elo'])} for row in rows])


@bp.get('/me')
@login_required
def my_profile():
    return get_profile(session['student_id'])


@bp.get('/<student_id>')
def get_profile(student_id):
    with get_conn() as conn:
        player = conn.execute(
            '''
            SELECT p.student_id, p.name, p.class_year, p.elo, p.total_games,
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
    return jsonify(player={**player, **rank_info(player['elo']), 'losses': player['total_games'] - player['wins']})


@bp.get('/<student_id>/elo')
def get_elo_history(student_id):
    with get_conn() as conn:
        if not conn.execute('SELECT 1 FROM players WHERE student_id = %s', (student_id,)).fetchone():
            return jsonify(error='Player not found.'), 404
        history = conn.execute(
            '''
            SELECT history_id, match_id, old_elo, new_elo, elo_change, created_at
            FROM elo_history
            WHERE student_id = %s
            ORDER BY created_at DESC, history_id DESC
            ''',
            (student_id,),
        ).fetchall()
    return jsonify(elo_history=history)


@bp.patch('/<student_id>')
@login_required
def update_player(student_id):
    data = json_body()
    me = session['student_id']
    with get_conn() as conn:
        manager = is_manager(conn, me)
        if student_id != me and not manager:
            return jsonify(error='You can only edit your own profile.'), 403
        fields = {}
        if 'name' in data:
            name = data['name']
            if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
                return jsonify(error='Name is required (up to 100 characters).'), 400
            fields['name'] = name.strip()
        if 'class_year' in data:
            if data['class_year'] in (None, ''):
                fields['class_year'] = None
            else:
                fields['class_year'] = to_int(data['class_year'])
                if fields['class_year'] is None:
                    return jsonify(error='Class year must be a number.'), 400
        if 'elo' in data:
            if not manager:
                return jsonify(error='Only managers can change elo.'), 403
            fields['elo'] = to_int(data['elo'])
            if fields['elo'] is None:
                return jsonify(error='Elo must be a number.'), 400
        if not fields:
            return jsonify(error='Nothing to change.'), 400
        assignments = ', '.join(f'{column} = %({column})s' for column in fields)
        updated = conn.execute(
            f'UPDATE players SET {assignments} WHERE student_id = %(student_id)s '
            'RETURNING student_id, name, class_year, elo, total_games',
            {**fields, 'student_id': student_id},
        ).fetchone()
    if not updated:
        return jsonify(error='Player not found.'), 404
    return jsonify(player={**updated, **rank_info(updated['elo'])})


@bp.delete('/<student_id>')
@manager_required
def delete_player(student_id):
    with get_conn() as conn:
        deleted = conn.execute(
            'DELETE FROM players WHERE student_id = %s RETURNING student_id', (student_id,)
        ).fetchone()
    if not deleted:
        return jsonify(error='Player not found.'), 404
    return jsonify(message='Player deleted.')
