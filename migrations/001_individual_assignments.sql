CREATE TABLE IF NOT EXISTS individual_assignments (
 assignment_id BIGINT PRIMARY KEY REFERENCES assignments(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS assignment_recipients (
 assignment_id BIGINT NOT NULL REFERENCES individual_assignments(assignment_id) ON DELETE CASCADE,
 student_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 PRIMARY KEY(assignment_id,student_id)
);
