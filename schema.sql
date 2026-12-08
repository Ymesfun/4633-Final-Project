CREATE DATABASE IF NOT EXISTS campus_leaderboard;
USE campus_leaderboard;

-- Users table (for participants and organizers)
CREATE TABLE users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('participant', 'organizer') NOT NULL DEFAULT 'participant',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Challenges table
CREATE TABLE challenges (
    challenge_id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    description TEXT,
    organizer_id INT NOT NULL,
    start_datetime DATETIME NOT NULL,
    end_datetime DATETIME NOT NULL,
    min_score DECIMAL(10, 2) DEFAULT 0,
    max_score DECIMAL(10, 2) DEFAULT 1000,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (organizer_id) REFERENCES users(user_id)
);

-- Challenges membership (for participants joining a challenge)
CREATE TABLE challenge_members (
    membership_id INT AUTO_INCREMENT PRIMARY KEY,
    challenge_id INT NOT NULL,
    user_id INT NOT NULL,
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_membership (challenge_id, user_id),
    FOREIGN KEY (challenge_id) REFERENCES challenges(challenge_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- Scores (Current active score for each submission)
CREATE TABLE scores (
    score_id INT AUTO_INCREMENT PRIMARY KEY,
    challenge_id INT NOT NULL,
    user_id INT NOT NULL,
    score_value DECIMAL(10, 2) NOT NULL,
    submitted_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NULL ON UPDATE CURRENT_TIMESTAMP(3),
    FOREIGN KEY (challenge_id) REFERENCES challenges(challenge_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    INDEX idx_leaderboard (challenge_id, score_value DESC, submitted_at ASC),
    UNIQUE KEY unique_user_score (challenge_id, user_id)   
);

-- Auditable Score History (The table that logs every submission and correction)
CREATE TABLE score_audit_log (
    audit_id INT AUTO_INCREMENT PRIMARY KEY,
    score_id INT NOT NULL,
    changed_by_user_id INT NOT NULL,
    action_type ENUM('SUBMIT', 'CORRECTION') NOT NULL,
    old_score DECIMAL(10, 2) NULL,
    new_score DECIMAL(10, 2) NOT NULL,
    reason VARCHAR(255) NULL,
    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (score_id) REFERENCES scores(score_id) ON DELETE CASCADE,
    FOREIGN KEY (changed_by_user_id) REFERENCES users(user_id)
);
