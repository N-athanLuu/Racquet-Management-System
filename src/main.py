# App setup: settings, routes, database error handling
import os
import secrets
from datetime import date, time, timedelta

import psycopg
from flask import Flask, jsonify, render_template
from flask.json.provider import DefaultJSONProvider
from psycopg import errors
from werkzeug.middleware.proxy_fix import ProxyFix

from api.courts import bp as courts_bp
from api.leaderboard import bp as leaderboard_bp
from api.matches import bp as matches_bp
from api.profiles import bp as players_bp
from api.queues import bp as queues_bp
from api.schedule import bp as schedule_bp
from api.sessions import bp as sessions_bp
from api.visuals import bp as visuals_bp
from auth import bp as auth_bp


class JSONProvider(DefaultJSONProvider):
    @staticmethod
    def default(value):
        if isinstance(value, (date, time)):
            return value.isoformat()
        return DefaultJSONProvider.default(value)


app = Flask(__name__)
app.json = JSONProvider(app)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

app.config.update(
    SECRET_KEY=os.environ.get('SECRET_KEY') or secrets.token_hex(32),
    PREFERRED_URL_SCHEME='https',
    SESSION_COOKIE_SECURE=os.environ.get('COOKIE_SECURE', '1') == '1',
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Strict',
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)

for blueprint in (auth_bp, players_bp, leaderboard_bp, sessions_bp, courts_bp, queues_bp, matches_bp, schedule_bp, visuals_bp):
    app.register_blueprint(blueprint)


# database errors -> plain messages
@app.errorhandler(errors.UniqueViolation)
def unique_violation(error):
    return jsonify(error='Already exists.'), 409


@app.errorhandler(errors.ForeignKeyViolation)
def foreign_key_violation(error):
    return jsonify(error='A related record is missing or still in use.'), 409


@app.errorhandler(errors.CheckViolation)
def check_violation(error):
    return jsonify(error='A value is out of the allowed range.'), 400


# any other database error, including no connection
@app.errorhandler(psycopg.Error)
def database_error(error):
    app.logger.error('Database operation failed: %s', type(error).__name__)
    return jsonify(error='The database is unavailable. Please try again later.'), 503


VERSION = secrets.token_hex(4)


@app.get('/')
def index():
    return render_template('index.html', version=VERSION)
