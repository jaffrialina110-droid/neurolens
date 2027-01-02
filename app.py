import os
import re
import io
import html
import json
import time
import base64
import binascii
import hashlib
import hmac
import secrets
import random
import sqlite3
from datetime import datetime, date, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

import streamlit as st
from modules.cognitive_progress import (
    normalize_cognitive_score,
    normalize_response_time_ms,
    normalize_cognitive_rounds,
    parse_cognitive_details,
)
from modules.language_preferences import (
    SUPPORTED_LANGUAGES,
    get_language_preference,
    save_language_preference,
    normalize_language,
)
from modules.i18n import translate_text
from modules.private_ask_ayna_store import SqlitePrivateAskAynaStore
from modules.auth_session_guard import (
    new_auth_session_id,
    resolve_active_auth_session,
    active_session_generation_matches,
    AuthSessionError,
)
from modules.login_rate_limit import (
    login_lockout_state,
    record_login_failure,
    clear_login_failures,
    LoginRateLimitError,
)
from modules.legacy_private_session import (
    private_session_expired,
    private_timeout_seconds,
    valid_private_pin,
    private_lockout_active,
    record_private_pin_failure,
    valid_private_recovery_code,
)
import streamlit.components.v1 as components
import pandas as pd

from modules.ebook_repository import (
    EbookRepositoryError,
    delete_chapter as delete_ebook_chapter_record,
    initialize_ebook_schema,
    load_chapters as load_ebook_chapter_records,
    save_chapter as save_ebook_chapter_record,
)

from PIL import (
    Image,
    ImageEnhance,
    ImageFilter,
    ImageDraw,
    ImageFont
)

# ============================================================
# NEUROLENS — OFFICIAL BRAND CONFIGURATION
# ============================================================

APP_NAME = "NEUROLENS"
CREATOR = "Ayna Jaffri"
TAGLINE = "Explore cognition, behavior & the brain"

APP_DIR = Path(__file__).resolve().parent

# Use the exact logo supplied by the creator.
LOGO_PATH = APP_DIR / "neurolens_logo.png"

if not LOGO_PATH.exists():
    raise FileNotFoundError(
        "Official NeuroLens logo missing. "
        "Upload neurolens_logo.png beside app.py."
    )

APP_LOGO = Image.open(LOGO_PATH).convert("RGBA")

st.set_page_config(
    page_title="NEUROLENS",
    page_icon=APP_LOGO,
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================
# OPTIONAL INTEGRATIONS
# ============================================================

try:
    from supabase import create_client
except ImportError:
    create_client = None

try:
    from google import genai
except ImportError:
    genai = None

try:
    import plotly.graph_objects as go
except ImportError:
    go = None

try:
    import numpy as np
except ImportError:
    np = None

# ============================================================
# CONFIGURATION AND SECRETS
# ============================================================

def get_secret(key, default=""):
    try:
        value = st.secrets.get(key, os.getenv(key, default))
    except Exception:
        value = os.getenv(key, default)

    return str(value or default).strip()


GEMINI_API_KEY = get_secret("GEMINI_API_KEY")
GEMINI_MODEL = get_secret(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
)

SUPABASE_URL = get_secret("SUPABASE_URL")
SUPABASE_KEY = get_secret("SUPABASE_KEY")

EASYPAISA_NAME = get_secret(
    "EASYPAISA_NAME",
    CREATOR
)

EASYPAISA_NUMBER = get_secret("EASYPAISA_NUMBER")
CONSULTATION_FEE = get_secret("CONSULTATION_FEE")
INTERNATIONAL_PAYMENT_URL = get_secret(
    "INTERNATIONAL_PAYMENT_URL"
)

# Never hardcode payment credentials or private API keys.

supabase = None

if create_client and SUPABASE_URL and SUPABASE_KEY:
    try:
        supabase = create_client(
            SUPABASE_URL,
            SUPABASE_KEY
        )
    except Exception:
        # Keep provider diagnostics out of session state and user-facing output.
        supabase = None


def database_connected():
    return supabase is not None


# ============================================================
# FEATURE FLAGS
# ============================================================

FEATURES = {
    "accounts": True,
    "brain_explorer": True,
    "cstc_learning": True,
    "ayna_ai": True,
    "personal_healing": True,
    "private_journal": True,
    "brain_puzzle": True,
    "cognitive_challenges": True,
    "research_library": True,
    "personal_ebook": True,
    "photo_studio": True,
    "progress_dashboard": True,
    "appointments": True,
    "owner_control_center": True,
    "staff_workspace": True,

    # Advanced Stage — separate extensions.
    "advanced_neurosocial": False,
    "advanced_brain_lab": False,
    "behaviour_decoding": False,
    "advanced_photo_studio": False,
    "research_engine_pro": False,
    "hardware_integrations": False,
}


def feature_enabled(name):
    return bool(FEATURES.get(name, False))


# ============================================================
# SESSION STATE
# ============================================================

DEFAULT_STATE = {
    "page": "Welcome",
    "language": "English",
    "authenticated": False,
    "user": None,
    "user_id": None,
    "ai_messages": [],
    "ai_requests_today": 0,
    "ai_request_date": str(date.today()),
    "private_unlocked": False,
    "private_last_activity": None,
    "private_failed_attempts": 0,
    "private_lock_until": None,
    "journal_entries": [],
    "ebook_chapters": [],
    "research_bookmarks": [],
    "challenge_results": [],
    "lab_results": [],
    "photo_original": None,
    "photo_edited": None,
    "appointment_requests": [],
    "owner_authenticated": False,
    "staff_authenticated": False,
}


for key, value in DEFAULT_STATE.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ============================================================
# PREMIUM NEUROLENS VISUAL DESIGN
# ============================================================

st.markdown(
    """
    <style>
    :root {
        --neuro-purple: #8057F5;
        --neuro-blue: #38BDF8;
        --neuro-dark: #101329;
        --neuro-glass: rgba(128, 87, 245, 0.10);
    }

    .stApp {
        background:
            radial-gradient(
                circle at 12% 8%,
                rgba(128,87,245,.13),
                transparent 30%
            ),
            radial-gradient(
                circle at 90% 20%,
                rgba(56,189,248,.10),
                transparent 28%
            );
    }

    .neuro-title {
        font-size: clamp(34px, 5vw, 58px);
        font-weight: 850;
        letter-spacing: 3px;
        margin-bottom: 0;
        background: linear-gradient(
            90deg,
            #A78BFA,
            #38BDF8
        );
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }

    .neuro-subtitle {
        font-size: 17px;
        opacity: .78;
    }

    .neuro-card {
        padding: 22px;
        border-radius: 20px;
        border: 1px solid rgba(150,150,255,.22);
        background: rgba(128,87,245,.07);
        margin-bottom: 14px;
    }

    .neuro-hero {
        padding: 30px;
        border-radius: 24px;
        border: 1px solid rgba(150,150,255,.25);
        background: linear-gradient(
            135deg,
            rgba(128,87,245,.15),
            rgba(56,189,248,.08)
        );
    }

    div.stButton > button {
        border-radius: 12px;
        min-height: 42px;
    }

    [data-testid="stSidebar"] {
        border-right: 1px solid rgba(150,150,255,.15);
    }
    </style>
    """,
    unsafe_allow_html=True
)


# ============================================================
# BRAND HEADER
# ============================================================

def render_brand_header():
    language = ayna_active_language()
    left, right = st.columns([1, 5])

    with left:
        st.image(APP_LOGO, width=105)

    with right:
        st.markdown(
            f'<div class="neuro-title">{html.escape(str(APP_NAME))}</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            f'<div class="neuro-subtitle">{html.escape(translate_text(TAGLINE, language))}</div>',
            unsafe_allow_html=True
        )

        st.caption(f"Created by {CREATOR}")


# ============================================================
# SECURITY HELPERS
# ============================================================

def hash_secret(value, salt=None):
    if salt is None:
        salt = secrets.token_bytes(32)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        value.encode("utf-8"),
        salt,
        310000
    )

    return salt.hex(), digest.hex()


def verify_secret(value, salt_hex, expected_hex):
    # Accept only the exact storage format produced by hash_secret().
    # Reject malformed values before PBKDF2 work and fail closed.
    if (
        type(value) is not str
        or not value
        or len(value) > 1024
        or type(salt_hex) is not str
        or len(salt_hex) != 64
        or type(expected_hex) is not str
        or len(expected_hex) != 64
    ):
        return False

    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
        if len(salt) != 32 or len(expected) != 32:
            return False
        _, actual_hex = hash_secret(value, salt)
        actual = bytes.fromhex(actual_hex)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, OverflowError):
        return False


def clear_private_session():
    """Lock the vault and discard its in-memory key and transient healing data."""
    st.session_state.private_unlocked = False
    st.session_state.private_last_activity = None
    st.session_state.pop("private_master_key", None)
    st.session_state.pop("private_session_user_id", None)
    st.session_state.pop("private_session_auth_id", None)
    st.session_state.pop("ebook_unlock_pin", None)
    st.session_state.pop("private_new_recovery_code", None)
    st.session_state.pop("journal_recovery_code", None)
    st.session_state.pop("journal_recovery_new_pin", None)
    st.session_state.pop("journal_unlock_pin", None)
    # A generated PDF is a transient plaintext copy of private chapter data.
    st.session_state.pop("ebook_pdf_export_bytes", None)
    # Remove decrypted/private account caches whenever the vault locks.
    for key in (
        "journal_entries",
        "ebook_chapters",
        "private_ask_ayna_messages",
        "private_ask_ayna_conversation_id",
        "private_ask_ayna_input",
        "private_ask_ayna_history_selector",
        "private_ask_ayna_gemini_consent",
        "private_ask_ayna_pending_reply",
    ):
        st.session_state.pop(key, None)
    # Clear transient Personal Healing form copies whenever the vault locks.
    # Persisted records remain encrypted in personal_healing_entries.
    for key in (
        "healing_checkins",
        "healing_reflections",
        "healing_prompt_answer",
        "latest_self_reflection",
    ):
        st.session_state.pop(key, None)


def clear_account_scoped_session_data():
    """Discard transient personal content before logout or account changes.

    Persistent records remain in the database; only browser-session copies and
    temporary reflections/media are removed here.
    """
    for key in (
        "healing_checkins",
        "healing_reflections",
        "healing_prompt_answer",
        "latest_self_reflection",
        "ebook_pdf_export_bytes",
        "photo_original",
        "photo_edited",
        # Account-owned result and content caches must not cross account boundaries.
        "journal_entries",
        "ebook_chapters",
        "research_bookmarks",
        "research_results",
        "challenge_results",
        "lab_results",
        "appointment_requests",
        # Conversation content and attached research/voice media belong to
        # the current account session and must not survive account changes.
        "ai_messages",
        "ayna_chat_messages",
        "ayna_conversation_id",
        "research_summary_text",
        "ayna_voice_question",
        "private_ask_ayna_messages",
        "private_ask_ayna_conversation_id",
        "private_ask_ayna_input",
        "private_ask_ayna_history_selector",
        "private_ask_ayna_gemini_consent",
        "private_ask_ayna_pending_reply",
        "ai_requests",
        "ai_requests_today",
        "ai_request_date",
        # Credential inputs and one-time recovery output are never retained
        # across logout, account switching, or forced session revocation.
        "journal_unlock_pin",
        "journal_recovery_code",
        "journal_recovery_new_pin",
        "private_new_recovery_code",
        "ebook_unlock_pin",
    ):
        st.session_state.pop(key, None)


def private_session_active(timeout_minutes=10):
    last = st.session_state.get("private_last_activity")
    current_user_id = st.session_state.get("user_id")
    bound_user_id = st.session_state.get("private_session_user_id")
    current_auth_id = st.session_state.get("auth_session_id")
    bound_auth_id = st.session_state.get("private_session_auth_id")
    master_key = st.session_state.get("private_master_key")

    # Treat malformed or incomplete session state as locked. In particular,
    # never subtract an untrusted/non-datetime activity value from datetime.now().
    if (
        st.session_state.get("authenticated") is not True
        or type(current_user_id) is not str
        or not current_user_id
        or bound_user_id != current_user_id
        or type(current_auth_id) is not str
        or not current_auth_id
        or bound_auth_id != current_auth_id
        or st.session_state.get("private_unlocked") is not True
        or type(last) is not datetime
        or type(master_key) is not str
        or not master_key
    ):
        clear_private_session()
        return False

    now = datetime.now()
    try:
        elapsed = (now - last).total_seconds()
    except (OverflowError, TypeError, ValueError):
        clear_private_session()
        return False

    timeout_seconds = private_timeout_seconds(timeout_minutes)
    if (
        timeout_seconds is None
        or private_session_expired(elapsed, timeout_seconds)
    ):
        clear_private_session()
        return False

    st.session_state.private_last_activity = now
    return True
# ============================================================
# NEUROLENS — DATABASE FOUNDATION
# ============================================================

# A host-mounted persistent volume can be selected with the server-side
# NEUROLENS_DB_PATH environment variable. Keep the repository-local default
# for development, but do not assume that path survives hosted restarts.
_configured_db_path = os.environ.get("NEUROLENS_DB_PATH", "").strip()
if _configured_db_path:
    DB_PATH = Path(_configured_db_path).expanduser()
    if not DB_PATH.is_absolute():
        DB_PATH = APP_DIR / DB_PATH
else:
    DB_PATH = APP_DIR / "neurolens_data.db"

DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_local_db():
    connection = sqlite3.connect(
        str(DB_PATH),
        timeout=30,
        check_same_thread=False
    )
    # SQLite foreign-key constraints are disabled by default per connection.
    # Enable them before any query so vault and account ownership constraints apply.
    connection.execute("PRAGMA foreign_keys = ON")
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    connection = get_local_db()
    cursor = connection.cursor()

    cursor.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        password_salt TEXT NOT NULL,
        display_name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        created_at TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        session_generation INTEGER NOT NULL DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS user_settings (
        user_id TEXT PRIMARY KEY,
        language TEXT DEFAULT 'English',
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS ai_conversations (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS ai_messages (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(conversation_id)
            REFERENCES ai_conversations(id),
        FOREIGN KEY(user_id)
            REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS challenge_results (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        challenge_type TEXT NOT NULL,
        score REAL DEFAULT 0,
        details TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS journal_entries (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        encrypted_content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS personal_healing_entries (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        encrypted_content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS research_bookmarks (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL,
        article_url TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS appointment_requests (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        purpose TEXT NOT NULL,
        preferred_date TEXT,
        preferred_time TEXT,
        contact_method TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        id TEXT PRIMARY KEY,
        user_id TEXT,
        action TEXT NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS login_rate_limits (
        identifier_digest TEXT PRIMARY KEY,
        failed_attempts INTEGER NOT NULL,
        locked_until REAL,
        updated_at REAL NOT NULL
    );
    """)

    # Backward-compatible migration for accounts created before session revocation.
    user_columns = {
        row[1] for row in cursor.execute("PRAGMA table_info(users)").fetchall()
    }
    if "session_generation" not in user_columns:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN session_generation INTEGER NOT NULL DEFAULT 0"
        )

    connection.commit()
    connection.close()


initialize_database()


# ============================================================
# DATABASE HELPERS
# ============================================================

def db_execute(query, values=()):
    connection = get_local_db()

    try:
        connection.execute(query, values)
        connection.commit()
        return True
    except sqlite3.Error:
        # Keep driver details out of the user interface; they may expose
        # schema, paths, or query information.
        st.error("Database operation failed. Please try again.")
        return False
    finally:
        connection.close()


def db_fetch_one(query, values=()):
    connection = get_local_db()

    try:
        result = connection.execute(
            query,
            values
        ).fetchone()

        return dict(result) if result else None
    finally:
        connection.close()


def db_fetch_all(query, values=()):
    connection = get_local_db()

    try:
        results = connection.execute(
            query,
            values
        ).fetchall()

        return [dict(row) for row in results]
    finally:
        connection.close()


def create_audit_log(user_id, action):
    db_execute(
        """
        INSERT INTO audit_logs
        (id, user_id, action, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (
            secrets.token_hex(16),
            user_id,
            action,
            datetime.now().isoformat()
        )
    )


# ============================================================
# ACCOUNT VALIDATION
# ============================================================

def valid_email(email):
    return bool(
        re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email.strip()
        )
    )


def valid_password(password):
    return (
        len(password) >= 10
        and any(c.isupper() for c in password)
        and any(c.islower() for c in password)
        and any(c.isdigit() for c in password)
    )


# ============================================================
# ACCOUNT REGISTRATION
# ============================================================

def register_user(username, email, password, display_name):
    username = username.strip()
    email = email.strip().lower()
    display_name = display_name.strip()

    if len(username) < 3:
        return False, "Username must contain at least 3 characters."

    if not valid_email(email):
        return False, "Enter a valid email address."

    if not valid_password(password):
        return False, (
            "Password must contain at least 10 characters, "
            "uppercase, lowercase and a number."
        )

    if len(display_name) < 2:
        return False, "Enter your display name."

    existing = db_fetch_one(
        """
        SELECT id FROM users
        WHERE username = ? OR email = ?
        """,
        (username, email)
    )

    if existing:
        return False, "Username or email is already registered."

    user_id = secrets.token_hex(16)
    salt, password_hash = hash_secret(password)
    now = datetime.now().isoformat()

    success = db_execute(
        """
        INSERT INTO users (
            id, username, email,
            password_hash, password_salt,
            display_name, role, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, 'user', ?)
        """,
        (
            user_id,
            username,
            email,
            password_hash,
            salt,
            display_name,
            now
        )
    )

    if not success:
        return False, "Account could not be created."

    db_execute(
        """
        INSERT INTO user_settings
        (user_id, language, created_at)
        VALUES (?, 'English', ?)
        """,
        (user_id, now)
    )

    create_audit_log(user_id, "account_created")

    return True, "Account created successfully."


# ============================================================
# ACCOUNT LOGIN
# ============================================================

def authenticate_user(identifier, password):
    if (
        type(identifier) is not str
        or not identifier
        or len(identifier) > 254
        or type(password) is not str
        or not password
        or len(password) > 1024
    ):
        return None

    identifier = identifier.strip().lower()
    if not identifier:
        return None

    connection_factory = get_local_db
    try:
        lockout = login_lockout_state(
            connection_factory, identifier, time.time()
        )
    except (LoginRateLimitError, ValueError, TypeError):
        # Authentication is unavailable if throttling state cannot be checked.
        return None

    if lockout["locked"]:
        return None

    user = db_fetch_one(
        """
        SELECT * FROM users
        WHERE lower(username) = ?
           OR lower(email) = ?
        """,
        (identifier, identifier)
    )

    active = user.get("active") if user else None
    account_active = bool(
        active is True or (type(active) is int and active == 1)
    )
    valid = False
    if account_active:
        valid = verify_secret(
            password,
            user.get("password_salt"),
            user.get("password_hash")
        )

    if not account_active or not valid:
        try:
            record_login_failure(
                connection_factory, identifier, time.time()
            )
        except (LoginRateLimitError, ValueError, TypeError):
            # Do not permit repeated guesses when the failure counter is unavailable.
            return None
        return None

    try:
        clear_login_failures(connection_factory, identifier)
    except (LoginRateLimitError, ValueError, TypeError):
        # Fail closed rather than issue a session while stale lockout state remains.
        return None

    return {
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "display_name": user["display_name"],
        "role": user["role"],
        "session_generation": user.get("session_generation", 0)
    }


def change_account_password(current_password, new_password, confirm_password):
    """Change the signed-in user's password after verifying the current one.

    No unauthenticated password-reset path is exposed: this app does not yet
    have verified email delivery or single-use reset-token infrastructure.
    """
    if not require_login():
        return False, "Please log in first."

    user_id = st.session_state.get("user_id")
    if (
        type(user_id) is not str
        or not user_id
        or len(user_id) > 256
        or user_id != user_id.strip()
    ):
        return False, "Please log out and log in again."

    if (
        type(current_password) is not str
        or not current_password
        or len(current_password) > 1024
        or type(new_password) is not str
        or len(new_password) > 1024
        or type(confirm_password) is not str
        or len(confirm_password) > 1024
    ):
        return False, "Enter valid password values."

    if not valid_password(new_password):
        return False, (
            "New password must contain at least 10 characters, "
            "uppercase, lowercase and a number."
        )

    if new_password != confirm_password:
        return False, "New password and confirmation do not match."

    connection = None
    try:
        connection = get_local_db()
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """SELECT password_hash, password_salt, active
               FROM users WHERE id = ?""",
            (user_id,),
        ).fetchone()

        if row is None or type(row["active"]) is not int or row["active"] != 1:
            connection.rollback()
            return False, "Account could not be verified."

        old_hash = row["password_hash"]
        old_salt = row["password_salt"]
        if not verify_secret(current_password, old_salt, old_hash):
            connection.rollback()
            return False, "Current password is incorrect."

        if verify_secret(new_password, old_salt, old_hash):
            connection.rollback()
            return False, "Choose a password different from your current password."

        new_salt, new_hash = hash_secret(new_password)
        cursor = connection.execute(
            """UPDATE users
               SET password_hash = ?, password_salt = ?,
                   session_generation = session_generation + 1
               WHERE id = ? AND password_hash = ?
                 AND password_salt = ? AND active = 1
                 AND typeof(session_generation) = 'integer'
                 AND session_generation >= 0""",
            (new_hash, new_salt, user_id, old_hash, old_salt),
        )
        if cursor.rowcount != 1:
            connection.rollback()
            return False, "Password could not be changed. Please try again."

        connection.commit()
    except (sqlite3.Error, ValueError, TypeError, OverflowError):
        if connection is not None:
            try:
                connection.rollback()
            except sqlite3.Error:
                pass
        return False, "Password security service is unavailable."
    finally:
        if connection is not None:
            connection.close()

    # A committed password change must always revoke this browser session.
    # Audit storage is best-effort here: an audit outage must not leave the
    # old authenticated session or its private runtime data in memory.
    try:
        create_audit_log(user_id, "password_changed")
    except Exception:
        pass

    # Close sensitive features and discard transient personal session data.
    clear_account_scoped_session_data()
    clear_private_session()
    st.session_state.pop("auth_session_id", None)
    st.session_state.pop("auth_session_generation", None)
    st.session_state.authenticated = False
    st.session_state.user = None
    st.session_state.user_id = None
    st.session_state.ai_messages = []
    return True, "Password updated. Please log in again."


def logout_current_session():
    """Best-effort audit, but always revoke authentication and private data."""
    user_id = st.session_state.get("user_id")
    try:
        if type(user_id) is str and user_id:
            create_audit_log(user_id, "logout")
    except Exception:
        # Audit availability must never prevent logout or private-data cleanup.
        pass

    # Close sensitive features and discard transient personal session data.
    try:
        clear_account_scoped_session_data()
    except Exception:
        # A partial account-cache cleanup must not block vault locking or logout.
        for key in (
            "healing_checkins", "healing_reflections", "healing_prompt_answer",
            "latest_self_reflection", "ebook_pdf_export_bytes", "photo_original",
            "photo_edited", "journal_entries", "ebook_chapters", "research_bookmarks",
            "research_results", "challenge_results", "lab_results", "appointment_requests",
            "ai_messages", "ayna_chat_messages", "ayna_conversation_id",
            "research_summary_text", "ayna_voice_question", "private_ask_ayna_messages",
            "private_ask_ayna_conversation_id", "private_ask_ayna_input",
            "private_ask_ayna_history_selector", "private_ask_ayna_gemini_consent",
            "private_ask_ayna_pending_reply", "ai_requests", "ai_requests_today",
            "ai_request_date", "journal_unlock_pin", "journal_recovery_code",
            "journal_recovery_new_pin", "private_new_recovery_code", "ebook_unlock_pin",
        ):
            st.session_state.pop(key, None)

    try:
        clear_private_session()
    except Exception:
        # Always discard the in-memory vault key even if broader cache cleanup fails.
        st.session_state.private_unlocked = False
        st.session_state.private_last_activity = None
        for key in (
            "private_master_key", "private_session_user_id", "private_session_auth_id",
            "ebook_unlock_pin", "private_new_recovery_code", "journal_recovery_code",
            "journal_recovery_new_pin", "journal_unlock_pin", "ebook_pdf_export_bytes",
            "journal_entries", "ebook_chapters", "private_ask_ayna_messages",
            "private_ask_ayna_conversation_id", "private_ask_ayna_input",
            "private_ask_ayna_history_selector", "private_ask_ayna_gemini_consent",
            "private_ask_ayna_pending_reply", "healing_checkins", "healing_reflections",
            "healing_prompt_answer", "latest_self_reflection",
        ):
            st.session_state.pop(key, None)

    st.session_state.pop("auth_session_id", None)
    st.session_state.pop("auth_session_generation", None)
    st.session_state.authenticated = False
    st.session_state.user = None
    st.session_state.user_id = None
    st.session_state.ai_messages = []


# ============================================================
# CURRENT USER ACCESS
# ============================================================

def current_user():
    if not st.session_state.authenticated:
        return None

    authenticated_user_id = st.session_state.get("user_id")
    session_user = st.session_state.get("user")

    # The separately stored authenticated ID is the identity anchor. Never
    # let a stale or malformed cached user object override that identity.
    if (
        type(authenticated_user_id) is not str
        or not authenticated_user_id
        or authenticated_user_id != authenticated_user_id.strip()
        or (
            session_user is not None
            and (
                type(session_user) is not dict
                or (
                    "id" in session_user
                    and session_user.get("id") != authenticated_user_id
                )
            )
        )
    ):
        return None

    return {
        **(session_user or {}),
        "id": authenticated_user_id,
    }


def require_login():
    """Revalidate this login against authoritative account state.

    Incrementing the account generation on password change revokes all
    previously issued browser sessions without persisting bearer tokens.
    """
    if st.session_state.get("authenticated") is not True:
        st.warning("Please login to access this feature.")
        return False

    def account_is_active(user_id):
        row = db_fetch_one(
            "SELECT active FROM users WHERE id = ?",
            (user_id,),
        )
        return bool(
            isinstance(row, dict)
            and (row.get("active") is True
                 or (type(row.get("active")) is int and row.get("active") == 1))
        )

    def current_session_generation(user_id):
        row = db_fetch_one(
            "SELECT session_generation FROM users WHERE id = ?",
            (user_id,),
        )
        if not isinstance(row, dict):
            raise AuthSessionError("Account session state is unavailable.")
        value = row.get("session_generation")
        if type(value) is not int or value < 0:
            raise AuthSessionError("Account session state is invalid.")
        return value

    try:
        active_session = resolve_active_auth_session(
            current_user_fn=current_user,
            auth_session_id_fn=lambda: st.session_state.get("auth_session_id"),
            account_is_active_fn=account_is_active,
            session_generation_fn=current_session_generation,
        )
        valid = active_session_generation_matches(
            st.session_state.get("auth_session_generation"),
            active_session,
            authenticated_user_id=st.session_state.get("user_id"),
            authenticated_session_id=st.session_state.get("auth_session_id"),
        )
    except Exception:
        valid = False

    if not valid:
        clear_account_scoped_session_data()
        clear_private_session()
        st.session_state.pop("auth_session_id", None)
        st.session_state.pop("auth_session_generation", None)
        st.session_state.authenticated = False
        st.session_state.user = None
        st.session_state.user_id = None
        st.session_state.ai_messages = []
        st.warning("Your login session is no longer valid. Please log in again.")
        return False

    return True


def user_data_query(table, columns="*"):
    allowed_tables = {
        "challenge_results",
        "journal_entries",
        "research_bookmarks",
        "appointment_requests"
    }

    # SQL identifiers cannot be bound as query parameters. Keep both the
    # table and projection fixed to known-safe values instead of interpolating
    # caller-controlled SQL fragments.
    if type(table) is not str or table not in allowed_tables:
        return []
    if type(columns) is not str or columns != "*":
        return []

    try:
        if not require_login():
            return []

        user_id = st.session_state.user_id
        if type(user_id) is not str or not user_id.strip():
            return []

        return db_fetch_all(
            f"""
            SELECT *
            FROM {table}
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,)
        )
    except Exception:
        # A missing session field or unavailable database must never expose
        # an unhandled error or fall back to an unscoped query.
        return []


# ============================================================
# ACCOUNT LOGIN / SIGNUP PAGE
# ============================================================

def page_account():
    language = ayna_active_language()
    render_brand_header()

    st.title(translate_text("Your NeuroLens Account", language))

    if st.session_state.authenticated:
        user = current_user()

        st.success(
            f"{translate_text('Welcome', language)}, {user['display_name']}!"
        )

        st.write(f"{translate_text('Username', language)}: {user['username']}")
        st.write(f"{translate_text('Email', language)}: {user['email']}")
        st.write(f"{translate_text('Account role', language)}: {user['role']}")

        with st.expander(translate_text("Change password", language)):
            with st.form("account_password_change_form", clear_on_submit=True):
                current_password = st.text_input(
                    translate_text("Current password", language),
                    type="password",
                    key="account_current_password",
                )
                new_password = st.text_input(
                    translate_text("New password", language),
                    type="password",
                    key="account_new_password",
                )
                confirm_password = st.text_input(
                    translate_text("Confirm new password", language),
                    type="password",
                    key="account_confirm_new_password",
                )
                password_change_submitted = st.form_submit_button(
                    translate_text("Update password", language),
                    use_container_width=True,
                )

            if password_change_submitted:
                changed, message = change_account_password(
                    current_password,
                    new_password,
                    confirm_password,
                )
                if changed:
                    st.success(translate_text(message, language))
                    st.rerun()
                else:
                    st.error(translate_text(message, language))

        if st.button(translate_text("Logout", language), use_container_width=True):
            logout_current_session()
            st.rerun()

        return

    login_tab, signup_tab = st.tabs([
        translate_text("Login", language),
        translate_text("Create Account", language)
    ])

    with login_tab:
        st.subheader(translate_text("Login to NeuroLens", language))

        identifier = st.text_input(
            translate_text("Username or email", language),
            key="account_login_identifier"
        )

        password = st.text_input(
            translate_text("Password", language),
            type="password",
            key="account_login_password"
        )

        if st.button(
            translate_text("Login", language),
            key="account_login_button",
            use_container_width=True
        ):
            user = authenticate_user(
                identifier,
                password
            )

            if user:
                clear_account_scoped_session_data()
                clear_private_session()
                st.session_state.auth_session_id = new_auth_session_id()
                st.session_state.auth_session_generation = user["session_generation"]
                st.session_state.authenticated = True
                st.session_state.user = user
                st.session_state.user_id = user["id"]

                create_audit_log(
                    user["id"],
                    "login"
                )

                st.success(translate_text("Login successful.", language))
                st.rerun()
            else:
                st.error(
                    translate_text("Login failed. Check your details.", language)
                )

    with signup_tab:
        st.subheader(translate_text("Create your account", language))

        display_name = st.text_input(
            translate_text("Display name", language),
            key="signup_display_name"
        )

        username = st.text_input(
            translate_text("Username", language),
            key="signup_username"
        )

        email = st.text_input(
            translate_text("Email address", language),
            key="signup_email"
        )

        new_password = st.text_input(
            translate_text("Password", language),
            type="password",
            key="signup_password"
        )

        confirm_password = st.text_input(
            translate_text("Confirm password", language),
            type="password",
            key="signup_confirm_password"
        )

        st.caption(
            translate_text(
                "Use at least 10 characters with uppercase, lowercase and a number.",
                language,
            )
        )

        if st.button(
            translate_text("Create Account", language),
            key="signup_button",
            use_container_width=True
        ):
            if new_password != confirm_password:
                st.error(translate_text("Passwords do not match.", language))

            else:
                success, message = register_user(
                    username,
                    email,
                    new_password,
                    display_name
                )

                if success:
                    st.success(translate_text(message, language))
                    st.info(
                        translate_text(
                            "You can now login using your username or email.",
                            language,
                        )
                    )
                else:
                    st.error(translate_text(message, language))


# ============================================================
# USER-SPECIFIC ACTIVITY STORAGE
# ============================================================

def save_challenge_result(
    challenge_type,
    score,
    details=None,
    result_id=None,
    created_at=None,
):
    if not require_login():
        return False

    # Keep the retry identity stable so an ambiguous earlier write can be
    # safely retried without creating a duplicate result.
    stable_result_id = result_id or secrets.token_hex(16)
    stable_created_at = created_at or datetime.now().isoformat()
    current_user_id = st.session_state.user_id

    inserted = db_execute(
        """
        INSERT OR IGNORE INTO challenge_results (
            id,
            user_id,
            challenge_type,
            score,
            details,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            stable_result_id,
            current_user_id,
            challenge_type,
            None if score is None else float(score),
            json.dumps(details or {}),
            stable_created_at
        )
    )

    if not inserted:
        return False

    # db_execute reports whether SQL execution completed, not whether
    # INSERT OR IGNORE actually inserted or found the intended existing row.
    # Confirm ownership and identity before reporting a successful save.
    saved_row = db_fetch_one(
        """
        SELECT id
        FROM challenge_results
        WHERE id = ? AND user_id = ?
        """,
        (stable_result_id, current_user_id)
    )
    return bool(saved_row)


def safe_external_http_url(value):
    """Accept only bounded absolute HTTP(S) URLs suitable for external links."""
    if type(value) is not str or not value or len(value) > 2048:
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return None
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme.lower() not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            return None
        # Accessing port validates malformed port syntax.
        if parsed.port is not None and not (1 <= parsed.port <= 65535):
            return None
    except (TypeError, ValueError):
        return None
    return value


def save_research_bookmark(title, article_url=""):
    if not require_login():
        return False
    if type(title) is not str or not title.strip() or len(title) > 300:
        return False
    if type(article_url) is not str:
        return False
    article_url = article_url.strip()
    if article_url and safe_external_http_url(article_url) is None:
        return False

    return db_execute(
        """
        INSERT INTO research_bookmarks (
            id,
            user_id,
            title,
            article_url,
            created_at
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            secrets.token_hex(16),
            st.session_state.user_id,
            title,
            article_url,
            datetime.now().isoformat()
        )
    )


# ============================================================
# ACCOUNT STATUS
# ============================================================

def account_status():
    if not st.session_state.authenticated:
        return "Guest"

    user = current_user()

    return user["display_name"]
# ============================================================
# NEUROLENS — WELCOME DASHBOARD
# ============================================================

def render_neural_animation():
    components.html(
        """
        <div class="neural-stage">
            <div class="neural-orbit orbit-one"></div>
            <div class="neural-orbit orbit-two"></div>
            <div class="neural-orbit orbit-three"></div>

            <div class="neural-brain">
                <div class="brain-core">N</div>
                <div class="brain-pulse"></div>
            </div>
        </div>

        <style>
        .neural-stage {
            height: 280px;
            position: relative;
            display: flex;
            align-items: center;
            justify-content: center;
            overflow: hidden;
        }

        .neural-brain {
            width: 125px;
            height: 125px;
            border-radius: 48% 52% 45% 55%;
            background: linear-gradient(
                135deg,
                #8057F5,
                #38BDF8
            );
            display: flex;
            align-items: center;
            justify-content: center;
            box-shadow:
                0 0 35px rgba(128,87,245,.65),
                0 0 75px rgba(56,189,248,.25);
            animation: brainFloat 3s ease-in-out infinite;
            position: relative;
            z-index: 2;
        }

        .brain-core {
            color: white;
            font-size: 48px;
            font-weight: 900;
            font-family: Arial;
        }

        .brain-pulse {
            position: absolute;
            inset: -15px;
            border: 2px solid #38BDF8;
            border-radius: 50%;
            animation: pulse 2s infinite;
        }

        .neural-orbit {
            position: absolute;
            border: 1px solid rgba(56,189,248,.45);
            border-radius: 50%;
            animation: rotateOrbit 12s linear infinite;
        }

        .orbit-one {
            width: 190px;
            height: 190px;
        }

        .orbit-two {
            width: 235px;
            height: 235px;
            animation-duration: 18s;
        }

        .orbit-three {
            width: 275px;
            height: 275px;
            animation-duration: 25s;
        }

        @keyframes brainFloat {
            0%, 100% {
                transform: translateY(0);
            }
            50% {
                transform: translateY(-12px);
            }
        }

        @keyframes pulse {
            0% {
                transform: scale(.85);
                opacity: .9;
            }
            100% {
                transform: scale(1.45);
                opacity: 0;
            }
        }

        @keyframes rotateOrbit {
            from {
                transform: rotate(0deg);
            }
            to {
                transform: rotate(360deg);
            }
        }
        </style>
        """,
        height=290
    )


# ============================================================
# FEATURE NAVIGATION
# ============================================================

INITIAL_STAGE_PAGES = [
    "Welcome",
    "Staging Feature Status",
    "Account",
    "Brain Explorer",
    "CSTC Learning",
    "Interactive Lab",
    "Brain Puzzle",
    "Cognitive Challenges",
    "Personal Healing",
    "Private Journal",
    "Research Library",
    "Personal eBook",
    "Photo Studio",
    "Progress Dashboard",
    "Appointments",
    "Ask Ayna AI",
    "Owner Control Center",
    "Staff Workspace",
    "Advanced Stage Preview",
    "Settings",
]


def navigate_to(page_name):
    st.session_state.page = page_name
    st.rerun()


# ============================================================
# FEATURE CARD
# ============================================================

def feature_card(title, description, page_name):
    with st.container(border=True):
        st.markdown(f"**{title}**")
        st.caption(description)

        if st.button(
            "Open",
            key=f"open_{page_name.replace(' ', '_')}",
            use_container_width=True
        ):
            navigate_to(page_name)


# ============================================================
# WELCOME DASHBOARD
# ============================================================

def page_welcome():
    language = ayna_active_language()
    render_brand_header()

    st.markdown(
        f"""
        <div class="neuro-hero">
            <h1>{html.escape(translate_text("Welcome to NeuroLens", language))}</h1>
            <h3>{html.escape(translate_text("Explore the science behind your mind.", language))}</h3>
            <p>{html.escape(translate_text(
                "Explore cognition, behavior, brain circuits, learning, memory and artificial intelligence through interactive neuroscience experiences.",
                language,
            ))}</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    left, right = st.columns([1.1, 1])

    with left:
        render_neural_animation()

    with right:
        st.markdown("### " + translate_text("Meet Ayna AI", language))

        st.write(
            translate_text(
                "Hello! I am Ayna, your NeuroLens AI learning companion. "
                "Let's explore the brain, behavior and cognition together.",
                language,
            )
        )

        st.caption(
            translate_text(
                "Educational AI assistant — not a medical professional.",
                language,
            )
        )

        if st.button(
            translate_text("Start Exploring", language),
            use_container_width=True,
            type="primary"
        ):
            navigate_to("Brain Explorer")

        if st.button(
            translate_text("Talk to Ayna AI", language),
            use_container_width=True
        ):
            navigate_to("Ask Ayna AI")

    st.divider()

    st.markdown("## " + translate_text("Enter the NeuroLens Worlds", language))
    st.caption(
        translate_text(
            "One connected platform for discovery, community, learning, recovery and research.",
            language,
        )
    )

    world_portals = [
        {
            "icon": "🧠",
            "name": "Brain & Lab World",
            "description": "Explore brain regions, neural circuits and interactive cognitive learning.",
            "target": "Explore Brain",
            "status": "Available",
        },
        {
            "icon": "🌐",
            "name": "NeuroSocial World",
            "description": "Connect with the NeuroLens community, discover activities and share interests.",
            "target": "NeuroSocial",
            "status": "Staging",
        },
        {
            "icon": "💙",
            "name": "Healing World",
            "description": "Explore private reflection, personal growth and recovery-support pathways.",
            "target": "Personal Healing",
            "status": "Available",
        },
        {
            "icon": "🔬",
            "name": "Research World",
            "description": "Explore scientific literature and build your research knowledge.",
            "target": "Research Library",
            "status": "Available",
        },
        {
            "icon": "👩‍🔬",
            "name": "Professional World",
            "description": "A preview of specialist profiles, credential checks, services and transparent fees.",
            "target": "Professional World",
            "status": "Preview",
        },
        {
            "icon": "🌱",
            "name": "NeuroLens Rise Collective",
            "description": "A consent-first preview of recovery alumni stories, peer encouragement and new career journeys.",
            "target": "NeuroLens Rise Collective",
            "status": "Preview",
        },
        {
            "icon": "🌍",
            "name": "Global Recovery Network",
            "description": "A planned international pathway connecting people with appropriately verified support professionals.",
            "target": None,
            "status": "Planned",
        },
        {
            "icon": "✨",
            "name": "Ayna AI Assistant",
            "description": "Meet the NeuroLens AI assistant for learning, research guidance and platform navigation.",
            "target": "Ayna AI",
            "status": "Available",
        },
        {
            "icon": "🤝",
            "name": "AI & Human Challenges",
            "description": "A planned space for fair, transparent creativity, reasoning and problem-solving comparisons.",
            "target": None,
            "status": "Planned",
        },
    ]

    portal_columns = st.columns(3)
    for portal_index, portal in enumerate(world_portals):
        with portal_columns[portal_index % 3]:
            with st.container(border=True):
                st.markdown(
                    f"<div style='font-size:30px;margin-bottom:6px'>{portal['icon']}</div>",
                    unsafe_allow_html=True,
                )
                st.markdown("### " + translate_text(portal["name"], language))
                st.caption(translate_text(portal["description"], language))
                st.caption(
                    translate_text("Status:", language)
                    + " "
                    + translate_text(portal["status"], language)
                )
                if portal["target"]:
                    if st.button(
                        translate_text("Enter World", language),
                        key=f"world_portal_{portal_index}",
                        use_container_width=True,
                    ):
                        navigate_to(portal["target"])
                else:
                    st.button(
                        translate_text("Coming Soon", language),
                        key=f"world_portal_{portal_index}",
                        use_container_width=True,
                        disabled=True,
                    )

    st.markdown("## " + translate_text("Explore NeuroLens", language))

    feature_data = [
        (
            "Brain Explorer",
            "Explore brain regions and their cognitive functions."
        ),
        (
            "CSTC Learning",
            "Learn direct, indirect and hyperdirect pathways."
        ),
        (
            "Interactive Lab",
            "Try cognitive experiments and learning activities."
        ),
        (
            "Brain Puzzle",
            "Reconstruct brain images using interactive puzzles."
        ),
        (
            "Cognitive Challenges",
            "Practice memory, attention, Stroop and decision tasks."
        ),
        (
            "Personal Healing",
            "Explore reflection and evidence-informed coping tools."
        ),
        (
            "Private Journal",
            "Keep personal reflections in a protected space."
        ),
        (
            "Research Library",
            "Discover neuroscience and research publications."
        ),
        (
            "Personal eBook",
            "Write and organize your own chapters and stories."
        ),
        (
            "Photo Studio",
            "Create portraits, effects and downloadable edits."
        ),
        (
            "Progress Dashboard",
            "Review your learning activity and self-reports."
        ),
        (
            "Appointments",
            "Submit a request for a discussion with the creator."
        ),
    ]

    columns = st.columns(3)

    for index, item in enumerate(feature_data):
        with columns[index % 3]:
            feature_card(
                translate_text(item[0], language),
                translate_text(item[1], language),
                item[0]
            )

    st.divider()

    st.markdown("## " + translate_text("Your Learning Journey", language))

    journey_steps = [
        "Discover the brain",
        "Understand neural circuits",
        "Explore cognitive processes",
        "Practice interactive challenges",
        "Read scientific research",
        "Track your learning progress"
    ]

    for index, step in enumerate(journey_steps, 1):
        st.markdown(
            f"**{index}.** {translate_text(step, language)}"
        )

    st.divider()

    st.markdown(
        f"""
        <div class="neuro-card">
            <h3>{html.escape(translate_text("Advanced Stage", language))}</h3>
            <p>{html.escape(translate_text(
                "Future extensions will include advanced NeuroSocial, 3D brain simulations, hardware integrations, research tools and expanded Ayna AI capabilities.",
                language,
            ))}</p>
            <p><b>{html.escape(translate_text("Status: Planned / Preview", language))}</b></p>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.caption(translate_text(
        "NeuroLens | Created by Ayna Jaffri | Explore cognition, behavior & the brain",
        language,
    ))


# ============================================================
# SIDEBAR NAVIGATION
# ============================================================

def render_sidebar():
    with st.sidebar:
        st.image(APP_LOGO, width=115)

        st.markdown("## NEUROLENS")
        st.caption(TAGLINE)

        if st.session_state.authenticated:
            user = current_user()
            st.success(
                f"Welcome, {user['display_name']}"
            )
        else:
            st.info("Guest access")

        st.divider()

        st.markdown("### Initial Stage")

        for page_name in INITIAL_STAGE_PAGES:
            if st.button(
                page_name,
                key=f"sidebar_{page_name}",
                use_container_width=True
            ):
                st.session_state.page = page_name
                st.rerun()

        st.divider()

        st.markdown("### Advanced Stage")

        st.caption("Planned extensions")

        advanced_pages = [
            "NeuroSocial Advanced",
            "Behaviour Decoding",
            "Advanced Brain Lab",
            "Research Engine Pro",
            "Hardware Hub"
        ]

        for page_name in advanced_pages:
            st.button(
                page_name,
                key=f"advanced_{page_name}",
                disabled=True,
                use_container_width=True
            )

        st.divider()

        st.caption(
            "NeuroLens © Ayna Jaffri"
        )


# ============================================================
# PAGE ROUTER
# ============================================================

def render_current_page():
    page = st.session_state.page

    if page == "Welcome":
        page_welcome()

    elif page == "Account":
        page_account()

    else:
        st.info(
            f"{page} module will be connected in its "
            "respective implementation section."
        )

        if st.button("Back to Welcome"):
            navigate_to("Welcome")


# ============================================================
# MAIN APPLICATION ENTRY
# ============================================================

# The application starts only once, at the final entry point below.
# ============================================================
# PART 4 — BRAIN EXPLORER
# ============================================================

BRAIN_REGIONS = {
    "Prefrontal Cortex": {
        "location": "Frontal lobe",
        "functions": [
            "Planning",
            "Working memory",
            "Decision-making",
            "Cognitive control",
            "Goal-directed behavior"
        ],
        "explanation": (
            "The prefrontal cortex contributes to executive "
            "functions, including planning, working memory, "
            "decision-making and cognitive control."
        ),
        "connection": (
            "It interacts with other cortical and subcortical "
            "regions, including the basal ganglia and thalamus."
        )
    },

    "Hippocampus": {
        "location": "Medial temporal lobe",
        "functions": [
            "Episodic memory",
            "Memory consolidation",
            "Spatial navigation",
            "Contextual learning"
        ],
        "explanation": (
            "The hippocampus is important for forming and "
            "retrieving episodic memories and for spatial "
            "and contextual learning."
        ),
        "connection": (
            "It interacts with cortical areas and other "
            "limbic structures."
        )
    },

    "Striatum": {
        "location": "Basal ganglia",
        "functions": [
            "Action selection",
            "Reward learning",
            "Habit formation",
            "Motor and cognitive loops"
        ],
        "explanation": (
            "The striatum receives cortical and thalamic input "
            "and participates in selecting and learning actions."
        ),
        "connection": (
            "It is a major input structure of the basal ganglia "
            "and participates in CSTC circuits."
        )
    },

    "Anterior Cingulate Cortex": {
        "location": "Medial frontal cortex",
        "functions": [
            "Conflict monitoring",
            "Error processing",
            "Effort allocation",
            "Motivational control"
        ],
        "explanation": (
            "The anterior cingulate cortex contributes to "
            "monitoring actions, detecting conflict and "
            "evaluating the need for control."
        ),
        "connection": (
            "It interacts with prefrontal, limbic and "
            "subcortical networks."
        )
    },

    "Amygdala": {
        "location": "Medial temporal lobe",
        "functions": [
            "Emotional learning",
            "Threat processing",
            "Emotional salience",
            "Associative learning"
        ],
        "explanation": (
            "The amygdala contributes to emotional learning "
            "and the processing of biologically relevant stimuli."
        ),
        "connection": (
            "It interacts with hippocampal, prefrontal and "
            "hypothalamic systems."
        )
    },

    "Thalamus": {
        "location": "Diencephalon",
        "functions": [
            "Information relay",
            "Sensory processing",
            "Cortical communication",
            "Motor circuit integration"
        ],
        "explanation": (
            "The thalamus is a major relay and integration "
            "structure connecting multiple brain networks."
        ),
        "connection": (
            "Basal ganglia output reaches motor and other "
            "cortical areas through thalamic nuclei."
        )
    }
}


def page_brain_explorer():

    render_brand_header()
    language = ayna_active_language()

    st.title(translate_text("Interactive Brain Explorer", ayna_active_language()))

    st.write(translate_text(
        "Explore selected brain structures, their functions and their connections with cognitive processes.",
        language,
    ))

    selected_region = st.selectbox(
        translate_text("Select a brain region", language),
        list(BRAIN_REGIONS.keys()),
        format_func=lambda region: translate_text(region, language)
    )

    data = BRAIN_REGIONS[selected_region]

    st.markdown(
        f"""
        <div class="neuro-card">
            <h2>{html.escape(translate_text(str(selected_region), language))}</h2>
            <p><b>{html.escape(translate_text("Location:", language))}</b> {html.escape(translate_text(str(data['location']), language))}</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    left, right = st.columns(2)

    with left:
        st.subheader(translate_text("Main functions", language))

        for function in data["functions"]:
            st.markdown(f"- {translate_text(function, language)}")

    with right:
        st.subheader(translate_text("Scientific explanation", language))
        st.write(translate_text(data["explanation"], language))

        st.subheader(translate_text("Neural connections", language))
        st.write(translate_text(data["connection"], language))

    st.divider()

    st.subheader(translate_text("Explore cognitive roles", language))

    for function in data["functions"]:
        with st.expander(translate_text(function, language)):
            st.write(translate_text(
                "This function is one of the processes associated with the selected brain region. Its performance depends on distributed brain networks rather than one isolated region.",
                language,
            ))

    st.caption(translate_text(
        "Educational overview. Brain functions are distributed and should not be interpreted as one-region-one-function.",
        language,
    ))


# ============================================================
# PART 4 — CSTC CIRCUIT LEARNING
# ============================================================

CSTC_PATHWAYS = {

    "Direct Pathway": {
        "summary": (
            "The direct pathway is commonly described as "
            "facilitating selected actions through reduced "
            "inhibitory output from basal ganglia output nuclei."
        ),

        "steps": [
            ("Cortex", "Excitatory glutamatergic input"),
            ("Striatum D1", "Inhibitory GABAergic projection"),
            ("GPi / SNr", "Reduced inhibitory output"),
            ("Thalamus", "Disinhibition"),
            ("Cortex", "Increased facilitation of selected activity")
        ],

        "direction": (
            "Cortex → Striatum D1 → GPi/SNr → Thalamus → Cortex"
        )
    },

    "Indirect Pathway": {
        "summary": (
            "The indirect pathway contributes to suppressing "
            "competing or unwanted actions through a sequence "
            "of inhibitory and excitatory connections."
        ),

        "steps": [
            ("Cortex", "Excitatory glutamatergic input"),
            ("Striatum D2", "Inhibitory GABAergic projection"),
            ("GPe", "Reduced inhibitory output"),
            ("STN", "Increased excitatory drive"),
            ("GPi / SNr", "Increased inhibitory output"),
            ("Thalamus", "Greater inhibition"),
            ("Cortex", "Reduced facilitation")
        ],

        "direction": (
            "Cortex → Striatum D2 → GPe → STN → GPi/SNr "
            "→ Thalamus → Cortex"
        )
    },

    "Hyperdirect Pathway": {
        "summary": (
            "The hyperdirect pathway provides a relatively "
            "rapid route from cortex to the subthalamic nucleus, "
            "which can increase basal ganglia output inhibition."
        ),

        "steps": [
            ("Cortex", "Excitatory glutamatergic projection"),
            ("STN", "Excitatory glutamatergic projection"),
            ("GPi / SNr", "Increased inhibitory output"),
            ("Thalamus", "Increased inhibition"),
            ("Cortex", "Reduced thalamocortical facilitation")
        ],

        "direction": (
            "Cortex → STN → GPi/SNr → Thalamus → Cortex"
        )
    }
}


def render_cstc_pathway(pathway_name):

    language = ayna_active_language()
    pathway = CSTC_PATHWAYS[pathway_name]

    st.markdown(f"### {translate_text(pathway_name, language)}")

    st.write(translate_text(pathway["summary"], language))

    st.markdown(f"**{translate_text('Circuit direction:', language)}**")

    st.code(
        pathway["direction"],
        language="text"
    )

    st.markdown(f"**{translate_text('Step-by-step circuit nodes:', language)}**")

    for index, step in enumerate(pathway["steps"]):

        node, explanation = step

        st.markdown(
            f"""
            <div class="neuro-card">
                <h4>{index + 1}. {html.escape(translate_text(str(node), language))}</h4>
                <p>{html.escape(translate_text(str(explanation), language))}</p>
            </div>
            """,
            unsafe_allow_html=True
        )

        if index < len(pathway["steps"]) - 1:
            st.markdown(
                "<div style='text-align:center;"
                "font-size:24px;color:#38BDF8'>↓</div>",
                unsafe_allow_html=True
            )


def page_cstc_learning():

    render_brand_header()
    language = ayna_active_language()

    st.title(translate_text("CSTC Circuit Learning", ayna_active_language()))

    st.write(translate_text(
        "Cortico-Striato-Thalamo-Cortical circuits connect cortical regions, basal ganglia structures and thalamic nuclei.",
        language,
    ))

    st.info(translate_text(
        "This section focuses on structural circuit organization. Functional and molecular explanations can be explored as separate learning layers.",
        language,
    ))

    selected_pathway = st.radio(
        translate_text("Choose a circuit", language),
        [
            "Direct Pathway",
            "Indirect Pathway",
            "Hyperdirect Pathway"
        ],
        horizontal=False,
        format_func=lambda pathway: translate_text(pathway, language),
    )

    render_cstc_pathway(selected_pathway)

    st.divider()

    st.subheader(translate_text("Important structures", language))

    structures = {
        "Striatum": (
            "Includes caudate nucleus and putamen in the "
            "dorsal striatum. D1 and D2 describe receptor "
            "populations, not completely separate anatomical organs."
        ),

        "GPe": (
            "External segment of globus pallidus. "
            "A key node in the indirect pathway."
        ),

        "STN": (
            "Subthalamic nucleus. Provides excitatory "
            "glutamatergic input to basal ganglia output nuclei."
        ),

        "GPi": (
            "Internal segment of globus pallidus. "
            "A major inhibitory output structure."
        ),

        "SNr": (
            "Substantia nigra pars reticulata. "
            "Another important basal ganglia output structure."
        ),

        "SNc": (
            "Substantia nigra pars compacta. "
            "Provides dopaminergic modulation of striatal circuits."
        ),

        "Thalamus": (
            "Relevant motor loop relays include VA and VL nuclei. "
            "Different CSTC loops involve different thalamic regions."
        )
    }

    for structure, description in structures.items():

        with st.expander(translate_text(structure, language)):

            st.write(translate_text(description, language))

    st.warning(translate_text(
        "Simplified teaching diagrams do not represent every collateral projection, feedback connection or cell-type-specific pathway.",
        language,
    ))
# ============================================================
# REGISTER PART 4 PAGES
# ============================================================

# These functions are now available to the main router.
# ============================================================
# PART 5 — INTERACTIVE NEUROSCIENCE LAB
# ============================================================

def save_experiment_result(
    name,
    score,
    details=None,
    result_type="task_performance",
):
    result_details = dict(details or {})
    result_details["result_type"] = result_type

    if st.session_state.authenticated:
        result_id = secrets.token_hex(16)
        created_at = datetime.now().isoformat()
        normalized_score = normalize_cognitive_score(score)
        try:
            saved = save_challenge_result(
                name,
                normalized_score,
                result_details,
                result_id=result_id,
                created_at=created_at,
            )
        except Exception:
            saved = False

        if saved:
            return True

        # Keep a visible session-only copy if the database write fails.
        pending = st.session_state.setdefault(
            "pending_challenge_results", []
        )
        pending.append({
            "id": result_id,
            "user_id": st.session_state.get("user_id"),
            "challenge_type": name,
            "score": normalized_score,
            "details": result_details,
            "created_at": created_at,
            "save_status": "pending",
        })
        return False

    st.session_state.challenge_results.append({
        "challenge": name,
        "score": score,
        "result_type": result_type,
        "details": result_details,
        "date": datetime.now().isoformat()
    })

    return True


def page_lab():

    render_brand_header()
    language = ayna_active_language()

    st.title(translate_text("Interactive Neuroscience Lab", ayna_active_language()))

    st.write(translate_text(
        "Welcome to your interactive cognitive learning lab. Choose an experiment and explore your task performance.",
        language,
    ))

    st.markdown(
        f"""
        <div class="neuro-card">
            <h3>{html.escape(translate_text("Neuroscience Learning Environment", language))}</h3>
            <p>{html.escape(translate_text("These experiments measure task performance, such as response accuracy and completion time. They do not directly measure brain activity.", language))}</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    experiment = st.selectbox(
        translate_text("Select your experiment", language),
        [
            "Memory Sequence",
            "Attention Detection",
            "Stroop Control",
            "Decision and Reward",
            "Pattern Recognition"
        ],
        format_func=lambda item: translate_text(item, language),
    )

    st.divider()

    if experiment == "Memory Sequence":
        memory_experiment()

    elif experiment == "Attention Detection":
        attention_experiment()

    elif experiment == "Stroop Control":
        stroop_experiment()

    elif experiment == "Decision and Reward":
        decision_experiment()

    elif experiment == "Pattern Recognition":
        pattern_experiment()


# ============================================================
# MEMORY EXPERIMENT
# ============================================================

def memory_experiment():

    language = ayna_active_language()
    st.subheader(translate_text("Memory Sequence", language))

    if "memory_sequence" not in st.session_state:
        st.session_state.memory_sequence = None

    if "memory_started" not in st.session_state:
        st.session_state.memory_started = False

    if "memory_submitted" not in st.session_state:
        st.session_state.memory_submitted = False

    if st.button(translate_text("Start Memory Experiment", language)):

        if (
            not st.session_state.get("memory_round_results")
            or not st.session_state.get("memory_session_id")
        ):
            st.session_state.memory_session_id = secrets.token_hex(6)

        sequence = [
            random.randint(0, 9)
            for _ in range(6)
        ]

        st.session_state.memory_sequence = sequence
        st.session_state.memory_started = True
        st.session_state.memory_submitted = False
        st.session_state.memory_started_at = time.perf_counter()
        st.rerun()

    if st.session_state.memory_started:

        st.info(translate_text(
            "Memorize this sequence. When you are ready, press Hide Sequence.",
            language,
        ))

        if not st.session_state.memory_submitted:
            st.markdown(
                "### " + "  —  ".join(
                    map(
                        str,
                        st.session_state.memory_sequence
                    )
                )
            )

            if st.button(translate_text("Hide Sequence", language)):
                st.session_state.memory_submitted = True
                st.session_state.memory_answer_started_at = time.perf_counter()
                st.rerun()

        else:
            round_number = len(
                st.session_state.get("memory_round_results", [])
            ) + 1
            st.caption(f"Round {round_number} of 3")
            answer = st.text_input(
                translate_text("Enter the six digits in the same order", language),
                max_chars=6,
                key=(
                    f"memory_answer_{st.session_state.memory_session_id}_"
                    f"round_{round_number}"
                ),
            )

            if st.button(translate_text("Submit Memory Answer", language)):

                correct = "".join(
                    map(
                        str,
                        st.session_state.memory_sequence
                    )
                )

                submitted = answer.strip()

                if len(submitted) != 6 or not submitted.isdigit():
                    st.error(translate_text("Enter exactly six digits.", language))

                else:
                    score = sum(
                        a == b
                        for a, b in zip(correct, submitted)
                    )

                    percentage = score / 6 * 100
                    response_time_ms = round(
                        max(
                            0.0,
                            time.perf_counter()
                            - st.session_state.get(
                                "memory_answer_started_at",
                                time.perf_counter(),
                            ),
                        ) * 1000,
                        2,
                    )

                    rounds = st.session_state.get(
                        "memory_round_results", []
                    )
                    rounds.append({
                        "round": len(rounds) + 1,
                        "correct_positions": score,
                        "total_positions": 6,
                        "accuracy_percent": round(percentage, 2),
                        "response_time_ms": response_time_ms,
                    })
                    st.session_state.memory_round_results = rounds

                    if len(rounds) >= 3:
                        average_accuracy = sum(
                            item["accuracy_percent"] for item in rounds
                        ) / len(rounds)
                        average_response_time = sum(
                            item["response_time_ms"] for item in rounds
                        ) / len(rounds)
                        save_experiment_result(
                            "Memory Sequence",
                            average_accuracy,
                            {
                                "rounds": rounds,
                                "round_count": len(rounds),
                                "average_response_time_ms": round(
                                    average_response_time, 2
                                ),
                            },
                        )
                        st.session_state.memory_round_results = []
                    else:
                        st.info(
                            f"Round {len(rounds)}/3 complete. "
                            "Start the next round to finish your session."
                        )

                    st.success(
                        f"{translate_text('Correct positions', language)}: {score}/6"
                    )

                    st.metric(
                        translate_text("Position accuracy", language),
                        f"{percentage:.1f}%"
                    )
                    st.metric("Response time", f"{response_time_ms:.0f} ms")

                    st.session_state.memory_started = False
                    st.session_state.memory_submitted = False
                    st.session_state.memory_sequence = None
                    if len(rounds) >= 3:
                        st.success(
                            "Three-round memory session saved. "
                            "Your result is the average accuracy across rounds."
                        )
                        st.session_state.memory_round_results = []


# ============================================================
# ATTENTION EXPERIMENT
# ============================================================

def attention_experiment():

    language = ayna_active_language()
    st.subheader(translate_text("Attention Detection", language))

    st.write(translate_text(
        "Find the target letter X among distractors.", language
    ))

    if "attention_grid" not in st.session_state:
        st.session_state.attention_grid = None

    if "attention_target" not in st.session_state:
        st.session_state.attention_target = None

    if st.button(translate_text("Generate Attention Task", language)):

        if (
            not st.session_state.get("attention_round_results")
            or not st.session_state.get("attention_session_id")
        ):
            st.session_state.attention_session_id = secrets.token_hex(6)

        letters = [
            random.choice(["O", "Q", "C", "G"])
            for _ in range(24)
        ]

        target_index = random.randint(0, 23)
        letters[target_index] = "X"

        st.session_state.attention_grid = letters
        st.session_state.attention_target = target_index
        st.session_state.attention_started_at = time.perf_counter()

    if st.session_state.attention_grid is not None:

        st.markdown("### " + translate_text("Find X", language))

        grid = st.columns(6)

        for index, letter in enumerate(
            st.session_state.attention_grid
        ):

            with grid[index % 6]:

                st.markdown(
                    f"<div class='neuro-card' "
                    f"style='text-align:center'>"
                    f"<h2>{html.escape(str(letter))}</h2></div>",
                    unsafe_allow_html=True
                )

        attention_round_number = len(
            st.session_state.get("attention_round_results", [])
        ) + 1
        st.caption(f"Round {attention_round_number} of 3")
        selected = st.number_input(
            translate_text("Enter the position of X (1–24)", language),
            min_value=1,
            max_value=24,
            step=1,
            key=(
                f"attention_answer_{st.session_state.attention_session_id}_"
                f"round_{attention_round_number}"
            ),
        )

        if st.button(translate_text("Check Attention Answer", language)):

            correct = (
                selected - 1
                == st.session_state.attention_target
            )

            score = 100 if correct else 0

            response_time_ms = round(
                max(
                    0.0,
                    time.perf_counter()
                    - st.session_state.get(
                        "attention_started_at",
                        time.perf_counter(),
                    ),
                ) * 1000,
                2,
            )
            rounds = st.session_state.get(
                "attention_round_results", []
            )
            rounds.append({
                "round": len(rounds) + 1,
                "correct": correct,
                "accuracy_percent": score,
                "response_time_ms": response_time_ms,
                "target_position": st.session_state.attention_target + 1,
            })
            st.session_state.attention_round_results = rounds

            if len(rounds) >= 3:
                average_accuracy = sum(
                    item["accuracy_percent"] for item in rounds
                ) / len(rounds)
                average_response_time = sum(
                    item["response_time_ms"] for item in rounds
                ) / len(rounds)
                save_experiment_result(
                    "Attention Detection",
                    average_accuracy,
                    {
                        "rounds": rounds,
                        "round_count": len(rounds),
                        "average_response_time_ms": round(
                            average_response_time, 2
                        ),
                    },
                )
                st.session_state.attention_round_results = []
                st.success("Three-round attention session saved.")
            else:
                st.info(
                    f"Round {len(rounds)}/3 complete. "
                    "Generate the next task to continue."
                )

            st.metric("Response time", f"{response_time_ms:.0f} ms")
            if correct:
                st.success(translate_text("Correct target detected!", language))

            else:
                st.error(
                    f"{translate_text('Not quite. The target was at position', language)} {st.session_state.attention_target + 1}."
                )

            st.session_state.attention_grid = None
            st.session_state.attention_target = None


# ============================================================
# STROOP CONTROL EXPERIMENT
# ============================================================

def stroop_experiment():

    language = ayna_active_language()
    st.subheader(translate_text("Stroop Control Task", language))

    st.write(translate_text(
        "Select the ink color, not the written word.", language
    ))

    colors = {
        "RED": "#FF3333",
        "BLUE": "#3399FF",
        "GREEN": "#20C878",
        "YELLOW": "#E6C229"
    }

    if "stroop_word" not in st.session_state:
        st.session_state.stroop_word = None

    if "stroop_ink" not in st.session_state:
        st.session_state.stroop_ink = None

    # Session state can be stale or malformed; only render known color keys.
    if (
        st.session_state.stroop_word not in colors
        or st.session_state.stroop_ink not in colors
    ):
        # Treat the trial as one pair; never render a valid word with an invalid ink.
        st.session_state.stroop_word = None
        st.session_state.stroop_ink = None

    if st.button(translate_text("Start Stroop Trial", language)):

        if (
            not st.session_state.get("stroop_round_results")
            or not st.session_state.get("stroop_session_id")
        ):
            st.session_state.stroop_session_id = secrets.token_hex(6)

        word = random.choice(list(colors.keys()))
        ink = random.choice(list(colors.keys()))

        st.session_state.stroop_word = word
        st.session_state.stroop_ink = ink
        st.session_state.stroop_started_at = time.perf_counter()

    if st.session_state.stroop_word:

        st.markdown(
            f"""
            <div style="
                padding:35px;
                text-align:center;
                font-size:44px;
                font-weight:900;
                color:{colors[st.session_state.stroop_ink]};
            ">
                {html.escape(str(st.session_state.stroop_word))}
            </div>
            """,
            unsafe_allow_html=True
        )

        stroop_round_number = len(
            st.session_state.get("stroop_round_results", [])
        ) + 1
        st.caption(f"Round {stroop_round_number} of 3")
        answer = st.radio(
            translate_text("What is the ink color?", language),
            list(colors.keys()),
            format_func=lambda item: translate_text(item, language),
            horizontal=True,
            key=(
                f"stroop_answer_{st.session_state.stroop_session_id}_"
                f"round_{stroop_round_number}"
            ),
        )

        if st.button(translate_text("Submit Stroop Answer", language)):

            correct = (
                answer == st.session_state.stroop_ink
            )

            score = 100 if correct else 0

            response_time_ms = round(
                max(
                    0.0,
                    time.perf_counter()
                    - st.session_state.get(
                        "stroop_started_at",
                        time.perf_counter(),
                    ),
                ) * 1000,
                2,
            )
            rounds = st.session_state.get("stroop_round_results", [])
            rounds.append({
                "round": len(rounds) + 1,
                "correct": correct,
                "accuracy_percent": score,
                "response_time_ms": response_time_ms,
                "word": st.session_state.stroop_word,
                "ink": st.session_state.stroop_ink,
            })
            st.session_state.stroop_round_results = rounds

            if len(rounds) >= 3:
                average_accuracy = sum(
                    item["accuracy_percent"] for item in rounds
                ) / len(rounds)
                average_response_time = sum(
                    item["response_time_ms"] for item in rounds
                ) / len(rounds)
                save_experiment_result(
                    "Stroop Control",
                    average_accuracy,
                    {
                        "rounds": rounds,
                        "round_count": len(rounds),
                        "average_response_time_ms": round(
                            average_response_time, 2
                        ),
                    },
                )
                st.session_state.stroop_round_results = []
                st.success("Three-round Stroop session saved.")
            else:
                st.info(
                    f"Round {len(rounds)}/3 complete. "
                    "Start the next trial to continue."
                )

            st.metric("Response time", f"{response_time_ms:.0f} ms")
            if correct:
                st.success(translate_text("Correct ink color!", language))

            else:
                st.error(
                    f"{translate_text('Incorrect. The ink color was', language)} {translate_text(st.session_state.stroop_ink, language)}."
                )

            st.session_state.stroop_word = None
            st.session_state.stroop_ink = None


# ============================================================
# DECISION AND REWARD EXPERIMENT
# ============================================================

def decision_experiment():

    language = ayna_active_language()
    st.subheader(translate_text("Decision and Reward", language))

    st.write(translate_text(
        "Choose between two hypothetical reward options.", language
    ))

    st.markdown(
        f"""
        <div class="neuro-card">
            <h3>{html.escape(translate_text("Option A", language))}</h3>
            <p>{html.escape(translate_text("Receive Rs. 1,000 today.", language))}</p>
        </div>

        <div class="neuro-card">
            <h3>{html.escape(translate_text("Option B", language))}</h3>
            <p>{html.escape(translate_text("Receive Rs. 1,500 after 30 days.", language))}</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    choice = st.radio(
        translate_text("Which option would you choose?", language),
        [
            "Option A — Rs. 1,000 today",
            "Option B — Rs. 1,500 after 30 days"
        ],
        format_func=lambda item: translate_text(item, language)
    )

    reason = st.text_area(
        translate_text("Why did you choose this option?", language),
        max_chars=500
    )

    if st.button(translate_text("Save My Decision", language)):

        save_experiment_result(
            "Decision and Reward",
            None,
            {
                "choice": choice,
                "reason": reason
            },
            result_type="preference_observation",
        )

        st.success(translate_text("Your decision has been recorded.", language))

        st.info(translate_text(
            "Reflection: Your choice may involve time preference, perceived uncertainty, immediate reward and future value. One choice cannot identify your personality or brain activity.",
            language,
        ))


# ============================================================
# PATTERN RECOGNITION EXPERIMENT
# ============================================================

def pattern_experiment():

    language = ayna_active_language()
    st.subheader(translate_text("Pattern Recognition", language))

    patterns = [
        {
            "sequence": [2, 4, 8, 16, 32],
            "answer": 64,
            "explanation": "Each number doubles."
        },
        {
            "sequence": [3, 6, 9, 12, 15],
            "answer": 18,
            "explanation": "Add 3 each time."
        },
        {
            "sequence": [1, 4, 9, 16, 25],
            "answer": 36,
            "explanation": "These are consecutive square numbers."
        },
        {
            "sequence": [5, 10, 20, 40, 80],
            "answer": 160,
            "explanation": "Each number doubles."
        }
    ]

    if "pattern_task" not in st.session_state:
        st.session_state.pattern_task = None

    if st.button(translate_text("Generate Pattern", language)):

        st.session_state.pattern_task = random.choice(
            patterns
        )

    if st.session_state.pattern_task:

        task = st.session_state.pattern_task

        sequence_text = " → ".join(
            map(str, task["sequence"])
        )

        st.markdown(
            f"### {sequence_text} → ?"
        )

        answer = st.number_input(
            translate_text("Enter the next number", language),
            min_value=0,
            max_value=10000,
            step=1
        )

        if st.button(translate_text("Check Pattern", language)):

            correct = answer == task["answer"]

            score = 100 if correct else 0

            save_experiment_result(
                "Pattern Recognition",
                score,
                {
                    "correct": correct,
                    "answer": task["answer"]
                }
            )

            if correct:
                st.success(translate_text("Correct pattern!", language))

            else:
                st.error(
                    f"{translate_text('The correct answer was', language)} {task['answer']}."
                )

            st.info(translate_text(task["explanation"], language))

            st.session_state.pattern_task = None


# ============================================================
# COGNITIVE CHALLENGES PAGE
# ============================================================

def page_cognitive_challenges():

    render_brand_header()
    language = ayna_active_language()

    st.title(translate_text("Cognitive Challenges", ayna_active_language()))

    st.write(translate_text(
        "Practice five cognitive task categories and review your task performance.",
        language,
    ))

    st.markdown(
        f"""
        <div class="neuro-card">
            <h3>{html.escape(translate_text("Learning and Self-Observation", language))}</h3>
            <p>{html.escape(translate_text("Results describe performance on these specific tasks only. They are not clinical assessments, IQ tests or direct measurements of brain activity.", language))}</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    challenge_names = [
        "Memory Sequence",
        "Attention Detection",
        "Stroop Control",
        "Decision and Reward",
        "Pattern Recognition"
    ]

    selected = st.selectbox(
        translate_text("Choose a cognitive challenge", language),
        challenge_names,
        format_func=lambda challenge: translate_text(challenge, language),
    )

    if selected == "Memory Sequence":
        memory_experiment()

    elif selected == "Attention Detection":
        attention_experiment()

    elif selected == "Stroop Control":
        stroop_experiment()

    elif selected == "Decision and Reward":
        decision_experiment()

    elif selected == "Pattern Recognition":
        pattern_experiment()


# ============================================================
# PART 5 PAGE REGISTRATION
# ============================================================

# page_lab() and page_cognitive_challenges()
# are now available for the final application router.

# ============================================================
# PART 6 — PERSONAL HEALING + PRIVATE JOURNAL
# ============================================================

import base64

try:
    from cryptography.fernet import Fernet, InvalidToken
except ImportError:
    Fernet = None
    InvalidToken = Exception


# ============================================================
# PRIVATE JOURNAL DATABASE EXTENSION
# ============================================================

def initialize_private_journal():

    connection = get_local_db()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS journal_vault (
            user_id TEXT PRIMARY KEY,
            pin_salt TEXT NOT NULL,
            pin_hash TEXT NOT NULL,
            recovery_salt TEXT NOT NULL,
            recovery_hash TEXT NOT NULL,
            pin_wrapped_key TEXT NOT NULL,
            recovery_wrapped_key TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS private_vault_lockouts (
            user_id TEXT PRIMARY KEY,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TEXT,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    connection.commit()
    connection.close()


initialize_private_journal()



# ============================================================
# ENCRYPTION HELPERS
# ============================================================

def derive_encryption_key(secret, salt_hex):

    salt = bytes.fromhex(salt_hex)

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        secret.encode("utf-8"),
        salt,
        480000,
        dklen=32
    )

    return base64.urlsafe_b64encode(derived)


def encrypt_private_data(data, master_key):

    if Fernet is None:
        raise RuntimeError(
            "Install cryptography to enable private encryption."
        )

    cipher = Fernet(master_key)

    return cipher.encrypt(
        data.encode("utf-8")
    ).decode("utf-8")


def decrypt_private_data(encrypted_data, master_key):

    if Fernet is None:
        raise RuntimeError(
            "Install cryptography to enable private encryption."
        )

    cipher = Fernet(master_key)

    return cipher.decrypt(
        encrypted_data.encode("utf-8")
    ).decode("utf-8")


# ============================================================
# CREATE PRIVATE JOURNAL VAULT
# ============================================================

def create_private_vault(pin):

    if not require_login():
        return False, "Please login first.", None

    if Fernet is None:
        return (
            False,
            "Encryption library is not installed.",
            None
        )

    if not valid_private_pin(pin):
        return (
            False,
            "PIN must contain 6 to 12 digits.",
            None
        )

    user_id = st.session_state.get("user_id")
    if (
        type(user_id) is not str
        or not user_id.strip()
        or len(user_id) > 256
        or not user_id.isprintable()
        or any(character.isspace() for character in user_id)
    ):
        return False, "Please log out and log in again.", None

    existing = db_fetch_one(
        """
        SELECT user_id FROM journal_vault
        WHERE user_id = ?
        """,
        (user_id,)
    )

    if existing:
        return (
            False,
            "A private vault already exists.",
            None
        )

    pin_salt, pin_hash = hash_secret(pin)

    recovery_code = secrets.token_urlsafe(24)

    recovery_salt, recovery_hash = hash_secret(
        recovery_code
    )

    master_key = Fernet.generate_key()

    pin_key = derive_encryption_key(
        pin,
        pin_salt
    )

    recovery_key = derive_encryption_key(
        recovery_code,
        recovery_salt
    )

    pin_wrapped_key = Fernet(
        pin_key
    ).encrypt(master_key).decode("utf-8")

    recovery_wrapped_key = Fernet(
        recovery_key
    ).encrypt(master_key).decode("utf-8")

    connection = get_local_db()

    try:
        connection.execute(
            """
            INSERT INTO journal_vault (
                user_id,
                pin_salt,
                pin_hash,
                recovery_salt,
                recovery_hash,
                pin_wrapped_key,
                recovery_wrapped_key,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                pin_salt,
                pin_hash,
                recovery_salt,
                recovery_hash,
                pin_wrapped_key,
                recovery_wrapped_key,
                datetime.now().isoformat()
            )
        )

        connection.commit()

    except sqlite3.Error:
        # Do not expose database paths, schema details, or driver diagnostics.
        return False, "Private vault could not be created. Please try again.", None

    finally:
        connection.close()

    create_audit_log(
        user_id,
        "private_vault_created"
    )

    return (
        True,
        "Private journal created.",
        recovery_code
    )


# ============================================================
# LOAD MASTER KEY USING PIN
# ============================================================

def verify_private_vault_pin_attempt(user_id, pin, now=None):
    """Atomically enforce lockout, verify the PIN, and persist its outcome.

    PIN verification and the account-keyed attempt counter share one
    BEGIN IMMEDIATE transaction. Parallel attempts therefore cannot all
    pass a stale pre-check before the fifth failure is recorded.
    """
    if (
        type(user_id) is not str
        or not user_id.strip()
        or len(user_id) > 256
        or not user_id.isprintable()
        or any(character.isspace() for character in user_id)
    ):
        return "error", None

    now = now or datetime.now()
    connection = get_local_db()
    try:
        connection.execute("BEGIN IMMEDIATE")
        lockout = connection.execute(
            "SELECT failed_attempts, locked_until FROM private_vault_lockouts WHERE user_id = ?",
            (user_id.strip(),)
        ).fetchone()

        attempts = 0
        if lockout:
            attempts = lockout["failed_attempts"]
            if type(attempts) is not int or attempts < 0:
                connection.rollback()
                return "error", None
            locked_until = lockout["locked_until"]
            # A threshold-level counter without its mandatory deadline is
            # corrupt security state; never let a correct credential bypass it.
            if attempts >= 5 and not locked_until:
                connection.rollback()
                return "error", None
            try:
                expiry = datetime.fromisoformat(locked_until) if locked_until else None
            except (TypeError, ValueError):
                connection.rollback()
                return "error", None
            if expiry and now < expiry:
                connection.rollback()
                return "locked", None
            if expiry:
                attempts = 0

        vault_row = connection.execute(
            "SELECT * FROM journal_vault WHERE user_id = ?",
            (user_id.strip(),)
        ).fetchone()
        if not vault_row:
            connection.rollback()
            return "missing", None
        vault = dict(vault_row)

        verified = (
            valid_private_pin(pin)
            and verify_secret(pin, vault["pin_salt"], vault["pin_hash"])
        )
        if verified:
            connection.execute(
                "DELETE FROM private_vault_lockouts WHERE user_id = ?",
                (user_id.strip(),)
            )
            connection.commit()
            return "verified", vault

        attempts += 1
        locked_until = (
            (now + timedelta(minutes=5)).isoformat()
            if attempts >= 5 else None
        )
        connection.execute(
            """
            INSERT INTO private_vault_lockouts
                (user_id, failed_attempts, locked_until, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                failed_attempts = excluded.failed_attempts,
                locked_until = excluded.locked_until,
                updated_at = excluded.updated_at
            """,
            (user_id.strip(), attempts, locked_until, now.isoformat())
        )
        connection.commit()
        return ("locked" if attempts >= 5 else "incorrect"), None
    except (sqlite3.Error, KeyError, TypeError, ValueError):
        connection.rollback()
        return "error", None
    finally:
        connection.close()


def unlock_private_vault(pin):
    # Every unlock attempt begins from a locked state. This prevents a failed
    # re-authentication attempt from leaving an earlier in-memory key usable.
    clear_private_session()

    if not require_login():
        return False

    if Fernet is None:
        st.error((translate_text("Encryption library is unavailable.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Encryption library is unavailable."))
        return False

    user_id = st.session_state.get("user_id")
    if (
        type(user_id) is not str
        or not user_id.strip()
        or len(user_id) > 256
        or not user_id.isprintable()
        or any(character.isspace() for character in user_id)
    ):
        clear_private_session()
        st.error((translate_text("Please log out and log in again before unlocking your private journal.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Please log out and log in again before unlocking your private journal."))
        return False

    auth_session_id = st.session_state.get("auth_session_id")
    if (
        type(auth_session_id) is not str
        or not auth_session_id
        or len(auth_session_id) > 256
        or not auth_session_id.isprintable()
        or any(character.isspace() for character in auth_session_id)
    ):
        clear_private_session()
        st.error("Please log out and log in again before unlocking your private journal.")
        return False

    attempt_status, vault = verify_private_vault_pin_attempt(
        user_id, pin, datetime.now()
    )
    if attempt_status == "locked":
        st.error((translate_text("Too many attempts. Vault locked for 5 minutes.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Too many attempts. Vault locked for 5 minutes."))
        return False
    if attempt_status == "incorrect":
        st.error((translate_text("Incorrect PIN.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Incorrect PIN."))
        return False
    if attempt_status == "missing":
        st.error((translate_text("Create your private journal first.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Create your private journal first."))
        return False
    if attempt_status != "verified" or not vault:
        clear_private_session()
        st.error((translate_text("Vault could not be unlocked. Please try again.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Vault could not be unlocked. Please try again."))
        return False

    pin_key = derive_encryption_key(
        pin,
        vault["pin_salt"]
    )

    try:
        master_key = Fernet(
            pin_key
        ).decrypt(
            vault["pin_wrapped_key"].encode("utf-8")
        )

    except Exception:
        st.error((translate_text("Vault could not be unlocked.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Vault could not be unlocked."))
        return False

    st.session_state.private_master_key = (
        base64.urlsafe_b64encode(master_key).decode("utf-8")
    )

    st.session_state.private_unlocked = True
    st.session_state.private_last_activity = datetime.now()
    st.session_state.private_session_user_id = user_id
    st.session_state.private_session_auth_id = auth_session_id
    st.session_state.private_failed_attempts = 0
    # PINs are transient input only; never retain them after successful unlock.
    st.session_state.pop("ebook_unlock_pin", None)

    create_audit_log(
        user_id,
        "private_vault_unlocked"
    )

    return True


# ============================================================
# RECOVER VAULT USING RECOVERY CODE
# ============================================================

def verify_and_recover_private_vault_pin(
    user_id, recovery_code, new_pin, now=None, return_recovery_code=False
):
    """Atomically verify recovery, rotate the PIN and consume the old recovery code."""
    if (
        type(user_id) is not str
        or not user_id.strip()
        or len(user_id) > 256
        or not user_id.isprintable()
        or any(character.isspace() for character in user_id)
    ):
        return "error"
    if not valid_private_pin(new_pin):
        return "invalid_pin"

    now = now or datetime.now()
    connection = get_local_db()
    try:
        connection.execute("BEGIN IMMEDIATE")
        lockout = connection.execute(
            "SELECT failed_attempts, locked_until FROM private_vault_lockouts WHERE user_id = ?",
            (user_id.strip(),)
        ).fetchone()

        attempts = 0
        if lockout:
            attempts = lockout["failed_attempts"]
            if type(attempts) is not int or attempts < 0:
                connection.rollback()
                return "error"
            locked_until = lockout["locked_until"]
            # A threshold-level counter without its mandatory deadline is
            # corrupt security state; never let a correct recovery code bypass it.
            if attempts >= 5 and not locked_until:
                connection.rollback()
                return "error"
            try:
                expiry = datetime.fromisoformat(locked_until) if locked_until else None
            except (TypeError, ValueError):
                connection.rollback()
                return "error"
            if expiry and now < expiry:
                connection.rollback()
                return "locked"
            if expiry:
                attempts = 0

        vault_row = connection.execute(
            "SELECT * FROM journal_vault WHERE user_id = ?",
            (user_id.strip(),)
        ).fetchone()
        if not vault_row:
            connection.rollback()
            return "missing"
        vault = dict(vault_row)

        recovery_valid = valid_private_recovery_code(recovery_code)
        if not recovery_valid or not verify_secret(
            recovery_code,
            vault["recovery_salt"],
            vault["recovery_hash"]
        ):
            attempts += 1
            locked_until = (
                (now + timedelta(minutes=5)).isoformat()
                if attempts >= 5 else None
            )
            connection.execute(
                """
                INSERT INTO private_vault_lockouts
                    (user_id, failed_attempts, locked_until, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    failed_attempts = excluded.failed_attempts,
                    locked_until = excluded.locked_until,
                    updated_at = excluded.updated_at
                """,
                (user_id.strip(), attempts, locked_until, now.isoformat())
            )
            connection.commit()
            return "locked" if attempts >= 5 else "incorrect"

        try:
            recovery_key = derive_encryption_key(
                recovery_code, vault["recovery_salt"]
            )
            master_key = Fernet(recovery_key).decrypt(
                vault["recovery_wrapped_key"].encode("utf-8")
            )
            new_salt, new_hash = hash_secret(new_pin)
            new_key = derive_encryption_key(new_pin, new_salt)
            wrapped_key = Fernet(new_key).encrypt(master_key).decode("utf-8")
        except Exception:
            connection.rollback()
            return "recovery_failed"

        replacement_recovery_code = secrets.token_urlsafe(24)
        replacement_recovery_salt, replacement_recovery_hash = hash_secret(
            replacement_recovery_code
        )
        replacement_recovery_key = derive_encryption_key(
            replacement_recovery_code, replacement_recovery_salt
        )
        replacement_recovery_wrapped_key = Fernet(
            replacement_recovery_key
        ).encrypt(master_key).decode("utf-8")

        cursor = connection.execute(
            """
            UPDATE journal_vault
            SET pin_salt = ?, pin_hash = ?, pin_wrapped_key = ?,
                recovery_salt = ?, recovery_hash = ?,
                recovery_wrapped_key = ?
            WHERE user_id = ?
            """,
            (
                new_salt, new_hash, wrapped_key,
                replacement_recovery_salt, replacement_recovery_hash,
                replacement_recovery_wrapped_key, user_id.strip()
            )
        )
        if cursor.rowcount != 1:
            connection.rollback()
            return "error"

        connection.execute(
            "DELETE FROM private_vault_lockouts WHERE user_id = ?",
            (user_id.strip(),)
        )
        # A recovered PIN is a security-sensitive credential reset. Bump the
        # account-wide generation in the same transaction so every previously
        # issued login (and therefore every unlocked private vault session) is
        # rejected on its next protected request.
        session_cursor = connection.execute(
            """
            UPDATE users
            SET session_generation = session_generation + 1
            WHERE id = ?
              AND typeof(session_generation) = 'integer'
              AND session_generation >= 0
            """,
            (user_id.strip(),)
        )
        if session_cursor.rowcount != 1:
            connection.rollback()
            return "error"
        connection.commit()
        if return_recovery_code:
            return "changed", replacement_recovery_code
        return "changed"
    except (sqlite3.Error, KeyError, TypeError, ValueError):
        connection.rollback()
        return "error"
    finally:
        connection.close()


def recover_private_vault(recovery_code, new_pin):

    if not require_login():
        return False, "Please login first."

    if Fernet is None:
        return False, "Encryption library is unavailable."

    if not valid_private_pin(new_pin):
        return False, "New PIN must contain 6 to 12 digits."

    user_id = st.session_state.get("user_id")
    if (
        type(user_id) is not str
        or not user_id.strip()
        or len(user_id) > 256
        or not user_id.isprintable()
        or any(character.isspace() for character in user_id)
    ):
        clear_private_session()
        return False, "Please log out and log in again."

    recovery_result = verify_and_recover_private_vault_pin(
        user_id, recovery_code, new_pin, datetime.now(),
        return_recovery_code=True
    )
    if isinstance(recovery_result, tuple) and len(recovery_result) == 2:
        recovery_status, replacement_recovery_code = recovery_result
    else:
        recovery_status = recovery_result
        replacement_recovery_code = None
    if recovery_status == "locked":
        return False, "Too many attempts. Vault locked for 5 minutes."
    if recovery_status == "incorrect":
        return False, "Incorrect recovery code."
    if recovery_status == "missing":
        return False, "Private vault does not exist."
    if recovery_status != "changed":
        return False, "PIN could not be changed. Please try again."

    st.session_state.private_failed_attempts = 0
    st.session_state.private_lock_until = None
    clear_private_session()

    create_audit_log(
        user_id,
        "private_vault_pin_recovered"
    )

    if not replacement_recovery_code:
        return False, "PIN changed, but a new recovery code could not be issued."
    st.session_state["private_new_recovery_code"] = replacement_recovery_code
    return True, "PIN changed successfully. Save your new recovery code now."

# ============================================================
# SAVE ENCRYPTED JOURNAL ENTRY
# ============================================================

def private_session_master_key():
    """Return a validated Fernet key only for a currently authorized login and vault session."""
    # The in-memory unlock binding is not sufficient on its own: an account
    # generation may have been revoked since the vault was unlocked. Recheck
    # authoritative login state at this central key-access boundary.
    try:
        login_valid = require_login()
    except Exception:
        login_valid = False
    if not login_valid:
        clear_private_session()
        return None
    if not private_session_active() or Fernet is None:
        return None
    try:
        encoded_key = st.session_state.get("private_master_key")
        if type(encoded_key) is not str or not encoded_key:
            raise ValueError("Missing private key")
        # The session value is an outer Base64 wrapper around the Fernet key
        # recovered from the PIN/recovery envelope. Decode exactly one layer.
        master_key = base64.urlsafe_b64decode(encoded_key.encode("ascii"))
        Fernet(master_key)
        return master_key
    except (ValueError, TypeError, UnicodeError, binascii.Error):
        clear_private_session()
        return None


def save_private_journal_entry(content):
    if not require_login():
        return False
    master_key = private_session_master_key()
    if master_key is None:
        st.error((translate_text("Unlock your journal first.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Unlock your journal first."))
        return False
    if type(content) is not str or len(content) > 100000:
        st.warning((translate_text("Entry must be text and no longer than 100,000 characters.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Entry must be text and no longer than 100,000 characters."))
        return False
    content = content.strip()
    if not content:
        st.warning((translate_text("Write something before saving.", ayna_active_language()) if callable(globals().get("translate_text")) and callable(globals().get("ayna_active_language")) else "Write something before saving."))
        return False
    try:
        encrypted = encrypt_private_data(content, master_key)
        entry_id = secrets.token_hex(16)
        now = datetime.now().isoformat()
        success = db_execute(
            """
            INSERT INTO journal_entries (
                id, user_id, encrypted_content, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (entry_id, st.session_state.user_id, encrypted, now, now)
        )
    except (ValueError, TypeError, UnicodeError, RuntimeError):
        return False
    if success:
        create_audit_log(st.session_state.user_id, "private_journal_entry_saved")
    return success


def save_private_healing_record(record_type, record):
    """Persist one encrypted Personal Healing record inside the user's vault."""
    if (
        not require_login()
        or type(record_type) is not str
        or record_type not in {"checkin", "reflection"}
    ):
        return False
    master_key = private_session_master_key()
    if master_key is None or not isinstance(record, dict):
        return False
    try:
        payload = json.dumps(
            {"type": record_type, "data": record},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if len(payload) > 20000:
            return False
        encrypted = encrypt_private_data(payload, master_key)
        record_id = secrets.token_hex(16)
        created_at = datetime.now().isoformat()
        return db_execute(
            """
            INSERT INTO personal_healing_entries
                (id, user_id, encrypted_content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (record_id, st.session_state.user_id, encrypted, created_at),
        )
    except (ValueError, TypeError, UnicodeError, RuntimeError):
        return False


def delete_private_healing_record(record_id):
    """Permanently delete one record owned by the signed-in, unlocked user."""
    if (
        not require_login()
        or type(record_id) is not str
        or len(record_id) != 32
        or any(char not in "0123456789abcdef" for char in record_id)
    ):
        return False
    master_key = private_session_master_key()
    if master_key is None:
        return False
    try:
        owned_record = db_fetch_one(
            """
            SELECT id FROM personal_healing_entries
            WHERE id = ? AND user_id = ?
            """,
            (record_id, st.session_state.user_id),
        )
        if not owned_record:
            return False
        return db_execute(
            """
            DELETE FROM personal_healing_entries
            WHERE id = ? AND user_id = ?
            """,
            (record_id, st.session_state.user_id),
        )
    except (sqlite3.Error, TypeError, ValueError, RuntimeError):
        return False


def get_private_healing_records():
    """Load and decrypt only the authenticated user's healing records."""
    if not require_login():
        return []
    master_key = private_session_master_key()
    if master_key is None:
        return []
    try:
        rows = db_fetch_all(
            """
            SELECT id, encrypted_content, created_at
            FROM personal_healing_entries
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 100
            """,
            (st.session_state.user_id,),
        )
    except sqlite3.Error:
        return []
    records = []
    for row in rows:
        try:
            encrypted = row.get("encrypted_content")
            if type(encrypted) is not str or not encrypted:
                continue
            decoded = json.loads(decrypt_private_data(encrypted, master_key))
            if (
                not isinstance(decoded, dict)
                or decoded.get("type") not in {"checkin", "reflection"}
                or not isinstance(decoded.get("data"), dict)
            ):
                continue
            records.append({
                "id": row["id"],
                "type": decoded["type"],
                "data": decoded["data"],
                "created_at": row["created_at"],
            })
        except (
            InvalidToken, ValueError, TypeError, UnicodeError,
            KeyError, AttributeError, RuntimeError,
        ):
            # Corrupt or mismatched encrypted records are not displayed.
            continue
    return records


def get_private_journal_entries():
    if not require_login():
        return []
    master_key = private_session_master_key()
    if master_key is None:
        return []
    try:
        entries = db_fetch_all(
            """
            SELECT id, encrypted_content, created_at
            FROM journal_entries
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (st.session_state.user_id,)
        )
    except sqlite3.Error:
        return []
    decrypted_entries = []
    for entry in entries:
        try:
            encrypted_content = entry.get("encrypted_content")
            if type(encrypted_content) is not str or not encrypted_content:
                raise ValueError("Invalid encrypted journal payload")
            content = decrypt_private_data(encrypted_content, master_key)
        except (
            InvalidToken,
            ValueError,
            TypeError,
            UnicodeError,
            KeyError,
            AttributeError,
            RuntimeError,
        ):
            content = "[Unable to decrypt entry]"
        decrypted_entries.append({
            "id": entry["id"],
            "content": content,
            "created_at": entry["created_at"]
        })
    return decrypted_entries


def delete_private_journal_entry(entry_id):
    if not require_login():
        return False
    if type(entry_id) is not str or re.fullmatch(r"[a-f0-9]{32}", entry_id) is None:
        return False
    if private_session_master_key() is None:
        return False
    connection = get_local_db()
    try:
        cursor = connection.execute(
            """
            DELETE FROM journal_entries
            WHERE id = ? AND user_id = ?
            """,
            (entry_id, st.session_state.user_id)
        )
        connection.commit()
        success = cursor.rowcount == 1
    except sqlite3.Error:
        return False
    finally:
        connection.close()
    if success:
        create_audit_log(st.session_state.user_id, "private_journal_entry_deleted")
    return success


# ============================================================
# PERSONAL JOURNAL PAGE
# ============================================================

def private_journal_entry_label(created_at):
    """Return a safe display label even when a stored timestamp is malformed."""
    if type(created_at) is not str or not created_at:
        return "Date unavailable"
    try:
        parsed = datetime.fromisoformat(created_at)
    except (TypeError, ValueError, OverflowError):
        return "Date unavailable"
    return parsed.strftime("%Y-%m-%d %H:%M")


def page_private_journal():

    render_brand_header()
    language = ayna_active_language()

    st.title(translate_text("Private Journal", ayna_active_language()))
    st.caption(translate_text("Your personal space. Private by default.", language))

    if not require_login():
        return

    if Fernet is None:
        st.error(
            translate_text(
                "Private encryption is unavailable. Install cryptography before using this feature.",
                language,
            )
        )
        return

    vault = db_fetch_one(
        """
        SELECT user_id FROM journal_vault
        WHERE user_id = ?
        """,
        (st.session_state.user_id,)
    )

    if not vault:

        st.subheader(translate_text("Create your private vault", language))

        with st.form("create_private_vault_form", clear_on_submit=True):
            pin = st.text_input(
                translate_text("Create a 6–12 digit PIN", language),
                type="password",
                key="journal_new_pin"
            )

            confirm = st.text_input(
                translate_text("Confirm PIN", language),
                type="password",
                key="journal_confirm_pin"
            )

            create_submitted = st.form_submit_button(translate_text("Create Private Journal", language))

        if create_submitted:
            if pin != confirm:
                st.error(translate_text("PINs do not match.", language))
            else:
                success, message, recovery = create_private_vault(pin)
                if success:
                    st.success(translate_text(message, language))
                    st.warning(
                        translate_text(
                            "Save this recovery code somewhere safe. It will not be shown again.",
                            language,
                        )
                    )
                    st.code(recovery)
                    st.info(
                        translate_text(
                            "After saving the recovery code, unlock your journal using your PIN.",
                            language,
                        )
                    )
                else:
                    st.error(translate_text(message, language))

        return

    if not private_session_active():

        st.subheader(translate_text("Unlock Private Journal", language))

        with st.form("unlock_private_vault_form", clear_on_submit=True):
            pin = st.text_input(
                translate_text("Enter your PIN", language),
                type="password",
                key="journal_unlock_pin"
            )
            unlock_submitted = st.form_submit_button(translate_text("Unlock Journal", language))

        if unlock_submitted:
            if unlock_private_vault(pin):
                st.success(translate_text("Journal unlocked.", language))
                st.rerun()

        with st.expander(translate_text("Forgot your PIN?", language)):
            with st.form("recover_private_vault_form", clear_on_submit=True):
                recovery_code = st.text_input(
                    translate_text("Recovery code", language),
                    type="password",
                    key="journal_recovery_code"
                )
                new_pin = st.text_input(
                    translate_text("New PIN", language),
                    type="password",
                    key="journal_recovery_new_pin"
                )
                recovery_submitted = st.form_submit_button(translate_text("Recover and Change PIN", language))

            if recovery_submitted:
                success, message = recover_private_vault(
                    recovery_code,
                    new_pin
                )
                if success:
                    st.success(translate_text(message, language))
                else:
                    st.error(translate_text(message, language))

            # Keep the replacement credential visible across ordinary reruns
            # until the user explicitly confirms that it has been saved.
            pending_recovery_code = st.session_state.get(
                "private_new_recovery_code"
            )
            if type(pending_recovery_code) is str and pending_recovery_code:
                st.warning(
                    translate_text(
                        "This is your new recovery code. The previous code is no longer valid. Save this code somewhere safe before continuing.",
                        language
                    )
                )
                st.code(pending_recovery_code)
                if st.button(
                    translate_text("I have saved my recovery code", language),
                    key="confirm_private_recovery_code_saved"
                ):
                    st.session_state.pop("private_new_recovery_code", None)
                    st.success(
                        translate_text(
                            "Recovery code confirmation saved for this session.",
                            language
                        )
                    )
                    st.rerun()

        return

    st.success(translate_text("Your private journal is unlocked.", language))

    st.subheader(translate_text("Write a private entry", language))

    content = st.text_area(
        translate_text("Your thoughts", language),
        height=180,
        placeholder=translate_text("Write your private reflection here...", language)
    )

    if st.button(translate_text("Save Private Entry", language)):

        if save_private_journal_entry(content):
            st.success(translate_text("Your encrypted entry has been saved.", language))
            st.rerun()

    st.divider()

    st.subheader(translate_text("Your saved entries", language))

    entries = get_private_journal_entries()

    if not entries:
        st.info(translate_text("No journal entries yet.", language))

    for entry in entries:

        with st.expander(
            private_journal_entry_label(entry.get("created_at"))
        ):

            st.write(entry["content"])

            if st.button(
                translate_text("Delete this entry", language),
                key=f"delete_journal_{entry['id']}"
            ):

                if delete_private_journal_entry(
                    entry["id"]
                ):
                    st.success(translate_text("Entry deleted.", language))
                    st.rerun()

    st.divider()

    if st.button(translate_text("Lock My Journal", language)):

        clear_private_session()

        if "private_master_key" in st.session_state:
            del st.session_state["private_master_key"]

        st.rerun()


# ============================================================
# PERSONAL HEALING CONTENT
# ============================================================

HEALING_EXERCISES = {

    "Grounding Exercise": {
        "description": (
            "A short sensory grounding activity to help "
            "you reconnect with the present moment."
        ),
        "steps": [
            "Notice five things you can see.",
            "Notice four things you can physically feel.",
            "Listen for three sounds around you.",
            "Identify two smells, if possible.",
            "Notice one taste or take a gentle breath."
        ]
    },

    "Gentle Breathing": {
        "description": (
            "A gentle breathing practice. Keep your breathing "
            "comfortable; do not force or hold your breath."
        ),
        "steps": [
            "Sit comfortably.",
            "Relax your shoulders.",
            "Breathe in gently.",
            "Breathe out slowly.",
            "Repeat for a few comfortable cycles."
        ]
    },

    "Thought Reflection": {
        "description": (
            "A structured way to observe a thought without "
            "automatically treating it as a fact."
        ),
        "steps": [
            "What happened?",
            "What thought appeared?",
            "What emotion did you notice?",
            "What evidence supports this thought?",
            "What is another possible interpretation?"
        ]
    },

    "Small Next Step": {
        "description": (
            "Break an overwhelming task into one manageable action."
        ),
        "steps": [
            "Name one thing that feels difficult.",
            "Identify the smallest possible next action.",
            "Decide when you can try it.",
            "Notice what support might help.",
            "Recognize the effort, not just the outcome."
        ]
    }
}


# ============================================================
# PERSONAL HEALING PAGE
# ============================================================

def page_personal_healing():

    render_brand_header()
    language = ayna_active_language()

    st.title(translate_text("Personal Healing Journey", language))

    # Personal Healing is part of the user's private journey. Reuse the
    # account-bound, PIN-unlocked vault session; never show reflection inputs
    # while logged out or while the private session is locked/expired.
    if not require_login():
        return

    if not private_session_active():
        st.info(translate_text(
            "Unlock your private journal first to access Personal Healing.",
            language,
        ))
        if st.button(translate_text("Open Private Journal", language)):
            st.session_state.page = "Private Journal"
            st.rerun()
        return

    if st.button(translate_text("Lock Personal Healing", language)):
        clear_private_session()
        st.rerun()

    st.write(translate_text(
        "A supportive space for reflection, emotional awareness and gentle self-care.",
        language,
    ))

    st.info(translate_text(
        "Ayna AI provides educational and supportive guidance. It is not a therapist, medical professional or replacement for mental-health treatment.",
        language,
    ))

    st.subheader(translate_text("Personal check-in", language))

    mood = st.select_slider(
        translate_text("How are you feeling right now?", language),
        options=[
            translate_text(item, language)
            for item in ("Very difficult", "Difficult", "Neutral", "Okay", "Good")
        ],
        value=translate_text("Neutral", language)
    )

    energy = st.select_slider(
        translate_text("How is your energy?", language),
        options=[
            translate_text(item, language)
            for item in ("Very low", "Low", "Moderate", "High", "Very high")
        ],
        value=translate_text("Moderate", language)
    )

    reflection = st.text_area(
        translate_text("Would you like to write what is on your mind?", language),
        placeholder=translate_text("Share only what you feel comfortable sharing.", language)
    )

    if st.button(translate_text("Save Check-in", language)):
        saved = save_private_healing_record(
            "checkin",
            {
                "mood": mood,
                "energy": energy,
                "reflection": reflection,
            },
        )
        if saved:
            st.success(translate_text("Your encrypted check-in has been saved.", language))
            st.rerun()
        else:
            st.error(translate_text("Unable to save your private check-in. Please try again.", language))

    st.divider()

    st.subheader(translate_text("Choose a supportive exercise", language))

    exercise_name = st.selectbox(
        translate_text("Select an exercise", language),
        list(HEALING_EXERCISES.keys()),
        format_func=lambda item: translate_text(item, language),
    )

    exercise = HEALING_EXERCISES[exercise_name]

    st.write(translate_text(exercise["description"], language))

    for index, step in enumerate(
        exercise["steps"],
        1
    ):
        st.markdown(f"**{index}.** {translate_text(step, language)}")

    st.divider()

    st.subheader(translate_text("Reflection prompts", language))

    prompt = random.choice([
        "What is one thing you handled today?",
        "What would you say to a friend feeling this way?",
        "What is one small thing you can control today?",
        "What do you need more of right now?",
        "What helped you feel safe or supported recently?"
    ])

    st.markdown(
        f"<div class='neuro-card'><h3>{html.escape(str(translate_text(prompt, language)))}</h3></div>",
        unsafe_allow_html=True
    )

    answer = st.text_area(
        translate_text("Your reflection", language),
        key="healing_prompt_answer"
    )

    if st.button(translate_text("Save Reflection", language)):
        saved = save_private_healing_record(
            "reflection",
            {"prompt": prompt, "answer": answer},
        )
        if saved:
            st.success(translate_text("Your encrypted reflection has been saved.", language))
            st.rerun()
        else:
            st.error(translate_text("Unable to save your private reflection. Please try again.", language))

    st.divider()
    st.subheader(translate_text("Your saved private healing records", language))
    saved_records = get_private_healing_records()
    if not saved_records:
        st.caption(translate_text("No saved healing records yet.", language))
    for record in saved_records:
        label = (
            "Personal check-in" if record["type"] == "checkin"
            else "Reflection"
        )
        with st.expander(f"{translate_text(label, language)} — {record['created_at'][:16]}"):
            data = record["data"]
            if record["type"] == "checkin":
                st.write(f"{translate_text('Mood', language)}: {data.get('mood', '')}")
                st.write(f"{translate_text('Energy', language)}: {data.get('energy', '')}")
                st.write(data.get("reflection", ""))
            else:
                st.write(data.get("prompt", ""))
                st.write(data.get("answer", ""))
            with st.form(key=f"delete_healing_record_{record['id']}"):
                confirmed = st.checkbox(
                    translate_text(
                        "I understand this permanently deletes this record.",
                        language,
                    )
                )
                submitted = st.form_submit_button(
                    translate_text("Delete this record", language)
                )
                if submitted:
                    if confirmed and delete_private_healing_record(record["id"]):
                        st.success(translate_text("Private record deleted.", language))
                        st.rerun()
                    elif not confirmed:
                        st.warning(translate_text(
                            "Confirm deletion before continuing.", language
                        ))
                    else:
                        st.error(translate_text(
                            "Unable to delete this private record.", language
                        ))

    st.divider()

    st.subheader(translate_text("Need additional support?", language))

    st.write(translate_text(
        "If distress feels overwhelming, consider speaking with a trusted person or qualified mental-health professional. If you may hurt yourself or someone else, seek immediate local emergency support and stay with someone you trust.",
        language,
    ))


# ============================================================
# PART 6 PAGE REGISTRATION
# ============================================================

# page_private_journal()
# page_personal_healing()
# are ready for the final router.
# ============================================================
# PART 7A — RESEARCH LIBRARY
# ============================================================

def search_europe_pmc(query, page_size=10):

    if type(query) is not str:
        return []
    query = query.strip()
    if not query or len(query) > 500:
        return []
    if type(page_size) is not int or page_size not in {5, 10, 20}:
        return []

    from urllib.parse import urlencode
    from urllib.request import Request, urlopen

    params = urlencode({
        "query": query,
        "format": "json",
        "pageSize": page_size,
        "resultType": "core"
    })

    url = (
        "https://www.ebi.ac.uk/europepmc/webservices/"
        "rest/search?" + params
    )

    request = Request(
        url,
        headers={
            "User-Agent": "NeuroLens-Research-App/1.0"
        }
    )

    try:
        # Bound upstream response memory use even if the provider misbehaves.
        with urlopen(request, timeout=20) as response:
            raw_data = response.read(2_000_001)
        if len(raw_data) > 2_000_000:
            raise ValueError("Research response exceeded size limit.")

        data = json.loads(raw_data.decode("utf-8"))
        if type(data) is not dict:
            raise ValueError("Unexpected research response.")
        result_list = data.get("resultList")
        if type(result_list) is not dict:
            return []
        results = result_list.get("result", [])
        if type(results) is not list:
            return []
        return [item for item in results[:page_size] if type(item) is dict]

    except Exception:
        st.error("Research search is temporarily unavailable. Please try again.")
        return []


def research_article_url(article):

    pmid = article.get("pmid")
    pmcid = article.get("pmcid")
    doi = article.get("doi")

    if pmcid:
        return f"https://europepmc.org/articles/{pmcid}"

    if pmid:
        return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"

    if doi:
        return f"https://doi.org/{doi}"

    return ""


def attach_research_summary_to_ai(summary_text):
    """Attach a research summary only to the currently authenticated account."""
    if not require_login():
        return False

    authenticated_user_id = st.session_state.get("user_id")
    user = st.session_state.get("user")
    if (
        type(authenticated_user_id) is not str
        or not authenticated_user_id.strip()
        or not isinstance(user, dict)
        or user.get("id") != authenticated_user_id
        or type(summary_text) is not str
        or not summary_text.strip()
    ):
        return False

    st.session_state["research_summary_text"] = summary_text
    st.session_state["page"] = "Ask Ayna AI"
    return True


def page_research_library():

    render_brand_header()
    language = ayna_active_language()

    st.title(translate_text("NeuroLens Research Library", ayna_active_language()))

    st.write(
        "Search scientific publications in neuroscience, mental health, cognition, behavior and related fields."
    )

    st.caption(
        "Research records are retrieved from Europe PMC. "
        "Full-text availability depends on publisher and access rights."
    )

    query = st.text_input(
        translate_text("Search research publications", language),
        placeholder=(
            "Example: cognitive neuroscience, CSTC circuits, "
            "consciousness, memory, addiction"
        )
    )

    max_results = st.selectbox(
        translate_text("Number of results", language),
        [5, 10, 20],
        index=1
    )

    if st.button(translate_text("Search Research", language)):

        results = search_europe_pmc(
            query,
            max_results
        )

        st.session_state.research_results = results

    results = st.session_state.get(
        "research_results",
        []
    )

    if results:

        st.divider()

        for index, article in enumerate(results):

            title = article.get(
                "title",
                "Title unavailable"
            )

            authors = article.get(
                "authorString",
                "Authors unavailable"
            )

            journal = article.get(
                "journalTitle",
                "Journal unavailable"
            )

            year = article.get(
                "firstPublicationDate",
                article.get("pubYear", "Date unavailable")
            )

            doi = article.get(
                "doi",
                "Not available"
            )

            abstract = article.get(
                "abstractText",
                "Abstract not available in this record."
            )

            article_url = research_article_url(article)

            # Keep untrusted provider titles out of Markdown-capable widget labels.
            with st.expander(
                f"Publication {index + 1}"
            ):

                st.write(title)
                st.write(f"**Authors:** {authors}")
                st.write(f"**Journal:** {journal}")
                st.write(f"**Publication date:** {year}")
                st.write(f"**DOI:** {doi}")

                st.markdown(f"**{translate_text('Abstract', language)}**")
                st.write(abstract)

                safe_article_url = safe_external_http_url(article_url)
                if safe_article_url:
                    st.link_button(
                        translate_text("Open publication", language),
                        safe_article_url
                    )

                if st.button(
                    translate_text("Bookmark Publication", language),
                    key=f"research_bookmark_{index}"
                ):

                    if require_login():

                        success = save_research_bookmark(
                            title,
                            article_url
                        )

                        if success:
                            st.success("Publication bookmarked.")

                if st.button(
                    translate_text("Prepare AI Summary", language),
                    key=f"research_summary_{index}"
                ):

                    summary_text = (
                        f"Title: {title}\\n"
                        f"Authors: {authors}\\n"
                        f"Journal: {journal}\\n"
                        f"Date: {year}\\n"
                        f"DOI: {doi}\\n"
                        f"Abstract: {abstract}"
                    )
                    if attach_research_summary_to_ai(summary_text):
                        st.rerun()
                    else:
                        st.warning(
                            translate_text(
                                "Please log in again to attach research context to Ask Ayna.",
                                language,
                            )
                        )

    elif query:
        st.info(
            "No results loaded yet. Press Search Research."
        )

    st.divider()

    st.subheader(translate_text("My Research Bookmarks", language))

    if require_login():

        bookmarks = user_data_query(
            "research_bookmarks"
        )

        if bookmarks:

            for item in bookmarks:

                st.write(item.get("title", "Saved publication"))

                safe_article_url = safe_external_http_url(
                    item.get("article_url", "")
                )
                if safe_article_url:
                    st.write(f"Article link: {safe_article_url}")

                st.caption(item["created_at"])

        else:
            st.info("You have not saved any publications yet.")
# ============================================================
# PART 7B — PERSONAL EBOOK DATABASE
# ============================================================

def initialize_ebook_database():
    connection = get_local_db()
    try:
        initialize_ebook_schema(connection)
    finally:
        connection.close()


initialize_ebook_database()


# ============================================================
# SAVE PRIVATE EBOOK CHAPTER
# ============================================================

def save_ebook_chapter(title, category, content):
    if not require_login():
        return False

    master_key = private_session_master_key()
    if master_key is None:
        return False

    connection = get_local_db()
    try:
        save_ebook_chapter_record(
            connection,
            st.session_state.user_id,
            title,
            category,
            content,
            lambda value: encrypt_private_data(value, master_key),
        )
        return True
    except (EbookRepositoryError, ValueError, TypeError, RuntimeError):
        st.error("Chapter could not be saved. Please try again.")
        return False
    finally:
        connection.close()


# ============================================================
# LOAD PRIVATE EBOOK CHAPTERS
# ============================================================

def load_ebook_chapters():
    if not require_login():
        return []

    master_key = private_session_master_key()
    if master_key is None:
        return []

    connection = get_local_db()
    try:
        return load_ebook_chapter_records(
            connection,
            st.session_state.user_id,
            lambda value: encrypt_private_data(value, master_key),
            lambda value: decrypt_private_data(value, master_key),
        )
    except EbookRepositoryError:
        st.error("Your eBook chapters could not be loaded.")
        return []
    finally:
        connection.close()


# ============================================================
# DELETE EBOOK CHAPTER
# ============================================================

def delete_ebook_chapter(chapter_id):
    if not require_login():
        return False

    if private_session_master_key() is None:
        return False

    connection = get_local_db()
    try:
        return delete_ebook_chapter_record(
            connection,
            st.session_state.user_id,
            chapter_id,
        )
    except EbookRepositoryError:
        st.error("Chapter could not be deleted. Please try again.")
        return False
    finally:
        connection.close()


# ============================================================
# EBOOK EXPORT
# ============================================================

def create_ebook_pdf(title, chapters):
    # PDF export is a plaintext disclosure path. Revalidate both the account
    # and the account-bound private vault session at the point of export.
    if not require_login():
        return None

    master_key = private_session_master_key()
    if master_key is None:
        return None

    try:
        from modules.ebook_pdf import build_ebook_pdf
    except ImportError:
        return None

    user = st.session_state.get("user")
    display_name = (
        user.get("display_name", "NeuroLens user")
        if isinstance(user, dict)
        else "NeuroLens user"
    )
    try:
        return build_ebook_pdf(title, chapters, display_name)
    except Exception:
        # Malformed content or PDF-library/layout failures must not crash the page.
        # Do not include private chapter text in any user-facing error or log.
        return None


# ============================================================
# PERSONAL EBOOK PAGE
# ============================================================

def page_personal_ebook():

    language = ayna_active_language()
    render_brand_header()

    st.title(translate_text("Personal eBook Studio", ayna_active_language()))

    st.write(translate_text("Create your own digital book with chapters, research notes, personal stories and reflections.", language))

    if not require_login():
        return

    if Fernet is None:
        st.error(translate_text("Encryption library is required.", language))
        return

    vault = db_fetch_one(
        """
        SELECT user_id FROM journal_vault
        WHERE user_id = ?
        """,
        (st.session_state.user_id,)
    )

    if not vault:
        st.warning(translate_text("Create your Private Journal vault first.", language))
        return

    if not private_session_active():

        st.info(translate_text("Unlock your Private Journal to access your encrypted eBook.", language))

        pin = st.text_input(
            translate_text("Enter your private PIN", language),
            type="password",
            key="ebook_unlock_pin"
        )

        if st.button(translate_text("Unlock eBook Studio", language)):

            if unlock_private_vault(pin):
                st.rerun()

        return

    st.subheader(translate_text("Create a new chapter", language))

    title = st.text_input(
        translate_text("Chapter title", language),
        placeholder=translate_text("My First Chapter", language)
    )

    category = st.selectbox(
        translate_text("Category", language),
        [
            "Personal Writing",
            "Research Notes",
            "Neuroscience",
            "Thoughts and Reflections",
            "Stories",
            "Learning Journal"
        ],
        format_func=lambda item: translate_text(item, language),
    )

    content = st.text_area(
        translate_text("Chapter content", language),
        height=260,
        placeholder=translate_text("Start writing your chapter...", language)
    )

    if st.button(translate_text("Save Chapter", language)):

        success = save_ebook_chapter(
            title,
            category,
            content
        )

        if success:
            st.session_state.pop("ebook_pdf_export_bytes", None)
            st.success(
                translate_text("Chapter saved in encrypted form.", language)
            )
            st.rerun()

        else:
            st.error(translate_text("Chapter could not be saved.", language))

    st.divider()

    st.subheader(translate_text("My eBook Chapters", language))

    chapters = load_ebook_chapters()

    if not chapters:

        st.info(translate_text("Your eBook is currently empty.", language))

    for chapter in chapters:

        # Chapter titles are user-provided data; keep them out of widget labels.
        with st.expander(
            f"Chapter {chapter.get('id', 'saved')}"
        ):

            st.write(chapter.get("title", "Untitled chapter"))
            st.caption(chapter["category"])
            st.write(chapter["content"])

            if st.button(
                translate_text("Delete Chapter", language),
                key=f"ebook_delete_{chapter['id']}"
            ):

                if delete_ebook_chapter(chapter["id"]):
                    st.session_state.pop("ebook_pdf_export_bytes", None)
                    st.success(translate_text("Chapter deleted.", language))
                    st.rerun()

    st.divider()

    if chapters:

        ebook_title = st.text_input(
            translate_text("Your book title", language),
            value=translate_text("My NeuroLens eBook", language)
        )

        if st.button(translate_text("Prepare PDF eBook", language)):

            pdf_data = create_ebook_pdf(
                ebook_title,
                chapters
            )

            if pdf_data:
                # Keep the generated file across Streamlit reruns so the
                # download control remains available after the prepare click.
                st.session_state["ebook_pdf_export_bytes"] = pdf_data
            else:
                st.session_state.pop("ebook_pdf_export_bytes", None)
                st.error(
                    translate_text("PDF export unavailable. Check chapter size and ensure ReportLab is installed.", language)
                )

        # Render on subsequent reruns until the vault locks. The lock/timeout
        # cleanup removes this transient plaintext copy from session state.
        saved_pdf = st.session_state.get("ebook_pdf_export_bytes")
        if saved_pdf:
            st.download_button(
                translate_text("Download My eBook PDF", language),
                data=saved_pdf,
                file_name="my_neurolens_ebook.pdf",
                mime="application/pdf",
                key="download_my_neurolens_ebook_pdf"
            )

    st.caption(
        translate_text("Your eBook chapters are encrypted at rest. PDF exports are downloaded as readable documents.", language)
    )
# ============================================================
# PART 8 — NEUROLENS CUTE STUDIO / PHOTO STUDIO
# ============================================================

def apply_photo_filter(image, filter_name):
    """Apply a real Pillow-based visual effect."""
    img = image.convert("RGB")

    if filter_name == "Lavender Sparkle":
        img = ImageEnhance.Color(img).enhance(0.88)
        img = ImageEnhance.Brightness(img).enhance(1.08)
        img = ImageEnhance.Contrast(img).enhance(0.92)
        overlay = Image.new("RGB", img.size, (205, 180, 255))
        img = Image.blend(img, overlay, 0.12)

    elif filter_name == "Cute Cat":
        img = ImageEnhance.Color(img).enhance(1.18)
        img = ImageEnhance.Brightness(img).enhance(1.06)
        img = ImageEnhance.Contrast(img).enhance(1.04)

    elif filter_name == "Butterfly Dream":
        img = ImageEnhance.Color(img).enhance(0.82)
        img = ImageEnhance.Brightness(img).enhance(1.12)
        overlay = Image.new("RGB", img.size, (255, 190, 220))
        img = Image.blend(img, overlay, 0.13)

    elif filter_name == "Clean Portrait":
        img = ImageEnhance.Color(img).enhance(0.96)
        img = ImageEnhance.Contrast(img).enhance(1.04)
        img = ImageEnhance.Sharpness(img).enhance(1.12)
        img = ImageEnhance.Brightness(img).enhance(1.03)

    elif filter_name == "Blue Cyber":
        img = ImageEnhance.Color(img).enhance(0.90)
        blue_layer = Image.new("RGB", img.size, (45, 105, 190))
        img = Image.blend(img, blue_layer, 0.22)
        img = ImageEnhance.Contrast(img).enhance(1.18)

    elif filter_name == "Cinematic Vintage":
        img = ImageEnhance.Color(img).enhance(0.72)
        warm_layer = Image.new("RGB", img.size, (190, 125, 75))
        img = Image.blend(img, warm_layer, 0.16)
        img = ImageEnhance.Contrast(img).enhance(1.12)

    return img


def add_photo_text(image, text_value):
    """Add user-provided text to the image."""
    if not text_value:
        return image

    img = image.convert("RGBA")
    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype("DejaVuSans.ttf", max(18, img.width // 22))
    except Exception:
        font = ImageFont.load_default()

    margin = max(12, img.width // 35)
    x = margin
    y = img.height - margin - max(25, img.width // 18)

    try:
        draw.text(
            (x + 2, y + 2),
            text_value,
            font=font,
            fill=(0, 0, 0, 150),
            stroke_width=1
        )
        draw.text(
            (x, y),
            text_value,
            font=font,
            fill=(255, 255, 255, 255),
            stroke_width=1
        )
    except Exception:
        pass

    return img.convert("RGB")


def page_photo_studio():
    language = ayna_active_language()
    st.title(translate_text("✨ Cute Studio", ayna_active_language()))
    st.caption(translate_text("Create your own photo aesthetic with NeuroLens.", language))

    st.info(
        translate_text("Photo filters are visual editing effects. They do not identify personality, emotions, or mental health.", language)
    )

    uploaded = st.file_uploader(
        translate_text("Upload a photo from your device", language),
        type=["jpg", "jpeg", "png", "webp"],
        key="studio_photo_upload"
    )

    if uploaded is None:
        st.markdown("### " + translate_text("Choose a photo to begin", language))
        st.write(
            translate_text("Upload a portrait, selfie, or any image. Your original image is kept unchanged in this editing session.", language)
        )
        return

    try:
        original = Image.open(uploaded).convert("RGB")
    except Exception:
        st.error(translate_text("Image could not be opened. Please try another image.", language))
        return

    st.markdown("### 1. " + translate_text("Choose your style", language))

    filter_names = [
        "Lavender Sparkle",
        "Cute Cat",
        "Butterfly Dream",
        "Clean Portrait",
        "Blue Cyber",
        "Cinematic Vintage"
    ]

    selected_filter = st.selectbox(
        translate_text("Photo filter", language),
        filter_names,
        format_func=lambda item: translate_text(item, language),
        key="studio_selected_filter"
    )

    st.markdown("### 2. " + translate_text("Adjust your photo", language))

    brightness = st.slider(
        translate_text("Brightness", language),
        min_value=50,
        max_value=150,
        value=100,
        key="studio_brightness"
    )

    contrast = st.slider(
        translate_text("Contrast", language),
        min_value=50,
        max_value=150,
        value=100,
        key="studio_contrast"
    )

    text_overlay = st.text_input(
        translate_text("Add your own caption (optional)", language),
        max_chars=60,
        key="studio_text_overlay"
    )

    edited = apply_photo_filter(original, selected_filter)

    edited = ImageEnhance.Brightness(edited).enhance(
        brightness / 100
    )

    edited = ImageEnhance.Contrast(edited).enhance(
        contrast / 100
    )

    edited = add_photo_text(edited, text_overlay)

    st.markdown("### 3. " + translate_text("Before and after", language))

    left, right = st.columns(2)

    with left:
        st.image(
            original,
            caption=translate_text("Original photo", language),
            use_container_width=True
        )

    with right:
        st.image(
            edited,
            caption=selected_filter,
            use_container_width=True
        )

    st.markdown("### 4. " + translate_text("Save your edited photo", language))

    output = io.BytesIO()
    edited.save(output, format="PNG")
    output.seek(0)

    st.download_button(
        translate_text("⬇️ Download edited photo", language),
        data=output.getvalue(),
        file_name="neurolens_photo.png",
        mime="image/png",
        use_container_width=True
    )

    st.caption(
        translate_text("Note: Cute Cat and Butterfly Dream currently apply color effects; automatic cat-ear placement, butterfly stickers, face tracking and background cutout are Advanced Stage features.", language)
    )
# ============================================================
# PART 7 PAGE REGISTRATION
# ============================================================

# page_research_library()
# page_personal_ebook()
# are ready for the final application router.
# ============================================================
# PART 8 — NEUROLENS CUTE STUDIO / PHOTO STUDIO
# ============================================================

def apply_photo_filter(image, filter_name):
    """Apply a real Pillow-based visual effect."""
    img = image.convert("RGB")

    if filter_name == "Lavender Sparkle":
        img = ImageEnhance.Color(img).enhance(0.88)
        img = ImageEnhance.Brightness(img).enhance(1.08)
        img = ImageEnhance.Contrast(img).enhance(0.92)
        overlay = Image.new("RGB", img.size, (205, 180, 255))
        img = Image.blend(img, overlay, 0.12)

    elif filter_name == "Cute Cat":
        img = ImageEnhance.Color(img).enhance(1.18)
        img = ImageEnhance.Brightness(img).enhance(1.06)
        img = ImageEnhance.Contrast(img).enhance(1.04)

    elif filter_name == "Butterfly Dream":
        img = ImageEnhance.Color(img).enhance(0.82)
        img = ImageEnhance.Brightness(img).enhance(1.12)
        overlay = Image.new("RGB", img.size, (255, 190, 220))
        img = Image.blend(img, overlay, 0.13)

    elif filter_name == "Clean Portrait":
        img = ImageEnhance.Color(img).enhance(0.96)
        img = ImageEnhance.Contrast(img).enhance(1.04)
        img = ImageEnhance.Sharpness(img).enhance(1.12)
        img = ImageEnhance.Brightness(img).enhance(1.03)

    elif filter_name == "Blue Cyber":
        img = ImageEnhance.Color(img).enhance(0.90)
        blue_layer = Image.new("RGB", img.size, (45, 105, 190))
        img = Image.blend(img, blue_layer, 0.22)
        img = ImageEnhance.Contrast(img).enhance(1.18)

    elif filter_name == "Cinematic Vintage":
        img = ImageEnhance.Color(img).enhance(0.72)
        warm_layer = Image.new("RGB", img.size, (190, 125, 75))
        img = Image.blend(img, warm_layer, 0.16)
        img = ImageEnhance.Contrast(img).enhance(1.12)

    return img


def add_photo_text(image, text_value):
    """Add user-provided text to the image."""
    if not text_value:
        return image

    img = image.convert("RGBA")
    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype("DejaVuSans.ttf", max(18, img.width // 22))
    except Exception:
        font = ImageFont.load_default()

    margin = max(12, img.width // 35)
    x = margin
    y = img.height - margin - max(25, img.width // 18)

    try:
        draw.text(
            (x + 2, y + 2),
            text_value,
            font=font,
            fill=(0, 0, 0, 150),
            stroke_width=1
        )
        draw.text(
            (x, y),
            text_value,
            font=font,
            fill=(255, 255, 255, 255),
            stroke_width=1
        )
    except Exception:
        pass

    return img.convert("RGB")


# PART 9 — NEUROLENS PROGRESS DASHBOARD
# ============================================================

def page_progress_dashboard():
    language = ayna_active_language()
    st.title(translate_text("📊 My Progress", language))
    st.caption(translate_text("Your learning journey and activity overview", language))

    user = st.session_state.get("user")

    if not user:
        st.info("Apni progress dekhne ke liye pehle login karein.")
        if st.button("Go to Account"):
            st.session_state.page = "Account"
            st.rerun()
        return

    user_id = user.get("id")

    st.markdown(f"### {translate_text('🧠 Your NeuroLens Journey', language)}")

    try:
        challenge_rows = db_fetch_all(
            """
            SELECT *
            FROM challenge_results
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,)
        )
    except Exception:
        challenge_rows = []

    # Include failed database writes for this account in the current session.
    # These rows are explicitly marked pending and are not represented as durable saves.
    pending_rows = st.session_state.get("pending_challenge_results", [])
    user_pending_rows = [
        item for item in pending_rows
        if item.get("user_id") == user_id
    ]

    if user_pending_rows:
        st.warning(
            "Some cognitive results are only saved in this session. "
            "Retry saving them before ending this session."
        )
        for pending_item in user_pending_rows:
            pending_id = pending_item.get("id")
            st.caption(
                f"Pending: {pending_item.get('challenge_type', 'Challenge')} "
                f"— {pending_item.get('created_at', '')}"
            )
            if st.button(
                "Retry save",
                key=f"retry_pending_challenge_{pending_id}",
            ):
                try:
                    retry_saved = save_challenge_result(
                        pending_item.get("challenge_type", "Challenge"),
                        normalize_cognitive_score(pending_item.get("score")),
                        pending_item.get("details", {}),
                        result_id=pending_id,
                        created_at=pending_item.get("created_at"),
                    )
                except Exception:
                    retry_saved = False

                if retry_saved:
                    st.session_state["pending_challenge_results"] = [
                        item for item in st.session_state.get(
                            "pending_challenge_results", []
                        )
                        if not (
                            item.get("id") == pending_id
                            and item.get("user_id") == user_id
                        )
                    ]
                    st.success("Result saved successfully.")
                    st.rerun()
                else:
                    st.error("Could not save this result yet. Please retry later.")

    for pending_item in pending_rows:
        if pending_item.get("user_id") == user_id:
            challenge_rows.append({
                "challenge_type": pending_item.get(
                    "challenge_type", "Challenge"
                ),
                "score": pending_item.get("score"),
                "details": pending_item.get("details", {}),
                "created_at": pending_item.get("created_at", ""),
                "save_status": "pending",
            })

    try:
        bookmark_rows = db_fetch_all(
            """
            SELECT *
            FROM research_bookmarks
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,)
        )
    except Exception:
        bookmark_rows = []

    try:
        journal_count = db_fetch_one(
            """
            SELECT COUNT(*) AS total
            FROM journal_entries
            WHERE user_id = ?
            """,
            (user_id,)
        )
        total_journal_entries = int((journal_count or {}).get("total", 0))
    except Exception:
        total_journal_entries = 0

    total_challenges = len(challenge_rows)
    total_bookmarks = len(bookmark_rows)

    col1, col2, col3 = st.columns(3)

    col1.metric(translate_text("Challenges", language), total_challenges)
    col2.metric(translate_text("Research Saved", language), total_bookmarks)
    col3.metric(translate_text("Journal Entries", language), total_journal_entries)

    st.divider()

    st.markdown(f"### {translate_text('🎯 Cognitive Challenge History', language)}")

    if challenge_rows:
        progress_data = []
        round_progress_data = []
        task_session_data = []
        response_times = []

        for item in challenge_rows:
            raw_details = parse_cognitive_details(
                item.get("details", {})
            )

            result_type = raw_details.get(
                "result_type",
                "task_performance",
            )
            score = normalize_cognitive_score(item.get("score"))
            is_preference = (
                result_type == "preference_observation"
                or score is None
            )
            raw_rounds = raw_details.get("rounds", [])
            rounds = normalize_cognitive_rounds(raw_rounds)

            response_time = normalize_response_time_ms(
                raw_details.get("average_response_time_ms")
            )
            if not is_preference and response_time is not None:
                response_times.append(response_time)

            if not is_preference:
                task_session_data.append({
                    "Challenge": item.get("challenge_type", "Challenge"),
                    "Score": score,
                    "Average response time (ms)": response_time,
                })

            progress_data.append({
                "Challenge": item.get("challenge_type", "Challenge"),
                "Result": (
                    "Preference reflection (not scored)"
                    if is_preference
                    else "Task performance"
                ),
                "Score": None if is_preference else score,
                "Rounds": len(rounds),
                "Average response time (ms)": (
                    round(response_time, 2)
                    if response_time is not None
                    else None
                ),
                "Date": item.get("created_at", ""),
                "Save status": (
                    "Pending — session only"
                    if item.get("save_status") == "pending"
                    else "Saved"
                ),
            })

            if not is_preference:
                for round_result in rounds:
                    if not isinstance(round_result, dict):
                        continue
                    round_progress_data.append({
                        "Challenge": item.get(
                            "challenge_type", "Challenge"
                        ),
                        "Round": round_result.get("round"),
                        "Accuracy (%)": round_result.get(
                            "accuracy_percent"
                        ),
                        "Response time (ms)": round_result.get(
                            "response_time_ms"
                        ),
                    })

        progress_df = pd.DataFrame(progress_data)

        task_trend_df = progress_df.loc[
            progress_df["Result"].eq("Task performance"),
            ["Date", "Score"],
        ].copy()
        task_trend_df["Date"] = pd.to_datetime(
            task_trend_df["Date"], errors="coerce", utc=True
        )
        task_trend_df["Score"] = pd.to_numeric(
            task_trend_df["Score"], errors="coerce"
        ).replace([float("inf"), float("-inf")], float("nan"))
        task_trend_df = task_trend_df.dropna(
            subset=["Date", "Score"]
        ).sort_values("Date")
        if not task_trend_df.empty:
            st.markdown("#### Cognitive performance over time")
            st.line_chart(
                task_trend_df.set_index("Date")["Score"]
            )

        if task_session_data:
            task_summary_df = pd.DataFrame(task_session_data)
            task_summary_df["Score"] = pd.to_numeric(
                task_summary_df["Score"], errors="coerce"
            ).replace([float("inf"), float("-inf")], float("nan"))
            task_summary_df["Average response time (ms)"] = pd.to_numeric(
                task_summary_df["Average response time (ms)"],
                errors="coerce",
            ).replace([float("inf"), float("-inf")], float("nan"))
            task_summary_df = (
                task_summary_df.groupby("Challenge", as_index=False)
                .agg(
                    Sessions=("Challenge", "size"),
                    **{
                        "Average accuracy (%)": ("Score", "mean"),
                        "Average response time (ms)": (
                            "Average response time (ms)", "mean"
                        ),
                    },
                )
            )
            task_summary_df["Average accuracy (%)"] = (
                task_summary_df["Average accuracy (%)"].round(2)
            )
            task_summary_df["Average response time (ms)"] = (
                task_summary_df["Average response time (ms)"].round(2)
            )
            st.markdown("#### Performance by cognitive task")
            st.dataframe(
                task_summary_df,
                use_container_width=True,
                hide_index=True,
            )

        st.dataframe(
            progress_df,
            use_container_width=True,
            hide_index=True
        )

        if "Score" in progress_df.columns:
            numeric_scores = pd.to_numeric(
                progress_df["Score"],
                errors="coerce"
            ).replace([float("inf"), float("-inf")], float("nan")).dropna()

            if not numeric_scores.empty:
                st.markdown("#### Scored task overview")
                st.line_chart(numeric_scores.reset_index(drop=True))

                st.metric(
                    "Average scored task result",
                    round(float(numeric_scores.mean()), 2)
                )

            if response_times:
                st.metric(
                    "Average task response time",
                    f"{sum(response_times) / len(response_times):.0f} ms",
                )

            if round_progress_data:
                st.markdown("#### Round-by-round performance")
                round_df = pd.DataFrame(round_progress_data)
                with st.expander("View individual cognitive task rounds"):
                    st.dataframe(
                        round_df,
                        use_container_width=True,
                        hide_index=True,
                    )

            if progress_df["Result"].eq(
                "Preference reflection (not scored)"
            ).any():
                st.caption(
                    "Preference reflections are shown separately and are "
                    "excluded from task-performance averages."
                )

    else:
        st.info(
            "Abhi koi saved challenge result nahi hai. "
            "Interactive Lab ya Cognitive Challenges try karein."
        )

    st.divider()

    st.markdown(f"### {translate_text('📚 Research Activity', language)}")

    if bookmark_rows:
        for item in bookmark_rows[:10]:
            title = item.get("title", "Saved research")
            st.write("•", title)
    else:
        st.write("Aapne abhi tak koi research article bookmark nahi kiya.")

    st.divider()

    st.markdown(f"### {translate_text('🌱 Personal Journey', language)}")

    st.metric(
        translate_text("Saved journal entries", language),
        total_journal_entries
    )

    st.caption(
        "Private Journal content yahan display nahi hota. "
        "Dashboard sirf entry count dikhata hai."
    )

    st.divider()

    st.markdown(f"### {translate_text('💜 Self-Reflection', language)}")

    st.write(
        "Aap apni daily experience ko reflect kar sakte hain. "
        "Yeh self-reported information hai, brain measurement nahi."
    )

    with st.form("neurolens_self_reflection"):
        sleep_quality = st.slider(
            translate_text("How was your sleep quality?", language),
            1, 10, 5
        )

        attention = st.slider(
            translate_text("How focused did you feel?", language),
            1, 10, 5
        )

        mental_load = st.slider(
            translate_text("How mentally overloaded did you feel?", language),
            1, 10, 5
        )

        memory_confidence = st.slider(
            translate_text("How confident did you feel about your memory?", language),
            1, 10, 5
        )

        submitted = st.form_submit_button(
            translate_text("Save reflection", language),
            use_container_width=True
        )

        if submitted:
            st.session_state["latest_self_reflection"] = {
                "sleep_quality": sleep_quality,
                "attention": attention,
                "mental_load": mental_load,
                "memory_confidence": memory_confidence,
                "saved_at": datetime.now().strftime(
                    "%Y-%m-%d %H:%M"
                )
            }

            st.success("Your reflection is saved for this session.")

    reflection = st.session_state.get("latest_self_reflection")

    if reflection:
        st.markdown(f"#### {translate_text('Your latest self-reflection', language)}")

        reflection_df = pd.DataFrame({
            "Metric": [
                "Sleep quality",
                "Attention",
                "Mental load",
                "Memory confidence"
            ],
            "Self-reported rating": [
                reflection["sleep_quality"],
                reflection["attention"],
                reflection["mental_load"],
                reflection["memory_confidence"]
            ]
        })

        st.bar_chart(
            reflection_df.set_index("Metric")
        )

        st.caption(
            "Session-only data: this reflection is not yet stored "
            "permanently in your account."
        )

    st.divider()

    st.markdown(f"### {translate_text('🚀 Keep Exploring', language)}")
# ============================================================
# PART 10 — NEUROLENS AYNA AI
# ============================================================

def ayna_active_language():
    """Resolve the current language from the signed-in account or guest session."""
    if st.session_state.get("authenticated") is True:
        user_id = st.session_state.get("user_id")
        if type(user_id) is str and user_id.strip():
            return get_language_preference(user_id, get_local_db)
    return normalize_language(
        st.session_state.get("neurolens_language_guest", "English")
    )


def ayna_system_prompt(language=None):
    language = normalize_language(
        language if language is not None else ayna_active_language()
    )
    language_instruction = (
        "Write all user-facing text in Roman English (Roman Urdu/Hindi style "
        "written in Latin script). Keep scientific terms accurate and explain "
        "them clearly."
        if language == "Roman English"
        else "Write all user-facing text in English."
    )
    return f"""
You are Ayna AI inside NeuroLens, an educational cognitive
neuroscience platform created by Ayna Jaffri.

Your main topics:
- Cognitive neuroscience
- Attention, memory and learning
- Emotion and decision-making
- Reward and motivation
- Cognitive control and CSTC circuits
- Consciousness and awareness
- Neuroplasticity and behavioral neuroscience
- Research methodology and scientific literature

Rules:
1. Explain science clearly and accurately.
2. Distinguish established evidence from hypotheses.
3. Never invent studies, authors, citations or results.
4. Never diagnose medical or psychiatric conditions.
5. Never claim that NeuroLens games measure brain activity.
6. Do not infer personality or hidden emotions from a person's face.
7. Explain limitations and uncertainty.
8. Encourage professional help for medical or mental-health concerns.
9. {language_instruction}
10. Be supportive, respectful and scientifically cautious.
"""


def ayna_generate_response(user_message, conversation_history=None):
    if genai is None or not GEMINI_API_KEY:
        return (
            "Ayna AI is not connected yet. Please add GEMINI_API_KEY "
            "to your Streamlit Secrets."
        )

    limit = int(globals().get("AI_SESSION_LIMIT", 20))

    if st.session_state.get("ai_requests", 0) >= limit:
        return (
            "Your current AI request limit has been reached. "
            "You can continue using the other NeuroLens learning modules."
        )

    history_text = ""

    for item in (conversation_history or [])[-8:]:
        role = item.get("role", "user")
        content = item.get("content", "")
        history_text += f"\n{role.upper()}: {content}\n"

    research_context = st.session_state.get(
        "research_summary_text", ""
    )

    prompt = f"""
{ayna_system_prompt()}

Preferred language:
{ayna_active_language()}

Previous conversation:
{history_text}

Research context supplied by the user:
{research_context}

Current user message:
{user_message}

Respond to the current message. Use the research context only
when relevant. Do not pretend that an abstract is a full paper.
"""

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt
        )

        answer = getattr(response, "text", None)

        if not answer:
            return "Ayna could not generate a response right now."

        st.session_state.ai_requests = (
            st.session_state.get("ai_requests", 0) + 1
        )

        return answer

    except Exception:
        return (
            "Ayna is temporarily unavailable. Please check your "
            "Gemini API key, model settings and internet connection."
        )


def ayna_speak_button(text_value, label="🔊 Listen to Ayna", language=None):
    # JSON quoting alone does not protect a value embedded in an HTML script:
    # escape HTML-significant characters so text cannot close the script element.
    language = normalize_language(
        language if language is not None else ayna_active_language()
    )
    speech_language = "en-PK" if language == "Roman English" else "en-US"
    safe_language = json.dumps(speech_language)

    safe_value = (
        json.dumps(str(text_value))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )

    components.html(
        f"""
        <button onclick="speakAyna()"
        style="
            width:100%;
            padding:12px;
            border-radius:12px;
            border:1px solid #777;
            background:#29234b;
            color:white;
            font-size:15px;">
            {html.escape(str(label))}
        </button>

        <script>
        function speakAyna() {{
            if (!window.speechSynthesis) {{
                alert("Voice output is not supported in this browser.");
                return;
            }}

            window.speechSynthesis.cancel();

            const message = {safe_value};
            const speech = new SpeechSynthesisUtterance(message);
            speech.lang = {safe_language};

            speech.rate = 0.95;
            speech.pitch = 1.0;

            window.speechSynthesis.speak(speech);
        }}
        </script>
        """,
        height=58
    )


def ayna_save_message(conversation_id, role, content):
    if not require_login():
        return False

    user_id = st.session_state.get("user_id")
    if (
        type(user_id) is not str
        or not user_id.strip()
        or type(conversation_id) is not str
        or not conversation_id.strip()
        or role not in ("user", "assistant")
        or type(content) is not str
    ):
        return False

    try:
        conversation = db_fetch_one(
            """
            SELECT id
            FROM ai_conversations
            WHERE id = ? AND user_id = ?
            """,
            (conversation_id, user_id)
        )
        if not conversation:
            return False

        return db_execute(
            """
            INSERT INTO ai_messages
            (id, conversation_id, user_id, role, content, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                secrets.token_hex(16),
                conversation_id,
                user_id,
                role,
                content,
                datetime.now().isoformat()
            )
        )
    except Exception:
        return False


def ayna_load_messages(conversation_id):
    if not require_login():
        return []

    user_id = st.session_state.get("user_id")
    if (
        type(user_id) is not str
        or not user_id.strip()
        or type(conversation_id) is not str
        or not conversation_id.strip()
    ):
        return []

    try:
        return db_fetch_all(
            """
            SELECT role, content, created_at
            FROM ai_messages
            WHERE conversation_id = ? AND user_id = ?
            ORDER BY created_at ASC
            """,
            (conversation_id, user_id)
        )
    except Exception:
        return []


def ayna_create_conversation(user_id, title):
    if not require_login():
        return None

    authenticated_user_id = st.session_state.get("user_id")
    if (
        type(authenticated_user_id) is not str
        or not authenticated_user_id.strip()
        or type(user_id) is not str
        or user_id != authenticated_user_id
        or type(title) is not str
    ):
        return None

    conversation_id = secrets.token_hex(16)
    now = datetime.now().isoformat()
    try:
        created = db_execute(
            """
            INSERT INTO ai_conversations
            (id, user_id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                conversation_id,
                authenticated_user_id,
                title[:100],
                now,
                now
            )
        )
        return conversation_id if created else None
    except Exception:
        return None


def page_ayna_ai():
    language = ayna_active_language()

    # This page can render private conversation content. Revalidate the live
    # account session before reading cached messages or attached research text.
    if not require_login():
        return

    authenticated_user_id = st.session_state.get("user_id")
    user = st.session_state.get("user")
    if (
        type(authenticated_user_id) is not str
        or not authenticated_user_id.strip()
        or not isinstance(user, dict)
        or user.get("id") != authenticated_user_id
    ):
        st.warning(translate_text("Please log in again to access your private AI workspace.", language))
        return

    user_id = authenticated_user_id

    st.title(translate_text("🤖 Ask Ayna AI", language))
    st.caption(
        translate_text(
            "Explore cognition, behavior, neuroscience and research with Ayna.",
            language,
        )
    )

    if "ayna_conversation_id" not in st.session_state:
        st.session_state.ayna_conversation_id = None

    if "ayna_chat_messages" not in st.session_state:
        st.session_state.ayna_chat_messages = []

    st.markdown(
        "### 💜 " + translate_text("Your AI Research Companion", language)
    )

    if st.session_state.get("research_summary_text"):
        with st.expander(translate_text("📚 Research context attached", language), expanded=True):
            st.write(st.session_state.research_summary_text)
            if st.button(translate_text("Clear research context", language)):
                st.session_state.research_summary_text = ""
                st.rerun()

    col1, col2 = st.columns(2)

    with col1:
        if st.button(translate_text("＋ New Conversation", language), use_container_width=True):
            st.session_state.ayna_conversation_id = None
            st.session_state.ayna_chat_messages = []
            st.rerun()

    with col2:
        st.metric(
            translate_text("AI requests this session", language),
            st.session_state.get("ai_requests", 0)
        )

    conversation_id = st.session_state.ayna_conversation_id

    if conversation_id:
        saved_messages = ayna_load_messages(conversation_id)

        if saved_messages:
            st.session_state.ayna_chat_messages = [
                {
                    "role": row["role"],
                    "content": row["content"]
                }
                for row in saved_messages
            ]

    for message in st.session_state.ayna_chat_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

            if message["role"] == "assistant":
                ayna_speak_button(
                    message["content"],
                    translate_text("🔊 Listen to this answer", language),
                    language,
                )

    user_message = st.chat_input(
        translate_text(
            "Ask Ayna about the brain, cognition or research...",
            language,
        )
    )

    if user_message:
        if not conversation_id:
            conversation_id = ayna_create_conversation(
                user_id,
                user_message
            )
            st.session_state.ayna_conversation_id = conversation_id

        st.session_state.ayna_chat_messages.append({
            "role": "user",
            "content": user_message
        })

        if conversation_id:
            ayna_save_message(
                conversation_id,
                "user",
                user_message
            )

        with st.chat_message("user"):
            st.markdown(user_message)

        with st.chat_message("assistant"):
            with st.spinner(translate_text("Ayna is thinking...", language)):
                answer = ayna_generate_response(
                    user_message,
                    st.session_state.ayna_chat_messages[:-1]
                )

            st.markdown(answer)

            ayna_speak_button(answer, language=language)

        st.session_state.ayna_chat_messages.append({
            "role": "assistant",
            "content": answer
        })

        if conversation_id:
            ayna_save_message(
                conversation_id,
                "assistant",
                answer
            )

        st.rerun()

    st.divider()

    st.markdown(
        "### 🎙️ " + translate_text("Ask Ayna using your voice", language)
    )

    voice_input = st.audio_input(
        translate_text("Record your question", language),
        key="ayna_voice_question"
    )

    if voice_input:
        st.audio(voice_input)

        if st.button(
            translate_text("Send voice question to Ayna", language),
            use_container_width=True
        ):
            limit = int(globals().get("AI_SESSION_LIMIT", 20))
            if st.session_state.get("ai_requests", 0) >= limit:
                st.warning(
                    translate_text(
                        "Your current AI request limit has been reached.",
                        language,
                    )
                )
            elif genai is None or not GEMINI_API_KEY:
                st.error(translate_text("Gemini API is not configured.", language))
            else:
                try:
                    from google.genai import types

                    client = genai.Client(api_key=GEMINI_API_KEY)

                    audio_part = types.Part.from_bytes(
                        data=voice_input.getvalue(),
                        mime_type=voice_input.type or "audio/wav"
                    )

                    response = client.models.generate_content(
                        model=GEMINI_MODEL,
                        contents=[
                            ayna_system_prompt(language)
                            + (
                                "\nTranscribe the spoken question and answer "
                                "in Roman English (Latin script). Keep the "
                                "original meaning and say if any part is unclear."
                                if language == "Roman English"
                                else "\nTranscribe the spoken question and answer "
                                "in English. Keep the original meaning and say "
                                "if any part is unclear."
                            ),
                            audio_part
                        ]
                    )

                    answer = getattr(response, "text", None)

                    if answer:
                        st.session_state.ai_requests = (
                            st.session_state.get("ai_requests", 0) + 1
                        )

                        st.session_state.ayna_chat_messages.append({
                            "role": "assistant",
                            "content": answer
                        })

                        st.success(
                            translate_text(
                                "Ayna has processed your voice question.",
                                language,
                            )
                        )
                        st.markdown(answer)
                        ayna_speak_button(answer, language=language)
                    else:
                        st.warning(translate_text("No answer was returned.", language))

                except Exception:
                    st.error(
                        translate_text(
                            "Voice processing failed. Try a shorter recording or check your Gemini configuration.",
                            language,
                        )
                    )

    st.caption(
        translate_text(
            "AI responses are educational assistance, not medical diagnosis or a substitute for professional advice.",
            language,
        )
    )
    if st.button(translate_text("Open Interactive Lab", language), use_container_width=True):
        st.session_state.page = "Interactive Lab"
        st.rerun()

    if st.button(translate_text("Explore the Brain", language), use_container_width=True):
        st.session_state.page = "Explore Brain"
        st.rerun()
def private_ask_ayna_generate_response(user_message, conversation_history, language):
    """Generate a private-chat answer without normal Ask Ayna context."""
    if genai is None or not GEMINI_API_KEY:
        return None
    limit = int(globals().get("AI_SESSION_LIMIT", 20))
    if st.session_state.get("ai_requests", 0) >= limit:
        return None
    history_text = ""
    for item in (conversation_history or [])[-8:]:
        role = item.get("role", "user")
        content = item.get("content", "")
        if role in ("user", "assistant") and type(content) is str:
            history_text += "\n" + role.upper() + ": " + content + "\n"
    prompt = (
        ayna_system_prompt(language)
        + "\nThis is a separate private conversation. Do not use normal Ask Ayna history or attached research context."
        + "\nPrevious private conversation:\n" + history_text
        + "\nCurrent user message:\n" + user_message
        + "\nAnswer clearly and cautiously."
    )
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
        answer = getattr(response, "text", None)
        if type(answer) is not str or not answer.strip():
            return None
        # The caller records quota only after the encrypted assistant reply is saved.
        return answer.strip()
    except Exception:
        return None


def private_ask_ayna_cache_pending_reply(user_id, conversation_id, answer):
    """Keep a generated-but-unsaved reply only in the current private session."""
    if (
        type(user_id) is not str or not user_id.strip()
        or type(conversation_id) is not str or len(conversation_id) != 32
        or type(answer) is not str or not answer.strip()
    ):
        return False
    st.session_state["private_ask_ayna_pending_reply"] = {
        "user_id": user_id,
        "conversation_id": conversation_id,
        "answer": answer.strip(),
    }
    return True


def private_ask_ayna_get_pending_reply(user_id, conversation_id):
    """Return a cached reply only for the exact account and conversation."""
    pending = st.session_state.get("private_ask_ayna_pending_reply")
    if not isinstance(pending, dict):
        return None
    if pending.get("user_id") != user_id or pending.get("conversation_id") != conversation_id:
        return None
    answer = pending.get("answer")
    return answer if type(answer) is str and answer.strip() else None


def private_ask_ayna_clear_pending_reply(user_id=None, conversation_id=None):
    """Clear the transient generated reply, optionally only for one chat."""
    pending = st.session_state.get("private_ask_ayna_pending_reply")
    if not isinstance(pending, dict):
        st.session_state.pop("private_ask_ayna_pending_reply", None)
        return
    if (
        (user_id is None or pending.get("user_id") == user_id)
        and (conversation_id is None or pending.get("conversation_id") == conversation_id)
    ):
        st.session_state.pop("private_ask_ayna_pending_reply", None)


def private_ask_ayna_save_reply(store, conversation_id, answer, user_id=None):
    """Persist an encrypted assistant reply before charging the session quota."""
    if not store.append_message(conversation_id, "assistant", answer):
        return False
    private_ask_ayna_clear_pending_reply(user_id, conversation_id)
    st.session_state.ai_requests = st.session_state.get("ai_requests", 0) + 1
    return True


def page_private_ask_ayna():
    """Render Private Ask Ayna only for an authenticated, unlocked vault owner."""
    language = ayna_active_language()
    if not require_login():
        return
    user_id = st.session_state.get("user_id")
    user = st.session_state.get("user")
    if (
        type(user_id) is not str or not user_id.strip()
        or not isinstance(user, dict) or user.get("id") != user_id
    ):
        st.warning(translate_text("Please log in again.", language))
        return
    if Fernet is None:
        st.error(translate_text("Private encryption is unavailable.", language))
        return
    if private_session_master_key() is None:
        st.warning(translate_text("Unlock your Private Journal vault first. Private Ask Ayna stays locked until then.", language))
        if st.button(translate_text("Open Private Journal to unlock", language)):
            st.session_state.page = "Private Journal"
            st.rerun()
        return

    store = SqlitePrivateAskAynaStore(
        connection_factory=get_local_db,
        authenticated_user_id=lambda: (
            st.session_state.get("user_id")
            if st.session_state.get("authenticated") is True
            and isinstance(st.session_state.get("user"), dict)
            and st.session_state.user.get("id") == st.session_state.get("user_id")
            else None
        ),
        private_key_provider=private_session_master_key,
        encrypt=encrypt_private_data,
        decrypt=decrypt_private_data,
    )
    try:
        store.initialize_schema()
        conversations = store.list_conversations()
    except Exception:
        st.error(translate_text("Private chat storage is unavailable. No message was loaded.", language))
        return

    st.title(translate_text("🔒 Private Ask Ayna", language))
    st.caption(translate_text("A separate encrypted chat. Your vault must remain unlocked to read or write history.", language))
    st.info(translate_text("Messages are encrypted in NeuroLens storage. To generate an AI reply, the current message and selected private chat context are sent to the configured Gemini service.", language))
    gemini_consent = st.checkbox(
        translate_text(
            "I agree that my messages in this private chat and its recent context may be sent to Gemini to generate Ayna's replies.",
            language,
        ),
        value=False,
        key="private_ask_ayna_gemini_consent",
    )
    st.caption(translate_text(
        "This permission stays active until you lock the vault, log out, or switch accounts.",
        language,
    ))

    known_ids = [item["id"] for item in conversations]
    current_id = st.session_state.get("private_ask_ayna_conversation_id")
    if current_id not in known_ids:
        current_id = known_ids[0] if known_ids else None
        st.session_state.private_ask_ayna_conversation_id = current_id

    new_col, delete_col = st.columns(2)
    with new_col:
        if st.button(translate_text("＋ New private chat", language), use_container_width=True):
            new_id = store.create_conversation_id()
            if new_id:
                private_ask_ayna_clear_pending_reply()
                st.session_state.private_ask_ayna_conversation_id = new_id
                st.session_state.private_ask_ayna_messages = []
                st.rerun()
            st.error(translate_text("Could not create a private chat.", language))
    with delete_col:
        if current_id and st.button(translate_text("Delete this chat", language), use_container_width=True):
            if store.delete_conversation(current_id):
                private_ask_ayna_clear_pending_reply()
                st.session_state.private_ask_ayna_conversation_id = None
                st.session_state.private_ask_ayna_messages = []
                st.rerun()
            st.error(translate_text("Could not delete this private chat.", language))

    if conversations:
        labels = {item["id"]: item["created_at"] for item in conversations}
        selected = st.selectbox(
            translate_text("Private chat history", language),
            options=known_ids,
            index=known_ids.index(current_id) if current_id in known_ids else 0,
            format_func=lambda item_id: labels.get(item_id, "Private conversation"),
            key="private_ask_ayna_history_selector",
        )
        if selected != current_id:
            private_ask_ayna_clear_pending_reply()
            st.session_state.private_ask_ayna_conversation_id = selected
            st.session_state.private_ask_ayna_messages = []
            st.rerun()

    current_id = st.session_state.get("private_ask_ayna_conversation_id")
    messages = store.load_messages(current_id) if current_id else []
    st.session_state.private_ask_ayna_messages = messages
    for message in messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # A saved user message may remain unanswered if Gemini is temporarily
    # unavailable. Offer an explicit retry so the strict alternating-turn
    # storage rule does not leave the conversation stuck.
    if messages and messages[-1].get("role") == "user":
        if st.button(translate_text("Retry Ayna's last reply", language), key="private_ask_ayna_retry"):
            if not gemini_consent:
                st.warning(translate_text(
                    "Please give consent before sending this private message to Gemini.",
                    language,
                ))
                return
            pending_message = messages[-1].get("content", "")
            answer = private_ask_ayna_get_pending_reply(user_id, current_id)
            if answer is None:
                answer = private_ask_ayna_generate_response(
                    pending_message, messages[:-1], language
                )
                if answer is not None:
                    private_ask_ayna_cache_pending_reply(
                        user_id, current_id, answer
                    )
            if answer is None:
                st.warning(translate_text(
                    "Ayna could not reply yet. Your saved message is safe; please try again later.",
                    language,
                ))
                st.rerun()
            if not private_ask_ayna_save_reply(store, current_id, answer, user_id):
                st.warning(translate_text(
                    "The reply was generated but could not be saved. You can retry it.",
                    language,
                ))
                st.rerun()
            st.rerun()

    prompt = st.chat_input(
        translate_text("Write a private message to Ayna...", language),
        key="private_ask_ayna_input",
    )
    if prompt:
        if not gemini_consent:
            st.warning(translate_text(
                "Please give consent before sending a message to Gemini. Your message was not saved or sent.",
                language,
            ))
            return
        if not current_id:
            current_id = store.create_conversation_id()
            st.session_state.private_ask_ayna_conversation_id = current_id
        if not current_id or not store.append_message(current_id, "user", prompt):
            st.error(translate_text("Your message could not be saved securely. Please try again.", language))
            return
        answer = private_ask_ayna_generate_response(prompt, messages, language)
        if answer is None:
            st.warning(translate_text("Ayna could not reply. Your message remains saved in the encrypted private chat.", language))
            st.rerun()
        private_ask_ayna_cache_pending_reply(user_id, current_id, answer)
        if not private_ask_ayna_save_reply(store, current_id, answer):
            st.warning(translate_text("The reply was generated but could not be saved to private history.", language))
            st.rerun()
        st.rerun()

    st.caption(translate_text("Educational support only. Not a medical diagnosis or emergency service. Lock your vault or log out when finished.", language))


# ============================================================
# PART 11 — APPOINTMENTS & CONSULTATION REQUESTS
# ============================================================

def initialize_appointment_table():
    created = db_execute("""
        CREATE TABLE IF NOT EXISTS appointment_requests (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            purpose TEXT NOT NULL,
            preferred_date TEXT,
            preferred_time TEXT,
            contact_method TEXT,
            message TEXT,
            fee TEXT,
            payment_status TEXT DEFAULT 'Not paid',
            appointment_status TEXT DEFAULT 'Pending',
            created_at TEXT NOT NULL
        )
    """)
    if not created:
        return False

    # Older app versions created a narrower table before consultation fields
    # were added. Add only known columns; never rebuild or discard user rows.
    try:
        existing_columns = {
            row["name"]
            for row in db_fetch_all("PRAGMA table_info(appointment_requests)")
        }
        required_columns = {
            "id", "user_id", "purpose", "preferred_date", "preferred_time",
            "contact_method", "message", "fee", "payment_status",
            "appointment_status", "created_at",
        }
        additive_columns = {
            "message": "TEXT",
            "fee": "TEXT",
            # Historical state is unknown when upgrading an older table.
            # Keep it NULL rather than inventing "unpaid" or "pending".
            # New requests explicitly write their initial states below.
            "payment_status": "TEXT",
            "appointment_status": "TEXT",
        }
        for column_name, column_definition in additive_columns.items():
            if column_name not in existing_columns:
                altered = db_execute(
                    f"ALTER TABLE appointment_requests "
                    f"ADD COLUMN {column_name} {column_definition}"
                )
                if not altered:
                    return False
                existing_columns.add(column_name)

        verified_columns = {
            row["name"]
            for row in db_fetch_all("PRAGMA table_info(appointment_requests)")
        }
        return required_columns.issubset(verified_columns)
    except Exception:
        return False


def create_appointment_request(
    user_id,
    purpose,
    preferred_date,
    preferred_time,
    contact_method,
    message,
    fee
):
    if not require_login():
        return False

    authenticated_user_id = st.session_state.get("user_id")
    if (
        type(authenticated_user_id) is not str
        or not authenticated_user_id.strip()
        or type(user_id) is not str
        or user_id != authenticated_user_id
    ):
        return False

    try:
        if not initialize_appointment_table():
            return False
        columns = db_fetch_all("PRAGMA table_info(appointment_requests)")
        id_column = next(
            (column for column in columns if column["name"] == "id"),
            None,
        )
        if not id_column:
            return False

        values = (
            user_id,
            purpose,
            preferred_date,
            preferred_time,
            contact_method,
            message,
            fee,
            "Not paid",
            "Pending",
            datetime.now().isoformat()
        )
        if (
            str(id_column.get("type", "")).upper() == "INTEGER"
            and id_column.get("pk") == 1
        ):
            # Preserve compatibility with an older INTEGER PRIMARY KEY table.
            return db_execute(
                """
                INSERT INTO appointment_requests
                (
                    user_id, purpose, preferred_date, preferred_time,
                    contact_method, message, fee, payment_status,
                    appointment_status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values
            )

        return db_execute(
            """
            INSERT INTO appointment_requests
            (
                id, user_id, purpose, preferred_date, preferred_time,
                contact_method, message, fee, payment_status,
                appointment_status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (secrets.token_hex(16),) + values
        )
    except Exception:
        return False


def get_user_appointments(user_id):
    if not require_login():
        return []

    authenticated_user_id = st.session_state.get("user_id")
    if (
        type(authenticated_user_id) is not str
        or not authenticated_user_id.strip()
        or type(user_id) is not str
        or user_id != authenticated_user_id
    ):
        return []

    try:
        if not initialize_appointment_table():
            return []
        return db_fetch_all(
            """
            SELECT *
            FROM appointment_requests
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (authenticated_user_id,)
        )
    except Exception:
        return []


def page_appointments():
    # Revalidate the active session before initializing storage or rendering
    # appointment UI. Bind every operation to the authoritative session ID,
    # never to a potentially stale cached user object.
    if not require_login():
        return

    authenticated_user_id = st.session_state.get("user_id")
    user = st.session_state.get("user")
    if (
        type(authenticated_user_id) is not str
        or not authenticated_user_id.strip()
        or not isinstance(user, dict)
        or user.get("id") != authenticated_user_id
    ):
        st.warning(
            translate_text(
                "Please log in again to access your appointment requests.",
                ayna_active_language(),
            )
        )
        return

    if not initialize_appointment_table():
        st.error(
            translate_text(
                "Appointment storage is temporarily unavailable. Please try again later.",
                ayna_active_language(),
            )
        )
        return

    st.title(translate_text("📅 Appointments & Consultation", ayna_active_language()))
    language = ayna_active_language()
    st.caption(translate_text("Appointment requests with Ayna Jaffri", language))

    user_id = authenticated_user_id

    st.info(
        translate_text(
            "Submit your preferred date and time. Your request will remain pending until availability is checked and confirmed.",
            language,
        )
    )

    st.markdown(f"### {translate_text('1. Select your appointment purpose', language)}")

    purposes = [
        "NeuroLens Discussion",
        "Cognitive Neuroscience Research Guidance",
        "Research Collaboration",
        "Research Methodology Discussion",
        "General Consultation"
    ]

    purpose = st.selectbox(
        translate_text("Purpose", language),
        purposes,
        format_func=lambda item: translate_text(item, language),
        key="appointment_purpose"
    )

    st.markdown(f"### {translate_text('2. Preferred date and time', language)}")

    preferred_date = st.date_input(
        translate_text("Preferred date", language),
        min_value=date.today(),
        key="appointment_date"
    )

    preferred_time = st.selectbox(
        translate_text("Preferred time", language),
        [
            "09:00 AM",
            "10:00 AM",
            "11:00 AM",
            "12:00 PM",
            "02:00 PM",
            "03:00 PM",
            "04:00 PM",
            "05:00 PM"
        ],
        key="appointment_time"
    )

    st.caption(
        translate_text(
            "These are requested time preferences, not confirmed available slots. All times are interpreted as Pakistan Standard Time.",
            language,
        )
    )

    st.markdown(f"### {translate_text('3. Contact preference', language)}")

    contact_method = st.radio(
        translate_text("How would you prefer to communicate?", language),
        [
            translate_text("Text / Email", language),
            translate_text("Video meeting (if mutually arranged)", language),
            translate_text("Call (if mutually arranged)", language)
        ],
        index=0,
        key="appointment_contact"
    )

    message = st.text_area(
        translate_text("Tell Ayna briefly what you would like to discuss", language),
        max_chars=1500,
        key="appointment_message"
    )

    configured_fee = str(
        globals().get("CONSULTATION_FEE", "")
    ).strip()

    if configured_fee:
        st.markdown(f"### {translate_text('4. Consultation fee', language)}")
        st.write(f"{translate_text('Configured consultation fee:', language)} {configured_fee}")
        st.caption(
            translate_text(
                "Confirm the applicable fee and payment instructions before making any payment.",
                language,
            )
        )
    else:
        st.markdown("### 4. Consultation fee")
        st.info(translate_text(
            "No consultation fee has been configured. Please confirm the terms before proceeding.",
            language,
        ))

    st.divider()

    if st.button(
        translate_text("📩 Submit Appointment Request", language),
        type="primary",
        use_container_width=True
    ):
        if preferred_date < date.today():
            st.error(translate_text("Please choose a future date.", language))
        elif not message.strip():
            st.error(translate_text("Please briefly describe the purpose of your request.", language))
        else:
            saved = create_appointment_request(
                user_id=user_id,
                purpose=purpose,
                preferred_date=preferred_date.isoformat(),
                preferred_time=preferred_time,
                contact_method=contact_method,
                message=message.strip(),
                fee=configured_fee or "To be confirmed"
            )

            if saved:
                st.success(
                    translate_text(
                        "Your appointment request has been submitted. Its status is Pending, not Confirmed.",
                        language,
                    )
                )
                st.rerun()
            else:
                st.error(
                    translate_text(
                        "Your request could not be saved. Please try again later.",
                        language,
                    )
                )

    st.divider()

    st.markdown(f"### {translate_text('5. My appointment requests', language)}")

    requests = get_user_appointments(user_id)

    if not requests:
        st.info(translate_text("You have not submitted an appointment request yet.", language))

    for index, request in enumerate(requests, start=1):
        # Appointment purpose and date are user-provided values. Keep them
        # out of the Markdown-capable expander label and render them as text.
        with st.expander(f"{translate_text('Appointment request', language)} {index}"):
            st.write(f"**{translate_text('Purpose:', language)}**", translate_text(request.get("purpose", "Appointment"), language))
            st.write(f"**{translate_text('Preferred date:', language)}**", request.get("preferred_date"))
            st.write(f"**{translate_text('Preferred time:', language)}**", request.get("preferred_time"))
            st.write(f"**{translate_text('Contact preference:', language)}**", translate_text(request.get("contact_method", ""), language))
            st.write(f"**{translate_text('Request:', language)}**", request.get("message"))
            st.write(f"**{translate_text('Fee:', language)}**", request.get("fee"))
            st.write(f"**{translate_text('Payment:', language)}**", translate_text(request.get("payment_status") or "Not recorded", language))
            st.write(f"**{translate_text('Status:', language)}**", translate_text(request.get("appointment_status") or "Not recorded", language))

    st.caption(
        translate_text(
            "Ayna Jaffri is the human creator/consultation contact. Ayna AI is a separate educational AI assistant. Submitting this form does not automatically book a meeting.",
            language,
        )
    )

# ============================================================
# PART 12 — NEUROLENS OWNER CONTROL CENTER
# ============================================================

def get_owner_email():
    return str(get_secret("OWNER_EMAIL", "") or "").strip().lower()


def is_neurolens_owner():
    # Revalidate the active login and read the email from the authoritative
    # account row. A stale session's cached email must never grant Owner access.
    if not require_login():
        return False

    user_id = st.session_state.get("user_id")
    if type(user_id) is not str or not user_id.strip():
        return False

    owner_email = get_owner_email()
    if not owner_email:
        return False

    account = db_fetch_one(
        "SELECT email FROM users WHERE id = ?",
        (user_id,),
    )
    if not isinstance(account, dict):
        return False

    account_email = str(account.get("email", "") or "").strip().lower()
    return bool(account_email and account_email == owner_email)


def owner_safe_count(table_name):
    # Enforce authorization at the data-access boundary, not only in the page.
    if not require_login() or not is_neurolens_owner():
        return 0

    allowed_tables = {
        "users",
        "ai_conversations",
        "ai_messages",
        "challenge_results",
        "research_bookmarks",
        "appointment_requests",
        "audit_logs",
    }

    if table_name not in allowed_tables:
        return 0

    try:
        result = db_fetch_all(
            f"SELECT COUNT(*) AS total FROM {table_name}"
        )

        if result:
            first = result[0]
            if isinstance(first, dict):
                return int(first.get("total", 0) or 0)

        return 0

    except Exception:
        return 0


def owner_recent_records(table_name, limit=10):
    # Enforce authorization at the data-access boundary, not only in the page.
    if not require_login() or not is_neurolens_owner():
        return []

    allowed_queries = {
        "users": """
            SELECT id, email, created_at
            FROM users
            ORDER BY id DESC
            LIMIT ?
        """,
        "appointments": """
            SELECT id, user_id, purpose, preferred_date,
                   preferred_time, contact_method,
                   payment_status, appointment_status, created_at
            FROM appointment_requests
            ORDER BY id DESC
            LIMIT ?
        """,
        "bookmarks": """
            SELECT user_id, title, created_at
            FROM research_bookmarks
            ORDER BY created_at DESC
            LIMIT ?
        """,
        "ai_usage": """
            SELECT conversation_id, role, created_at
            FROM ai_messages
            ORDER BY created_at DESC
            LIMIT ?
        """,
        "audit": """
            SELECT id, user_id, action, created_at
            FROM audit_logs
            ORDER BY id DESC
            LIMIT ?
        """,
    }

    if table_name not in allowed_queries:
        return []

    # SQLite treats a negative LIMIT as "no limit"; reject unsafe bounds.
    if type(limit) is not int or not 1 <= limit <= 100:
        return []

    try:
        return db_fetch_all(allowed_queries[table_name], (limit,)) or []
    except Exception:
        return []


def page_owner_control_center():
    language = ayna_active_language()

    st.title(translate_text("🛡️ NeuroLens Owner Control Center", language))
    st.caption(translate_text("Platform overview, operational monitoring and management", language))

    # Validate the authoritative login/session generation before owner UI.
    if not require_login():
        return

    if not is_neurolens_owner():
        st.error(translate_text("Access denied. Owner permission required.", language))
        return

    st.success(translate_text("Owner access verified.", language))

    st.markdown("### " + translate_text("Platform Overview", language))

    metric_data = [
        ("Registered Users", "users"),
        ("AI Conversations", "ai_conversations"),
        ("AI Messages", "ai_messages"),
        ("Challenge Results", "challenge_results"),
        ("Research Bookmarks", "research_bookmarks"),
        ("Appointment Requests", "appointment_requests"),
        ("Audit Records", "audit_logs"),
    ]

    for start in range(0, len(metric_data), 3):
        cols = st.columns(3)

        for col, item in zip(cols, metric_data[start:start + 3]):
            label, table = item
            with col:
                st.metric(translate_text(label, language), owner_safe_count(table))

    st.divider()

    tab_users, tab_appointments, tab_research, tab_ai, tab_security, tab_staff, tab_roadmap = st.tabs([
        translate_text(label, language) for label in [
            "Users", "Appointments", "Research", "AI Activity",
            "Security", "Staff Management", "Advanced Stage"
        ]
    ])
    with tab_users:
        st.subheader(translate_text("Registered Users", language))

        users = owner_recent_records("users", 30)

        if users:
            st.dataframe(
                pd.DataFrame(users),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info(translate_text("No user records available.", language))

        st.caption(translate_text(
            "This view shows basic account information only. It does not provide access to private journal entries.", language
        ))

    with tab_appointments:
        st.subheader(translate_text("Appointment Requests", language))

        appointments = owner_recent_records("appointments", 50)

        if appointments:
            st.dataframe(
                pd.DataFrame(appointments),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info(translate_text("No appointment requests available.", language))

        st.warning(translate_text(
            "Requests shown here are not automatically confirmed. Payment and appointment status must be verified separately.", language
        ))

    with tab_research:
        st.subheader(translate_text("Research Activity", language))

        bookmarks = owner_recent_records("bookmarks", 30)

        if bookmarks:
            st.dataframe(
                pd.DataFrame(bookmarks),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info(translate_text("No research bookmarks available.", language))

    with tab_ai:
        st.subheader(translate_text("AI Activity Overview", language))

        messages = owner_recent_records("ai_usage", 30)

        if messages:
            st.dataframe(
                pd.DataFrame(messages),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info(translate_text("No AI activity records available.", language))

        st.caption(translate_text(
            "This is operational metadata, not a private conversation viewer. Private Ayna conversations must remain protected.", language
        ))

    with tab_security:
        st.subheader(translate_text("Security and Audit Overview", language))

        st.write(translate_text("Audit records:", language), owner_safe_count("audit_logs"))

        audit_records = owner_recent_records("audit", 30)

        if audit_records:
            st.dataframe(
                pd.DataFrame(audit_records),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info(translate_text("No audit records available.", language))

        st.warning(translate_text(
            "This dashboard does not replace database-level security, Supabase RLS policies, server-side authorization or security audits.", language
        ))

    with tab_staff:
        st.subheader(translate_text("Staff Access Management", language))
        st.caption(translate_text("Only existing user accounts can be assigned a staff role.", language))

        staff_user_id = st.text_input(
            translate_text("Existing NeuroLens user ID", language),
            key="owner_staff_user_id"
        ).strip()
        staff_role = st.selectbox(
            translate_text("Staff role", language),
            list(STAFF_ROLES.keys()),
            key="owner_staff_role"
        )

        if st.button(translate_text("Assign / Update Staff Role", language), key="owner_assign_staff"):
            if create_staff_member(staff_user_id, staff_role):
                st.success(translate_text("Staff role assigned or updated.", language))
                st.rerun()
            else:
                st.error(translate_text("Role could not be assigned. Verify the user ID and try again.", language))

        st.divider()
        st.subheader(translate_text("Current Staff Accounts", language))
        initialize_staff_tables()
        staff_members = db_fetch_all(
            """
            SELECT user_id, role, status, created_at
            FROM staff_members
            ORDER BY id DESC
            """
        ) or []
        if staff_members:
            st.dataframe(pd.DataFrame(staff_members), use_container_width=True, hide_index=True)
            active_ids = [
                str(member.get("user_id"))
                for member in staff_members
                if isinstance(member, dict) and member.get("status") == "active"
            ]
            if active_ids:
                revoke_user_id = st.selectbox(
                    translate_text("Select staff account to deactivate", language),
                    active_ids,
                    key="owner_revoke_staff_id"
                )
                if st.button(translate_text("Deactivate Staff Access", language), key="owner_deactivate_staff"):
                    if deactivate_staff_member(revoke_user_id):
                        st.success(translate_text("Staff access deactivated.", language))
                        st.rerun()
                    else:
                        st.error(translate_text("Staff access could not be deactivated.", language))
        else:
            st.info(translate_text("No staff accounts have been assigned.", language))

        st.divider()
        st.subheader(translate_text("Staff Role Audit History", language))
        staff_role_events = get_staff_role_audit_events(50)
        if staff_role_events:
            st.dataframe(
                pd.DataFrame(staff_role_events),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info(translate_text("No staff role changes recorded yet.", language))
        st.caption(translate_text(
            "Role changes are recorded with the acting owner, affected account, previous and new role/status, and timestamp. Audit events are append-only through normal application SQL; database administrators can still alter the database.", language
        ))

    with tab_roadmap:
        st.subheader(translate_text("Advanced Stage — Preview", language))

        planned_features = [
            "NeuroSocial advanced community and private messaging",
            "Advanced Ayna AI research assistant",
            "Research Workspace and Research Engine Pro",
            "3D Brain and advanced CSTC circuit simulations",
            "EEG and eye-tracking hardware integrations",
            "Advanced Behaviour Decoding",
            "Advanced Photo Studio and face-tracking effects",
            "Staff Workspace and role-based permissions",
            "Advanced privacy and security controls",
            "Advanced analytics and platform monitoring",
        ]

        for feature in planned_features:
            st.markdown(f"- 🔒 {translate_text('Planned:', language)} {translate_text(feature, language)}")

        st.info(translate_text(
            "These features are roadmap previews, not claims that the Advanced Stage is already operational.", language
        ))

    st.divider()

    if st.button(translate_text("Refresh Owner Dashboard", language), use_container_width=True):
        st.rerun()

# ============================================================
# PART 13 — STAFF WORKSPACE & ROLE-BASED ACCESS
# ============================================================

STAFF_ROLES = {
    "Admin": [
        "view_staff",
        "manage_staff",
        "view_tasks",
        "create_tasks",
        "update_tasks",
        "manage_tasks",
        "view_projects",
        "manage_projects",
    ],
    "Researcher": [
        "view_tasks",
        "update_tasks",
        "view_projects",
    ],
    "Moderator": [
        "view_tasks",
        "update_tasks",
    ],
    "Support Staff": [
        "view_tasks",
        "update_tasks",
    ],
}


def initialize_staff_tables():
    # Application account IDs are opaque TEXT tokens, never integer IDs.
    # New databases therefore use TEXT for every user-identity reference.
    # Existing SQLite tables are intentionally not rebuilt here: SQLite's
    # dynamic typing preserves non-numeric legacy account tokens in INTEGER-
    # affinity columns, and a destructive table rebuild needs a separate,
    # verified data migration with backups and foreign-key checks.
    db_execute("""
        CREATE TABLE IF NOT EXISTS staff_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL UNIQUE,
            role TEXT NOT NULL,
            status TEXT DEFAULT 'active',
            created_at TEXT NOT NULL
        )
    """)

    db_execute("""
        CREATE TABLE IF NOT EXISTS staff_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            category TEXT DEFAULT 'General',
            assigned_to TEXT,
            status TEXT DEFAULT 'Pending',
            created_by TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    db_execute("""
        CREATE TABLE IF NOT EXISTS staff_role_audit_events (
            id TEXT PRIMARY KEY,
            actor_user_id TEXT NOT NULL,
            target_user_id TEXT NOT NULL,
            action TEXT NOT NULL,
            previous_role TEXT,
            new_role TEXT,
            previous_status TEXT,
            new_status TEXT,
            created_at TEXT NOT NULL
        )
    """)
    db_execute("""
        CREATE INDEX IF NOT EXISTS idx_staff_role_audit_target_created
        ON staff_role_audit_events(target_user_id, created_at DESC)
    """)
    db_execute("""
        CREATE TRIGGER IF NOT EXISTS trg_staff_role_audit_no_update
        BEFORE UPDATE ON staff_role_audit_events
        BEGIN
            SELECT RAISE(ABORT, 'Staff role audit events are append-only');
        END
    """)
    db_execute("""
        CREATE TRIGGER IF NOT EXISTS trg_staff_role_audit_no_delete
        BEFORE DELETE ON staff_role_audit_events
        BEGIN
            SELECT RAISE(ABORT, 'Staff role audit events are append-only');
        END
    """)

    db_execute("""
        CREATE TABLE IF NOT EXISTS research_projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            status TEXT DEFAULT 'Planning',
            created_by TEXT,
            created_at TEXT NOT NULL
        )
    """)


def get_staff_record(user_id):
    if type(user_id) is not str or not user_id.strip():
        return None

    # Staff-role metadata is still account data: never query it for an
    # unauthenticated or revoked session, even when called as a helper.
    if not require_login():
        return None

    initialize_staff_tables()

    return db_fetch_one(
        """
        SELECT staff_members.user_id, staff_members.role, staff_members.status
        FROM staff_members
        WHERE staff_members.user_id = ?
        AND staff_members.status = 'active'
        """,
        (user_id,)
    )


def get_staff_role(user_id):
    record = get_staff_record(user_id)

    if not record:
        return None

    if isinstance(record, dict):
        role = record.get("role")
        return role if role in STAFF_ROLES else None

    return None


def staff_has_permission(user_id, permission):
    # Require a live authenticated session, not merely a leftover user object.
    # Bind all three session identity fields to prevent stale-session access.
    session_user = st.session_state.get("user")
    if (
        st.session_state.get("authenticated") is not True
        or type(user_id) is not str
        or not user_id.strip()
        or st.session_state.get("user_id") != user_id
        or not isinstance(session_user, dict)
        or session_user.get("id") != user_id
        or type(permission) is not str
        or not permission.strip()
    ):
        return False

    # Revalidate the browser session against authoritative account state.
    # The session's boolean flag alone is not sufficient after revocation.
    if not require_login():
        return False

    role = get_staff_role(user_id)
    if not role:
        return False

    return permission in STAFF_ROLES.get(role, [])


def create_staff_member(user_id, role):
    if (
        type(user_id) is not str
        or not user_id.strip()
        or type(role) is not str
        or role not in STAFF_ROLES
    ):
        return False

    if not require_login() or not is_neurolens_owner():
        return False

    actor_user_id = st.session_state.get("user_id")
    if type(actor_user_id) is not str or not actor_user_id.strip():
        return False

    initialize_staff_tables()
    connection = get_local_db()
    try:
        target = connection.execute(
            "SELECT id FROM users WHERE id = ?",
            (user_id.strip(),),
        ).fetchone()
        if target is None:
            return False

        previous = connection.execute(
            "SELECT role, status FROM staff_members WHERE user_id = ?",
            (user_id.strip(),),
        ).fetchone()
        previous_role = previous[0] if previous is not None else None
        previous_status = previous[1] if previous is not None else None

        if previous is None:
            action = "role_assigned"
        elif previous_status != "active":
            action = "role_reactivated"
        elif previous_role != role:
            action = "role_changed"
        else:
            action = "role_confirmed"

        now = datetime.now().isoformat()
        connection.execute(
            """
            INSERT INTO staff_members
            (user_id, role, status, created_at)
            VALUES (?, ?, 'active', ?)
            ON CONFLICT(user_id)
            DO UPDATE SET role = excluded.role, status = 'active'
            """,
            (user_id.strip(), role, now),
        )
        connection.execute(
            """
            INSERT INTO staff_role_audit_events
            (id, actor_user_id, target_user_id, action,
             previous_role, new_role, previous_status, new_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)
            """,
            (
                secrets.token_hex(16),
                actor_user_id,
                user_id.strip(),
                action,
                previous_role,
                role,
                previous_status,
                now,
            ),
        )
        connection.commit()
        return True
    except sqlite3.Error:
        connection.rollback()
        return False
    finally:
        connection.close()


def deactivate_staff_member(user_id):
    if type(user_id) is not str or not user_id.strip():
        return False
    if not require_login() or not is_neurolens_owner():
        return False

    actor_user_id = st.session_state.get("user_id")
    if type(actor_user_id) is not str or not actor_user_id.strip():
        return False

    initialize_staff_tables()
    connection = get_local_db()
    try:
        previous = connection.execute(
            "SELECT role, status FROM staff_members WHERE user_id = ?",
            (user_id.strip(),),
        ).fetchone()
        if previous is None or previous[1] != "active":
            return False

        now = datetime.now().isoformat()
        connection.execute(
            """
            UPDATE staff_members
            SET status = 'inactive'
            WHERE user_id = ? AND status = 'active'
            """,
            (user_id.strip(),),
        )
        connection.execute(
            """
            INSERT INTO staff_role_audit_events
            (id, actor_user_id, target_user_id, action,
             previous_role, new_role, previous_status, new_status, created_at)
            VALUES (?, ?, ?, 'role_deactivated', ?, ?, 'active', 'inactive', ?)
            """,
            (
                secrets.token_hex(16),
                actor_user_id,
                user_id.strip(),
                previous[0],
                previous[0],
                now,
            ),
        )
        connection.commit()
        return True
    except sqlite3.Error:
        connection.rollback()
        return False
    finally:
        connection.close()


def get_staff_role_audit_events(limit=50):
    if (
        type(limit) is not int
        or limit < 1
        or limit > 100
        or not require_login()
        or not is_neurolens_owner()
    ):
        return []

    initialize_staff_tables()
    return db_fetch_all(
        """
        SELECT id, actor_user_id, target_user_id, action,
               previous_role, new_role, previous_status, new_status, created_at
        FROM staff_role_audit_events
        ORDER BY created_at DESC, id DESC
        LIMIT ?
        """,
        (limit,),
    ) or []


def create_staff_task(title, description, category, assigned_to, created_by):
    if (
        type(title) is not str
        or not title.strip()
        or type(description) is not str
        or type(category) is not str
        or not category.strip()
        or type(assigned_to) is not str
        or not assigned_to.strip()
        or type(created_by) is not str
        or not created_by.strip()
    ):
        return False

    # Bind the claimed creator to the authenticated session to prevent
    # callers from impersonating another staff member with create permission.
    session_user = st.session_state.get("user")
    if not isinstance(session_user, dict) or session_user.get("id") != created_by:
        return False

    # Only an active staff member with the persisted create_tasks permission
    # may create assignments, and the assignee must also be active staff.
    if not staff_has_permission(created_by, "create_tasks"):
        return False
    if not get_staff_record(assigned_to):
        return False

    initialize_staff_tables()
    now = datetime.now().isoformat()

    return db_execute(
        """
        INSERT INTO staff_tasks
        (title, description, category, assigned_to,
         status, created_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'Pending', ?, ?, ?)
        """,
        (
            title.strip(),
            description.strip(),
            category.strip(),
            assigned_to,
            created_by,
            now,
            now,
        )
    )


def get_staff_tasks(user_id, role=None):
    # Scope reads to the authenticated account; callers cannot request
    # another staff member's task list by supplying their identifier.
    session_user = st.session_state.get("user")
    if (
        st.session_state.get("authenticated") is not True
        or type(user_id) is not str
        or not user_id.strip()
        or st.session_state.get("user_id") != user_id
        or not isinstance(session_user, dict)
        or session_user.get("id") != user_id
    ):
        return []

    # Revalidate the login and explicit permission before reading staff-role
    # records or task data. Never trust a role supplied by the caller.
    if not staff_has_permission(user_id, "view_tasks"):
        return []
    trusted_role = get_staff_role(user_id)
    if not trusted_role:
        return []

    initialize_staff_tables()

    if trusted_role == "Admin":
        return db_fetch_all(
            """
            SELECT id, title, description, category, assigned_to,
                   status, created_at, updated_at
            FROM staff_tasks
            ORDER BY id DESC
            """
        ) or []

    return db_fetch_all(
        """
        SELECT id, title, description, category, status,
               created_at, updated_at
        FROM staff_tasks
        WHERE assigned_to = ?
        ORDER BY id DESC
        """,
        (user_id,)
    ) or []


def update_staff_task(task_id, status, user_id, role=None):
    allowed_statuses = [
        "Pending",
        "In Progress",
        "Completed",
        "On Hold",
    ]

    if (
        type(task_id) is not int
        or task_id <= 0
        or type(status) is not str
        or status not in allowed_statuses
        or type(user_id) is not str
        or not user_id.strip()
    ):
        return False

    # Bind task updates to the authenticated account before checking its
    # persisted role, preventing caller-supplied identity impersonation.
    session_user = st.session_state.get("user")
    if not isinstance(session_user, dict) or session_user.get("id") != user_id:
        return False

    # Enforce the persisted update permission, not merely an active role.
    if not staff_has_permission(user_id, "update_tasks"):
        return False

    trusted_role = get_staff_role(user_id)
    if not trusted_role:
        return False

    initialize_staff_tables()

    if trusted_role == "Admin":
        return db_execute(
            """
            UPDATE staff_tasks
            SET status = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, datetime.now().isoformat(), task_id)
        )
    else:
        return db_execute(
            """
            UPDATE staff_tasks
            SET status = ?, updated_at = ?
            WHERE id = ? AND assigned_to = ?
            """,
            (
                status,
                datetime.now().isoformat(),
                task_id,
                user_id,
            )
        )

def get_staff_projects(user_id):
    # Project reads must be bound to the authenticated account and its
    # persisted active staff role, not a caller-supplied role value.
    if type(user_id) is not str or not user_id.strip():
        return None

    session_user = st.session_state.get("user")
    if not isinstance(session_user, dict) or session_user.get("id") != user_id:
        return None

    if not staff_has_permission(user_id, "view_projects"):
        return None

    initialize_staff_tables()
    return db_fetch_all(
        """
        SELECT id, title, description, status, created_at
        FROM research_projects
        ORDER BY id DESC
        """
    ) or []

def delete_staff_task(task_id, user_id):
    if type(task_id) is not int or task_id <= 0:
        return False
    if type(user_id) is not str or not user_id.strip():
        return False

    session_user = st.session_state.get("user")
    if not isinstance(session_user, dict) or session_user.get("id") != user_id:
        return False
    if not staff_has_permission(user_id, "manage_tasks"):
        return False

    initialize_staff_tables()
    return db_execute("DELETE FROM staff_tasks WHERE id = ?", (task_id,))


def create_research_project(title, description, status, created_by):
    allowed_statuses = ["Planning", "Active", "On Hold", "Completed"]
    if (
        type(title) is not str or not title.strip()
        or type(description) is not str
        or type(status) is not str or status not in allowed_statuses
        or type(created_by) is not str or not created_by.strip()
    ):
        return False

    session_user = st.session_state.get("user")
    if not isinstance(session_user, dict) or session_user.get("id") != created_by:
        return False
    if not staff_has_permission(created_by, "manage_projects"):
        return False

    initialize_staff_tables()
    return db_execute(
        """
        INSERT INTO research_projects
        (title, description, status, created_by, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (title.strip(), description.strip(), status, created_by, datetime.now().isoformat())
    )


def update_research_project(project_id, title, description, status, user_id):
    allowed_statuses = ["Planning", "Active", "On Hold", "Completed"]
    if (
        type(project_id) is not int or project_id <= 0
        or type(title) is not str or not title.strip()
        or type(description) is not str
        or type(status) is not str or status not in allowed_statuses
        or type(user_id) is not str or not user_id.strip()
    ):
        return False

    session_user = st.session_state.get("user")
    if not isinstance(session_user, dict) or session_user.get("id") != user_id:
        return False
    if not staff_has_permission(user_id, "manage_projects"):
        return False

    initialize_staff_tables()
    return db_execute(
        """
        UPDATE research_projects
        SET title = ?, description = ?, status = ?
        WHERE id = ?
        """,
        (title.strip(), description.strip(), status, project_id)
    )


def delete_research_project(project_id, user_id):
    if type(project_id) is not int or project_id <= 0:
        return False
    if type(user_id) is not str or not user_id.strip():
        return False

    session_user = st.session_state.get("user")
    if not isinstance(session_user, dict) or session_user.get("id") != user_id:
        return False
    if not staff_has_permission(user_id, "manage_projects"):
        return False

    initialize_staff_tables()
    return db_execute("DELETE FROM research_projects WHERE id = ?", (project_id,))


def get_staff_directory(user_id):
    if type(user_id) is not str or not user_id.strip():
        return []
    session_user = st.session_state.get("user")
    if not isinstance(session_user, dict) or session_user.get("id") != user_id:
        return []
    if not staff_has_permission(user_id, "view_staff"):
        return []

    initialize_staff_tables()
    return db_fetch_all(
        """
        SELECT id, role, status, created_at
        FROM staff_members
        ORDER BY id DESC
        """
    ) or []


def page_staff_workspace():
    language = ayna_active_language()
    st.title(translate_text("👥 NeuroLens Staff Workspace", language))
    st.caption(translate_text("Role-based workspace for platform operations", language))

    # Revalidate account status and session generation before rendering any
    # staff workspace data; a stale browser session must fail closed.
    if not require_login():
        return

    user = st.session_state.get("user")

    if not user:
        st.warning(translate_text("Please login first.", language))
        return

    user_id = user.get("id")

    if not user_id:
        st.error(translate_text("User account ID is unavailable.", language))
        return

    initialize_staff_tables()

    if is_neurolens_owner():
        st.info(
            translate_text("Owner account detected. Staff management access can be configured through the Owner Control Center.", language)
        )

    role = get_staff_role(user_id)

    if not role:
        st.error(
            translate_text("Staff access has not been assigned to this account. Please contact the platform owner.", language)
        )
        return

    st.success(translate_text("Staff role", language) + f": {translate_text(role, language)}")

    permissions = STAFF_ROLES.get(role, [])

    st.markdown("### " + translate_text("Your Permissions", language))

    for permission in permissions:
        st.markdown(f"- ✅ {translate_text(permission.replace('_', ' ').title(), language)}")

    tab_tasks, tab_projects, tab_team = st.tabs([
        translate_text("My Tasks", language),
        translate_text("Research Projects", language),
        translate_text("Team", language)
    ])

    with tab_tasks:
        st.subheader(translate_text("Assigned Tasks", language))

        if staff_has_permission(user_id, "create_tasks"):
            active_staff = db_fetch_all(
                "SELECT user_id FROM staff_members WHERE status = 'active' ORDER BY user_id"
            ) or []
            assignee_ids = [
                item.get("user_id") for item in active_staff
                if isinstance(item, dict) and isinstance(item.get("user_id"), str)
            ]
            if assignee_ids:
                with st.expander(translate_text("Create Staff Task", language)):
                    with st.form("create_staff_task_form"):
                        task_title = st.text_input(translate_text("Task title", language))
                        task_description = st.text_area(translate_text("Task description", language))
                        task_category = st.text_input(translate_text("Task category", language), value="General")
                        task_assignee = st.selectbox(translate_text("Assign to staff account", language), assignee_ids)
                        create_task_clicked = st.form_submit_button(translate_text("Create Task", language))
                    if create_task_clicked:
                        if create_staff_task(
                            task_title, task_description, task_category,
                            task_assignee, user_id
                        ):
                            st.success(translate_text("Task created.", language))
                            st.rerun()
                        else:
                            st.error(translate_text("Task could not be created. Check the details and staff assignment.", language))

        tasks = get_staff_tasks(user_id, role)

        if tasks:
            for task in tasks:
                if not isinstance(task, dict):
                    continue

                # Task fields may be user-supplied. Keep them out of
                # Markdown-capable widget labels and render them as plain text.
                with st.expander(translate_text("Staff task", language)):
                    st.write("**Title:**", task.get("title", "Task"))
                    st.write("**Status:**", task.get("status", "Pending"))
                    st.write("**Description:**", task.get("description", ""))
                    st.write("**Category:**", task.get("category", "General"))

                    current_status = task.get("status", "Pending")

                    statuses = [
                        "Pending",
                        "In Progress",
                        "Completed",
                        "On Hold",
                    ]

                    selected_status = st.selectbox(
                        translate_text("Update status", language),
                        statuses,
                        format_func=lambda item: translate_text(item, language),
                        index=statuses.index(current_status)
                        if current_status in statuses else 0,
                        key=f"staff_task_{task.get('id')}"
                    )

                    if st.button(
                        translate_text("Save Task Status", language),
                        key=f"save_staff_task_{task.get('id')}"
                    ):
                        if staff_has_permission(user_id, "update_tasks"):
                            updated = update_staff_task(
                                task.get("id"),
                                selected_status,
                                user_id,
                                role
                            )
                            if updated:
                                st.success(translate_text("Task status updated.", language))
                                st.rerun()
                            else:
                                st.error(translate_text("Task status could not be updated. Please try again.", language))
                        else:
                            st.error(translate_text("You do not have permission.", language))

                    if staff_has_permission(user_id, "manage_tasks"):
                        if st.button(translate_text("Delete Task", language), key=f"delete_staff_task_{task.get('id')}"):
                            if delete_staff_task(task.get("id"), user_id):
                                st.success(translate_text("Task deleted.", language))
                                st.rerun()
                            else:
                                st.error(translate_text("Task could not be deleted.", language))
        else:
            st.info(translate_text("No tasks assigned yet.", language))

    with tab_projects:
        st.subheader(translate_text("Research Projects", language))

        if staff_has_permission(user_id, "manage_projects"):
            with st.expander(translate_text("Create Research Project", language)):
                with st.form("create_research_project_form"):
                    project_title = st.text_input(translate_text("Project title", language))
                    project_description = st.text_area(translate_text("Project description", language))
                    project_status = st.selectbox(
                        translate_text("Project status", language), ["Planning", "Active", "On Hold", "Completed"],
                        format_func=lambda item: translate_text(item, language)
                    )
                    create_project_clicked = st.form_submit_button(translate_text("Create Project", language))
                if create_project_clicked:
                    if create_research_project(
                        project_title, project_description, project_status, user_id
                    ):
                        st.success(translate_text("Project created.", language))
                        st.rerun()
                    else:
                        st.error(translate_text("Project could not be created. Check the details.", language))

        projects = get_staff_projects(user_id)

        if projects is None:
            st.info(translate_text("Your account does not have project access.", language))
        elif projects:
            st.dataframe(
                pd.DataFrame(projects),
                use_container_width=True,
                hide_index=True
            )
            if staff_has_permission(user_id, "manage_projects"):
                project_by_id = {
                    item.get("id"): item for item in projects
                    if isinstance(item, dict) and type(item.get("id")) is int
                }
                if project_by_id:
                    selected_project_id = st.selectbox(
                        translate_text("Select project to manage", language),
                        list(project_by_id.keys()),
                        format_func=lambda project_id: project_by_id[project_id].get("title", f"Project {project_id}"),
                        key="manage_research_project_id"
                    )
                    selected_project = project_by_id[selected_project_id]
                    with st.form("update_research_project_form"):
                        edited_title = st.text_input(
                            translate_text("Edit project title", language), value=selected_project.get("title", "")
                        )
                        edited_description = st.text_area(
                            translate_text("Edit project description", language),
                            value=selected_project.get("description", "")
                        )
                        project_statuses = ["Planning", "Active", "On Hold", "Completed"]
                        current_project_status = selected_project.get("status", "Planning")
                        edited_status = st.selectbox(
                            translate_text("Edit project status", language),
                            project_statuses,
                            format_func=lambda item: translate_text(item, language),
                            index=project_statuses.index(current_project_status)
                            if current_project_status in project_statuses else 0
                        )
                        update_project_clicked = st.form_submit_button(translate_text("Save Project Changes", language))
                    if update_project_clicked:
                        if update_research_project(
                            selected_project_id, edited_title, edited_description,
                            edited_status, user_id
                        ):
                            st.success(translate_text("Project updated.", language))
                            st.rerun()
                        else:
                            st.error(translate_text("Project could not be updated.", language))
                    if st.button(
                        translate_text("Delete Selected Project", language),
                        key=f"delete_research_project_{selected_project_id}"
                    ):
                        if delete_research_project(selected_project_id, user_id):
                            st.success(translate_text("Project deleted.", language))
                            st.rerun()
                        else:
                            st.error(translate_text("Project could not be deleted.", language))
        else:
            st.info(translate_text("No research projects available.", language))

    with tab_team:
        st.subheader(translate_text("Team Directory", language))

        if "view_staff" in permissions:
            members = get_staff_directory(user_id)
            if members:
                st.dataframe(
                    pd.DataFrame(members),
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info(translate_text("No staff members found.", language))
        else:
            st.info(translate_text("Team directory access is restricted.", language))

    st.divider()

    st.caption(
        translate_text("Staff workspace does not provide access to private journals, healing reflections, passwords or private AI conversations.", language)
    )

# ============================================================
# PART 14 — ADVANCED STAGE EXTENSION REGISTRY
# ============================================================

ADVANCED_STAGE_MODULES = {
    "neurosocial_pro": {
        "name": "NeuroSocial Pro",
        "description": "Advanced community, private messaging and challenges",
        "status": "Planned",
        "enabled": False,
    },
    "behaviour_decoding_pro": {
        "name": "Behaviour Decoding Pro",
        "description": "AI-assisted voice and behaviour reflection",
        "status": "Planned",
        "enabled": False,
    },
    "research_engine_pro": {
        "name": "Research Engine Pro",
        "description": "Advanced literature review and research workspace",
        "status": "Planned",
        "enabled": False,
    },
    "brain_lab_3d": {
        "name": "Advanced Brain Lab",
        "description": "3D brain exploration and advanced CSTC simulations",
        "status": "Planned",
        "enabled": False,
    },
    "hardware_hub": {
        "name": "Neuroscience Hardware Hub",
        "description": "EEG, eye tracking and biosignal integrations",
        "status": "Planned",
        "enabled": False,
    },
    "photo_studio_pro": {
        "name": "Photo Studio Pro",
        "description": "Advanced filters, tracking and sticker tools",
        "status": "Planned",
        "enabled": False,
    },
    "healing_visual_stories": {
        "name": "Healing Visual Stories",
        "description": "AI-assisted visual stories and guided reflection",
        "status": "Planned",
        "enabled": False,
    },
    "advanced_privacy": {
        "name": "Advanced Privacy",
        "description": "Expanded account privacy and security controls",
        "status": "Planned",
        "enabled": False,
    },
}


def initialize_extension_registry():
    db_execute("""
        CREATE TABLE IF NOT EXISTS extension_registry (
            extension_key TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            description TEXT DEFAULT '',
            status TEXT DEFAULT 'Planned',
            enabled INTEGER DEFAULT 0,
            updated_at TEXT NOT NULL
        )
    """)

    db_execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            description TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
    """)

    for key, module in ADVANCED_STAGE_MODULES.items():
        db_execute(
            """
            INSERT OR IGNORE INTO extension_registry
            (extension_key, display_name, description, status,
             enabled, updated_at)
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (
                key,
                module["name"],
                module["description"],
                "Planned",
                datetime.now().isoformat(),
            )
        )


def register_advanced_extension(
    extension_key,
    display_name,
    description,
    status="Planned"
):
    if not re.fullmatch(r"[a-z0-9_]{2,60}", extension_key or ""):
        return False

    allowed_statuses = {
        "Planned",
        "Preview",
        "Available",
        "Disabled",
    }

    if status not in allowed_statuses:
        return False

    initialize_extension_registry()

    db_execute(
        """
        INSERT INTO extension_registry
        (extension_key, display_name, description,
         status, enabled, updated_at)
        VALUES (?, ?, ?, ?, 0, ?)
        ON CONFLICT(extension_key)
        DO UPDATE SET
            display_name = excluded.display_name,
            description = excluded.description,
            status = excluded.status,
            updated_at = excluded.updated_at
        """,
        (
            extension_key,
            display_name,
            description,
            status,
            datetime.now().isoformat(),
        )
    )

    return True


def is_extension_enabled(extension_key):
    initialize_extension_registry()

    record = db_fetch_one(
        """
        SELECT enabled, status
        FROM extension_registry
        WHERE extension_key = ?
        """,
        (extension_key,)
    )

    if not record:
        return False

    if isinstance(record, dict):
        return (
            bool(record.get("enabled"))
            and record.get("status") == "Available"
        )

    return False


def get_extension_registry():
    initialize_extension_registry()

    return db_fetch_all(
        """
        SELECT extension_key, display_name, description,
               status, enabled, updated_at
        FROM extension_registry
        ORDER BY display_name
        """
    ) or []


def record_schema_migration(version, description):
    if not isinstance(version, int) or version < 1:
        return False

    db_execute(
        """
        INSERT OR IGNORE INTO schema_migrations
        (version, description, applied_at)
        VALUES (?, ?, ?)
        """,
        (
            version,
            description,
            datetime.now().isoformat(),
        )
    )

    return True


def get_schema_version():
    try:
        record = db_fetch_one(
            "SELECT MAX(version) AS version FROM schema_migrations"
        )

        if isinstance(record, dict):
            return int(record.get("version") or 0)

    except Exception:
        pass

    return 0


def safe_extension_call(extension_function, *args, **kwargs):
    """
    Optional extension failures must not stop the core app.
    """
    try:
        if not callable(extension_function):
            return None

        return extension_function(*args, **kwargs)

    except Exception as error:
        try:
            st.warning(
                "An optional NeuroLens extension is temporarily unavailable."
            )
            print("NeuroLens extension error:", error)
        except Exception:
            pass

        return None


def page_advanced_stage():
    language = ayna_active_language()
    st.title(translate_text("🚀 NeuroLens Advanced Stage", ayna_active_language()))
    st.caption(translate_text("Future expansion modules and research technology roadmap", language))

    initialize_extension_registry()

    st.info(
        translate_text("Advanced Stage is a planned expansion. The Initial Stage remains separate and independent.", language)
    )

    extensions = get_extension_registry()

    if not extensions:
        st.info(translate_text("No extension modules registered.", language))
        return

    for extension in extensions:
        if not isinstance(extension, dict):
            continue

        with st.container(border=True):
            st.subheader(translate_text(extension.get("display_name", "Extension"), language))
            st.write(translate_text(extension.get("description", ""), language))

            status = extension.get("status", "Planned")

            if status == "Available":
                st.success(translate_text("Available", language))
            elif status == "Preview":
                st.info(translate_text("Preview", language))
            else:
                st.caption(f"{translate_text('Status:', language)} {translate_text(status, language)}")

            st.caption(
                translate_text("Extension key:", language)
                + " "
                + str(extension.get("extension_key", ""))
            )

    st.divider()

    st.subheader(translate_text("Architecture Principles", language))

    principles = [
        "Keep Initial Stage independent and stable.",
        "Add Advanced features through separate modules.",
        "Use feature flags before enabling new functionality.",
        "Use backward-compatible database migrations.",
        "Isolate optional module errors.",
        "Never expose private user data to unauthorized roles.",
        "Test extensions before production activation.",
    ]

    for principle in principles:
        st.markdown(f"- ✅ {translate_text(principle, language)}")

    st.caption(
        f"{translate_text('Current database migration version:', language)} {get_schema_version()}"
    )

# ============================================================
# PART 15 — FINAL NAVIGATION, PAGE ROUTER & APP STARTUP
# Replace the OLD sidebar, router and footer section with this.
# ============================================================

def page_rise_collective_preview():
    """Consent-first preview of the future NeuroLens recovery alumni community."""
    language = ayna_active_language()
    st.title(translate_text("🌱 NeuroLens Rise Collective", language))
    st.caption(translate_text("From Recovery to Possibility.", language))

    st.info(
        translate_text(
            "This is a concept preview, not an active recovery service or peer-support programme. No recovery status, health history or personal story is collected on this page.",
            language,
        )
    )

    st.markdown(
        translate_text(
            "A voluntary community concept for people who choose to celebrate their next chapter, build skills, explore career opportunities and encourage one another.",
            language,
        )
    )

    st.subheader(translate_text("A new journey, on your terms", language))
    journey_areas = [
        (
            "My New Journey",
            "A private space to reflect on personal goals and milestones.",
        ),
        (
            "Recovery Stories",
            "Share a story only when you choose; public visibility is never the default.",
        ),
        (
            "Career Restart",
            "Explore learning pathways, CV support and professional development.",
        ),
        (
            "Peer Mentorship",
            "A future trained-peer programme with clear boundaries and referral routes.",
        ),
        (
            "Skills & Learning",
            "Build practical skills through learning activities and community projects.",
        ),
        (
            "Community Projects",
            "Join voluntary projects that support learning, inclusion and positive change.",
        ),
    ]

    for title, description in journey_areas:
        with st.container(border=True):
            st.markdown("**" + translate_text(title, language) + "**")
            st.write(translate_text(description, language))

    st.divider()
    st.subheader(translate_text("Optional recognition badges", language))
    st.caption(
        translate_text(
            "Badge names are design concepts. No badge is issued or verified by this preview.",
            language,
        )
    )
    for badge_name, description in [
        ("NeuroLens Recovery Graduate", "For completion of an approved recovery programme."),
        ("NeuroLens Resilience", "For a milestone the participant chooses to recognise."),
        ("NeuroLens New Beginnings", "For celebrating a new personal or career chapter."),
        ("NeuroLens Recovery Advocate", "For an approved advocacy contribution with appropriate training."),
    ]:
        st.markdown(
            f"- **{translate_text(badge_name, language)}** — "
            f"{translate_text(description, language)}"
        )

    st.warning(
        translate_text(
            "Privacy principle: recovery-related identity and badges remain private by default. Public display requires a separate, informed opt-in. Peer mentors do not replace licensed clinicians, and this community must never be presented as emergency or clinical care.",
            language,
        )
    )

    st.subheader(translate_text("Future development requirements", language))
    for requirement in [
        "Voluntary participation and user-controlled visibility.",
        "Clear moderation, safeguarding and reporting processes.",
        "Peer mentor training, supervision and referral boundaries.",
        "Accessible skills, education and career pathways.",
        "Separate clinical care records from community profiles.",
    ]:
        st.markdown("- " + translate_text(requirement, language))


def page_currency_revenue_dashboard():
    """Owner-only entry point for the demo revenue dashboard."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.revenue_dashboard import render_revenue_dashboard
    render_revenue_dashboard(st, pd)


def page_research_data_analytics():
    """Owner-only entry point for governed research data analytics."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_data_analytics import render_research_data_analytics
    render_research_data_analytics(st)






def page_neurotechnology_lab():
    """Owner-only preview of neurotechnology and digital health innovation."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.neurotechnology_lab import render_neurotechnology_lab
    render_neurotechnology_lab(st)


def page_digital_health_interoperability():
    """Owner-only preview of standards-based digital health interoperability."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.digital_health_interoperability import render_interoperability_hub
    render_interoperability_hub(st)

def page_neurodata_governance():
    """Owner-only preview of governed NeuroData standards and analytics."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.neurodata_governance import render_neurodata_hub
    render_neurodata_hub(st)


def page_research_quality_reproducibility():
    """Owner-only preview of research quality and reproducibility workflows."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_quality_reproducibility import render_research_quality
    render_research_quality(st)


def page_research_transparency_integrity():
    """Owner-only preview of research transparency and scientific integrity."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_transparency_integrity import render_research_transparency
    render_research_transparency(st)


def page_open_science_repository():
    """Owner-only preview of open-science and governed repository workflows."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.open_science_repository import render_open_science_repository
    render_open_science_repository(st)


def page_research_funding_monitor():
    """Owner-only preview of research milestone and grant performance monitoring."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_funding_monitor import render_research_funding_monitor
    render_research_funding_monitor(st)

def page_research_team_workspace():
    """Owner-only preview of international research team coordination."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_team_workspace import render_research_team_workspace
    render_research_team_workspace(st)


def page_innovation_incubator():
    """Owner-only preview of global research innovation incubation."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.innovation_incubator import render_innovation_incubator
    render_innovation_incubator(st)


def page_career_accelerator():
    """Owner-only preview of global research mentorship and career development."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.career_accelerator import render_career_accelerator
    render_career_accelerator(st)


def page_learning_academy():
    """Owner-only preview of the global research learning academy."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.learning_academy import render_learning_academy
    render_learning_academy(st)


def page_research_events():
    """Owner-only preview of global research events."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_events import render_research_events
    render_research_events(st)


def page_international_partnerships():
    """Owner-only preview of international institutional partnerships."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.international_partnerships import render_partnership_hub
    render_partnership_hub(st)


def page_funding_discovery():
    """Owner-only preview of international grant discovery."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.funding_discovery import render_funding_discovery
    render_funding_discovery(st)


def page_grant_management():
    """Owner-only preview of grant and funding management."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.grant_management import render_grant_management
    render_grant_management(st)


def page_research_impact():
    """Owner-only preview of research impact and scientific outcomes."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_impact import render_research_impact
    render_research_impact(st)


def page_publication_authorship_studio():
    """Owner-only preview of manuscript and authorship management."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.publication_authorship import render_publication_studio
    render_publication_studio(st)


def page_research_project_governance():
    """Owner-only preview of international research project governance."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_project_governance import render_project_governance
    render_project_governance(st)


def page_researcher_roles_permissions():
    """Owner-only preview of researcher identity, roles and permissions."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.researcher_roles_permissions import render_researcher_roles
    render_researcher_roles(st)


def page_participant_privacy_retention():
    """Owner-only preview of participant privacy and retention governance."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.participant_privacy_retention import render_privacy_retention
    render_privacy_retention(st)


def page_research_ethics_consent():
    """Owner-only preview of research ethics and participant consent governance."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_ethics_consent import render_ethics_consent
    render_ethics_consent(st)


def page_research_data_access_governance():
    """Owner-only preview of research dataset access governance."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_data_access_governance import render_access_governance
    render_access_governance(st)


def page_assessment_protocol_builder():
    """Owner-only entry point for cognitive assessment protocol design."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.assessment_protocol_builder import render_assessment_protocol_builder
    render_assessment_protocol_builder(st)


def page_learning_intelligence_integration():
    """Owner-only entry point for learning and cognitive-performance integration."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.learning_intelligence_integration import render_learning_intelligence_integration
    render_learning_intelligence_integration(st)


def page_attention_memory_engine():
    """Owner-only entry point for attention, memory and executive-function preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.attention_memory_engine import render_attention_memory_engine
    render_attention_memory_engine(st)


def page_emotion_stress_engine():
    """Owner-only entry point for emotion and stress research preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.emotion_stress_engine import render_emotion_stress_engine
    render_emotion_stress_engine(st)


def page_neuroplasticity_engine():
    """Owner-only entry point for neuroplasticity and learning preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.neuroplasticity_engine import render_neuroplasticity_engine
    render_neuroplasticity_engine(st)


def page_consciousness_framework():
    """Owner-only entry point for consciousness research framework preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.consciousness_framework import render_consciousness_framework
    render_consciousness_framework(st)


def page_advanced_brain_research():
    """Owner-only entry point for advanced brain and behaviour research preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.advanced_brain_research import render_advanced_brain_research
    render_advanced_brain_research(st)


def page_cognitive_intelligence():
    """Owner-only entry point for cognitive and behavioural intelligence preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.cognitive_intelligence import render_cognitive_intelligence
    render_cognitive_intelligence(st)


def page_knowledge_intelligence():
    """Owner-only entry point for scientific knowledge intelligence preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.knowledge_intelligence import render_knowledge_intelligence
    render_knowledge_intelligence(st)


def page_research_workspace():
    """Owner-only entry point for research workspace and publication preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_workspace import render_research_workspace
    render_research_workspace(st)


def page_research_collaboration():
    """Owner-only entry point for international research collaboration preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.research_collaboration import render_research_collaboration
    render_research_collaboration(st)


def page_global_specialist_directory():
    """Render the consent-first global specialist directory preview."""
    if not require_login():
        return
    from modules.global_specialist_directory import render_specialist_directory
    render_specialist_directory(st)


def page_professional_credentials():
    """Owner-only entry point for credential review workflow preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.professional_credentials import render_credential_management
    render_credential_management(st)


def page_country_payout_rules():
    """Owner-only entry point for country payout rules preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.country_payout_rules import render_country_payout_rules
    render_country_payout_rules(st)


def page_professional_payouts():
    """Owner-only entry point for the global professional payout preview."""
    if not require_login():
        return
    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return
    from modules.professional_payouts import render_professional_payout_dashboard
    render_professional_payout_dashboard(st, pd)


def page_professional_world_preview():
    """Preview the planned professional network without collecting credentials."""
    language = ayna_active_language()
    st.title(translate_text("👩‍⚕️ Professional World", language))
    st.caption(
        translate_text(
            "A global professional network for learning, consultation and responsible collaboration.",
            language,
        )
    )
    st.info(
        translate_text(
            "Development preview only. This page does not register professionals, collect identity documents, verify licences, accept payments or create patient relationships.",
            language,
        )
    )

    st.subheader(translate_text("Professional categories", language))
    categories = [
        ("Addiction Medicine Specialists", "Clinical assessment and evidence-based addiction care."),
        ("Psychiatrists", "Mental health assessment and medical treatment within licensed scope."),
        ("Clinical Psychologists", "Psychological assessment and therapy within professional scope."),
        ("Neuroscientists & Researchers", "Research, education and scientific collaboration."),
        ("Psychotherapists & Counsellors", "Therapeutic and counselling services within local regulations."),
        ("Recovery Support Professionals", "Structured non-clinical recovery support and referral."),
    ]
    for category, description in categories:
        with st.container(border=True):
            st.markdown("**" + translate_text(category, language) + "**")
            st.write(translate_text(description, language))

    st.divider()
    st.subheader(translate_text("Professional verification pathway", language))
    verification_steps = [
        "Professional creates a profile and selects their professional category.",
        "Identity and qualification documents are submitted through a secure, access-controlled process.",
        "The relevant licensing or registration authority is checked where applicable.",
        "Scope of practice, country and document validity are reviewed by an authorised verifier.",
        "Profile is marked Verified only after checks pass; otherwise it remains Pending or Not Verified.",
        "Renewal dates, complaints, suspensions and audit history are managed through a documented process.",
    ]
    for index, step in enumerate(verification_steps, start=1):
        st.markdown(f"{index}. {translate_text(step, language)}")

    st.warning(
        translate_text(
            "A self-declared profile is not a verified professional. Verification requirements differ by country and profession. NeuroLens must not imply that it grants a licence or replaces a regulator.",
            language,
        )
    )

    st.divider()
    st.subheader(translate_text("Draft fee and commission calculator", language))
    st.caption(
        translate_text(
            "Illustrative figures only. Nothing is charged or saved. Subscription and consultation are separate transactions; do not apply two commissions to the same payment.",
            language,
        )
    )
    consultation_fee = st.number_input(
        translate_text("Example consultation price (PKR)", language),
        min_value=0,
        max_value=10000000,
        value=5000,
        step=500,
        key="professional_preview_consultation_fee",
    )
    consultation_share = st.slider(
        translate_text("Draft platform share of consultation", language),
        min_value=0,
        max_value=50,
        value=20,
        step=1,
        key="professional_preview_consultation_share",
    )
    subscription_fee = st.number_input(
        translate_text("Example monthly professional subscription (PKR)", language),
        min_value=0,
        max_value=10000000,
        value=1000,
        step=100,
        key="professional_preview_subscription_fee",
    )
    subscription_share = st.slider(
        translate_text("Draft platform share of subscription", language),
        min_value=0,
        max_value=100,
        value=50,
        step=1,
        key="professional_preview_subscription_share",
    )

    platform_consultation = round(consultation_fee * consultation_share / 100, 2)
    professional_consultation = round(consultation_fee - platform_consultation, 2)
    platform_subscription = round(subscription_fee * subscription_share / 100, 2)
    professional_subscription = round(subscription_fee - platform_subscription, 2)

    col1, col2 = st.columns(2)
    with col1:
        st.metric(
            translate_text("Platform share — consultation", language),
            f"PKR {platform_consultation:,.2f}",
        )
        st.metric(
            translate_text("Professional receives — consultation", language),
            f"PKR {professional_consultation:,.2f}",
        )
    with col2:
        st.metric(
            translate_text("Platform share — subscription", language),
            f"PKR {platform_subscription:,.2f}",
        )
        st.metric(
            translate_text("Professional receives — subscription", language),
            f"PKR {professional_subscription:,.2f}",
        )

    st.caption(
        translate_text(
            "The 50% subscription share and 20% consultation share are draft scenarios based on earlier planning, not approved commercial terms. Taxes, payment-provider fees, refunds, chargebacks and local law are not included.",
            language,
        )
    )

    st.subheader(translate_text("Before launch", language))
    launch_requirements = [
        "Publish the professional agreement, subscription price and commission schedule before registration.",
        "Show payout timing, taxes, payment-provider fees, refund rules and chargeback handling.",
        "Obtain jurisdiction-specific legal and regulatory review for each service category.",
        "Use secure credential storage, least-privilege access and verification audit logs.",
        "Keep patient care records separate from professional directory and research data.",
        "Do not make payment or research participation a condition of receiving care.",
        "Keep the creator/owner account separate from professional customer subscriptions.",
    ]
    for requirement in launch_requirements:
        st.markdown("- " + translate_text(requirement, language))

    st.error(
        translate_text(
            "No live sign-up or payment is enabled in this preview. Professional verification and payment processing require a separately tested backend and authorised reviewers.",
            language,
        )
    )


def page_staging_feature_status():
    language = ayna_active_language()
    st.title(translate_text("NeuroLens — Staging Feature Status", ayna_active_language()))
    st.caption(translate_text("Source-level audit only. These labels do not mean a feature has passed live testing.", language))

    st.warning(
        translate_text(
            "This is a development preview. Do not enter real personal, health, journal, payment, or account information. Staging credentials and a separate test database must be configured before live testing.",
            language,
        )
    )

    rows = [
        ("Welcome / creator branding", "Code present", "Page function exists; staging runtime not yet verified."),
        ("Account login and registration", "Legacy implementation present", "Uses the existing app account schema; new Phase 1 auth is not connected."),
        ("Cognitive Neuroscience Lab", "Code present", "Page function exists; experiments and device behavior need staging tests."),
        ("Cognitive Challenges", "Code present", "Page function exists; scores are not brain-activity measurements."),
        ("CSTC Circuit Learning", "Code present", "Page function exists; scientific content needs review."),
        ("Explore Brain", "Code present", "Page function exists; runtime not yet verified."),
        ("Personal Healing / Private Journal", "Security review required", "Hardened Phase 1 PIN module is not integrated; do not use for real private content."),
        ("Research Library", "Code present", "Page function exists; external API and source coverage need tests."),
        ("Personal eBook", "Code present", "Page function exists; runtime not yet verified."),
        ("Photo Studio", "Code present", "Page function exists; camera/device behavior needs tests."),
        ("Progress Dashboard", "Code present", "Page function exists; data correctness and account isolation need tests."),
        ("Ayna AI", "Code present", "Page function exists; Gemini key and bilingual behavior need tests."),
        ("Private Ask Ayna", "Staging UI and encrypted storage integrated", "Requires authenticated login and unlocked Private Journal vault; AI replies use the configured Gemini service. Full hosted privacy review remains pending."),
        ("Appointments", "Code present", "Page function exists; booking/payment flow is not verified."),
        ("Owner Control Center / Staff Workspace", "Access review required", "Role checks and private-data boundaries need security testing."),
        ("NeuroSocial PostgreSQL staging integration", "Staging-gated; disabled by default", "A dedicated PostgreSQL runtime and navigation route exist. Hosted staging credentials, migrations, and account identity links are still required; no SQLite fallback is used."),
        ("Professional World", "Preview only", "Professional categories, verification workflow and draft commission calculator are UI concepts; no credential collection, verification or payment processing is enabled."),
        ("Brain Journey / Brain Puzzle / Settings / other mapped pages", "Not implemented in app.py", "No matching page function was found in the current app source."),
        ("Phase 1 auth, storage and private-lock modules", "Isolated foundation", "Unit-tested modules are not yet safely integrated with the legacy account/database schema."),
    ]

    st.subheader(translate_text("Feature audit", language))
    for feature, status, detail in rows:
        with st.container(border=True):
            st.markdown(f"**{translate_text(feature, language)}**")
            st.write(translate_text(status, language))
            st.caption(translate_text(detail, language))

    st.divider()
    st.subheader(translate_text("Release gates", language))
    st.markdown(
        "\n".join(
            "- " + translate_text(item, language)
            for item in (
                "Separate staging secrets and test database: pending",
                "App startup and page-by-page runtime testing: pending",
                "Account isolation, private-data and role-access tests: pending",
                "Backup/restore and migration validation: pending",
                "Owner approval before production release: required",
            )
        )
    )


NEUROLENS_NAVIGATION = [
    # Only pages with a matching implementation are exposed in this build.
    "Welcome",
    "Staging Feature Status",
    "Account",
    "NeuroSocial",
    "NeuroLens Rise Collective",
    "Professional World",
    "Currency & Revenue",
    "Professional Payouts",
    "Country Payout Rules",
    "Professional Verification",
    "Global Specialist Network",
    "International Research Collaboration",
    "Global Research Workspace",
    "Research Data Access & Governance Hub",
    "International Research Ethics & Consent",
    "Participant Privacy & Data Retention",
    "Global Researcher Identity, Roles & Permissions",
    "International Research Project Governance",
    "Global Research Publication & Authorship Studio",
    "Global Research Impact & Scientific Outcomes",
    "Global Research Funding & Grant Management",
    "International Grant Discovery & Funding Marketplace",
    "International Research Partnerships Hub",
    "Global Research Events & Conferences Network",
    "Global Research Training & Education Academy",
    "Global Research Mentorship & Career Accelerator",
    "Global Research Innovation & Startup Incubator",
    "Neurotechnology & Digital Health Innovation Lab",
    "Global Digital Health Interoperability Hub",
    "Global NeuroData Standards, Privacy & Secure Analytics",
    "Global Research Quality, Reproducibility & Evidence Validation",
    "Global Research Transparency, Peer Review & Scientific Integrity Hub",
    "Global Research Data Sharing, Open Science & Repository Hub",
    "Global Research Collaboration Projects & Team Workspace",
    "Global Research Monitoring, Milestones & Project Performance": ("page_research_funding_monitor",),
    "Knowledge & Scientific Intelligence",
    "Cognitive & Behavioural Intelligence",
    "Advanced Brain & Behaviour Research",
    "Consciousness & Awareness Research",
    "Neuroplasticity & Learning Engine",
    "Emotion, Stress & Behaviour Regulation",
    "Lab",
    "Cognitive Challenges",
    "CSTC Circuit Learning",
    "Explore Brain",
    "Personal Healing",
    "Private Journal",
    "Research Library",
    "Personal eBook",
    "Photo Studio",
    "Progress Dashboard",
    "Ayna AI",
    "Private Ask Ayna",
    "Appointments",
    "Owner Control Center",
    "Staff Workspace",
    "Advanced Stage",
]


NEUROLENS_PAGE_FUNCTIONS = {
    "Welcome": ("page_welcome",),
    "Staging Feature Status": ("page_staging_feature_status",),
    "Account": ("page_account",),
    "Lab": ("page_lab",),
    "Cognitive Challenges": ("page_cognitive_challenges",),
    "CSTC Circuit Learning": ("page_cstc_learning",),
    "Explore Brain": ("page_brain_explorer", "page_explore_brain"),
    "Brain Journey": ("page_brain_journey",),
    "Brain Puzzle": ("page_brain_puzzle",),
    "Personal Healing": ("page_personal_healing",),
    "Private Journal": ("page_private_journal",),
    "Research Library": ("page_research_library",),
    "Research Book": ("page_research_book",),
    "Personal eBook": ("page_personal_ebook",),
    "Photo Studio": ("page_photo_studio",),
    "Progress Dashboard": ("page_progress_dashboard", "page_progress"),
    "My Progress": ("page_progress_dashboard", "page_progress"),
    "Ayna AI": ("page_ayna_ai", "page_ask_ayna"),
    "Ask Ayna": ("page_ayna_ai", "page_ask_ayna"),
    "Private Ask Ayna": ("page_private_ask_ayna",),
    "AI Mood & Behaviour": ("page_mood_behaviour",),
    "NeuroSocial": ("page_neurosocial",),
    "NeuroLens Rise Collective": ("page_rise_collective_preview",),
    "Professional World": ("page_professional_world_preview",),
    "Currency & Revenue": ("page_currency_revenue_dashboard",),
    "Professional Payouts": ("page_professional_payouts",),
    "Country Payout Rules": ("page_country_payout_rules",),
    "Professional Verification": ("page_professional_credentials",),
    "Global Specialist Network": ("page_global_specialist_directory",),
    "International Research Collaboration": ("page_research_collaboration",),
    "Global Research Workspace": ("page_research_workspace",),
    "Knowledge & Scientific Intelligence": ("page_knowledge_intelligence",),
    "Cognitive & Behavioural Intelligence": ("page_cognitive_intelligence",),
    "Advanced Brain & Behaviour Research": ("page_advanced_brain_research",),
    "Consciousness & Awareness Research": ("page_consciousness_framework",),
    "Neuroplasticity & Learning Engine": ("page_neuroplasticity_engine",),
    "Emotion, Stress & Behaviour Regulation": ("page_emotion_stress_engine",),
    "Attention, Memory & Executive Function": ("page_attention_memory_engine",),
    "Learning, Intelligence & Cognitive Performance": ("page_learning_intelligence_integration",),
    "Cognitive Assessment & Research Protocol Builder": ("page_assessment_protocol_builder",),
    "Research Data & Analytics Engine": ("page_research_data_analytics",),
    "Research Data Access & Governance Hub": ("page_research_data_access_governance",),
    "International Research Ethics & Consent": ("page_research_ethics_consent",),
    "Participant Privacy & Data Retention": ("page_participant_privacy_retention",),
    "Global Researcher Identity, Roles & Permissions": ("page_researcher_roles_permissions",),
    "International Research Project Governance": ("page_research_project_governance",),
    "Global Research Publication & Authorship Studio": ("page_publication_authorship_studio",),
    "Global Research Impact & Scientific Outcomes": ("page_research_impact",),
    "Global Research Funding & Grant Management": ("page_grant_management",),
    "International Grant Discovery & Funding Marketplace": ("page_funding_discovery",),
    "International Research Partnerships Hub": ("page_international_partnerships",),
    "Global Research Events & Conferences Network": ("page_research_events",),
    "Global Research Training & Education Academy": ("page_learning_academy",),
    "Global Research Mentorship & Career Accelerator": ("page_career_accelerator",),
    "Global Research Innovation & Startup Incubator": ("page_innovation_incubator",),
    "Neurotechnology & Digital Health Innovation Lab": ("page_neurotechnology_lab",),
    "Global Digital Health Interoperability Hub": ("page_digital_health_interoperability",),
    "Global NeuroData Standards, Privacy & Secure Analytics": ("page_neurodata_governance",),
    "Global Research Quality, Reproducibility & Evidence Validation": ("page_research_quality_reproducibility",),
    "Global Research Transparency, Peer Review & Scientific Integrity Hub": ("page_research_transparency_integrity",),
    "Global Research Data Sharing, Open Science & Repository Hub": ("page_open_science_repository",),
    "Global Research Collaboration Projects & Team Workspace": ("page_research_team_workspace",),
    "Behaviour Decoding Forum": ("page_forum",),
    "Eye Tracking": ("page_eye_tracking",),
    "EEG / Biosignal Lab": ("page_eeg_lab",),
    "Brain Exercises": ("page_brain_exercises",),
    "Appointments": ("page_appointments",),
    "Payment Demo": ("page_payment_demo",),
    "Owner Control Center": ("page_owner_control_center",),
    "Staff Workspace": ("page_staff_workspace",),
    "Advanced Stage": ("page_advanced_stage",),
    "System Health": ("page_system_health",),
    "Settings": ("page_settings",),
}


def neurolens_find_page_function(page_name):
    candidates = NEUROLENS_PAGE_FUNCTIONS.get(page_name, ())

    for function_name in candidates:
        function = globals().get(function_name)

        if callable(function):
            return function

    return None


def neurolens_initialize_modules():
    """
    Initialize available modules without allowing an optional
    module failure to stop the main application.
    """

    initializers = [
        "initialize_database",
        "initialize_appointment_table",
        "initialize_staff_tables",
        "initialize_extension_registry",
    ]

    for initializer_name in initializers:
        initializer = globals().get(initializer_name)

        if callable(initializer):
            try:
                initializer()
            except Exception:
                # Startup diagnostics must never leak exception text, which
                # may contain database paths, credentials, or private data.
                print(
                    f"NeuroLens initialization warning "
                    f"({initializer_name}): initialization failed."
                )


def neurolens_render_sidebar():
    with st.sidebar:

        logo_path = globals().get("LOGO_PATH")

        if logo_path and os.path.exists(str(logo_path)):
            st.image(str(logo_path), use_container_width=True)
        else:
            app_logo = globals().get("APP_LOGO")

            if app_logo and os.path.exists(str(app_logo)):
                st.image(str(app_logo), use_container_width=True)

        app_name = globals().get("APP_NAME", "NEUROLENS")
        creator = globals().get("CREATOR", "Ayna Jaffri")

        st.markdown(
            f"""
            <div style="text-align:center;padding:5px 8px 12px;">
                <h2>{html.escape(str(app_name))}</h2>
                <div>{html.escape(str(creator))}</div>
                <small>{html.escape(translate_text(TAGLINE, ayna_active_language()))}</small>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.divider()

        # Resolve language settings only from the authenticated server-side
        # account context. Guest selection remains session-local.
        language_user_id = None
        if st.session_state.get("authenticated") is True:
            if require_login():
                candidate_user_id = st.session_state.get("user_id")
                if type(candidate_user_id) is str and candidate_user_id.strip():
                    language_user_id = candidate_user_id

        if language_user_id:
            saved_language = get_language_preference(
                language_user_id, get_local_db
            )
            language_widget_key = (
                f"neurolens_language_{language_user_id}"
            )
        else:
            saved_language = "English"
            language_widget_key = "neurolens_language_guest"

        if language_widget_key not in st.session_state:
            st.session_state[language_widget_key] = saved_language

        selected_language = st.selectbox(
            translate_text("Language preference / Zubaan", saved_language),
            options=SUPPORTED_LANGUAGES,
            key=language_widget_key,
            help=translate_text("Choose Roman English or English. Signed-in preferences are saved to your account.", saved_language),
        )

        if language_user_id and selected_language != saved_language:
            if not save_language_preference(
                language_user_id, selected_language, get_local_db
            ):
                st.warning(
                    translate_text("Language preference could not be saved. Please try again.", selected_language)
                )
            else:
                st.caption(
                translate_text(
                    "Language preference saved to your account.",
                    selected_language,
                )
            )
        elif not language_user_id:
            st.caption(
                translate_text(
                    "Guest language choice lasts for this session.",
                    selected_language,
                )
            )

        st.caption(
            translate_text("Scientific terms may remain in English to preserve accuracy.", selected_language)
        )
        st.divider()

        current_page = st.session_state.get("page", "Welcome")

        if current_page not in NEUROLENS_NAVIGATION:
            current_page = "Welcome"
            st.session_state.page = current_page

        selected_page = st.radio(
            translate_text("Navigate NeuroLens", selected_language),
            NEUROLENS_NAVIGATION,
            index=NEUROLENS_NAVIGATION.index(current_page),
            key="neurolens_main_navigation",
            format_func=lambda page: translate_text(page, selected_language),
        )

        if selected_page != current_page:
            st.session_state.page = selected_page
            st.rerun()

        st.divider()

        st.caption(
            translate_text("Initial Stage and Advanced Stage are kept as separate feature areas.", selected_language)
        )


def neurolens_render_current_page():
    # Revalidate any existing login before dispatching to any page. This
    # catches password-change revocation and account deactivation even on
    # pages whose content is otherwise available to guests.
    if st.session_state.get("authenticated") is True:
        if not require_login():
            return

    page_name = st.session_state.get("page", "Welcome")

    page_function = neurolens_find_page_function(page_name)

    if not callable(page_function):
        st.warning(
            f"The page '{page_name}' is not available in this build yet."
        )
        st.info(
            "Check that its module code has been added before opening it."
        )
        return

    try:
        page_function()

    except Exception:
        # Never expose raw exception text: database paths, SQL details,
        # provider responses, or other internal data may be included.
        st.error(
            f"The '{page_name}' page encountered an error."
        )

        st.caption(
            "The error has been isolated to this page. "
            "Other pages may still be available. "
            "Please try again later."
        )

        safe_error_message = "Page execution failed."
        st.session_state["last_error"] = safe_error_message

        try:
            if "health_log" in st.session_state:
                st.session_state.health_log.append({
                    "time": datetime.now().strftime("%H:%M:%S"),
                    "kind": "ERROR",
                    "feature": page_name,
                    "message": safe_error_message,
                })
        except Exception:
            pass


def page_neurosocial():
    """Staging-only PostgreSQL NeuroSocial entry point; disabled by default."""
    from modules.postgres_neurosocial_runtime import render_staging_neurosocial

    render_staging_neurosocial(
        st=st,
        current_user_fn=current_user,
        authenticated=st.session_state.get("authenticated") is True,
    )


def run_neurolens():
    if "page" not in st.session_state:
        st.session_state.page = "Welcome"

    neurolens_initialize_modules()

    render_header_function = globals().get("render_header")

    if callable(render_header_function):
        try:
            render_header_function()
        except Exception:
            pass

    neurolens_render_sidebar()

    neurolens_render_current_page()

    st.divider()

    app_name = globals().get("APP_NAME", "NEUROLENS")
    creator = globals().get("CREATOR", "Ayna Jaffri")

    st.markdown(
        f"""
        <div style="text-align:center;opacity:0.65;font-size:13px;">
            {html.escape(str(app_name))} · {html.escape(translate_text(TAGLINE, ayna_active_language()))}
            <br>
            Created by {html.escape(str(creator))}
        </div>
        """,
        unsafe_allow_html=True,
    )


# This must be the ONLY final app startup block.
if __name__ == "__main__":
    run_neurolens()

