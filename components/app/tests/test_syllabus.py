from __future__ import annotations

from sqlalchemy import text

from app.models.session import Session as UserSession
from app.models.user import User
from app.services import syllabus_context


def _auth_headers(db, user_id: int = 1) -> dict[str, str]:
    db.query(UserSession).delete()
    db.query(User).delete()
    db.commit()

    user = User(id=user_id, email=f"u{user_id}@example.com", password_hash="x")
    db.add(user)
    db.add(UserSession(user_id=user_id, token=f"token-{user_id}"))
    db.commit()
    return {"Authorization": f"Bearer token-{user_id}"}


def _create_hierarchy_tables(db) -> None:
    db.execute(text("DROP TABLE IF EXISTS content_points"))
    db.execute(text("DROP TABLE IF EXISTS subsubtopics"))
    db.execute(text("DROP TABLE IF EXISTS subtopics"))
    db.execute(text("DROP TABLE IF EXISTS topics"))
    db.execute(text("DROP TABLE IF EXISTS streams"))
    db.execute(text("DROP TABLE IF EXISTS year_levels"))
    db.execute(text("DROP TABLE IF EXISTS curricula"))

    db.execute(text("""
        CREATE TABLE curricula (
            id INTEGER PRIMARY KEY,
            code TEXT,
            name TEXT
        )
    """))
    db.execute(text("""
        CREATE TABLE year_levels (
            id INTEGER PRIMARY KEY,
            curriculum_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0
        )
    """))
    db.execute(text("""
        CREATE TABLE streams (
            id INTEGER PRIMARY KEY,
            year_level_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0
        )
    """))
    db.execute(text("""
        CREATE TABLE topics (
            id INTEGER PRIMARY KEY,
            stream_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0
        )
    """))
    db.execute(text("""
        CREATE TABLE subtopics (
            id INTEGER PRIMARY KEY,
            topic_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0
        )
    """))
    db.execute(text("""
        CREATE TABLE subsubtopics (
            id INTEGER PRIMARY KEY,
            subtopic_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0
        )
    """))
    db.execute(text("""
        CREATE TABLE content_points (
            id INTEGER PRIMARY KEY,
            subtopic_id INTEGER,
            subsubtopic_id INTEGER,
            label TEXT,
            sort_order INTEGER DEFAULT 0
        )
    """))
    db.commit()
    syllabus_context._reset_caches()


def _seed_nsw_and_ac(db) -> None:
    db.execute(text("INSERT INTO curricula (id, code, name) VALUES (1, 'NSW', 'New South Wales'), (2, 'AC', 'Australian Curriculum')"))
    db.execute(text(
        """
        INSERT INTO year_levels (id, curriculum_id, name, sort_order) VALUES
        (101, 1, 'Year 7', 7), (102, 1, 'Year 8', 8),
        (103, 1, 'Year 9', 9), (104, 1, 'Year 10', 10),
        (105, 1, 'Year 11', 11),
        (201, 2, 'Year 7', 7)
        """
    ))
    db.execute(text(
        """
        INSERT INTO streams (id, year_level_id, name, sort_order) VALUES
        (1001, 101, 'Mathematics', 1),
        (1002, 102, 'Mathematics', 1),
        (1003, 102, 'Accelerated', 2),
        (1004, 103, 'Mathematics', 1),
        (1005, 104, 'Mathematics', 1),
        (1006, 105, 'Advanced', 1),
        (2001, 201, 'General', 1)
        """
    ))
    db.commit()


def _seed_modules_for_legacy(db) -> None:
    db.execute(text("DROP TABLE IF EXISTS concepts"))
    db.execute(text("DROP TABLE IF EXISTS modules"))
    db.execute(text("""
        CREATE TABLE modules (
            id INTEGER PRIMARY KEY,
            module_name TEXT NOT NULL,
            curriculum_code TEXT NOT NULL,
            year_level INTEGER NOT NULL
        )
    """))
    db.execute(text("""
        CREATE TABLE concepts (
            id INTEGER PRIMARY KEY,
            module_id INTEGER NOT NULL,
            concept_code TEXT,
            topic TEXT,
            learning_objective TEXT
        )
    """))
    db.execute(text(
        """
        INSERT INTO modules (id, module_name, curriculum_code, year_level) VALUES
        (1, 'Number Patterns', 'AC', 4),
        (2, 'Fractions', 'NC', 5)
        """
    ))
    db.execute(text(
        """
        INSERT INTO concepts (id, module_id, concept_code, topic, learning_objective) VALUES
        (101, 1, 'NP-1', 'Patterns', 'Recognise and extend number patterns'),
        (102, 1, 'NP-2', 'Patterns', 'Solve simple pattern rules')
        """
    ))
    db.execute(text(
        """
        INSERT INTO user_concept_mastery (user_id, concept_id, mastery, confidence, status)
        VALUES (1, 101, 0.6, 0.8, 'ok'), (1, 102, 0.2, 0.7, 'ok')
        """
    ))
    db.commit()


def test_get_settings_auto_initializes_default_and_persists(client, db):
    _create_hierarchy_tables(db)
    _seed_nsw_and_ac(db)
    headers = _auth_headers(db)

    resp = client.get('/syllabus/settings', headers=headers)
    assert resp.status_code == 200
    payload = resp.json()
    assert payload['ok'] is True
    assert payload['settings']['curriculum_code'] == 'NSW'
    assert payload['settings']['year_level_name'].startswith('Stage 4')

    row = db.execute(text('SELECT user_id, curriculum_id, year_level_id, stream_id FROM user_syllabus_settings WHERE user_id = 1')).mappings().first()
    assert row is not None
    assert int(row['curriculum_id']) == 1
    assert int(row['year_level_id']) == 101


def test_put_settings_validates_normal_year_stream_and_roundtrip(client, db):
    _create_hierarchy_tables(db)
    _seed_nsw_and_ac(db)
    headers = _auth_headers(db)

    bad = client.put('/syllabus/settings', headers=headers, json={'curriculum_id': 1, 'year_level_id': 201, 'stream_id': 2001})
    assert bad.status_code == 400
    assert 'year_level does not belong to curriculum' in bad.json()['detail']

    ok = client.put('/syllabus/settings', headers=headers, json={'curriculum_id': 2, 'year_level_id': 201, 'stream_id': 2001, 'subject_code': 'MATH'})
    assert ok.status_code == 200
    assert ok.json()['settings']['curriculum_code'] == 'AC'

    get_back = client.get('/syllabus/settings', headers=headers)
    assert get_back.status_code == 200
    assert get_back.json()['settings']['stream_id'] == 2001


def test_put_settings_stage_alias_maps_and_restricts_streams(client, db):
    _create_hierarchy_tables(db)
    _seed_nsw_and_ac(db)
    headers = _auth_headers(db)

    stage4 = client.put('/syllabus/settings', headers=headers, json={'curriculum_id': 1, 'year_level_id': syllabus_context.STAGE_4_ID, 'stream_id': 1002})
    assert stage4.status_code == 200
    data = stage4.json()['settings']
    assert data['year_level_id'] == syllabus_context.STAGE_4_ID
    assert data['stream_id'] == 1001  # canonical Year 7 stream id for same stream name

    invalid_stage5_stream = client.put('/syllabus/settings', headers=headers, json={'curriculum_id': 1, 'year_level_id': syllabus_context.STAGE_5_ID, 'stream_id': 1002})
    assert invalid_stage5_stream.status_code == 400
    assert 'stream does not belong to selected stage' in invalid_stage5_stream.json()['detail']


def test_get_options_supports_root_stage_alias_and_stream_dedup(client, db):
    _create_hierarchy_tables(db)
    _seed_nsw_and_ac(db)
    _seed_modules_for_legacy(db)
    headers = _auth_headers(db)

    root = client.get('/syllabus/options', headers=headers)
    assert root.status_code == 200
    curriculum_codes = {row['code'] for row in root.json()['curricula']}
    assert {'NSW', 'AC', 'NC'}.issubset(curriculum_codes)

    years = client.get('/syllabus/options?curriculum_id=1', headers=headers)
    year_names = {row['name'] for row in years.json()['year_levels']}
    assert 'Stage 4 (Year 7-8)' in year_names
    assert 'Stage 5 (Year 9-10)' in year_names
    assert 'Year 7' not in year_names

    streams = client.get(f"/syllabus/options?curriculum_id=1&year_level_id={syllabus_context.STAGE_4_ID}", headers=headers)
    stream_items = streams.json()['streams']
    names = [item['name'] for item in stream_items]
    assert names.count('Mathematics') == 1
    assert stream_items[0]['id'] == 1001


def test_stream_tree_handles_subsubtopic_and_flat_structures_with_na_fallback(client, db):
    _create_hierarchy_tables(db)
    _seed_nsw_and_ac(db)
    headers = _auth_headers(db)

    db.execute(text("INSERT INTO topics (id, stream_id, name, sort_order) VALUES (1, 1001, 'Number', 1), (2, 1001, 'Algebra', 2)"))
    db.execute(text("INSERT INTO subtopics (id, topic_id, name, sort_order) VALUES (11, 1, 'Integers', 1), (21, 2, 'Expressions', 1)"))
    db.execute(text("INSERT INTO subsubtopics (id, subtopic_id, name, sort_order) VALUES (111, 11, 'Operations', 1)"))
    db.execute(text("INSERT INTO content_points (id, subsubtopic_id, label, sort_order) VALUES (10001, 111, 'Add/subtract integers', 1)"))
    db.execute(text("INSERT INTO content_points (id, subtopic_id, label, sort_order) VALUES (10002, 21, 'Expand simple expressions', 1)"))
    db.commit()

    # save to this stream first
    client.put('/syllabus/settings', headers=headers, json={'curriculum_id': 1, 'year_level_id': 101, 'stream_id': 1001})

    resp = client.get('/syllabus/stream-tree', headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data['context']['display_label'] == 'Stage 4 (Year 7-8) — Mathematics'

    number = next(topic for topic in data['topics'] if topic['name'] == 'Number')
    integers = number['subtopics'][0]
    assert len(integers['subsubtopics']) == 1
    assert integers['subsubtopics'][0]['content_points'][0]['label'] == 'Add/subtract integers'

    algebra = next(topic for topic in data['topics'] if topic['name'] == 'Algebra')
    expressions = algebra['subtopics'][0]
    assert expressions['subsubtopics'] == []

    # a subtopic with no points should fallback to N/A
    db.execute(text("INSERT INTO subtopics (id, topic_id, name, sort_order) VALUES (22, 2, 'No Content', 2)"))
    db.commit()
    resp2 = client.get('/syllabus/stream-tree', headers=headers)
    no_content = next(s for t in resp2.json()['topics'] if t['name'] == 'Algebra' for s in t['subtopics'] if s['name'] == 'No Content')
    assert no_content['content_points'][0]['label'] == 'N/A'


def test_legacy_stream_tree_compatibility_for_y4_to_y6(client, db):
    _create_hierarchy_tables(db)
    _seed_nsw_and_ac(db)
    _seed_modules_for_legacy(db)
    headers = _auth_headers(db)

    save = client.put('/syllabus/settings', headers=headers, json={'curriculum_id': -1001, 'year_level_id': 4})
    assert save.status_code == 200
    assert save.json()['settings']['selection_kind'] == 'legacy'

    tree = client.get('/syllabus/stream-tree', headers=headers)
    assert tree.status_code == 200
    payload = tree.json()
    assert payload['context']['year_level_name'] == 'Year 4'
    first_point = payload['topics'][0]['subtopics'][0]['content_points'][0]
    assert first_point['label'] == 'Recognise and extend number patterns'
    assert first_point['mastery'] == 0.6


def test_auth_required_for_syllabus_routes(client):
    assert client.get('/syllabus/settings').status_code == 401
    assert client.get('/syllabus/options').status_code == 401
    assert client.get('/syllabus/stream-tree').status_code == 401