-- ============================================================
-- 002_curriculum_seed.sql
-- Creates curriculum hierarchy tables and seeds NSW data
-- ============================================================

-- ------------------------------------------------------------
-- Table definitions
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS curricula (
    id INT AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS year_levels (
    id INT AUTO_INCREMENT PRIMARY KEY,
    curriculum_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    sort_order INT NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (curriculum_id) REFERENCES curricula(id),
    UNIQUE KEY (curriculum_id, name)
);

CREATE TABLE IF NOT EXISTS streams (
    id INT AUTO_INCREMENT PRIMARY KEY,
    year_level_id INT NOT NULL,
    name VARCHAR(255) NOT NULL,
    sort_order INT NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (year_level_id) REFERENCES year_levels(id),
    UNIQUE KEY (year_level_id, name)
);

CREATE TABLE IF NOT EXISTS topics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    stream_id INT NOT NULL,
    name VARCHAR(255) NOT NULL,
    sort_order INT NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (stream_id) REFERENCES streams(id),
    UNIQUE KEY (stream_id, name)
);

CREATE TABLE IF NOT EXISTS subtopics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    topic_id INT NOT NULL,
    code VARCHAR(50) NULL,
    name VARCHAR(255) NOT NULL,
    sort_order INT NOT NULL DEFAULT 0,
    content_path VARCHAR(500) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (topic_id) REFERENCES topics(id),
    UNIQUE KEY (topic_id, name)
);

CREATE TABLE IF NOT EXISTS content_points (
    id INT AUTO_INCREMENT PRIMARY KEY,
    subtopic_id INT NOT NULL,
    sort_order INT NOT NULL,
    label TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (subtopic_id) REFERENCES subtopics(id),
    UNIQUE KEY (subtopic_id, sort_order)
);

-- ------------------------------------------------------------
-- Seed: Curriculum
-- ------------------------------------------------------------

INSERT INTO curricula (id, code, name) VALUES
(1, 'nsw', 'NSW Curriculum');

-- ------------------------------------------------------------
-- Seed: Year Levels
-- ------------------------------------------------------------

INSERT INTO year_levels (id, curriculum_id, name, sort_order) VALUES
(1, 1, 'Year 7',  1),
(2, 1, 'Year 8',  2),
(3, 1, 'Year 9',  3),
(4, 1, 'Year 10', 4),
(5, 1, 'Year 11', 5),
(6, 1, 'Year 12', 6);

-- ------------------------------------------------------------
-- Seed: Streams
-- ------------------------------------------------------------
-- Year 7:  id=1
-- Year 8:  id=2
-- Year 9:  id=3,4
-- Year 10: id=5,6
-- Year 11: id=7,8,9
-- Year 12: id=10,11,12,13,14

INSERT INTO streams (id, year_level_id, name, sort_order) VALUES
(1,  1, 'Mathematics',            1),
(2,  2, 'Mathematics',            1),
(3,  3, 'Mathematics Core',       1),
(4,  3, 'Mathematics Paths',      2),
(5,  4, 'Mathematics Core',       1),
(6,  4, 'Mathematics Paths',      2),
(7,  5, 'Mathematics Advanced',   1),
(8,  5, 'Mathematics Extension 1',2),
(9,  5, 'Mathematics Standard',   3),
(10, 6, 'Mathematics Advanced',   1),
(11, 6, 'Mathematics Extension 1',2),
(12, 6, 'Mathematics Extension 2',3),
(13, 6, 'Mathematics Standard 1', 4),
(14, 6, 'Mathematics Standard 2', 5);

-- ------------------------------------------------------------
-- Seed: Topics
-- ------------------------------------------------------------
-- Assigning explicit IDs sequentially.
--
-- Stage 4 / Year 7 (stream 1): topics 1-9
-- Stage 4 / Year 8 (stream 2): topics 10-18
-- Stage 5 Core / Year 9 (stream 3): topics 19-26
-- Stage 5 Paths / Year 9 (stream 4): topics 27-35
-- Stage 5 Core / Year 10 (stream 5): topics 36-43
-- Stage 5 Paths / Year 10 (stream 6): topics 44-52
-- Year 11 Advanced (stream 7): topics 53-57
-- Year 11 Ext 1 (stream 8): topics 58-60
-- Year 11 Standard (stream 9): topics 61-65
-- Year 12 Advanced (stream 10): topics 66-70
-- Year 12 Ext 1 (stream 11): topics 71-75
-- Year 12 Ext 2 (stream 12): topics 76-80
-- Year 12 Std 1 (stream 13): topics 81-84
-- Year 12 Std 2 (stream 14): topics 85-89

INSERT INTO topics (id, stream_id, name, sort_order) VALUES
-- Stage 4 / Year 7 (stream=1)
(1,  1, 'Number and finance',                          1),
(2,  1, 'Algebra and equations',                       2),
(3,  1, 'Ratios and rates',                            3),
(4,  1, 'Linear and non-linear relationships',         4),
(5,  1, 'Pythagoras and trigonometry',                  5),
(6,  1, 'Length, area and volume',                      6),
(7,  1, 'Geometrical properties and figures',           7),
(8,  1, 'Data classification, visualisation and analysis',8),
(9,  1, 'Probability',                                  9),

-- Stage 4 / Year 8 (stream=2)
(10, 2, 'Number and finance',                          1),
(11, 2, 'Algebra and equations',                       2),
(12, 2, 'Ratios and rates',                            3),
(13, 2, 'Linear and non-linear relationships',         4),
(14, 2, 'Pythagoras and trigonometry',                  5),
(15, 2, 'Length, area and volume',                      6),
(16, 2, 'Geometrical properties and figures',           7),
(17, 2, 'Data classification, visualisation and analysis',8),
(18, 2, 'Probability',                                  9),

-- Stage 5 Core / Year 9 (stream=3)
(19, 3, 'Number and finance',                          1),
(20, 3, 'Algebra and equations',                       2),
(21, 3, 'Linear and non-linear relationships',         3),
(22, 3, 'Pythagoras and trigonometry',                  4),
(23, 3, 'Length, area and volume',                      5),
(24, 3, 'Geometrical properties and figures',           6),
(25, 3, 'Data classification, visualisation and analysis',7),
(26, 3, 'Probability',                                  8),

-- Stage 5 Paths / Year 9 (stream=4)
(27, 4, 'Further algebra and equations',               1),
(28, 4, 'Variation and rates of change',               2),
(29, 4, 'Functions and graphs',                        3),
(30, 4, 'Further trigonometry',                        4),
(31, 4, 'Further area and volume',                     5),
(32, 4, 'Geometrical figures and proof',               6),
(33, 4, 'Introduction to networks',                    7),
(34, 4, 'Data analysis and statistical enquiry',       8),
(35, 4, 'Further probability',                         9),

-- Stage 5 Core / Year 10 (stream=5)
(36, 5, 'Number and finance',                          1),
(37, 5, 'Algebra and equations',                       2),
(38, 5, 'Linear and non-linear relationships',         3),
(39, 5, 'Pythagoras and trigonometry',                  4),
(40, 5, 'Length, area and volume',                      5),
(41, 5, 'Geometrical properties and figures',           6),
(42, 5, 'Data classification, visualisation and analysis',7),
(43, 5, 'Probability',                                  8),

-- Stage 5 Paths / Year 10 (stream=6)
(44, 6, 'Further algebra and equations',               1),
(45, 6, 'Variation and rates of change',               2),
(46, 6, 'Functions and graphs',                        3),
(47, 6, 'Further trigonometry',                        4),
(48, 6, 'Further area and volume',                     5),
(49, 6, 'Geometrical figures and proof',               6),
(50, 6, 'Introduction to networks',                    7),
(51, 6, 'Data analysis and statistical enquiry',       8),
(52, 6, 'Further probability',                         9),

-- Year 11 Advanced (stream=7)
(53, 7, 'Functions',                                   1),
(54, 7, 'Trigonometric Functions',                     2),
(55, 7, 'Exponential and Logarithmic Functions',       3),
(56, 7, 'Calculus',                                    4),
(57, 7, 'Statistical Analysis',                        5),

-- Year 11 Extension 1 (stream=8)
(58, 8, 'Functions',                                   1),
(59, 8, 'Trigonometric Functions',                     2),
(60, 8, 'Combinatorics',                               3),

-- Year 11 Standard (stream=9)
(61, 9, 'Algebra',                                     1),
(62, 9, 'Financial Mathematics',                       2),
(63, 9, 'Measurement',                                 3),
(64, 9, 'Networks',                                    4),
(65, 9, 'Statistics',                                  5),

-- Year 12 Advanced (stream=10)
(66, 10, 'Functions',                                  1),
(67, 10, 'Sequences and Series',                       2),
(68, 10, 'Calculus',                                   3),
(69, 10, 'Statistical Analysis',                       4),
(70, 10, 'Financial Mathematics',                      5),

-- Year 12 Extension 1 (stream=11)
(71, 11, 'Proof',                                      1),
(72, 11, 'Vectors',                                    2),
(73, 11, 'Trigonometric Functions',                    3),
(74, 11, 'Calculus',                                   4),
(75, 11, 'Statistical Analysis',                       5),

-- Year 12 Extension 2 (stream=12)
(76, 12, 'Proof',                                      1),
(77, 12, 'Vectors',                                    2),
(78, 12, 'Complex Numbers',                            3),
(79, 12, 'Calculus',                                   4),
(80, 12, 'Mechanics',                                  5),

-- Year 12 Standard 1 (stream=13)
(81, 13, 'Algebra',                                    1),
(82, 13, 'Financial Mathematics',                      2),
(83, 13, 'Measurement',                                3),
(84, 13, 'Statistics',                                 4),

-- Year 12 Standard 2 (stream=14)
(85, 14, 'Algebra',                                    1),
(86, 14, 'Financial Mathematics',                      2),
(87, 14, 'Measurement',                                3),
(88, 14, 'Networks',                                   4),
(89, 14, 'Statistics',                                 5);

-- ------------------------------------------------------------
-- Seed: Subtopics
-- ------------------------------------------------------------
-- content_path abbreviations used below:
--   s4  = data/curriculum/nsw/stage4/mathematics
--   s5c = data/curriculum/nsw/stage5/mathematics_core
--   s5p = data/curriculum/nsw/stage5/mathematics_paths
--   y11 = data/curriculum/nsw/year11/{stream_snake}
--   y12 = data/curriculum/nsw/year12/{stream_snake}

INSERT INTO subtopics (id, topic_id, code, name, sort_order, content_path) VALUES
-- ==========================================================
-- STAGE 4 / YEAR 7 (topics 1-9) — all paths point to stage4
-- ==========================================================

-- Topic 1: Number and finance
(1,  1, NULL, 'Computation with integers',             1, 'data/curriculum/nsw/stage4/mathematics/number_and_finance/computation_with_integers/content_points.md'),
(2,  1, NULL, 'Fractions decimals and percentages',    2, 'data/curriculum/nsw/stage4/mathematics/number_and_finance/fractions_decimals_and_percentages/content_points.md'),

-- Topic 2: Algebra and equations
(3,  2, NULL, 'Algebraic techniques',                  1, 'data/curriculum/nsw/stage4/mathematics/algebra_and_equations/algebraic_techniques/content_points.md'),
(4,  2, NULL, 'Indices',                               2, 'data/curriculum/nsw/stage4/mathematics/algebra_and_equations/indices/content_points.md'),
(5,  2, NULL, 'Equations',                             3, 'data/curriculum/nsw/stage4/mathematics/algebra_and_equations/equations/content_points.md'),

-- Topic 3: Ratios and rates
(6,  3, NULL, 'Ratios and rates',                      1, 'data/curriculum/nsw/stage4/mathematics/ratios_and_rates/ratios_and_rates/content_points.md'),

-- Topic 4: Linear and non-linear relationships
(7,  4, NULL, 'Linear relationships',                  1, 'data/curriculum/nsw/stage4/mathematics/linear_and_non_linear_relationships/linear_relationships/content_points.md'),

-- Topic 5: Pythagoras and trigonometry
(8,  5, NULL, 'Right-angled triangles (Pythagoras'' theorem)', 1, 'data/curriculum/nsw/stage4/mathematics/pythagoras_and_trigonometry/right_angled_triangles_pythagoras_theorem/content_points.md'),

-- Topic 6: Length, area and volume
(9,  6, NULL, 'Length',                                1, 'data/curriculum/nsw/stage4/mathematics/length_area_and_volume/length/content_points.md'),
(10, 6, NULL, 'Area',                                  2, 'data/curriculum/nsw/stage4/mathematics/length_area_and_volume/area/content_points.md'),
(11, 6, NULL, 'Volume',                                3, 'data/curriculum/nsw/stage4/mathematics/length_area_and_volume/volume/content_points.md'),

-- Topic 7: Geometrical properties and figures
(12, 7, NULL, 'Angle relationships',                   1, 'data/curriculum/nsw/stage4/mathematics/geometrical_properties_and_figures/angle_relationships/content_points.md'),
(13, 7, NULL, 'Properties of geometrical figures',     2, 'data/curriculum/nsw/stage4/mathematics/geometrical_properties_and_figures/properties_of_geometrical_figures/content_points.md'),

-- Topic 8: Data classification, visualisation and analysis
(14, 8, NULL, 'Data classification and visualisation', 1, 'data/curriculum/nsw/stage4/mathematics/data_classification_visualisation_and_analysis/data_classification_and_visualisation/content_points.md'),
(15, 8, NULL, 'Data analysis',                         2, 'data/curriculum/nsw/stage4/mathematics/data_classification_visualisation_and_analysis/data_analysis/content_points.md'),

-- Topic 9: Probability
(16, 9, NULL, 'Probability',                           1, 'data/curriculum/nsw/stage4/mathematics/probability/probability/content_points.md'),

-- ==========================================================
-- STAGE 4 / YEAR 8 (topics 10-18) — SAME stage4 paths
-- ==========================================================

-- Topic 10: Number and finance
(17, 10, NULL, 'Computation with integers',            1, 'data/curriculum/nsw/stage4/mathematics/number_and_finance/computation_with_integers/content_points.md'),
(18, 10, NULL, 'Fractions decimals and percentages',   2, 'data/curriculum/nsw/stage4/mathematics/number_and_finance/fractions_decimals_and_percentages/content_points.md'),

-- Topic 11: Algebra and equations
(19, 11, NULL, 'Algebraic techniques',                 1, 'data/curriculum/nsw/stage4/mathematics/algebra_and_equations/algebraic_techniques/content_points.md'),
(20, 11, NULL, 'Indices',                              2, 'data/curriculum/nsw/stage4/mathematics/algebra_and_equations/indices/content_points.md'),
(21, 11, NULL, 'Equations',                            3, 'data/curriculum/nsw/stage4/mathematics/algebra_and_equations/equations/content_points.md'),

-- Topic 12: Ratios and rates
(22, 12, NULL, 'Ratios and rates',                     1, 'data/curriculum/nsw/stage4/mathematics/ratios_and_rates/ratios_and_rates/content_points.md'),

-- Topic 13: Linear and non-linear relationships
(23, 13, NULL, 'Linear relationships',                 1, 'data/curriculum/nsw/stage4/mathematics/linear_and_non_linear_relationships/linear_relationships/content_points.md'),

-- Topic 14: Pythagoras and trigonometry
(24, 14, NULL, 'Right-angled triangles (Pythagoras'' theorem)', 1, 'data/curriculum/nsw/stage4/mathematics/pythagoras_and_trigonometry/right_angled_triangles_pythagoras_theorem/content_points.md'),

-- Topic 15: Length, area and volume
(25, 15, NULL, 'Length',                               1, 'data/curriculum/nsw/stage4/mathematics/length_area_and_volume/length/content_points.md'),
(26, 15, NULL, 'Area',                                 2, 'data/curriculum/nsw/stage4/mathematics/length_area_and_volume/area/content_points.md'),
(27, 15, NULL, 'Volume',                               3, 'data/curriculum/nsw/stage4/mathematics/length_area_and_volume/volume/content_points.md'),

-- Topic 16: Geometrical properties and figures
(28, 16, NULL, 'Angle relationships',                  1, 'data/curriculum/nsw/stage4/mathematics/geometrical_properties_and_figures/angle_relationships/content_points.md'),
(29, 16, NULL, 'Properties of geometrical figures',    2, 'data/curriculum/nsw/stage4/mathematics/geometrical_properties_and_figures/properties_of_geometrical_figures/content_points.md'),

-- Topic 17: Data classification, visualisation and analysis
(30, 17, NULL, 'Data classification and visualisation',1, 'data/curriculum/nsw/stage4/mathematics/data_classification_visualisation_and_analysis/data_classification_and_visualisation/content_points.md'),
(31, 17, NULL, 'Data analysis',                        2, 'data/curriculum/nsw/stage4/mathematics/data_classification_visualisation_and_analysis/data_analysis/content_points.md'),

-- Topic 18: Probability
(32, 18, NULL, 'Probability',                          1, 'data/curriculum/nsw/stage4/mathematics/probability/probability/content_points.md'),

-- ==========================================================
-- STAGE 5 CORE / YEAR 9 (topics 19-26)
-- ==========================================================

-- Topic 19: Number and finance
(33, 19, NULL, 'Financial mathematics A',              1, 'data/curriculum/nsw/stage5/mathematics_core/number_and_finance/financial_mathematics_a/content_points.md'),
(34, 19, NULL, 'Financial mathematics B',              2, 'data/curriculum/nsw/stage5/mathematics_core/number_and_finance/financial_mathematics_b/content_points.md'),
(35, 19, NULL, 'Numbers of any magnitude',             3, 'data/curriculum/nsw/stage5/mathematics_core/number_and_finance/numbers_of_any_magnitude/content_points.md'),

-- Topic 20: Algebra and equations
(36, 20, NULL, 'Algebraic techniques A',               1, 'data/curriculum/nsw/stage5/mathematics_core/algebra_and_equations/algebraic_techniques_a/content_points.md'),
(37, 20, NULL, 'Indices A',                            2, 'data/curriculum/nsw/stage5/mathematics_core/algebra_and_equations/indices_a/content_points.md'),
(38, 20, NULL, 'Equations A',                          3, 'data/curriculum/nsw/stage5/mathematics_core/algebra_and_equations/equations_a/content_points.md'),

-- Topic 21: Linear and non-linear relationships
(39, 21, NULL, 'Linear relationships A',               1, 'data/curriculum/nsw/stage5/mathematics_core/linear_and_non_linear_relationships/linear_relationships_a/content_points.md'),
(40, 21, NULL, 'Linear relationships B',               2, 'data/curriculum/nsw/stage5/mathematics_core/linear_and_non_linear_relationships/linear_relationships_b/content_points.md'),
(41, 21, NULL, 'Non-linear relationships A',           3, 'data/curriculum/nsw/stage5/mathematics_core/linear_and_non_linear_relationships/non_linear_relationships_a/content_points.md'),
(42, 21, NULL, 'Non-linear relationships B',           4, 'data/curriculum/nsw/stage5/mathematics_core/linear_and_non_linear_relationships/non_linear_relationships_b/content_points.md'),

-- Topic 22: Pythagoras and trigonometry
(43, 22, NULL, 'Trigonometry A',                       1, 'data/curriculum/nsw/stage5/mathematics_core/pythagoras_and_trigonometry/trigonometry_a/content_points.md'),
(44, 22, NULL, 'Trigonometry B',                       2, 'data/curriculum/nsw/stage5/mathematics_core/pythagoras_and_trigonometry/trigonometry_b/content_points.md'),

-- Topic 23: Length, area and volume
(45, 23, NULL, 'Area and surface area A',              1, 'data/curriculum/nsw/stage5/mathematics_core/length_area_and_volume/area_and_surface_area_a/content_points.md'),
(46, 23, NULL, 'Volume A',                             2, 'data/curriculum/nsw/stage5/mathematics_core/length_area_and_volume/volume_a/content_points.md'),

-- Topic 24: Geometrical properties and figures
(47, 24, NULL, 'Properties of geometrical figures A',  1, 'data/curriculum/nsw/stage5/mathematics_core/geometrical_properties_and_figures/properties_of_geometrical_figures_a/content_points.md'),

-- Topic 25: Data classification, visualisation and analysis
(48, 25, NULL, 'Data analysis A',                      1, 'data/curriculum/nsw/stage5/mathematics_core/data_classification_visualisation_and_analysis/data_analysis_a/content_points.md'),
(49, 25, NULL, 'Data analysis B',                      2, 'data/curriculum/nsw/stage5/mathematics_core/data_classification_visualisation_and_analysis/data_analysis_b/content_points.md'),

-- Topic 26: Probability
(50, 26, NULL, 'Probability A',                        1, 'data/curriculum/nsw/stage5/mathematics_core/probability/probability_a/content_points.md'),

-- ==========================================================
-- STAGE 5 PATHS / YEAR 9 (topics 27-35)
-- ==========================================================

-- Topic 27: Further algebra and equations
(51, 27, NULL, 'Algebraic techniques B',               1, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/algebraic_techniques_b/content_points.md'),
(52, 27, NULL, 'Algebraic techniques C',               2, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/algebraic_techniques_c/content_points.md'),
(53, 27, NULL, 'Indices B',                            3, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/indices_b/content_points.md'),
(54, 27, NULL, 'Indices C',                            4, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/indices_c/content_points.md'),
(55, 27, NULL, 'Equations B',                          5, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/equations_b/content_points.md'),
(56, 27, NULL, 'Equations C',                          6, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/equations_c/content_points.md'),

-- Topic 28: Variation and rates of change
(57, 28, NULL, 'Variation and rates of change A',      1, 'data/curriculum/nsw/stage5/mathematics_paths/variation_and_rates_of_change/variation_and_rates_of_change_a/content_points.md'),
(58, 28, NULL, 'Variation and rates of change B',      2, 'data/curriculum/nsw/stage5/mathematics_paths/variation_and_rates_of_change/variation_and_rates_of_change_b/content_points.md'),

-- Topic 29: Functions and graphs
(59, 29, NULL, 'Linear relationships C',               1, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/linear_relationships_c/content_points.md'),
(60, 29, NULL, 'Non-linear relationships C',           2, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/non_linear_relationships_c/content_points.md'),
(61, 29, NULL, 'Polynomials',                          3, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/polynomials/content_points.md'),
(62, 29, NULL, 'Logarithms',                           4, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/logarithms/content_points.md'),
(63, 29, NULL, 'Functions and other graphs',           5, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/functions_and_other_graphs/content_points.md'),

-- Topic 30: Further trigonometry
(64, 30, NULL, 'Trigonometry C',                       1, 'data/curriculum/nsw/stage5/mathematics_paths/further_trigonometry/trigonometry_c/content_points.md'),
(65, 30, NULL, 'Trigonometry D',                       2, 'data/curriculum/nsw/stage5/mathematics_paths/further_trigonometry/trigonometry_d/content_points.md'),

-- Topic 31: Further area and volume
(66, 31, NULL, 'Area and surface area B',              1, 'data/curriculum/nsw/stage5/mathematics_paths/further_area_and_volume/area_and_surface_area_b/content_points.md'),
(67, 31, NULL, 'Volume B',                             2, 'data/curriculum/nsw/stage5/mathematics_paths/further_area_and_volume/volume_b/content_points.md'),

-- Topic 32: Geometrical figures and proof
(68, 32, NULL, 'Properties of geometrical figures B',  1, 'data/curriculum/nsw/stage5/mathematics_paths/geometrical_figures_and_proof/properties_of_geometrical_figures_b/content_points.md'),
(69, 32, NULL, 'Properties of geometrical figures C',  2, 'data/curriculum/nsw/stage5/mathematics_paths/geometrical_figures_and_proof/properties_of_geometrical_figures_c/content_points.md'),
(70, 32, NULL, 'Circle geometry',                      3, 'data/curriculum/nsw/stage5/mathematics_paths/geometrical_figures_and_proof/circle_geometry/content_points.md'),

-- Topic 33: Introduction to networks
(71, 33, NULL, 'Introduction to networks',             1, 'data/curriculum/nsw/stage5/mathematics_paths/introduction_to_networks/introduction_to_networks/content_points.md'),

-- Topic 34: Data analysis and statistical enquiry
(72, 34, NULL, 'Data analysis C',                      1, 'data/curriculum/nsw/stage5/mathematics_paths/data_analysis_and_statistical_enquiry/data_analysis_c/content_points.md'),

-- Topic 35: Further probability
(73, 35, NULL, 'Probability B',                        1, 'data/curriculum/nsw/stage5/mathematics_paths/further_probability/probability_b/content_points.md'),

-- ==========================================================
-- STAGE 5 CORE / YEAR 10 (topics 36-43) — SAME stage5 core paths
-- ==========================================================

-- Topic 36: Number and finance
(74, 36, NULL, 'Financial mathematics A',              1, 'data/curriculum/nsw/stage5/mathematics_core/number_and_finance/financial_mathematics_a/content_points.md'),
(75, 36, NULL, 'Financial mathematics B',              2, 'data/curriculum/nsw/stage5/mathematics_core/number_and_finance/financial_mathematics_b/content_points.md'),
(76, 36, NULL, 'Numbers of any magnitude',             3, 'data/curriculum/nsw/stage5/mathematics_core/number_and_finance/numbers_of_any_magnitude/content_points.md'),

-- Topic 37: Algebra and equations
(77, 37, NULL, 'Algebraic techniques A',               1, 'data/curriculum/nsw/stage5/mathematics_core/algebra_and_equations/algebraic_techniques_a/content_points.md'),
(78, 37, NULL, 'Indices A',                            2, 'data/curriculum/nsw/stage5/mathematics_core/algebra_and_equations/indices_a/content_points.md'),
(79, 37, NULL, 'Equations A',                          3, 'data/curriculum/nsw/stage5/mathematics_core/algebra_and_equations/equations_a/content_points.md'),

-- Topic 38: Linear and non-linear relationships
(80, 38, NULL, 'Linear relationships A',               1, 'data/curriculum/nsw/stage5/mathematics_core/linear_and_non_linear_relationships/linear_relationships_a/content_points.md'),
(81, 38, NULL, 'Linear relationships B',               2, 'data/curriculum/nsw/stage5/mathematics_core/linear_and_non_linear_relationships/linear_relationships_b/content_points.md'),
(82, 38, NULL, 'Non-linear relationships A',           3, 'data/curriculum/nsw/stage5/mathematics_core/linear_and_non_linear_relationships/non_linear_relationships_a/content_points.md'),
(83, 38, NULL, 'Non-linear relationships B',           4, 'data/curriculum/nsw/stage5/mathematics_core/linear_and_non_linear_relationships/non_linear_relationships_b/content_points.md'),

-- Topic 39: Pythagoras and trigonometry
(84, 39, NULL, 'Trigonometry A',                       1, 'data/curriculum/nsw/stage5/mathematics_core/pythagoras_and_trigonometry/trigonometry_a/content_points.md'),
(85, 39, NULL, 'Trigonometry B',                       2, 'data/curriculum/nsw/stage5/mathematics_core/pythagoras_and_trigonometry/trigonometry_b/content_points.md'),

-- Topic 40: Length, area and volume
(86, 40, NULL, 'Area and surface area A',              1, 'data/curriculum/nsw/stage5/mathematics_core/length_area_and_volume/area_and_surface_area_a/content_points.md'),
(87, 40, NULL, 'Volume A',                             2, 'data/curriculum/nsw/stage5/mathematics_core/length_area_and_volume/volume_a/content_points.md'),

-- Topic 41: Geometrical properties and figures
(88, 41, NULL, 'Properties of geometrical figures A',  1, 'data/curriculum/nsw/stage5/mathematics_core/geometrical_properties_and_figures/properties_of_geometrical_figures_a/content_points.md'),

-- Topic 42: Data classification, visualisation and analysis
(89, 42, NULL, 'Data analysis A',                      1, 'data/curriculum/nsw/stage5/mathematics_core/data_classification_visualisation_and_analysis/data_analysis_a/content_points.md'),
(90, 42, NULL, 'Data analysis B',                      2, 'data/curriculum/nsw/stage5/mathematics_core/data_classification_visualisation_and_analysis/data_analysis_b/content_points.md'),

-- Topic 43: Probability
(91, 43, NULL, 'Probability A',                        1, 'data/curriculum/nsw/stage5/mathematics_core/probability/probability_a/content_points.md'),

-- ==========================================================
-- STAGE 5 PATHS / YEAR 10 (topics 44-52) — SAME stage5 paths
-- ==========================================================

-- Topic 44: Further algebra and equations
(92,  44, NULL, 'Algebraic techniques B',              1, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/algebraic_techniques_b/content_points.md'),
(93,  44, NULL, 'Algebraic techniques C',              2, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/algebraic_techniques_c/content_points.md'),
(94,  44, NULL, 'Indices B',                           3, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/indices_b/content_points.md'),
(95,  44, NULL, 'Indices C',                           4, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/indices_c/content_points.md'),
(96,  44, NULL, 'Equations B',                         5, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/equations_b/content_points.md'),
(97,  44, NULL, 'Equations C',                         6, 'data/curriculum/nsw/stage5/mathematics_paths/further_algebra_and_equations/equations_c/content_points.md'),

-- Topic 45: Variation and rates of change
(98,  45, NULL, 'Variation and rates of change A',     1, 'data/curriculum/nsw/stage5/mathematics_paths/variation_and_rates_of_change/variation_and_rates_of_change_a/content_points.md'),
(99,  45, NULL, 'Variation and rates of change B',     2, 'data/curriculum/nsw/stage5/mathematics_paths/variation_and_rates_of_change/variation_and_rates_of_change_b/content_points.md'),

-- Topic 46: Functions and graphs
(100, 46, NULL, 'Linear relationships C',              1, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/linear_relationships_c/content_points.md'),
(101, 46, NULL, 'Non-linear relationships C',          2, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/non_linear_relationships_c/content_points.md'),
(102, 46, NULL, 'Polynomials',                         3, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/polynomials/content_points.md'),
(103, 46, NULL, 'Logarithms',                          4, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/logarithms/content_points.md'),
(104, 46, NULL, 'Functions and other graphs',          5, 'data/curriculum/nsw/stage5/mathematics_paths/functions_and_graphs/functions_and_other_graphs/content_points.md'),

-- Topic 47: Further trigonometry
(105, 47, NULL, 'Trigonometry C',                      1, 'data/curriculum/nsw/stage5/mathematics_paths/further_trigonometry/trigonometry_c/content_points.md'),
(106, 47, NULL, 'Trigonometry D',                      2, 'data/curriculum/nsw/stage5/mathematics_paths/further_trigonometry/trigonometry_d/content_points.md'),

-- Topic 48: Further area and volume
(107, 48, NULL, 'Area and surface area B',             1, 'data/curriculum/nsw/stage5/mathematics_paths/further_area_and_volume/area_and_surface_area_b/content_points.md'),
(108, 48, NULL, 'Volume B',                            2, 'data/curriculum/nsw/stage5/mathematics_paths/further_area_and_volume/volume_b/content_points.md'),

-- Topic 49: Geometrical figures and proof
(109, 49, NULL, 'Properties of geometrical figures B', 1, 'data/curriculum/nsw/stage5/mathematics_paths/geometrical_figures_and_proof/properties_of_geometrical_figures_b/content_points.md'),
(110, 49, NULL, 'Properties of geometrical figures C', 2, 'data/curriculum/nsw/stage5/mathematics_paths/geometrical_figures_and_proof/properties_of_geometrical_figures_c/content_points.md'),
(111, 49, NULL, 'Circle geometry',                     3, 'data/curriculum/nsw/stage5/mathematics_paths/geometrical_figures_and_proof/circle_geometry/content_points.md'),

-- Topic 50: Introduction to networks
(112, 50, NULL, 'Introduction to networks',            1, 'data/curriculum/nsw/stage5/mathematics_paths/introduction_to_networks/introduction_to_networks/content_points.md'),

-- Topic 51: Data analysis and statistical enquiry
(113, 51, NULL, 'Data analysis C',                     1, 'data/curriculum/nsw/stage5/mathematics_paths/data_analysis_and_statistical_enquiry/data_analysis_c/content_points.md'),

-- Topic 52: Further probability
(114, 52, NULL, 'Probability B',                       1, 'data/curriculum/nsw/stage5/mathematics_paths/further_probability/probability_b/content_points.md'),

-- ==========================================================
-- YEAR 11 — MATHEMATICS ADVANCED (stream=7, topics 53-57)
-- ==========================================================

-- Topic 53: Functions
(115, 53, NULL, 'Working with functions',              1, 'data/curriculum/nsw/year11/mathematics_advanced/functions/working_with_functions/content_points.md'),
(116, 53, NULL, 'Graph transformations',               2, 'data/curriculum/nsw/year11/mathematics_advanced/functions/graph_transformations/content_points.md'),

-- Topic 54: Trigonometric Functions
(117, 54, NULL, 'Trigonometry and measure of angles',  1, 'data/curriculum/nsw/year11/mathematics_advanced/trigonometric_functions/trigonometry_and_measure_of_angles/content_points.md'),
(118, 54, NULL, 'Trigonometric identities and equations',2, 'data/curriculum/nsw/year11/mathematics_advanced/trigonometric_functions/trigonometric_identities_and_equations/content_points.md'),

-- Topic 55: Exponential and Logarithmic Functions
(119, 55, NULL, 'Exponential and logarithmic functions',1, 'data/curriculum/nsw/year11/mathematics_advanced/exponential_and_logarithmic_functions/exponential_and_logarithmic_functions/content_points.md'),

-- Topic 56: Calculus
(120, 56, NULL, 'Introduction to differentiation',    1, 'data/curriculum/nsw/year11/mathematics_advanced/calculus/introduction_to_differentiation/content_points.md'),

-- Topic 57: Statistical Analysis
(121, 57, NULL, 'Probability and data',                1, 'data/curriculum/nsw/year11/mathematics_advanced/statistical_analysis/probability_and_data/content_points.md'),

-- ==========================================================
-- YEAR 11 — MATHEMATICS EXTENSION 1 (stream=8, topics 58-60)
-- ==========================================================

-- Topic 58: Functions
(122, 58, NULL, 'Further work with functions',         1, 'data/curriculum/nsw/year11/mathematics_extension_1/functions/further_work_with_functions/content_points.md'),
(123, 58, NULL, 'Polynomials',                         2, 'data/curriculum/nsw/year11/mathematics_extension_1/functions/polynomials/content_points.md'),

-- Topic 59: Trigonometric Functions
(124, 59, NULL, 'Further trigonometry',                1, 'data/curriculum/nsw/year11/mathematics_extension_1/trigonometric_functions/further_trigonometry/content_points.md'),

-- Topic 60: Combinatorics
(125, 60, NULL, 'Permutations and combinations',      1, 'data/curriculum/nsw/year11/mathematics_extension_1/combinatorics/permutations_and_combinations/content_points.md'),
(126, 60, NULL, 'The binomial theorem',                2, 'data/curriculum/nsw/year11/mathematics_extension_1/combinatorics/the_binomial_theorem/content_points.md'),

-- ==========================================================
-- YEAR 11 — MATHEMATICS STANDARD (stream=9, topics 61-65)
-- ==========================================================

-- Topic 61: Algebra
(127, 61, NULL, 'Formulas and equations',              1, 'data/curriculum/nsw/year11/mathematics_standard/algebra/formulas_and_equations/content_points.md'),
(128, 61, NULL, 'Linear relationships',                2, 'data/curriculum/nsw/year11/mathematics_standard/algebra/linear_relationships/content_points.md'),

-- Topic 62: Financial Mathematics
(129, 62, NULL, 'Earning money',                       1, 'data/curriculum/nsw/year11/mathematics_standard/financial_mathematics/earning_money/content_points.md'),
(130, 62, NULL, 'Managing money',                      2, 'data/curriculum/nsw/year11/mathematics_standard/financial_mathematics/managing_money/content_points.md'),

-- Topic 63: Measurement
(131, 63, NULL, 'Applications of measurement',         1, 'data/curriculum/nsw/year11/mathematics_standard/measurement/applications_of_measurement/content_points.md'),
(132, 63, NULL, 'Time and location',                   2, 'data/curriculum/nsw/year11/mathematics_standard/measurement/time_and_location/content_points.md'),

-- Topic 64: Networks
(133, 64, NULL, 'Networks paths and trees',            1, 'data/curriculum/nsw/year11/mathematics_standard/networks/networks_paths_and_trees/content_points.md'),

-- Topic 65: Statistics
(134, 65, NULL, 'Data analysis',                       1, 'data/curriculum/nsw/year11/mathematics_standard/statistics/data_analysis/content_points.md'),

-- ==========================================================
-- YEAR 12 — MATHEMATICS ADVANCED (stream=10, topics 66-70)
-- ==========================================================

-- Topic 66: Functions
(135, 66, NULL, 'Further graph transformations and modelling', 1, 'data/curriculum/nsw/year12/mathematics_advanced/functions/further_graph_transformations_and_modelling/content_points.md'),

-- Topic 67: Sequences and Series
(136, 67, NULL, 'Sequences and series',                1, 'data/curriculum/nsw/year12/mathematics_advanced/sequences_and_series/sequences_and_series/content_points.md'),

-- Topic 68: Calculus
(137, 68, NULL, 'Differential calculus',               1, 'data/curriculum/nsw/year12/mathematics_advanced/calculus/differential_calculus/content_points.md'),
(138, 68, NULL, 'Integral calculus',                   2, 'data/curriculum/nsw/year12/mathematics_advanced/calculus/integral_calculus/content_points.md'),
(139, 68, NULL, 'Applications of calculus',            3, 'data/curriculum/nsw/year12/mathematics_advanced/calculus/applications_of_calculus/content_points.md'),

-- Topic 69: Statistical Analysis
(140, 69, NULL, 'Random variables',                    1, 'data/curriculum/nsw/year12/mathematics_advanced/statistical_analysis/random_variables/content_points.md'),

-- Topic 70: Financial Mathematics
(141, 70, NULL, 'Financial mathematics',               1, 'data/curriculum/nsw/year12/mathematics_advanced/financial_mathematics/financial_mathematics/content_points.md'),

-- ==========================================================
-- YEAR 12 — MATHEMATICS EXTENSION 1 (stream=11, topics 71-75)
-- ==========================================================

-- Topic 71: Proof
(142, 71, NULL, 'Proof by mathematical induction',     1, 'data/curriculum/nsw/year12/mathematics_extension_1/proof/proof_by_mathematical_induction/content_points.md'),

-- Topic 72: Vectors
(143, 72, NULL, 'Introduction to vectors',             1, 'data/curriculum/nsw/year12/mathematics_extension_1/vectors/introduction_to_vectors/content_points.md'),

-- Topic 73: Trigonometric Functions
(144, 73, NULL, 'Inverse trigonometric functions',     1, 'data/curriculum/nsw/year12/mathematics_extension_1/trigonometric_functions/inverse_trigonometric_functions/content_points.md'),

-- Topic 74: Calculus
(145, 74, NULL, 'Further calculus skills',             1, 'data/curriculum/nsw/year12/mathematics_extension_1/calculus/further_calculus_skills/content_points.md'),
(146, 74, NULL, 'Further applications of calculus',    2, 'data/curriculum/nsw/year12/mathematics_extension_1/calculus/further_applications_of_calculus/content_points.md'),

-- Topic 75: Statistical Analysis
(147, 75, NULL, 'The binomial distribution and the sampling distribution of the mean', 1, 'data/curriculum/nsw/year12/mathematics_extension_1/statistical_analysis/the_binomial_distribution_and_the_sampling_distribution_of_the_mean/content_points.md'),

-- ==========================================================
-- YEAR 12 — MATHEMATICS EXTENSION 2 (stream=12, topics 76-80)
-- ==========================================================

-- Topic 76: Proof
(148, 76, NULL, 'The nature of proof',                 1, 'data/curriculum/nsw/year12/mathematics_extension_2/proof/the_nature_of_proof/content_points.md'),

-- Topic 77: Vectors
(149, 77, NULL, 'Further work with vectors',           1, 'data/curriculum/nsw/year12/mathematics_extension_2/vectors/further_work_with_vectors/content_points.md'),

-- Topic 78: Complex Numbers
(150, 78, NULL, 'Introduction to complex numbers',     1, 'data/curriculum/nsw/year12/mathematics_extension_2/complex_numbers/introduction_to_complex_numbers/content_points.md'),

-- Topic 79: Calculus
(151, 79, NULL, 'Further integration',                 1, 'data/curriculum/nsw/year12/mathematics_extension_2/calculus/further_integration/content_points.md'),

-- Topic 80: Mechanics
(152, 80, NULL, 'Applications of calculus to mechanics',1, 'data/curriculum/nsw/year12/mathematics_extension_2/mechanics/applications_of_calculus_to_mechanics/content_points.md'),

-- ==========================================================
-- YEAR 12 — MATHEMATICS STANDARD 1 (stream=13, topics 81-84)
-- ==========================================================

-- Topic 81: Algebra
(153, 81, NULL, 'Algebraic relationships',             1, 'data/curriculum/nsw/year12/mathematics_standard_1/algebra/algebraic_relationships/content_points.md'),

-- Topic 82: Financial Mathematics
(154, 82, NULL, 'Investment',                          1, 'data/curriculum/nsw/year12/mathematics_standard_1/financial_mathematics/investment/content_points.md'),
(155, 82, NULL, 'Depreciation and loans',              2, 'data/curriculum/nsw/year12/mathematics_standard_1/financial_mathematics/depreciation_and_loans/content_points.md'),

-- Topic 83: Measurement
(156, 83, NULL, 'Right-angled triangles',              1, 'data/curriculum/nsw/year12/mathematics_standard_1/measurement/right_angled_triangles/content_points.md'),
(157, 83, NULL, 'Ratios and rates',                    2, 'data/curriculum/nsw/year12/mathematics_standard_1/measurement/ratios_and_rates/content_points.md'),

-- Topic 84: Statistics
(158, 84, NULL, 'Bivariate data analysis',             1, 'data/curriculum/nsw/year12/mathematics_standard_1/statistics/bivariate_data_analysis/content_points.md'),
(159, 84, NULL, 'Relative frequency and probability',  2, 'data/curriculum/nsw/year12/mathematics_standard_1/statistics/relative_frequency_and_probability/content_points.md'),

-- ==========================================================
-- YEAR 12 — MATHEMATICS STANDARD 2 (stream=14, topics 85-89)
-- ==========================================================

-- Topic 85: Algebra
(160, 85, NULL, 'Algebraic relationships',             1, 'data/curriculum/nsw/year12/mathematics_standard_2/algebra/algebraic_relationships/content_points.md'),

-- Topic 86: Financial Mathematics
(161, 86, NULL, 'Investment and loans',                1, 'data/curriculum/nsw/year12/mathematics_standard_2/financial_mathematics/investment_and_loans/content_points.md'),
(162, 86, NULL, 'Annuities',                           2, 'data/curriculum/nsw/year12/mathematics_standard_2/financial_mathematics/annuities/content_points.md'),

-- Topic 87: Measurement
(163, 87, NULL, 'Trigonometry',                        1, 'data/curriculum/nsw/year12/mathematics_standard_2/measurement/trigonometry/content_points.md'),
(164, 87, NULL, 'Ratios and rates',                    2, 'data/curriculum/nsw/year12/mathematics_standard_2/measurement/ratios_and_rates/content_points.md'),

-- Topic 88: Networks
(165, 88, NULL, 'Network flow',                        1, 'data/curriculum/nsw/year12/mathematics_standard_2/networks/network_flow/content_points.md'),
(166, 88, NULL, 'Critical path analysis',              2, 'data/curriculum/nsw/year12/mathematics_standard_2/networks/critical_path_analysis/content_points.md'),

-- Topic 89: Statistics
(167, 89, NULL, 'Bivariate data analysis',             1, 'data/curriculum/nsw/year12/mathematics_standard_2/statistics/bivariate_data_analysis/content_points.md'),
(168, 89, NULL, 'Relative frequency and probability',  2, 'data/curriculum/nsw/year12/mathematics_standard_2/statistics/relative_frequency_and_probability/content_points.md'),
(169, 89, NULL, 'The normal distribution',             3, 'data/curriculum/nsw/year12/mathematics_standard_2/statistics/the_normal_distribution/content_points.md');

-- content_points table left empty — to be populated by sync script
