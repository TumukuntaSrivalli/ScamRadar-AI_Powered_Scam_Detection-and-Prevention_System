import os
import sqlite3
import json
import hashlib
import hmac
import secrets
from datetime import datetime

# Try MySQL import
try:
    import mysql.connector
    MYSQL_AVAILABLE = True
except ImportError:
    MYSQL_AVAILABLE = False

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "scamradar")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

PBKDF2_ITERATIONS = 100_000

def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"

def verify_password(plain_password: str, stored_password: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    if not stored_password or not plain_password:
        return False
    if stored_password.startswith("pbkdf2_sha256$"):
        try:
            _, iter_str, salt, expected_hex = stored_password.split("$", 3)
            dk = hashlib.pbkdf2_hmac(
                "sha256",
                plain_password.encode("utf-8"),
                salt.encode("utf-8"),
                int(iter_str),
            )
            return hmac.compare_digest(dk.hex(), expected_hex)
        except Exception:
            return False
    return hmac.compare_digest(plain_password, stored_password)

# Local SQLite fallback path (uses /tmp on serverless environments like Vercel)
if os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
    SQLITE_DB_PATH = "/tmp/scamradar.db"
else:
    SQLITE_DB_PATH = os.path.join(os.path.dirname(__file__), "scamradar.db")

def get_db_connection():
    """Connect to MySQL database server, creating database if needed."""
    if MYSQL_AVAILABLE:
        try:
            # First connect without db name to ensure DB exists
            server_conn = mysql.connector.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASSWORD
            )
            cursor = server_conn.cursor()
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}`")
            server_conn.close()

            # Connect to scamradar DB
            conn = mysql.connector.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASSWORD,
                database=DB_NAME
            )
            return ("mysql", conn)
        except Exception as e:
            print(f"[DB WARNING] MySQL connection failed: {e}. Falling back to local SQLite.")
    
    # SQLite fallback
    conn = sqlite3.connect(SQLITE_DB_PATH)
    conn.row_factory = sqlite3.Row
    return ("sqlite", conn)

def init_db():
    """Creates users and scam_reports tables in MySQL."""
    db_type, conn = get_db_connection()
    cursor = conn.cursor()

    if db_type == "mysql":
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                email VARCHAR(255) UNIQUE NOT NULL,
                password VARCHAR(255) NOT NULL,
                role VARCHAR(50) DEFAULT 'user',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS scam_reports (
                id VARCHAR(100) PRIMARY KEY,
                user_email VARCHAR(255) NOT NULL,
                file_name VARCHAR(255) NOT NULL,
                file_type VARCHAR(50) NOT NULL,
                is_scam TINYINT(1) NOT NULL,
                confidence_score INT NULL,
                category VARCHAR(255) NOT NULL,
                explanation TEXT,
                red_flags JSON,
                transcript TEXT,
                recommendations JSON,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        for col_sql in (
            "ALTER TABLE scam_reports MODIFY confidence_score INT NULL",
            "ALTER TABLE scam_reports ADD COLUMN explanation TEXT",
            "ALTER TABLE scam_reports ADD COLUMN red_flags JSON",
        ):
            try:
                cursor.execute(col_sql)
                conn.commit()
            except Exception:
                pass
    else:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT DEFAULT 'user',
                created_at TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS scam_reports (
                id TEXT PRIMARY KEY,
                user_email TEXT NOT NULL,
                file_name TEXT NOT NULL,
                file_type TEXT NOT NULL,
                is_scam INTEGER NOT NULL,
                confidence_score INTEGER,
                category TEXT NOT NULL,
                explanation TEXT,
                red_flags TEXT,
                transcript TEXT,
                recommendations TEXT,
                created_at TEXT
            )
        """)
        conn.commit()
        for col_sql in (
            "ALTER TABLE scam_reports ADD COLUMN explanation TEXT",
            "ALTER TABLE scam_reports ADD COLUMN red_flags TEXT",
        ):
            try:
                cursor.execute(col_sql)
                conn.commit()
            except Exception:
                pass
        # SQLite cannot ALTER COLUMN to drop NOT NULL; rebuild table if legacy schema enforces it
        cols = cursor.execute("PRAGMA table_info(scam_reports)").fetchall()
        score_col = next((c for c in cols if c[1] == "confidence_score"), None)
        if score_col and score_col[3] == 1:
            cursor.execute("""
                CREATE TABLE scam_reports_new (
                    id TEXT PRIMARY KEY,
                    user_email TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    is_scam INTEGER NOT NULL,
                    confidence_score INTEGER,
                    category TEXT NOT NULL,
                    explanation TEXT,
                    red_flags TEXT,
                    transcript TEXT,
                    recommendations TEXT,
                    created_at TEXT
                )
            """)
            cursor.execute("""
                INSERT INTO scam_reports_new (id, user_email, file_name, file_type, is_scam, confidence_score, category, explanation, red_flags, transcript, recommendations, created_at)
                SELECT id, user_email, file_name, file_type, is_scam, confidence_score, category, explanation, red_flags, transcript, recommendations, created_at
                FROM scam_reports
            """)
            cursor.execute("DROP TABLE scam_reports")
            cursor.execute("ALTER TABLE scam_reports_new RENAME TO scam_reports")
            conn.commit()

    conn.close()

    # Configure master admin strictly from environment variables (never hardcoded email or password)
    if ADMIN_EMAIL and ADMIN_PASSWORD:
        hashed_admin_pw = hash_password(ADMIN_PASSWORD)
        db_type, conn = get_db_connection()
        cursor = conn.cursor()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if db_type == "mysql":
            cursor.execute("SELECT id FROM users WHERE LOWER(email) = %s", (ADMIN_EMAIL,))
            if cursor.fetchone():
                cursor.execute(
                    "UPDATE users SET password = %s, role = 'admin' WHERE LOWER(email) = %s",
                    (hashed_admin_pw, ADMIN_EMAIL),
                )
            else:
                cursor.execute(
                    "INSERT INTO users (name, email, password, role, created_at) VALUES (%s, %s, %s, %s, %s)",
                    ("System Administrator", ADMIN_EMAIL, hashed_admin_pw, "admin", now_str),
                )
        else:
            cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (ADMIN_EMAIL,))
            if cursor.fetchone():
                cursor.execute(
                    "UPDATE users SET password = ?, role = 'admin' WHERE LOWER(email) = ?",
                    (hashed_admin_pw, ADMIN_EMAIL),
                )
            else:
                cursor.execute(
                    "INSERT INTO users (name, email, password, role, created_at) VALUES (?, ?, ?, ?, ?)",
                    ("System Administrator", ADMIN_EMAIL, hashed_admin_pw, "admin", now_str),
                )
        conn.commit()
        conn.close()
    else:
        print("[AUTH WARNING] ADMIN_EMAIL / ADMIN_PASSWORD are not set in environment; skipping automatic admin provisioning.")

def register_user(name: str, email: str, password: str, role: str = "user"):
    """Registers user in database with a salted PBKDF2 password hash. Strictly restricts admin creation."""
    clean_email = email.strip().lower()

    # Prevent registering or overriding admin account
    if (ADMIN_EMAIL and clean_email == ADMIN_EMAIL) or (role and role.lower() == "admin"):
        return False, "Administrator accounts cannot be registered. Only the pre-configured System Administrator has admin access."

    enforced_role = "user"
    hashed_pw = hash_password(password)
    db_type, conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        if db_type == "mysql":
            cursor.execute("SELECT email FROM users WHERE LOWER(email) = %s", (clean_email,))
            if cursor.fetchone():
                conn.close()
                return False, "Email address already registered"
            
            cursor.execute(
                "INSERT INTO users (name, email, password, role, created_at) VALUES (%s, %s, %s, %s, %s)",
                (name, clean_email, hashed_pw, enforced_role, now_str)
            )
        else:
            cursor.execute("SELECT email FROM users WHERE LOWER(email) = ?", (clean_email,))
            if cursor.fetchone():
                conn.close()
                return False, "Email address already registered"

            cursor.execute(
                "INSERT INTO users (name, email, password, role, created_at) VALUES (?, ?, ?, ?, ?)",
                (name, clean_email, hashed_pw, enforced_role, now_str)
            )

        conn.commit()
        conn.close()
        return True, "User registered successfully"
    except Exception as e:
        conn.close()
        return False, str(e)

def login_user(email: str, password: str):
    """Authenticates user against database and upgrades legacy plaintext hashes transparently."""
    db_type, conn = get_db_connection()
    cursor = conn.cursor()
    clean_email = email.strip().lower()

    if db_type == "mysql":
        cursor.execute("SELECT name, email, password, role FROM users WHERE LOWER(email) = %s", (clean_email,))
        user = cursor.fetchone()
    else:
        cursor.execute("SELECT name, email, password, role FROM users WHERE LOWER(email) = ?", (clean_email,))
        user = cursor.fetchone()

    if not user:
        conn.close()
        return False, "Invalid email or password", None

    if db_type == "mysql" and isinstance(user, tuple):
        u_name, u_email, u_pwd, u_role = user
    elif db_type == "sqlite":
        u_name, u_email, u_pwd, u_role = user["name"], user["email"], user["password"], user["role"]
    else:
        u_name, u_email, u_pwd, u_role = user[0], user[1], user[2], user[3]

    if not verify_password(password.strip(), u_pwd):
        conn.close()
        return False, "Invalid email or password", None

    # Upgrade legacy plaintext password to salted PBKDF2 hash on successful login
    if not u_pwd.startswith("pbkdf2_sha256$"):
        new_hash = hash_password(password.strip())
        if db_type == "mysql":
            cursor.execute("UPDATE users SET password = %s WHERE LOWER(email) = %s", (new_hash, clean_email))
        else:
            cursor.execute("UPDATE users SET password = ? WHERE LOWER(email) = ?", (new_hash, clean_email))
        conn.commit()

    conn.close()

    # Strictly enforce admin role only for server-stored admin records (and ADMIN_EMAIL if configured)
    effective_role = "admin" if (u_role == "admin" and (not ADMIN_EMAIL or clean_email == ADMIN_EMAIL)) else "user"

    return True, "Login successful", {"name": u_name, "email": u_email, "role": effective_role}

def get_all_users():
    """Returns list of registered users WITHOUT passwords."""
    db_type, conn = get_db_connection()
    cursor = conn.cursor()
    
    if db_type == "mysql":
        cursor.execute("SELECT id, name, email, role, created_at FROM users")
        rows = cursor.fetchall()
        users = [{"id": r[0], "name": r[1], "email": r[2], "role": r[3], "created_at": str(r[4])} for r in rows]
    else:
        cursor.execute("SELECT id, name, email, role, created_at FROM users")
        rows = cursor.fetchall()
        users = [{"id": r["id"], "name": r["name"], "email": r["email"], "role": r["role"], "created_at": r["created_at"]} for r in rows]

    conn.close()
    return users

def save_report(report_dict: dict):
    """Saves scan report record into database (including explanation and red_flags)."""
    db_type, conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    rec_json = json.dumps(report_dict.get("recommendations", []))
    flags_json = json.dumps(report_dict.get("red_flags", []))
    is_scam_val = 1 if report_dict.get("is_scam") else 0
    score_val = report_dict.get("confidence_score")
    explanation_val = report_dict.get("explanation") or ""

    if db_type == "mysql":
        cursor.execute("""
            INSERT INTO scam_reports (id, user_email, file_name, file_type, is_scam, confidence_score, category, explanation, red_flags, transcript, recommendations, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                confidence_score=VALUES(confidence_score),
                explanation=VALUES(explanation),
                red_flags=VALUES(red_flags),
                recommendations=VALUES(recommendations)
        """, (
            report_dict["id"],
            report_dict["user_email"],
            report_dict["file_name"],
            report_dict["file_type"],
            is_scam_val,
            score_val,
            report_dict["category"],
            explanation_val,
            flags_json,
            report_dict.get("transcript", ""),
            rec_json,
            now_str
        ))
    else:
        cursor.execute("""
            INSERT OR REPLACE INTO scam_reports (id, user_email, file_name, file_type, is_scam, confidence_score, category, explanation, red_flags, transcript, recommendations, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            report_dict["id"],
            report_dict["user_email"],
            report_dict["file_name"],
            report_dict["file_type"],
            is_scam_val,
            score_val,
            report_dict["category"],
            explanation_val,
            flags_json,
            report_dict.get("transcript", ""),
            rec_json,
            now_str
        ))

    conn.commit()
    conn.close()

def _parse_json_list(val):
    if not val:
        return []
    if isinstance(val, list):
        return val
    try:
        parsed = json.loads(val)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []

def get_reports_by_user(user_email: str):
    """Fetches reports for specific user from database."""
    db_type, conn = get_db_connection()
    cursor = conn.cursor()
    clean_email = user_email.strip().lower()

    if db_type == "mysql":
        cursor.execute("SELECT id, user_email, file_name, file_type, is_scam, confidence_score, category, explanation, red_flags, transcript, recommendations, created_at FROM scam_reports WHERE LOWER(user_email) = %s ORDER BY created_at DESC", (clean_email,))
        rows = cursor.fetchall()
        reports = [
            {
                "id": r[0], "userEmail": r[1], "fileName": r[2], "fileType": r[3],
                "isScam": bool(r[4]), "confidenceScore": r[5], "category": r[6],
                "explanation": r[7] or None, "redFlags": _parse_json_list(r[8]),
                "transcript": r[9] or None, "recommendations": _parse_json_list(r[10]), "date": str(r[11])
            } for r in rows
        ]
    else:
        cursor.execute("SELECT id, user_email, file_name, file_type, is_scam, confidence_score, category, explanation, red_flags, transcript, recommendations, created_at FROM scam_reports WHERE LOWER(user_email) = ? ORDER BY created_at DESC", (clean_email,))
        rows = cursor.fetchall()
        reports = [
            {
                "id": r["id"], "userEmail": r["user_email"], "fileName": r["file_name"], "fileType": r["file_type"],
                "isScam": bool(r["is_scam"]), "confidenceScore": r["confidence_score"], "category": r["category"],
                "explanation": r["explanation"] or None, "redFlags": _parse_json_list(r["red_flags"]),
                "transcript": r["transcript"] or None, "recommendations": _parse_json_list(r["recommendations"]), "date": r["created_at"]
            } for r in rows
        ]

    conn.close()
    return reports

def get_all_reports():
    """Fetches all scam reports stored in database."""
    db_type, conn = get_db_connection()
    cursor = conn.cursor()

    if db_type == "mysql":
        cursor.execute("SELECT id, user_email, file_name, file_type, is_scam, confidence_score, category, explanation, red_flags, transcript, recommendations, created_at FROM scam_reports ORDER BY created_at DESC")
        rows = cursor.fetchall()
        reports = [
            {
                "id": r[0], "userEmail": r[1], "fileName": r[2], "fileType": r[3],
                "isScam": bool(r[4]), "confidenceScore": r[5], "category": r[6],
                "explanation": r[7] or None, "redFlags": _parse_json_list(r[8]),
                "transcript": r[9] or None, "recommendations": _parse_json_list(r[10]), "date": str(r[11])
            } for r in rows
        ]
    else:
        cursor.execute("SELECT id, user_email, file_name, file_type, is_scam, confidence_score, category, explanation, red_flags, transcript, recommendations, created_at FROM scam_reports ORDER BY created_at DESC")
        rows = cursor.fetchall()
        reports = [
            {
                "id": r["id"], "userEmail": r["user_email"], "fileName": r["file_name"], "fileType": r["file_type"],
                "isScam": bool(r["is_scam"]), "confidenceScore": r["confidence_score"], "category": r["category"],
                "explanation": r["explanation"] or None, "redFlags": _parse_json_list(r["red_flags"]),
                "transcript": r["transcript"] or None, "recommendations": _parse_json_list(r["recommendations"]), "date": r["created_at"]
            } for r in rows
        ]

    conn.close()
    return reports

def get_report_owner(report_id: str):
    """Returns owner email for a report ID, or None if not found."""
    db_type, conn = get_db_connection()
    cursor = conn.cursor()
    if db_type == "mysql":
        cursor.execute("SELECT user_email FROM scam_reports WHERE id = %s", (report_id,))
        row = cursor.fetchone()
        owner = row[0] if row else None
    else:
        cursor.execute("SELECT user_email FROM scam_reports WHERE id = ?", (report_id,))
        row = cursor.fetchone()
        owner = row["user_email"] if row else None
    conn.close()
    return owner

def delete_report(report_id: str) -> bool:
    """Deletes a report by ID from the database."""
    db_type, conn = get_db_connection()
    cursor = conn.cursor()
    if db_type == "mysql":
        cursor.execute("DELETE FROM scam_reports WHERE id = %s", (report_id,))
    else:
        cursor.execute("DELETE FROM scam_reports WHERE id = ?", (report_id,))
    deleted = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return deleted

