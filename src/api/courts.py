from flask import Blueprint, jsonify

from api.validation import json_body, to_int
from auth import manager_required
from db import get_conn

bp = Blueprint('courts', __name__, url_prefix='/api/courts')

COLUMNS = 'court_id, court_name, active_session_id'


def read_fields(data, partial):
    fields = {}
    if 'court_name' in data or not partial:
        name = data.get('court_name')
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            return None, 'Court name is required (up to 100 characters).'
        fields['court_name'] = name.strip()
    if 'active_session_id' in data:
        if data['active_session_id'] in (None, ''):
            fields['active_session_id'] = None
        else:
            fields['active_session_id'] = to_int(data['active_session_id'])
            if fields['active_session_id'] is None:
                return None, 'active_session_id must be a number or empty.'
    return fields, None


@bp.get('')
def list_courts():
    with get_conn() as conn:
        rows = conn.execute(f'SELECT {COLUMNS} FROM courts ORDER BY court_name').fetchall()
    return jsonify(courts=rows)


@bp.get('/<int:court_id>')
def get_court(court_id):
    with get_conn() as conn:
        row = conn.execute(f'SELECT {COLUMNS} FROM courts WHERE court_id = %s', (court_id,)).fetchone()
    if not row:
        return jsonify(error='Court not found.'), 404
    return jsonify(court=row)


@bp.post('')
@manager_required
def create_court():
    fields, error = read_fields(json_body(), partial=False)
    if error:
        return jsonify(error=error), 400
    fields.setdefault('active_session_id', None)
    with get_conn() as conn:
        row = conn.execute(
            'INSERT INTO courts (court_name, active_session_id) '
            f'VALUES (%(court_name)s, %(active_session_id)s) RETURNING {COLUMNS}',
            fields,
        ).fetchone()
    return jsonify(court=row), 201


@bp.patch('/<int:court_id>')
@manager_required
def update_court(court_id):
    fields, error = read_fields(json_body(), partial=True)
    if error:
        return jsonify(error=error), 400
    if not fields:
        return jsonify(error='Nothing to change.'), 400
    assignments = ', '.join(f'{column} = %({column})s' for column in fields)
    with get_conn() as conn:
        row = conn.execute(
            f'UPDATE courts SET {assignments} WHERE court_id = %(court_id)s RETURNING {COLUMNS}',
            {**fields, 'court_id': court_id},
        ).fetchone()
    if not row:
        return jsonify(error='Court not found.'), 404
    return jsonify(court=row)


@bp.delete('/<int:court_id>')
@manager_required
def delete_court(court_id):
    with get_conn() as conn:
        deleted = conn.execute(
            'DELETE FROM courts WHERE court_id = %s RETURNING court_id', (court_id,)
        ).fetchone()
    if not deleted:
        return jsonify(error='Court not found.'), 404
    return jsonify(message='Court deleted.')
