### Racquet Management System Web Application  
by Carden Dang, Nathan Luu, Troy Quach

Access finalized web app through: https://tennis.byn8.app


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
