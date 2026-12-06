# Sign up, log in, log out, access checks (table: players)
import secrets
import time
from collections import defaultdict
from functools import wraps

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from api.validation import json_body, to_int
from db import get_conn

bp = Blueprint('auth', __name__, url_prefix='/api')

MAX_FAILED_LOGINS = 5
LOGIN_WINDOW_SECONDS = 15 * 60
DUMMY_HASH = generate_password_hash(secrets.token_hex(16))

failed_logins = defaultdict(list)


# 5 wrong passwords from one IP = wait 15 minutes
def too_many_failures(ip):
    cutoff = time.monotonic() - LOGIN_WINDOW_SECONDS
    failed_logins[ip] = [t for t in failed_logins[ip] if t > cutoff]
    return len(failed_logins[ip]) >= MAX_FAILED_LOGINS


# SELECT: is this player a manager
def is_manager(conn, student_id):
    return conn.execute(
        'SELECT 1 FROM players WHERE student_id = %s AND is_manager', (student_id,)
    ).fetchone() is not None


# put above a route: must be logged in
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get('student_id'):
            return jsonify(error='Please log in.'), 401
        return view(*args, **kwargs)
    return wrapper


# put above a route: must be a manager
def manager_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        student_id = session.get('student_id')
        if not student_id:
            return jsonify(error='Please log in.'), 401
        with get_conn() as conn:
            if not is_manager(conn, student_id):
                return jsonify(error='Only managers can do this.'), 403
        return view(*args, **kwargs)
    return wrapper


# block changes sent from other websites
@bp.before_app_request
def check_origin():
    if request.path.startswith('/api/') and request.method in ('POST', 'PATCH'):
        origin = request.headers.get('Origin')
        if origin and origin != request.host_url.rstrip('/'):
            return jsonify(error='Request origin is not allowed.'), 403
        if not request.is_json:
            return jsonify(error='JSON is required.'), 415


# SELECT: who is logged in
@bp.get('/session')
@login_required
def current_session():
    with get_conn() as conn:
        player = conn.execute(
            'SELECT student_id, name, class_year, is_manager FROM players WHERE student_id = %s',
            (session['student_id'],),
        ).fetchone()
    if not player:
        session.clear()
        return jsonify(error='Please log in.'), 401
    return jsonify(user=player)


# INSERT: new player, password stored as a hash
@bp.post('/signup')
def signup():
    data = json_body()
    student_id, name, password = (data.get(key) for key in ('student_id', 'name', 'password'))
    if not all(isinstance(value, str) for value in (student_id, name, password)):
        return jsonify(error='Student ID, name and password are required.'), 400
    student_id, name = student_id.strip(), name.strip()
    if len(student_id) != 9 or not student_id.isdigit():
        return jsonify(error='Student ID must be 9 digits.'), 400
    if not name or len(name) > 100:
        return jsonify(error='Name is required (up to 100 characters).'), 400
    if not 8 <= len(password) <= 128:
        return jsonify(error='Password must be 8-128 characters.'), 400
    class_year = None
    if data.get('class_year') not in (None, ''):
        class_year = to_int(data['class_year'])
        if class_year is None:
            return jsonify(error='Class year must be a number.'), 400
    with get_conn() as conn:
        created = conn.execute(
            'INSERT INTO players (student_id, name, class_year, password) VALUES (%s, %s, %s, %s) '
            'ON CONFLICT (student_id) DO NOTHING RETURNING student_id',
            (student_id, name, class_year, generate_password_hash(password)),
        ).fetchone()
    if not created:
        return jsonify(error='This student ID already has an account. Please log in.'), 409
    return jsonify(message='Account created. Please log in.'), 201


# SELECT: find the player, check the password
@bp.post('/login')
def login():
    ip = request.remote_addr or 'unknown'
    if too_many_failures(ip):
        return jsonify(error='Too many failed logins. Try again in 15 minutes.'), 429
    data = json_body()
    student_id, password = data.get('student_id'), data.get('password')
    if not isinstance(student_id, str) or not isinstance(password, str) or len(password) > 128:
        return jsonify(error='Enter your student ID and password.'), 400
    with get_conn() as conn:
        player = conn.execute(
            'SELECT student_id, name, class_year, is_manager, password FROM players WHERE student_id = %s',
            (student_id.strip(),),
        ).fetchone()
    if not check_password_hash(player['password'] if player else DUMMY_HASH, password):
        failed_logins[ip].append(time.monotonic())
        return jsonify(error='Incorrect student ID or password.'), 401
    session.clear()
    session['student_id'] = player['student_id']
    session.permanent = True
    del player['password']
    return jsonify(user=player)


# clear the login cookie
@bp.post('/logout')
def logout():
    session.clear()
    return jsonify(message='Logged out.')
