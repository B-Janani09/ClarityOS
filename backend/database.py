
import sqlite3
import json

from pathlib import Path
from datetime import datetime


# =========================================================
# CLARITYOS 2.0 - DATABASE CONFIGURATION
# =========================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = BASE_DIR / "clarityos.db"


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def now():
    return datetime.now().isoformat(timespec="seconds")


def get_columns(connection, table):
    rows = connection.execute(
        f"PRAGMA table_info({table})"
    ).fetchall()
    return [row["name"] for row in rows]


def add_missing_column(connection, table, column, definition):
    if column not in get_columns(connection, table):
        connection.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )


# =========================================================
# DATABASE INITIALIZATION
# =========================================================

def initialize_database():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                email TEXT UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'customer',
                created_at TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL DEFAULT 'Untitled Project',
                description TEXT DEFAULT '',
                created_at TEXT,
                updated_at TEXT
            )
        """)

        add_missing_column(
            connection, "projects", "name",
            "TEXT NOT NULL DEFAULT 'Untitled Project'"
        )
        add_missing_column(
            connection, "projects", "description", "TEXT DEFAULT ''"
        )
        add_missing_column(
            connection, "projects", "created_at", "TEXT"
        )
        add_missing_column(
            connection, "projects", "updated_at", "TEXT"
        )
        add_missing_column(
            connection, "projects", "user_id",
            "INTEGER REFERENCES users(id)"
        )

        if "project_name" in get_columns(connection, "projects"):
            connection.execute("""
                UPDATE projects
                SET name = project_name
                WHERE (name IS NULL OR name = 'Untitled Project')
                  AND project_name IS NOT NULL
                  AND project_name != ''
            """)

        connection.execute("""
            UPDATE projects SET created_at = ?
            WHERE created_at IS NULL
        """, (now(),))

        connection.execute("""
            UPDATE projects SET updated_at = created_at
            WHERE updated_at IS NULL
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                input_text TEXT DEFAULT '',
                result TEXT DEFAULT '{}',
                created_at TEXT,
                FOREIGN KEY(project_id)
                    REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        for column, definition in {
            "project_id": "INTEGER",
            "input_text": "TEXT DEFAULT ''",
            "result": "TEXT DEFAULT '{}'",
            "created_at": "TEXT"
        }.items():
            add_missing_column(
                connection, "analyses", column, definition
            )

        if "result_json" in get_columns(connection, "analyses"):
            connection.execute("""
                UPDATE analyses SET result = result_json
                WHERE result IS NULL OR result = '{}'
            """)

        connection.execute("""
            UPDATE analyses SET created_at = ?
            WHERE created_at IS NULL
        """, (now(),))

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS requirements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id INTEGER NOT NULL,
                requirement TEXT DEFAULT '',
                category TEXT DEFAULT '',
                priority TEXT DEFAULT 'Medium',
                status TEXT DEFAULT 'missing',
                evidence TEXT DEFAULT '',
                answer TEXT DEFAULT '',
                source TEXT DEFAULT '',
                FOREIGN KEY(analysis_id)
                    REFERENCES analyses(id) ON DELETE CASCADE
            )
        """)

        for column, definition in {
            "analysis_id": "INTEGER",
            "requirement": "TEXT DEFAULT ''",
            "category": "TEXT DEFAULT ''",
            "priority": "TEXT DEFAULT 'Medium'",
            "status": "TEXT DEFAULT 'missing'",
            "evidence": "TEXT DEFAULT ''",
            "answer": "TEXT DEFAULT ''",
            "source": "TEXT DEFAULT ''"
        }.items():
            add_missing_column(
                connection, "requirements", column, definition
            )

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clarification_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id INTEGER NOT NULL,
                category TEXT DEFAULT '',
                question TEXT DEFAULT '',
                answer TEXT DEFAULT '',
                priority INTEGER DEFAULT 1,
                status TEXT DEFAULT 'pending',
                FOREIGN KEY(analysis_id)
                    REFERENCES analyses(id) ON DELETE CASCADE
            )
        """)

        for column, definition in {
            "analysis_id": "INTEGER",
            "category": "TEXT DEFAULT ''",
            "question": "TEXT DEFAULT ''",
            "answer": "TEXT DEFAULT ''",
            "priority": "INTEGER DEFAULT 1",
            "status": "TEXT DEFAULT 'pending'",
            "qkey": "TEXT DEFAULT ''"
        }.items():
            add_missing_column(
                connection, "clarification_questions",
                column, definition
            )

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS brief_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                brief_content TEXT NOT NULL,
                version INTEGER DEFAULT 1,
                created_at TEXT,
                FOREIGN KEY(project_id)
                    REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        for column, definition in {
            "project_id": "INTEGER",
            "brief_content": "TEXT DEFAULT ''",
            "version": "INTEGER DEFAULT 1",
            "created_at": "TEXT"
        }.items():
            add_missing_column(
                connection, "brief_versions", column, definition
            )

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_projects_user
            ON projects(user_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_analyses_project
            ON analyses(project_id)
        """)

        connection.commit()
        print("ClarityOS database initialized successfully.")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# =========================================================
# SAVE ANALYSIS REVISION - NO LOGIN REQUIRED
# =========================================================

def save_analysis_revision(
    request_text,
    analysis,
    project_id=None,
    user_id=None
):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        project_name = analysis.get(
            "project_name", "Untitled Project"
        )
        timestamp = now()

        if project_id is None:
            cursor.execute("""
                INSERT INTO projects (
                    name, description, created_at, updated_at
                )
                VALUES (?, ?, ?, ?)
            """, (
                project_name,
                request_text,
                timestamp,
                timestamp
            ))

            project_id = cursor.lastrowid

        else:
            existing = cursor.execute("""
                SELECT id FROM projects WHERE id = ?
            """, (project_id,)).fetchone()

            if not existing:
                raise ValueError("Project not found.")

            cursor.execute("""
                UPDATE projects
                SET name = ?, description = ?, updated_at = ?
                WHERE id = ?
            """, (
                project_name,
                request_text,
                timestamp,
                project_id
            ))

        cursor.execute("""
            INSERT INTO analyses (
                project_id, input_text, result, created_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            project_id,
            request_text,
            json.dumps(analysis),
            timestamp
        ))

        analysis_id = cursor.lastrowid

        for item in analysis.get("requirements", []):
            cursor.execute("""
                INSERT INTO requirements (
                    analysis_id, requirement, category,
                    priority, status, evidence, answer, source
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                analysis_id,
                item.get("title", item.get("description", "")),
                item.get("category", ""),
                item.get("priority", "Medium"),
                item.get("status", "missing"),
                item.get("evidence", ""),
                item.get("answer", ""),
                item.get("source", "")
            ))

        for index, item in enumerate(analysis.get("questions", [])):
            cursor.execute("""
                INSERT INTO clarification_questions (
                    analysis_id, category, question,
                    answer, priority, status, qkey
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                analysis_id,
                item.get("category", ""),
                item.get("question", ""),
                item.get("answer", ""),
                item.get("priority", index + 1),
                item.get("status", "pending"),
                item.get("key", "")
            ))

        connection.commit()

        return {
            "project_id": project_id,
            "analysis_id": analysis_id
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# =========================================================
# GET PROJECTS
# =========================================================

def get_all_projects(user_id=None):
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT p.*,
                (SELECT COUNT(*) FROM analyses a
                 WHERE a.project_id = p.id) AS analysis_count
            FROM projects p
            ORDER BY p.id DESC
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def get_project(project_id, user_id=None):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT * FROM projects WHERE id = ?
        """, (project_id,)).fetchone()

        return dict(row) if row else None

    finally:
        connection.close()


# =========================================================
# GET LATEST ANALYSIS
# =========================================================

def get_latest_analysis(project_id, user_id=None):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT *
            FROM analyses
            WHERE project_id = ?
            ORDER BY id DESC
            LIMIT 1
        """, (project_id,)).fetchone()

        if not row:
            return None

        result = dict(row)

        try:
            result["result"] = json.loads(
                result.get("result") or "{}"
            )
        except (json.JSONDecodeError, TypeError):
            result["result"] = {}

        return result

    finally:
        connection.close()


# =========================================================
# GET REQUIREMENTS
# =========================================================

def get_requirements(analysis_id, user_id=None):
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT * FROM requirements
            WHERE analysis_id = ?
            ORDER BY id ASC
        """, (analysis_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# =========================================================
# GET CLARIFICATION QUESTIONS
# =========================================================

def get_questions(analysis_id, user_id=None):
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT * FROM clarification_questions
            WHERE analysis_id = ?
            ORDER BY priority ASC, id ASC
        """, (analysis_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# =========================================================
# GET ANSWERS BY QUESTION KEY
# =========================================================

def get_answers_by_key(analysis_id, user_id=None):
    questions = get_questions(analysis_id)

    return {
        item["qkey"]: item["answer"]
        for item in questions
        if item.get("answer") and item.get("qkey")
    }


# =========================================================
# SAVE CLARIFICATION ANSWER
# =========================================================

def save_answer(question_id, answer_text, user_id=None):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            UPDATE clarification_questions
            SET answer = ?, status = 'answered'
            WHERE id = ?
        """, (answer_text, question_id))

        connection.commit()
        return cursor.rowcount > 0

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# =========================================================
# SAVE PROJECT BRIEF
# =========================================================

def save_brief(project_id, brief_content, user_id=None):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        existing_project = cursor.execute("""
            SELECT id FROM projects WHERE id = ?
        """, (project_id,)).fetchone()

        if not existing_project:
            raise ValueError("Project not found.")

        existing = cursor.execute("""
            SELECT MAX(version) AS latest_version
            FROM brief_versions
            WHERE project_id = ?
        """, (project_id,)).fetchone()

        version = (existing["latest_version"] or 0) + 1

        cursor.execute("""
            INSERT INTO brief_versions (
                project_id, brief_content, version, created_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            project_id, brief_content, version, now()
        ))

        connection.commit()
        return version

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# =========================================================
# GET BRIEF HISTORY
# =========================================================

def get_brief_history(project_id, user_id=None):
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT * FROM brief_versions
            WHERE project_id = ?
            ORDER BY version DESC
        """, (project_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# =========================================================
# DELETE PROJECT
# =========================================================

def delete_project(project_id, user_id=None):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            DELETE FROM projects
            WHERE id = ?
        """, (project_id,))

        connection.commit()
        return cursor.rowcount > 0

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
