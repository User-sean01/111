-- ============================================================
-- 002_curriculum_seed.sql
-- Creates the dynamic curriculum_nodes table (adjacency list)
-- with versioning support via syllabus_versions.
-- Data is populated by scripts/sync_curriculum.py from
-- dataAuto/nsw_curriculum/.
-- ============================================================

-- Drop old fixed-depth tables if they exist (reverse FK order)
DROP TABLE IF EXISTS content_points;
DROP TABLE IF EXISTS subsubtopics;
DROP TABLE IF EXISTS subtopics;
DROP TABLE IF EXISTS topics;
DROP TABLE IF EXISTS streams;
DROP TABLE IF EXISTS year_levels;
DROP TABLE IF EXISTS curricula;

-- Syllabus version snapshots (one row per sync run)
CREATE TABLE IF NOT EXISTS syllabus_versions (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    edition_slug    VARCHAR(255)  NOT NULL,
    version_label   VARCHAR(50)   NOT NULL,
    display_name    VARCHAR(255)  NULL,
    scraped_at      DATETIME      NULL,
    is_latest       BOOLEAN       NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY (edition_slug, version_label)
);

-- Single self-referencing table for arbitrary-depth curriculum hierarchy
CREATE TABLE IF NOT EXISTS curriculum_nodes (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    parent_id    INT NULL,
    version_id   INT NULL,
    node_type    VARCHAR(50)   NOT NULL,
    name         VARCHAR(500)  NOT NULL,
    content_path VARCHAR(500)  NULL,
    label        TEXT          NULL,
    sort_order   INT           NOT NULL DEFAULT 0,
    depth        SMALLINT      NOT NULL DEFAULT 0,
    path         VARCHAR(1000) NOT NULL DEFAULT '/',
    created_at   TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (parent_id) REFERENCES curriculum_nodes(id) ON DELETE CASCADE,
    FOREIGN KEY (version_id) REFERENCES syllabus_versions(id) ON DELETE CASCADE,
    INDEX idx_parent      (parent_id),
    INDEX idx_version     (version_id),
    INDEX idx_path        (path(255)),
    INDEX idx_type_parent (node_type, parent_id),
    INDEX idx_depth       (depth)
);
