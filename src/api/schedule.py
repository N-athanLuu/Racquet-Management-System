# Weekly schedule (table: schedule)
from flask import Blueprint, jsonify

from db import get_conn

bp = Blueprint('schedule', __name__, url_prefix='/api/schedule')


# SELECT: the weekly schedule
@bp.get('')
def get_schedule():
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT schedule_id, sport, weekday, label, location, start_time, end_time '
            'FROM schedule ORDER BY weekday, start_time'
        ).fetchall()
    return jsonify(schedule=rows)
