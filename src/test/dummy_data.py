import os

import psycopg
from werkzeug.security import generate_password_hash

DATABASE_URL = os.environ.get('DATABASE_URL', 'postgresql://tennis:tennis@localhost:5432/tennis')

PLAYERS = [
    ('017966338', 'jeffery', 3),
    ('017966339', 'maria', 2),
    ('017966340', 'kevin', 4),
    ('017966341', 'priya', 1),
]

with psycopg.connect(DATABASE_URL) as conn:
    password_hash = generate_password_hash('password123')
    for student_id, name, class_year in PLAYERS:
        conn.execute(
            'INSERT INTO players (student_id, name, class_year, password) VALUES (%s, %s, %s, %s) '
            'ON CONFLICT (student_id) DO NOTHING',
            (student_id, name, class_year, password_hash),
        )
    conn.execute('INSERT INTO courts (court_name) VALUES (%s), (%s) ON CONFLICT DO NOTHING', ('Court 1', 'Court 2'))
    for row in conn.execute('SELECT student_id, name, elo FROM players ORDER BY student_id'):
        print(row)
