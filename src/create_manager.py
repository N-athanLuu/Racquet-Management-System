import os
from getpass import getpass

import psycopg
from werkzeug.security import generate_password_hash

DATABASE_URL = os.environ.get('DATABASE_URL', 'postgresql://tennis:tennis@localhost:5432/tennis')

if __name__ == '__main__':
    student_id = input('Enter student_id: ').strip()
    manager_name = input('Enter manager name: ').strip()
    class_year = input('Enter class year (blank for none): ').strip() or None
    password = getpass('Enter password: ')

    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(
            '''
            INSERT INTO players (student_id, name, class_year, password, is_manager)
            VALUES (%s, %s, %s, %s, TRUE)
            ON CONFLICT (student_id) DO UPDATE SET is_manager = TRUE
            ''',
            (student_id, manager_name, class_year, generate_password_hash(password)),
        )

    print(f'\n{manager_name} ({student_id}) is now a manager.')
