-- ============================================================
-- 003_content_mastery.sql
-- Creates mastery tracking table for NSW curriculum content points
-- ============================================================

-- User mastery for NSW curriculum content points
CREATE TABLE IF NOT EXISTS user_content_point_mastery (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    content_point_id INT NOT NULL,
    mastery DECIMAL(5,4) NOT NULL DEFAULT 0.0000,
    attempts_count INT NOT NULL DEFAULT 0,
    correct_count INT NOT NULL DEFAULT 0,
    last_practiced_at TIMESTAMP NULL DEFAULT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_content_point (user_id, content_point_id),
    KEY idx_ucpm_user (user_id),
    KEY idx_ucpm_content_point (content_point_id),
    CONSTRAINT fk_ucpm_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_ucpm_content_point FOREIGN KEY (content_point_id) REFERENCES content_points(id) ON DELETE CASCADE
);

-- User mastery aggregated at subtopic level (for faster queries)
CREATE TABLE IF NOT EXISTS user_subtopic_mastery (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    subtopic_id INT NOT NULL,
    mastery DECIMAL(5,4) NOT NULL DEFAULT 0.0000,
    last_updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_subtopic (user_id, subtopic_id),
    KEY idx_usm_user (user_id),
    KEY idx_usm_subtopic (subtopic_id),
    CONSTRAINT fk_usm_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_usm_subtopic FOREIGN KEY (subtopic_id) REFERENCES subtopics(id) ON DELETE CASCADE
);

-- User mastery aggregated at topic level (for faster queries)
CREATE TABLE IF NOT EXISTS user_topic_mastery (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    topic_id INT NOT NULL,
    mastery DECIMAL(5,4) NOT NULL DEFAULT 0.0000,
    last_updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_topic (user_id, topic_id),
    KEY idx_utm_user (user_id),
    KEY idx_utm_topic (topic_id),
    CONSTRAINT fk_utm_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_utm_topic FOREIGN KEY (topic_id) REFERENCES topics(id) ON DELETE CASCADE
);
