# Elo graph image, drawn with matplotlib (table: elo_history)
import io

from flask import Blueprint, send_file
from matplotlib.figure import Figure

from db import get_conn

bp = Blueprint('visuals', __name__, url_prefix='/api/players')


# SELECT: a player's elo after each match, returned as a PNG line graph
@bp.get('/<student_id>/elo.png')
def elo_graph(student_id):
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT new_elo FROM elo_history WHERE student_id = %s ORDER BY created_at, history_id',
            (student_id,),
        ).fetchall()
    elos = [200] + [row['new_elo'] for row in rows]

    figure = Figure(figsize=(7, 3))
    axes = figure.subplots()
    axes.plot(range(len(elos)), elos, color='#125abb')
    axes.set_xlabel('Matches played')
    axes.set_ylabel('Elo')
    axes.grid(alpha=0.3)

    image = io.BytesIO()
    figure.savefig(image, format='png', dpi=120, bbox_inches='tight')
    image.seek(0)
    return send_file(image, mimetype='image/png')
