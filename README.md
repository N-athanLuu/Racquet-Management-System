### Racquet Management System Web Application  
by Carden Dang, Nathan Luu, Troy Quach

Access finalized web app through: https://tennis.byn8.app


### Running tests

```
docker compose up -d db
pip install -r requirements-dev.txt
pytest
```

The tests create and drop a separate `tennis_test` database on the Postgres server at `TEST_DATABASE_URL` (default `postgresql://tennis:tennis@localhost:5432/tennis`). They never write to the `tennis` database itself.

### Next actionables

`src/test/test_roadmap.py` has a test for each item below. Each test is marked `xfail` until its feature is built.

1. A player can only be in one place at a time: one queue, or one match. A court hosts one match at a time.
2. Ending a session (setting `is_active` to false) clears its queue.
3. Players can change their own password with `PATCH /api/players/me/password`.

### Suggestions:

Create endpoints for leaderboard, sessions, queue, courts, matches, elo

ensure sessions,queue, and courts are only writable/changable by managers

logged in players can also change the queue

Alpine.js -> login/signup + overview, leaderboard, sessions and queue, calendar, courts & matches, 

profile - # on leaderboard, rank, name + class year 

rate-limit login

We use student ID as login/username (already in database) and it ensures the person is a student

Signup page is for everyone, but administrators will manually set managers

overview, leaderboard, sessions and queue, calender, etc will be public, only managers will have change access
