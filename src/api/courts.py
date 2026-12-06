# Courts (table: courts)
from flask import Blueprint, jsonify

from api.validation import json_body
from auth import manager_required
from db import get_conn

bp = Blueprint('courts', __name__, url_prefix='/api/courts')

COLUMNS = 'court_id, court_name, sport'
SPORTS = ['Tennis', 'Pickleball', 'Badminton']


def read_fields(data, partial):
    fields = {}
    if 'court_name' in data or not partial:
        name = data.get('court_name')
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            return None, 'Court name is required (up to 100 characters).'
        fields['court_name'] = name.strip()
    if 'sport' in data:
        if data['sport'] not in SPORTS:
            return None, 'Sport must be Tennis, Pickleball or Badminton.'
        fields['sport'] = data['sport']
    return fields, None


# SELECT: all courts
@bp.get('')
def list_courts():
    with get_conn() as conn:
        rows = conn.execute(f'SELECT {COLUMNS} FROM courts ORDER BY court_name').fetchall()
    return jsonify(courts=rows)


# SELECT: one court
@bp.get('/<int:court_id>')
def get_court(court_id):
    with get_conn() as conn:
        row = conn.execute(f'SELECT {COLUMNS} FROM courts WHERE court_id = %s', (court_id,)).fetchone()
    if not row:
        return jsonify(error='Court not found.'), 404
    return jsonify(court=row)


# INSERT: add a court (managers)
@bp.post('')
@manager_required
def create_court():
    fields, error = read_fields(json_body(), partial=False)
    if error:
        return jsonify(error=error), 400
    fields.setdefault('sport', 'Tennis')
    with get_conn() as conn:
        conn.execute('INSERT INTO courts (court_name, sport) VALUES (%(court_name)s, %(sport)s)', fields)
        row = conn.execute(f'SELECT {COLUMNS} FROM courts WHERE court_name = %s', (fields['court_name'],)).fetchone()
    return jsonify(court=row), 201


# UPDATE: rename a court or change its sport (managers)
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
        conn.execute(f'UPDATE courts SET {assignments} WHERE court_id = %(court_id)s', {**fields, 'court_id': court_id})
        row = conn.execute(f'SELECT {COLUMNS} FROM courts WHERE court_id = %s', (court_id,)).fetchone()
    if not row:
        return jsonify(error='Court not found.'), 404
    return jsonify(court=row)


# DELETE: remove a court (managers)
@bp.delete('/<int:court_id>')
@manager_required
def delete_court(court_id):
    with get_conn() as conn:
        deleted = conn.execute('DELETE FROM courts WHERE court_id = %s', (court_id,)).rowcount
    if deleted == 0:
        return jsonify(error='Court not found.'), 404
    return jsonify(message='Court deleted.')
