# Players: list, search, profile, edit, delete (tables: players, elo_history, matches)
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from api.ranking import rank_info
from api.validation import json_body, to_int
from auth import is_manager, login_required, manager_required
from db import get_conn

bp = Blueprint('players', __name__, url_prefix='/api/players')

SORT_COLUMNS = {
    'name': 'name',
    'elo': 'elo DESC',
    'class_year': 'class_year',
    'total_games': 'total_games DESC',
}


# SELECT: all players, with search and sort
@bp.get('')
def list_players():
    search = request.args.get('search', '').strip()
    sort = request.args.get('sort', 'name')
    if sort not in SORT_COLUMNS:
        return jsonify(error='Sort must be one of: ' + ', '.join(SORT_COLUMNS)), 400
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT student_id, name, class_year, elo, total_games FROM players '
            'WHERE name LIKE %s OR student_id LIKE %s '
            f'ORDER BY {SORT_COLUMNS[sort]}, name',
            (f'%{search}%', f'%{search}%'),
        ).fetchall()
    return jsonify(players=[{**row, **rank_info(row['elo'])} for row in rows])


# SELECT: your own profile
@bp.get('/me')
@login_required
def my_profile():
    return get_profile(session['student_id'])


# UPDATE: change your own password
@bp.patch('/me/password')
@login_required
def change_password():
    data = json_body()
    current, new = data.get('current_password'), data.get('new_password')
    if not isinstance(current, str) or not isinstance(new, str):
        return jsonify(error='Current and new password are required.'), 400
    if not 8 <= len(new) <= 128:
        return jsonify(error='Password must be 8-128 characters.'), 400
    me = session['student_id']
    with get_conn() as conn:
        player = conn.execute('SELECT password FROM players WHERE student_id = %s', (me,)).fetchone()
        if not player or not check_password_hash(player['password'], current):
            return jsonify(error='Current password is incorrect.'), 403
        conn.execute(
            'UPDATE players SET password = %s WHERE student_id = %s', (generate_password_hash(new), me)
        )
    return jsonify(message='Password changed.')


# SELECT: one player with position, wins, losses
@bp.get('/<student_id>')
def get_profile(student_id):
    with get_conn() as conn:
        player = conn.execute(
            '''
            SELECT p.student_id, p.name, p.class_year, p.elo, p.total_games,
                   l.rank AS leaderboard_position,
                   (SELECT COUNT(*) FROM elo_history h WHERE h.student_id = p.student_id AND h.elo_change > 0) AS wins
            FROM players p
            JOIN leaderboard l USING (student_id)
            WHERE p.student_id = %s
            ''',
            (student_id,),
        ).fetchone()
    if not player:
        return jsonify(error='Player not found.'), 404
    return jsonify(player={**player, **rank_info(player['elo']), 'losses': player['total_games'] - player['wins']})


# SELECT: elo after each match (for the graph)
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


# UPDATE: name, student ID, class year (elo: managers only)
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
        if 'student_id' in data:
            new_id = data['student_id']
            if not isinstance(new_id, str) or len(new_id.strip()) != 9 or not new_id.strip().isdigit():
                return jsonify(error='Student ID must be 9 digits.'), 400
            fields['student_id'] = new_id.strip()
            taken = conn.execute('SELECT 1 FROM players WHERE student_id = %s', (fields['student_id'],)).fetchone()
            if taken and fields['student_id'] != student_id:
                return jsonify(error='That student ID is already taken.'), 409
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
        conn.execute(f'UPDATE players SET {assignments} WHERE student_id = %(old_id)s', {**fields, 'old_id': student_id})
        updated = conn.execute(
            'SELECT student_id, name, class_year, elo, total_games FROM players WHERE student_id = %s',
            (fields.get('student_id', student_id),),
        ).fetchone()
    if not updated:
        return jsonify(error='Player not found.'), 404
    if student_id == me:
        session['student_id'] = updated['student_id']
    return jsonify(player={**updated, **rank_info(updated['elo'])})


# DELETE: remove a player with no matches (managers)
@bp.delete('/<student_id>')
@manager_required
def delete_player(student_id):
    with get_conn() as conn:
        played = conn.execute(
            'SELECT 1 FROM matches WHERE %s IN (player1_id, player2_id, player3_id, player4_id) LIMIT 1',
            (student_id,),
        ).fetchone()
        if played:
            return jsonify(error='This player has match history and cannot be deleted.'), 409
        deleted = conn.execute('DELETE FROM players WHERE student_id = %s', (student_id,)).rowcount
    if deleted == 0:
        return jsonify(error='Player not found.'), 404
    return jsonify(message='Player deleted.')
