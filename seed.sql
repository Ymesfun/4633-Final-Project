USE campus_leaderboard;

-- can initialize basic password hash with python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('<your_secure_pass>'))"
INSERT INTO users (user_id, name, email, password_hash, role) VALUES
(1, 'Prof. Miller (Organizer)', 'organizer@campus.edu', '<YOUR_WERKZEUG_HASH>', 'organizer'),
(2, 'Alex Chen', 'alex@campus.edu', '<YOUR_WERKZEUG_HASH>', 'participant'),
(3, 'Bao Nguyen', 'bao@campus.edu', '<YOUR_WERKZEUG_HASH>', 'participant'),
(4, 'Casey Rivera', 'casey@campus.edu', '<YOUR_WERKZEUG_HASH>', 'participant');

INSERT INTO challenges (challenge_id, title, description, organizer_id, start_datetime, end_datetime, min_score, max_score) VALUES
(1, 'Campus Hackathon Sprint', 'Submit your final benchmark score before the deadline.', 1, NOW() - INTERVAL 1 DAY, NOW() + INTERVAL 7 DAY, 0, 1000),
(2, 'Fall Trivia Classic', 'Completed campus trivia event.', 1, NOW() - INTERVAL 10 DAY, NOW() - INTERVAL 3 DAY, 0, 500);

INSERT INTO challenge_members (challenge_id, user_id) VALUES
(1, 2),
(1, 3),
(1, 4);

-- 4. Seed Scores (Alex and Bao are tied at 920.00; Alex submitted earlier so Alex ranks #1)
INSERT INTO scores (score_id, challenge_id, user_id, score_value, submitted_at, updated_at) VALUES
(1, 1, 2, 920.00, NOW() - INTERVAL 2 HOUR, NULL),
(2, 1, 3, 920.00, NOW() - INTERVAL 1 HOUR, NULL),
(3, 1, 4, 845.50, NOW() - INTERVAL 30 MINUTE, NOW() - INTERVAL 10 MINUTE);

-- 5. Seed Audit Log (Shows initial submissions plus an organizer correction on Casey's score)
INSERT INTO score_audit_log (score_id, changed_by_user_id, action_type, old_score, new_score, reason) VALUES
(1, 2, 'SUBMIT', NULL, 920.00, NULL),
(2, 3, 'SUBMIT', NULL, 920.00, NULL),
(3, 4, 'SUBMIT', NULL, 800.00, NULL),
(3, 1, 'CORRECTION', 800.00, 845.50, 'Bonus round points verified');