-- Additive foundation for ONE school per database. Run via migrate_school.py.
-- Existing student accounts, subjects, attempts and snapshots are not changed.
CREATE TABLE IF NOT EXISTS teachers (
    teacher_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS school_years (
    school_year_id INT AUTO_INCREMENT PRIMARY KEY,
    start_year SMALLINT UNSIGNED NOT NULL UNIQUE,
    CONSTRAINT ck_school_year_range CHECK (start_year BETWEEN 1900 AND 9998)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS school_classes (
    class_id INT AUTO_INCREMENT PRIMARY KEY,
    school_year_id INT NOT NULL,
    grade TINYINT UNSIGNED NOT NULL,
    class_name VARCHAR(30) NOT NULL,
    UNIQUE KEY uq_school_class_name (school_year_id, class_name),
    UNIQUE KEY uq_school_class_year (class_id, school_year_id),
    CONSTRAINT ck_school_class_grade CHECK (grade BETWEEN 6 AND 12),
    FOREIGN KEY (school_year_id) REFERENCES school_years(school_year_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS class_enrollments (
    enrollment_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    class_id INT NOT NULL,
    school_year_id INT NOT NULL,
    UNIQUE KEY uq_student_school_year (student_id, school_year_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id),
    FOREIGN KEY (class_id, school_year_id) REFERENCES school_classes(class_id, school_year_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS teaching_assignments (
    class_id INT NOT NULL,
    subject_id INT NOT NULL,
    teacher_id INT NOT NULL,
    PRIMARY KEY (class_id, subject_id, teacher_id),
    KEY ix_teaching_teacher (teacher_id, class_id),
    FOREIGN KEY (class_id) REFERENCES school_classes(class_id),
    FOREIGN KEY (subject_id) REFERENCES subjects(subject_id),
    FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
