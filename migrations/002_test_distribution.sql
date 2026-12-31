CREATE TABLE IF NOT EXISTS exam_distribution (
 exam_id BIGINT PRIMARY KEY REFERENCES exams(id) ON DELETE CASCADE,
 restricted BIGINT NOT NULL DEFAULT 1 CHECK(restricted IN (0,1)),
 workbook TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS exam_recipients (
 exam_id BIGINT NOT NULL REFERENCES exam_distribution(exam_id) ON DELETE CASCADE,
 student_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 PRIMARY KEY(exam_id,student_id)
);
CREATE TABLE IF NOT EXISTS exam_reviews (
 attempt_id BIGINT PRIMARY KEY REFERENCES attempts(id) ON DELETE CASCADE,
 score BIGINT NOT NULL CHECK(score>=0),
 feedback TEXT NOT NULL,
 reviewer_id BIGINT NOT NULL,
 released BIGINT
);
