# CLI script to insert manager, (cmd: docker compose exec web python src/create_manager.py)
import os
import sys
from getpass import getpass

import psycopg
from werkzeug.security import generate_password_hash

DATABASE_URL = os.environ.get('DATABASE_URL', 'postgresql://tennis:tennis@localhost:5432/tennis')

if __name__ == '__main__':
    student_id = input('Enter student_id: ').strip()
    manager_name = input('Enter manager name: ').strip()
    class_year = input('Enter class year (blank for none): ').strip() or None
    password = getpass('Enter password: ')
    confirm = getpass('Confirm password: ')
    while password != confirm:
        print('Passwords do not match. Try again.')
        password = getpass('Enter password: ')
        confirm = getpass('Confirm password: ')

    try:
        with psycopg.connect(DATABASE_URL) as conn:
            exists = conn.execute('SELECT 1 FROM players WHERE student_id = %s', (student_id,)).fetchone()
            if exists:
                conn.execute('UPDATE players SET is_manager = TRUE WHERE student_id = %s', (student_id,))
            else:
                conn.execute(
                    'INSERT INTO players (student_id, name, class_year, password, is_manager) '
                    'VALUES (%s, %s, %s, %s, TRUE)',
                    (student_id, manager_name, class_year, generate_password_hash(password)),
                )
    except psycopg.OperationalError:
        sys.exit('Could not connect to the database. Is it running? Check DATABASE_URL.')
    except psycopg.Error as error:
        sys.exit(f'The database rejected this account: {type(error).__name__}.')

    print(f'\n{manager_name} ({student_id}) is now a manager.')
