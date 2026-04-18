import sqlite3
import os
import json
from datetime import datetime

# ─────────────────────────────────────────────
# DB PATH
# ─────────────────────────────────────────────

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_FILE = os.path.join(BASE_DIR, "jobs.db")


# ─────────────────────────────────────────────
# CONNECTION
# ─────────────────────────────────────────────

def get_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


# ─────────────────────────────────────────────
# INIT DB (CLEANED - NO ALTER LOOP)
# ─────────────────────────────────────────────

def init_db():
    conn = get_connection()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT UNIQUE,
            title TEXT,
            company TEXT,
            location TEXT,
            salary TEXT,
            description TEXT,
            url TEXT,
            date_scraped TEXT,

            match_score REAL DEFAULT NULL,
            definite TEXT DEFAULT '[]',
            missing TEXT DEFAULT '[]',

            applied INTEGER DEFAULT 0,
            ineligible INTEGER DEFAULT 0,
            ineligible_reason TEXT DEFAULT ''
        )
    """)

    conn.commit()
    conn.close()


# ─────────────────────────────────────────────
# SAVE JOB
# ─────────────────────────────────────────────

def save_job(job: dict) -> bool:
    init_db()
    conn = get_connection()
    c = conn.cursor()

    try:
        c.execute("""
            INSERT OR IGNORE INTO jobs
            (job_id, title, company, location, salary, description, url, date_scraped)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            job.get("job_id"),
            job.get("title"),
            job.get("company"),
            job.get("location"),
            job.get("salary"),
            job.get("description"),
            job.get("url"),
            datetime.now().strftime("%Y-%m-%d")
        ))

        conn.commit()

        if c.rowcount > 0:
            print(f"ROWCOUNT: 1 | {job.get('title')}")

        return c.rowcount > 0

    except Exception as e:
        print(f"Error saving job: {e}")
        return False

    finally:
        conn.close()


# ─────────────────────────────────────────────
# UPDATE SCORE
# ─────────────────────────────────────────────

def update_job_score(job_id: str, score: float, definite: list, missing: list):
    conn = get_connection()
    c = conn.cursor()

    c.execute("""
        UPDATE jobs
        SET match_score = ?,
            definite = ?,
            missing = ?
        WHERE job_id = ?
    """, (
        score,
        json.dumps(definite),
        json.dumps(missing),
        job_id
    ))

    conn.commit()
    conn.close()


# ─────────────────────────────────────────────
# INELIGIBILITY
# ─────────────────────────────────────────────

def mark_ineligible(job_id: str, reason: str = ""):
    conn = get_connection()
    c = conn.cursor()

    c.execute("""
        UPDATE jobs
        SET ineligible = 1,
            ineligible_reason = ?
        WHERE job_id = ?
    """, (reason, job_id))

    conn.commit()
    conn.close()


# ─────────────────────────────────────────────
# TOP JOBS (FIXED LOGIC BUG)
# ─────────────────────────────────────────────

def get_top_jobs(limit: int = 10, min_score: float = 0):
    init_db()
    conn = get_connection()
    c = conn.cursor()

    c.execute("""
        SELECT *
        FROM jobs
        WHERE match_score IS NOT NULL
          AND match_score >= ?
          AND ineligible = 0
        ORDER BY match_score DESC, date_scraped DESC
        LIMIT ?
    """, (min_score, limit))

    rows = c.fetchall()
    conn.close()

    results = []

    for row in rows:
        job = dict(row)

        try:
            job["definite"] = json.loads(job.get("definite", "[]"))
            job["missing"] = json.loads(job.get("missing", "[]"))
        except Exception:
            job["definite"] = []
            job["missing"] = []

        results.append(job)

    return results


# ─────────────────────────────────────────────
# UNPROCESSED JOBS (FIXED LOGIC)
# ─────────────────────────────────────────────

def get_all_unscored_jobs():
    """
    FIX:
    - corrected SQL precedence bug
    - simplified condition logic
    """

    init_db()
    conn = get_connection()
    c = conn.cursor()

    c.execute("""
        SELECT *
        FROM jobs
        WHERE match_score IS NULL or match_score = 0
          AND ineligible = 0
        ORDER BY date_scraped DESC
    """)

    rows = c.fetchall()
    conn.close()

    return [dict(r) for r in rows]


# ─────────────────────────────────────────────
# APPLY TRACKING
# ─────────────────────────────────────────────

def mark_applied(job_id: str):
    conn = get_connection()
    c = conn.cursor()

    c.execute("""
        UPDATE jobs
        SET applied = 1
        WHERE job_id = ?
    """, (job_id,))

    conn.commit()
    conn.close()


# ─────────────────────────────────────────────
# DAILY COUNT
# ─────────────────────────────────────────────

def get_job_count_today() -> int:
    init_db()
    conn = get_connection()
    c = conn.cursor()

    today = datetime.now().strftime("%Y-%m-%d")

    c.execute("""
        SELECT COUNT(*)
        FROM jobs
        WHERE date_scraped = ?
          AND ineligible = 0
    """, (today,))

    count = c.fetchone()[0]
    conn.close()

    return count