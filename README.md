### Racquet Management System Web Application
by Carden Dang, Nathan Luu, Troy Quach

Access finalized web app through: https://racquet.byn8.app

### Project overview

A web application for running drop-in tennis, pickleball and badminton sessions for students. The main function is that players can sign up with their student ID and queue for a court, while managers put players into singles or doubles matches and record the winner, and every result updates an elo ranking and leaderboard.

It has three parts: a Python (Flask) server, a PostgreSQL database, and a browser front end. The server talks to the database through **psycopg 3**, a Python database connector, with hand-written SQL (No ORM is used).

### Dependencies and required software

Program is containerized, so you would only need docker to install!!!!  
With Docker there is nothing to configure, the compose file does everything

Only dependences are:
flask
psycopg[binary]
matplotlib

We also used DBeaver for DB visualizations
### Running the app

Run every command from the project folder

1. Create a file named `.env` in the project folder:

   ```
   SECRET_KEY={you can put any password here}
   COOKIE_SECURE=1
   TUNNEL_TOKEN={cloudflare tunnel token}
   ```

   if deploying locally for testing/etc, put any secret key, cookie secure=0, and leave tunnel token empty

2. Start it and create a manager account:

   ```
   docker compose up -d --build
   docker compose exec web python src/create_manager.py
   ```

3. Open @ `racquet.byn8.app` (localhost:5000)

### Testing and validation

Run our test cases while the app is running:

```
docker compose exec -w /app/src web python -m tests.test_app
```
