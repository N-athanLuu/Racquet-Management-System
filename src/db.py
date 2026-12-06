# Database connection (psycopg 3, plain SQL, no ORM)
import os

import psycopg
from psycopg.rows import dict_row


# open a connection: commits at the end of the "with" block, rolls back on error
def get_conn():
    return psycopg.connect(os.environ['DATABASE_URL'], row_factory=dict_row)
