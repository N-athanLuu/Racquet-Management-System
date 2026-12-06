-- Tables, indexes, the leaderboard view, and the starting courts and schedule.

CREATE TABLE players (
    student_id VARCHAR(9) PRIMARY KEY,
    name TEXT NOT NULL,
    class_year INT,
    total_games INT NOT NULL DEFAULT 0,
    elo INT NOT NULL DEFAULT 200 CHECK (elo >=200),
    password TEXT NOT NULL,
    is_manager BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- weekday: 0 = sunday, ..., 6 = saturday
CREATE TABLE schedule (
    schedule_id SERIAL PRIMARY KEY,
    sport TEXT NOT NULL CHECK (sport IN ('Tennis', 'Pickleball', 'Badminton')),
    weekday INT NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    label TEXT NOT NULL,
    location TEXT NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL
);

-- elo_bracket: 0 = open to everyone, 1 = bronze, 2 = silver, 3 = gold, 4 = platinum, 5 = diamond
CREATE TABLE game_sessions (
    session_id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    sport TEXT NOT NULL DEFAULT 'Tennis' CHECK (sport IN ('Tennis', 'Pickleball', 'Badminton')),
    schedule_id INT REFERENCES schedule(schedule_id) ON DELETE SET NULL,
    session_date DATE NOT NULL DEFAULT CURRENT_DATE,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    elo_bracket INT NOT NULL DEFAULT 0 CHECK (elo_bracket BETWEEN 0 AND 5),
    is_active BOOLEAN DEFAULT FALSE,
    UNIQUE (schedule_id, session_date)
);

CREATE TABLE courts (
    court_id SERIAL PRIMARY KEY,
    court_name TEXT NOT NULL UNIQUE,
    sport TEXT NOT NULL DEFAULT 'Tennis' CHECK (sport IN ('Tennis', 'Pickleball', 'Badminton'))
);

-- ON UPDATE CASCADE: a player can change their student ID
CREATE TABLE queue (
    queue_id SERIAL PRIMARY KEY,
    session_id INT NOT NULL REFERENCES game_sessions(session_id) ON DELETE CASCADE,
    student_id VARCHAR(9) NOT NULL REFERENCES players(student_id) ON DELETE CASCADE ON UPDATE CASCADE,
    format TEXT NOT NULL DEFAULT 'singles' CHECK (format IN ('singles', 'doubles')),
    court_id INT REFERENCES courts(court_id) ON DELETE SET NULL,
    partner_id VARCHAR(9) REFERENCES players(student_id) ON DELETE SET NULL ON UPDATE CASCADE,
    joined_at TIMESTAMP DEFAULT NOW(),
    UNIQUE (session_id, student_id)
);

-- doubles: player3 is with player1, player4 is with player2. winner_id is player1 or player2
CREATE TABLE matches (
    match_id SERIAL PRIMARY KEY,
    session_id INT REFERENCES game_sessions(session_id) ON DELETE SET NULL,
    court_id INT NOT NULL REFERENCES courts(court_id),
    player1_id VARCHAR(9) NOT NULL REFERENCES players(student_id) ON UPDATE CASCADE,
    player2_id VARCHAR(9) NOT NULL REFERENCES players(student_id) ON UPDATE CASCADE,
    player3_id VARCHAR(9) REFERENCES players(student_id) ON UPDATE CASCADE,
    player4_id VARCHAR(9) REFERENCES players(student_id) ON UPDATE CASCADE,
    winner_id VARCHAR(9) REFERENCES players(student_id) ON UPDATE CASCADE,
    started_at TIMESTAMP DEFAULT NOW(),
    ended_at TIMESTAMP
);

CREATE TABLE elo_history (
    history_id SERIAL PRIMARY KEY,
    student_id VARCHAR(9) NOT NULL REFERENCES players(student_id) ON DELETE CASCADE ON UPDATE CASCADE,
    match_id INT REFERENCES matches(match_id) ON DELETE SET NULL,
    new_elo INT NOT NULL,
    old_elo INT NOT NULL,
    elo_change INT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE (match_id, student_id)
);

-- position 1, 2, 3, ... by elo. players with the same elo are ordered by name
CREATE VIEW leaderboard AS
SELECT ROW_NUMBER() OVER (ORDER BY elo DESC, name) AS rank, student_id, name, elo
FROM players;

CREATE INDEX queue_student_idx ON queue (student_id);
CREATE INDEX elo_history_student_idx ON elo_history (student_id);
CREATE INDEX matches_active_court_idx ON matches (court_id) WHERE ended_at IS NULL;
CREATE INDEX game_sessions_date_idx ON game_sessions (session_date);

-- ----- courts: 5 each sport (so 15 total)
INSERT INTO courts (court_name, sport) VALUES
    ('Tennis 1', 'Tennis'),
    ('Tennis 2', 'Tennis'),
    ('Tennis 3', 'Tennis'),
    ('Tennis 4', 'Tennis'),
    ('Tennis 5', 'Tennis'),
    ('Pickleball 1', 'Pickleball'),
    ('Pickleball 2', 'Pickleball'),
    ('Pickleball 3', 'Pickleball'),
    ('Pickleball 4', 'Pickleball'),
    ('Pickleball 5', 'Pickleball'),
    ('Badminton 1', 'Badminton'),
    ('Badminton 2', 'Badminton'),
    ('Badminton 3', 'Badminton'),
    ('Badminton 4', 'Badminton'),
    ('Badminton 5', 'Badminton');

-- ----- schedule: the weekly hours, 0 = sunday, ..., 6 = saturday
-- tennis is not in the SRAC, so it can overlap the gym sports
-- pickleball open gym: same times as tennis open gym, in the Basketball Section
INSERT INTO schedule (sport, weekday, label, location, start_time, end_time) VALUES
    ('Badminton', 0, 'Open Gym', 'SRAC MAC Gym', '10:00', '16:00'),
    ('Tennis', 0, 'Open Gym', 'Tennis courts (not in the SRAC)', '11:00', '16:00'),
    ('Tennis', 0, 'Open Gym', 'Tennis courts (not in the SRAC)', '17:00', '19:00'),
    ('Tennis', 1, 'Open Gym', 'Tennis courts (not in the SRAC)', '11:00', '16:00'),
    ('Badminton', 2, 'Open Gym', 'SRAC MAC Gym', '06:00', '15:30'),
    ('Badminton', 2, 'Club Sports', 'SRAC MAC Gym', '16:00', '18:00'),
    ('Tennis', 2, 'Club Sports', 'Tennis courts (not in the SRAC)', '18:00', '20:00'),
    ('Pickleball', 2, 'IMs', 'SRAC MAC Gym', '18:30', '23:00'),
    ('Tennis', 3, 'Open Gym', 'Tennis courts (not in the SRAC)', '11:00', '16:00'),
    ('Badminton', 4, 'Open Gym', 'SRAC MAC Gym', '06:00', '15:30'),
    ('Badminton', 4, 'Club Sports', 'SRAC MAC Gym', '16:00', '18:00'),
    ('Tennis', 4, 'Club Sports', 'Tennis courts (not in the SRAC)', '18:00', '20:00'),
    ('Tennis', 5, 'Open Gym', 'Tennis courts (not in the SRAC)', '11:00', '16:00'),
    ('Tennis', 6, 'Open Gym', 'Tennis courts (not in the SRAC)', '11:00', '16:00'),
    ('Badminton', 6, 'Open Gym', 'SRAC MAC Gym', '14:15', '20:00'),
    ('Pickleball', 0, 'Open Gym', 'Basketball Section', '11:00', '16:00'),
    ('Pickleball', 0, 'Open Gym', 'Basketball Section', '17:00', '19:00'),
    ('Pickleball', 1, 'Open Gym', 'Basketball Section', '11:00', '16:00'),
    ('Pickleball', 3, 'Open Gym', 'Basketball Section', '11:00', '16:00'),
    ('Pickleball', 5, 'Open Gym', 'Basketball Section', '11:00', '16:00'),
    ('Pickleball', 6, 'Open Gym', 'Basketball Section', '11:00', '16:00');
