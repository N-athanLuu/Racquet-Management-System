### Racquet Management System Web Application
by Carden Dang, Nathan Luu, Troy Quach

Access finalized web app through: https://racquet.byn8.app

### Project overview

A web application for running drop-in tennis, pickleball and badminton sessions for students. Players sign up with their student ID and queue for a court. Managers put players into singles or doubles matches and record the winner, and every result updates an elo ranking and leaderboard.

It has three parts: a Python (Flask) server, a PostgreSQL database, and a browser front end. The server talks to the database through **psycopg 3**, a Python database connector, with hand-written SQL. No ORM is used.

### Project structure

```
db/
  create_schema.sql      tables, keys, constraints, indexes, view, courts and schedule
  initialize_data.sql    15+ rows for every table (courts, schedule, demo data)
src/
  main.py                starts the app; database error handling
  db.py                  opens the database connection
  auth.py                sign up, log in, access checks
  create_manager.py      command-line script to create a manager
  api/                   one file per area, each with its SQL:
                         profiles, sessions, queues, matches, courts, schedule, leaderboard, visuals
  templates/index.html   the page
  static/                JavaScript and CSS
compose.yaml             the three containers: database, web app, tunnel
Dockerfile               builds the web app container
requirements.txt         Python packages
```

All database code is in `src/db.py`, `src/auth.py`, `src/create_manager.py` and `src/api/`. Each file has a comment which states its main function, and has comments naming its SQL operation (how the CRUD works).

### Dependencies and required software

Program is containerized, so you would only need docker to install!!!!


### Features

- Sign up and log in with your 9-digit student ID. Administrators make someone a manager with `create_manager.py`.
- **Overview**: pick a sport to see its 5 courts (who is playing, how many are waiting), this week's hours, and the top 5 players.
- **Calendar**: the weekly hours for tennis, pickleball and badminton, with where each one is played.
- **Leaderboard**: every player ranked by elo. Click a player to see their profile and elo graph.
- **Sessions & Queue**: sessions are created automatically from the calendar for the next 7 days, and managers can add one by hand. Players join the queue as singles or doubles, and can ask for a court or a partner from the same queue. Managers assign courts, start singles or doubles matches, record the winning side, and delete sessions.
- **Profile** and **Settings** (from the name menu, top right): change your name, student ID, class year and password.
- **Players** (managers only): search by name or student ID, sort by any column, edit a player, delete a player.
- Everything is public to read. Only managers can manage sessions, courts, matches and other players.
- A player can only be in one queue or one match at a time, and a court hosts one match at a time. Ending a session clears its queue.
- Logins are rate-limited (5 failed attempts per IP every 15 minutes).

### Database scripts

| File | What it does |
|---|---|
| `db/create_schema.sql` | Creates the 7 tables, their keys and constraints, the indexes, and the `leaderboard` view. Also inserts the starting data: the 15 courts and the weekly schedule. |
| `db/initialize_data.sql` | Loads 15 or more rows into every table: the 15 courts and 21 schedule rows (these replace the same rows from `create_schema.sql`), and demo data: 20 players, 77 sessions, 176 matches, 704 elo history rows and 15 queue entries. After both scripts, every table has at least 15 rows and no NULL values. |

Docker initializes everything from the compose file, so you'd have to run it yourself (cmds below)

```
psql -U tennis -d tennis -f db/create_schema.sql
psql -U tennis -d tennis -f db/initialize_data.sql
```

Every demo player (student IDs `900000001` to `900000020`) has the password `racquet123`

### Running the app

Run every command from the project folder

1. Create a file named `.env` in the project folder:

   ```
   SECRET_KEY=any-long-random-text
   COOKIE_SECURE=0
   TUNNEL_TOKEN=
   ```


2. Start it and create a manager account:

   ```
   docker compose up -d --build
   docker compose exec web python src/create_manager.py
   ```

3. Open http://localhost:5000

### Database connection

With Docker there is nothing to configure, the compose file does everything

### Permissions and paths

- No absolute paths are used since every path in the project is relative to the project folder.
- No file permissions need to be changed as well b/c nothing in the project has to be marked executable.
- On Linux, your user must be allowed to run Docker (be in the `docker` group, or use `sudo`).
- The app uses port 5000 and the database uses port 5432 locally (so on your machine), meaning if another program already uses one of them, change the left-hand number of that `ports:` line in `compose.yaml`.

The SQL scripts only run when the database volume is empty. After changing them, reset the database with `docker compose down -v` (this deletes all data) and start again.

### APIs

| Method | Path | Who |
|---|---|---|
| POST | `/api/signup`, `/api/login`, `/api/logout` | anyone |
| GET | `/api/session` | logged in |
| GET | `/api/players` (`?search=` and `?sort=name, elo, class_year, total_games`) | anyone |
| GET | `/api/players/<id>`, `/api/players/<id>/elo` | anyone |
| GET | `/api/players/<id>/elo.png` (elo graph image, drawn with matplotlib) | anyone |
| GET | `/api/players/me` | logged in |
| PATCH | `/api/players/me/password` | logged in |
| PATCH | `/api/players/<id>` (name, student ID, class year; elo for managers) | that player, or a manager |
| DELETE | `/api/players/<id>` (blocked if the player has match history) | manager |
| GET | `/api/leaderboard` (`?search=` by name; `al` means contains, `al%` means starts with; `?sort=elo, rank, class_year` and `?order=asc, desc`) | anyone |
| GET | `/api/sessions`, `/api/sessions/<id>` | anyone |
| POST, PATCH, DELETE | `/api/sessions`, `/api/sessions/<id>` | manager |
| GET | `/api/sessions/<id>/queue` | anyone |
| POST, PATCH, DELETE | `/api/sessions/<id>/queue`, `/api/sessions/<id>/queue/<id or me>` (format, court, partner) | yourself, or a manager for anyone |
| GET | `/api/schedule` | anyone |
| GET | `/api/courts`, `/api/courts/<id>` | anyone |
| POST, PATCH, DELETE | `/api/courts`, `/api/courts/<id>` | manager |
| GET | `/api/matches`, `/api/matches/<id>` | anyone |
| POST | `/api/matches` (start a match; add `player3_id` and `player4_id` for doubles) | manager |
| PATCH | `/api/matches/<id>` (winner is player 1 or 2; their partner wins too) | manager |
| DELETE | `/api/matches/<id>` | manager |
