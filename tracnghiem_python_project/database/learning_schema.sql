-- School learning tables are separate from the legacy, unclassified question bank.
CREATE TABLE IF NOT EXISTS curriculum_topics (
    topic_id INT AUTO_INCREMENT PRIMARY KEY,
    subject_id INT NOT NULL,
    grade TINYINT UNSIGNED NOT NULL,
    chapter_name VARCHAR(100) NOT NULL,
    topic_name VARCHAR(100) NOT NULL,
    UNIQUE KEY uq_curriculum_topic (subject_id,grade,chapter_name,topic_name),
    CONSTRAINT ck_curriculum_grade CHECK (grade BETWEEN 6 AND 12),
    FOREIGN KEY (subject_id) REFERENCES subjects(subject_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS school_questions (
    question_id INT AUTO_INCREMENT PRIMARY KEY,
    topic_id INT NOT NULL,
    difficulty ENUM('EASY','MEDIUM','HARD') NOT NULL,
    question_text TEXT NOT NULL,
    options_json LONGTEXT NOT NULL,
    correct_index TINYINT UNSIGNED NOT NULL,
    explanation TEXT NOT NULL,
    source_reference VARCHAR(500) NOT NULL DEFAULT '',
    state ENUM('draft','approved') NOT NULL DEFAULT 'draft',
    author_teacher_id INT NULL,
    approved_teacher_id INT NULL,
    revision INT NOT NULL DEFAULT 1,
    CONSTRAINT ck_school_answer CHECK (correct_index BETWEEN 0 AND 3),
    FOREIGN KEY (topic_id) REFERENCES curriculum_topics(topic_id),
    FOREIGN KEY (author_teacher_id) REFERENCES teachers(teacher_id),
    FOREIGN KEY (approved_teacher_id) REFERENCES teachers(teacher_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS school_assignments (
    assignment_id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    subject_id INT NOT NULL,
    grade TINYINT UNSIGNED NOT NULL,
    difficulty ENUM('EASY','MEDIUM','HARD','MIXED') NOT NULL,
    questions_snapshot LONGTEXT NOT NULL,
    opens_at DOUBLE NOT NULL,
    closes_at DOUBLE NOT NULL,
    duration_seconds INT NOT NULL,
    max_attempts TINYINT UNSIGNED NOT NULL DEFAULT 1,
    score_policy ENUM('best','latest') NOT NULL DEFAULT 'best',
    release_policy ENUM('immediate','after_close') NOT NULL DEFAULT 'after_close',
    ai_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    creator_teacher_id INT NULL,
    creator_admin_id INT NULL,
    CONSTRAINT ck_assignment_window CHECK (closes_at>opens_at),
    CONSTRAINT ck_assignment_duration CHECK (duration_seconds BETWEEN 60 AND 10800),
    CONSTRAINT ck_assignment_attempts CHECK (max_attempts BETWEEN 1 AND 10),
    CONSTRAINT ck_assignment_creator CHECK ((creator_teacher_id IS NOT NULL AND creator_admin_id IS NULL) OR (creator_teacher_id IS NULL AND creator_admin_id IS NOT NULL)),
    FOREIGN KEY (subject_id) REFERENCES subjects(subject_id),
    FOREIGN KEY (creator_teacher_id) REFERENCES teachers(teacher_id),
    FOREIGN KEY (creator_admin_id) REFERENCES admins(admin_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS assignment_classes (
    assignment_id INT NOT NULL,
    class_id INT NOT NULL,
    PRIMARY KEY (assignment_id,class_id),
    FOREIGN KEY (assignment_id) REFERENCES school_assignments(assignment_id),
    FOREIGN KEY (class_id) REFERENCES school_classes(class_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS exam_sessions (
    run_id CHAR(32) PRIMARY KEY,
    session_id BIGINT AUTO_INCREMENT UNIQUE,
    student_id INT NOT NULL,
    assignment_id INT NULL,
    payload LONGTEXT NOT NULL,
    deadline DOUBLE NOT NULL,
    started_at DOUBLE NOT NULL,
    status ENUM('active','submitted') NOT NULL DEFAULT 'active',
    result_snapshot LONGTEXT NULL,
    score DECIMAL(5,2) NULL,
    submitted_at DOUBLE NULL,
    KEY ix_student_sessions (student_id,assignment_id,status),
    KEY ix_sessions_due (status,deadline),
    UNIQUE KEY uq_run_student (run_id,student_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id),
    FOREIGN KEY (assignment_id) REFERENCES school_assignments(assignment_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS study_marks (
    run_id CHAR(32) NOT NULL,
    student_id INT NOT NULL,
    question_index INT NOT NULL,
    bookmarked BOOLEAN NOT NULL DEFAULT FALSE,
    needs_help BOOLEAN NOT NULL DEFAULT FALSE,
    understood BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (run_id,student_id,question_index),
    FOREIGN KEY (run_id,student_id) REFERENCES exam_sessions(run_id,student_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS ai_usage_daily (
    usage_day DATE NOT NULL,
    student_id INT NOT NULL,
    requests_count INT NOT NULL DEFAULT 0,
    PRIMARY KEY (usage_day,student_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS school_ai_usage (
    usage_day DATE PRIMARY KEY,
    requests_count INT NOT NULL DEFAULT 0,
    reserved_tokens BIGINT NOT NULL DEFAULT 0,
    total_tokens BIGINT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS ai_explanations (
    request_id CHAR(32) PRIMARY KEY,
    student_id INT NOT NULL,
    run_id CHAR(32) NOT NULL,
    question_index INT NOT NULL,
    cache_key CHAR(64) NOT NULL,
    requested_at DOUBLE NOT NULL,
    usage_day DATE NOT NULL,
    reserved_tokens INT NOT NULL DEFAULT 0,
    state ENUM('pending','succeeded','failed') NOT NULL,
    answer TEXT NULL,
    model VARCHAR(100) NOT NULL,
    total_tokens INT NOT NULL DEFAULT 0,
    feedback VARCHAR(1000) NULL,
    UNIQUE KEY uq_ai_cache (student_id,cache_key),
    KEY ix_ai_pending (state,requested_at),
    FOREIGN KEY (run_id,student_id) REFERENCES exam_sessions(run_id,student_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS login_failures (
    role VARCHAR(10) NOT NULL,
    username VARCHAR(50) NOT NULL,
    failures INT NOT NULL DEFAULT 0,
    window_start DOUBLE NOT NULL,
    locked_until DOUBLE NOT NULL DEFAULT 0,
    PRIMARY KEY (role,username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS student_sessions (
    token_hash CHAR(64) PRIMARY KEY,
    student_id INT NOT NULL,
    expires_at DOUBLE NOT NULL,
    KEY ix_student_sessions_student (student_id),
    KEY ix_student_sessions_expiry (expires_at),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
