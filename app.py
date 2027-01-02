import os
import re
import io
import json
import time
import base64
import hashlib
import hmac
import secrets
import random
import sqlite3
from datetime import datetime, date, timedelta
from pathlib import Path
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

import streamlit as st
import streamlit.components.v1 as components
import pandas as pd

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

try:
    from scipy import stats as scipy_stats
except ImportError:
    scipy_stats = None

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
supabase_error = None

if create_client and SUPABASE_URL and SUPABASE_KEY:
    try:
        supabase = create_client(
            SUPABASE_URL,
            SUPABASE_KEY
        )
    except Exception as exc:
        supabase_error = str(exc)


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

    /* Keep wide research outputs inside the available mobile viewport. */
    [data-testid="stDataFrame"],
    [data-testid="stTable"] {
        max-width: 100%;
    }

    @media (max-width: 640px) {
        .neuro-title {
            font-size: clamp(27px, 8vw, 38px);
            letter-spacing: 1px;
            overflow-wrap: anywhere;
        }

        .neuro-subtitle {
            font-size: 14px;
        }

        .neuro-card,
        .neuro-hero {
            padding: 14px;
            border-radius: 15px;
        }

        div.stButton > button {
            width: 100%;
            min-height: 44px;
            white-space: normal;
        }

        [data-testid="stDataFrame"],
        [data-testid="stTable"] {
            overflow-x: auto;
        }
    }

    @media (prefers-reduced-motion: reduce) {
        *,
        *::before,
        *::after {
            animation-duration: 0.01ms !important;
            animation-iteration-count: 1 !important;
            scroll-behavior: auto !important;
        }
    }
    </style>
    """,
    unsafe_allow_html=True
)


# ============================================================
# BRAND HEADER
# ============================================================

def render_brand_header():
    left, right = st.columns([1, 5])

    with left:
        st.image(APP_LOGO, width=105)

    with right:
        st.markdown(
            f'<div class="neuro-title">{APP_NAME}</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            f'<div class="neuro-subtitle">{TAGLINE}</div>',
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
    try:
        salt = bytes.fromhex(salt_hex)
        _, actual = hash_secret(value, salt)

        return hmac.compare_digest(
            actual,
            expected_hex
        )
    except Exception:
        return False


def clear_private_session():
    st.session_state.private_unlocked = False
    st.session_state.private_last_activity = None
    st.session_state.pop("private_session_user_id", None)

    # Remove the in-memory encryption key whenever the private session
    # ends or times out; do not leave decrypted-access material in state.
    if "private_master_key" in st.session_state:
        del st.session_state["private_master_key"]

    # Clear PIN and recovery-code widget values whenever the vault locks.
    for key in (
        "journal_new_pin",
        "journal_confirm_pin",
        "journal_unlock_pin",
        "journal_recovery_code",
        "journal_recovery_new_pin",
    ):
        st.session_state.pop(key, None)


def private_session_active(timeout_minutes=10):
    # Bind every unlocked vault session to the account that unlocked it.
    # A different login in the same browser session must never inherit it.
    active_user_id = st.session_state.get("user_id")
    vault_user_id = st.session_state.get("private_session_user_id")
    if (
        not st.session_state.get("authenticated")
        or not active_user_id
        or not vault_user_id
        or active_user_id != vault_user_id
    ):
        clear_private_session()
        return False

    last = st.session_state.private_last_activity

    if not st.session_state.private_unlocked or not last:
        return False

    elapsed = (
        datetime.now() - last
    ).total_seconds()
    if elapsed > timeout_minutes * 60:
        clear_private_session()
        return False

    st.session_state.private_last_activity = datetime.now()
    return True
# ============================================================
# NEUROLENS — DATABASE FOUNDATION
# ============================================================

DB_PATH = APP_DIR / "neurolens_data.db"


def get_local_db():
    connection = sqlite3.connect(
        str(DB_PATH),
        check_same_thread=False
    )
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
        active INTEGER NOT NULL DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS user_settings (
        user_id TEXT PRIMARY KEY,
        language TEXT DEFAULT 'English',
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS world_preferences (
        user_id TEXT PRIMARY KEY,
        profile_visibility TEXT NOT NULL DEFAULT 'Private',
        social_discoverable INTEGER NOT NULL DEFAULT 0,
        professional_discoverable INTEGER NOT NULL DEFAULT 0,
        healing_private INTEGER NOT NULL DEFAULT 1,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS world_connection_requests (
        id TEXT PRIMARY KEY,
        requester_id TEXT NOT NULL,
        recipient_id TEXT NOT NULL,
        world TEXT NOT NULL CHECK(world IN ('social', 'professional')),
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK(status IN ('pending', 'accepted', 'declined', 'cancelled')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(requester_id) REFERENCES users(id),
        FOREIGN KEY(recipient_id) REFERENCES users(id),
        CHECK(requester_id != recipient_id)
    );

    CREATE UNIQUE INDEX IF NOT EXISTS idx_world_pending_connection_unique
    ON world_connection_requests(requester_id, recipient_id, world)
    WHERE status = 'pending';

    CREATE INDEX IF NOT EXISTS idx_world_connection_incoming
    ON world_connection_requests(recipient_id, status, created_at);

    CREATE INDEX IF NOT EXISTS idx_world_connection_outgoing
    ON world_connection_requests(requester_id, status, created_at);

    CREATE TABLE IF NOT EXISTS world_direct_messages (
        id TEXT PRIMARY KEY,
        world TEXT NOT NULL CHECK(world IN ('social', 'professional')),
        sender_id TEXT NOT NULL,
        recipient_id TEXT NOT NULL,
        message_text TEXT NOT NULL CHECK(length(message_text) BETWEEN 1 AND 2000),
        created_at TEXT NOT NULL,
        FOREIGN KEY(sender_id) REFERENCES users(id),
        FOREIGN KEY(recipient_id) REFERENCES users(id),
        CHECK(sender_id != recipient_id)
    );

    CREATE INDEX IF NOT EXISTS idx_world_messages_pair
    ON world_direct_messages(world, sender_id, recipient_id, created_at);

    CREATE TABLE IF NOT EXISTS world_message_reads (
        message_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        read_at TEXT NOT NULL,
        PRIMARY KEY(message_id, user_id),
        FOREIGN KEY(message_id) REFERENCES world_direct_messages(id),
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS world_member_blocks (
        id TEXT PRIMARY KEY,
        blocker_id TEXT NOT NULL,
        blocked_id TEXT NOT NULL,
        world TEXT NOT NULL CHECK(world IN ('social', 'professional')),
        created_at TEXT NOT NULL,
        FOREIGN KEY(blocker_id) REFERENCES users(id),
        FOREIGN KEY(blocked_id) REFERENCES users(id),
        CHECK(blocker_id != blocked_id),
        UNIQUE(blocker_id, blocked_id, world)
    );

    CREATE TABLE IF NOT EXISTS world_message_reports (
        id TEXT PRIMARY KEY,
        message_id TEXT NOT NULL,
        reporter_id TEXT NOT NULL,
        reason TEXT NOT NULL CHECK(length(reason) BETWEEN 3 AND 500),
        status TEXT NOT NULL DEFAULT 'submitted'
            CHECK(status IN ('submitted', 'reviewed', 'closed')),
        created_at TEXT NOT NULL,
        FOREIGN KEY(message_id) REFERENCES world_direct_messages(id),
        FOREIGN KEY(reporter_id) REFERENCES users(id),
        UNIQUE(message_id, reporter_id)
    );

    CREATE INDEX IF NOT EXISTS idx_world_unread_messages
    ON world_direct_messages(recipient_id, world, created_at);

    CREATE TABLE IF NOT EXISTS professional_collaboration_invites (
        id TEXT PRIMARY KEY,
        inviter_id TEXT NOT NULL,
        invitee_id TEXT NOT NULL,
        project_title TEXT NOT NULL CHECK(length(project_title) BETWEEN 3 AND 120),
        project_summary TEXT NOT NULL DEFAULT '' CHECK(length(project_summary) <= 1000),
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK(status IN ('pending', 'accepted', 'declined', 'cancelled')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(inviter_id) REFERENCES users(id),
        FOREIGN KEY(invitee_id) REFERENCES users(id),
        CHECK(inviter_id != invitee_id)
    );

    CREATE UNIQUE INDEX IF NOT EXISTS idx_professional_invite_pending
    ON professional_collaboration_invites(inviter_id, invitee_id, project_title)
    WHERE status = 'pending';

    CREATE INDEX IF NOT EXISTS idx_professional_invite_inbox
    ON professional_collaboration_invites(invitee_id, status, created_at);

    CREATE TABLE IF NOT EXISTS professional_team_agreements (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        created_by TEXT NOT NULL,
        title TEXT NOT NULL CHECK(length(title) BETWEEN 3 AND 140),
        scope TEXT NOT NULL CHECK(length(scope) BETWEEN 10 AND 3000),
        responsibilities TEXT NOT NULL CHECK(length(responsibilities) BETWEEN 10 AND 3000),
        deliverables TEXT NOT NULL DEFAULT '' CHECK(length(deliverables) <= 3000),
        funding_terms TEXT NOT NULL DEFAULT '' CHECK(length(funding_terms) <= 2000),
        authorship_terms TEXT NOT NULL DEFAULT '' CHECK(length(authorship_terms) <= 2000),
        target_date TEXT,
        status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft', 'open', 'closed')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(created_by) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS professional_team_agreement_consents (
        agreement_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        decision TEXT NOT NULL CHECK(decision IN ('accepted', 'declined')),
        note TEXT NOT NULL DEFAULT '' CHECK(length(note) <= 1000),
        decided_at TEXT NOT NULL,
        PRIMARY KEY(agreement_id, user_id),
        FOREIGN KEY(agreement_id) REFERENCES professional_team_agreements(id),
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS professional_team_agreement_version_consents (
        agreement_id TEXT NOT NULL,
        version_number INTEGER NOT NULL CHECK(version_number >= 1),
        user_id TEXT NOT NULL,
        decision TEXT NOT NULL CHECK(decision IN ('accepted', 'declined')),
        note TEXT NOT NULL DEFAULT '' CHECK(length(note) <= 1000),
        decided_at TEXT NOT NULL,
        PRIMARY KEY(agreement_id, version_number, user_id),
        FOREIGN KEY(agreement_id) REFERENCES professional_team_agreements(id),
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_agreement_version_consents
    ON professional_team_agreement_version_consents(agreement_id, version_number, decided_at);

    CREATE TABLE IF NOT EXISTS professional_team_agreement_lifecycle (
        agreement_id TEXT PRIMARY KEY,
        review_date TEXT,
        renewal_date TEXT,
        lifecycle_status TEXT NOT NULL DEFAULT 'active'
            CHECK(lifecycle_status IN ('active', 'under_review', 'renewal_due', 'closed')),
        updated_by TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(agreement_id) REFERENCES professional_team_agreements(id),
        FOREIGN KEY(updated_by) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS professional_team_agreement_amendments (
        id TEXT PRIMARY KEY,
        agreement_id TEXT NOT NULL,
        version_number INTEGER NOT NULL CHECK(version_number >= 2),
        change_summary TEXT NOT NULL CHECK(length(change_summary) BETWEEN 5 AND 1000),
        title TEXT NOT NULL,
        scope TEXT NOT NULL,
        responsibilities TEXT NOT NULL,
        deliverables TEXT NOT NULL DEFAULT '',
        funding_terms TEXT NOT NULL DEFAULT '',
        authorship_terms TEXT NOT NULL DEFAULT '',
        target_date TEXT,
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(agreement_id, version_number),
        FOREIGN KEY(agreement_id) REFERENCES professional_team_agreements(id),
        FOREIGN KEY(created_by) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_team_agreement_amendments
    ON professional_team_agreement_amendments(agreement_id, version_number DESC);

    CREATE TABLE IF NOT EXISTS grant_proposal_drafts (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 160),
        funder TEXT NOT NULL DEFAULT '',
        deadline TEXT NOT NULL DEFAULT '',
        currency TEXT NOT NULL DEFAULT '',
        proposal_markdown TEXT NOT NULL,
        workpackages_json TEXT NOT NULL DEFAULT '[]',
        budget_json TEXT NOT NULL DEFAULT '[]',
        checklist_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_grant_drafts_owner
    ON grant_proposal_drafts(user_id, updated_at);

    CREATE TABLE IF NOT EXISTS global_funding_calls (
        id TEXT PRIMARY KEY,
        owner_id TEXT NOT NULL,
        funder TEXT NOT NULL CHECK(length(funder) BETWEEN 2 AND 160),
        title TEXT NOT NULL CHECK(length(title) BETWEEN 5 AND 160),
        country TEXT NOT NULL CHECK(length(country) BETWEEN 2 AND 80),
        award TEXT NOT NULL CHECK(length(award) BETWEEN 2 AND 120),
        eligibility TEXT NOT NULL CHECK(length(eligibility) BETWEEN 10 AND 1500),
        deadline TEXT NOT NULL,
        source_url TEXT NOT NULL,
        description TEXT NOT NULL CHECK(length(description) BETWEEN 20 AND 3000),
        status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'closed')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(owner_id) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_global_funding_deadline
    ON global_funding_calls(status, deadline);

    CREATE TABLE IF NOT EXISTS global_funding_bookmarks (
        user_id TEXT NOT NULL,
        call_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY(user_id, call_id),
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(call_id) REFERENCES global_funding_calls(id)
    );

    CREATE TABLE IF NOT EXISTS global_research_opportunities (
        id TEXT PRIMARY KEY,
        owner_id TEXT NOT NULL,
        title TEXT NOT NULL CHECK(length(title) BETWEEN 5 AND 160),
        opportunity_type TEXT NOT NULL CHECK(opportunity_type IN ('Research collaboration', 'Research assistant / volunteer', 'Paid research role', 'Mentorship', 'Funding / grant', 'Data or methods support', 'Other')),
        country TEXT NOT NULL CHECK(length(country) BETWEEN 2 AND 80),
        remote_allowed INTEGER NOT NULL DEFAULT 1 CHECK(remote_allowed IN (0, 1)),
        description TEXT NOT NULL CHECK(length(description) BETWEEN 20 AND 3000),
        deadline TEXT,
        status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'closed')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(owner_id) REFERENCES users(id)
    );

    CREATE INDEX IF NOT EXISTS idx_global_opportunities_status
    ON global_research_opportunities(status, created_at);

    CREATE TABLE IF NOT EXISTS global_research_opportunity_applications (
        id TEXT PRIMARY KEY,
        opportunity_id TEXT NOT NULL,
        applicant_id TEXT NOT NULL,
        message TEXT NOT NULL CHECK(length(message) BETWEEN 10 AND 1500),
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'declined', 'withdrawn')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(opportunity_id, applicant_id),
        FOREIGN KEY(opportunity_id) REFERENCES global_research_opportunities(id),
        FOREIGN KEY(applicant_id) REFERENCES users(id)
    );

    CREATE INDEX IF NOT EXISTS idx_global_opportunity_applications
    ON global_research_opportunity_applications(opportunity_id, status, created_at);

    CREATE TABLE IF NOT EXISTS professional_partner_verification_requests (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        evidence_type TEXT NOT NULL CHECK(evidence_type IN ('Official staff directory', 'Institutional email domain', 'Public institutional profile', 'Other public evidence')),
        organisation_url TEXT NOT NULL CHECK(length(organisation_url) BETWEEN 8 AND 500),
        evidence_url TEXT NOT NULL CHECK(length(evidence_url) BETWEEN 8 AND 500),
        applicant_note TEXT NOT NULL DEFAULT '' CHECK(length(applicant_note) <= 1500),
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'needs_info', 'verified', 'not_verified')),
        reviewer_note TEXT NOT NULL DEFAULT '' CHECK(length(reviewer_note) <= 1500),
        reviewed_by TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(reviewed_by) REFERENCES users(id)
    );

    CREATE INDEX IF NOT EXISTS idx_partner_verification_status
    ON professional_partner_verification_requests(status, created_at);

    CREATE TABLE IF NOT EXISTS professional_partner_profiles (
        user_id TEXT PRIMARY KEY,
        organisation_name TEXT NOT NULL CHECK(length(organisation_name) BETWEEN 2 AND 160),
        country TEXT NOT NULL CHECK(length(country) BETWEEN 2 AND 80),
        organisation_type TEXT NOT NULL CHECK(organisation_type IN ('University', 'Research institute', 'Hospital or health service', 'Non-profit or NGO', 'Industry', 'Independent researcher', 'Other')),
        professional_role TEXT NOT NULL CHECK(length(professional_role) BETWEEN 2 AND 100),
        public_listing INTEGER NOT NULL DEFAULT 0 CHECK(public_listing IN (0, 1)),
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS professional_project_teams (
        id TEXT PRIMARY KEY,
        source_invite_id TEXT NOT NULL UNIQUE,
        owner_id TEXT NOT NULL,
        title TEXT NOT NULL,
        summary TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'archived')),
        created_at TEXT NOT NULL,
        FOREIGN KEY(source_invite_id) REFERENCES professional_collaboration_invites(id),
        FOREIGN KEY(owner_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS professional_project_team_members (
        team_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        member_role TEXT NOT NULL DEFAULT 'contributor'
            CHECK(member_role IN ('owner', 'lead', 'contributor', 'observer')),
        joined_at TEXT NOT NULL,
        PRIMARY KEY(team_id, user_id),
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE INDEX IF NOT EXISTS idx_professional_team_members_user
    ON professional_project_team_members(user_id, joined_at);

    CREATE TABLE IF NOT EXISTS professional_project_tasks (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        title TEXT NOT NULL CHECK(length(title) BETWEEN 3 AND 160),
        description TEXT NOT NULL DEFAULT '' CHECK(length(description) <= 1500),
        assigned_to TEXT,
        due_date TEXT,
        status TEXT NOT NULL DEFAULT 'not_started'
            CHECK(status IN ('not_started', 'in_progress', 'blocked', 'completed')),
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(assigned_to) REFERENCES users(id),
        FOREIGN KEY(created_by) REFERENCES users(id)
    );

    CREATE INDEX IF NOT EXISTS idx_professional_project_tasks_team
    ON professional_project_tasks(team_id, status, created_at);

    CREATE TABLE IF NOT EXISTS professional_team_partner_organisations (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        organisation_name TEXT NOT NULL CHECK(length(organisation_name) BETWEEN 2 AND 160),
        country TEXT NOT NULL CHECK(length(country) BETWEEN 2 AND 80),
        organisation_type TEXT NOT NULL CHECK(length(organisation_type) BETWEEN 2 AND 80),
        collaboration_scope TEXT NOT NULL CHECK(length(collaboration_scope) BETWEEN 1 AND 1500),
        coordinator_role TEXT NOT NULL DEFAULT '',
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(created_by) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_team_partner_orgs
    ON professional_team_partner_organisations(team_id, created_at);

    CREATE TABLE IF NOT EXISTS professional_team_milestones (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        title TEXT NOT NULL CHECK(length(title) BETWEEN 3 AND 160),
        description TEXT NOT NULL DEFAULT '',
        due_date TEXT,
        status TEXT NOT NULL DEFAULT 'planned'
            CHECK(status IN ('planned', 'in_progress', 'at_risk', 'completed')),
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(created_by) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_team_milestones
    ON professional_team_milestones(team_id, status, due_date);

    CREATE TABLE IF NOT EXISTS professional_team_risk_register (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        item_type TEXT NOT NULL CHECK(item_type IN ('risk', 'dependency')),
        title TEXT NOT NULL CHECK(length(title) BETWEEN 3 AND 160),
        description TEXT NOT NULL CHECK(length(description) BETWEEN 5 AND 1800),
        severity TEXT NOT NULL DEFAULT 'medium'
            CHECK(severity IN ('low', 'medium', 'high', 'critical')),
        mitigation_plan TEXT NOT NULL DEFAULT '' CHECK(length(mitigation_plan) <= 1800),
        linked_deliverable_id TEXT,
        responsible_member_id TEXT,
        due_date TEXT,
        status TEXT NOT NULL DEFAULT 'open'
            CHECK(status IN ('open', 'monitoring', 'mitigated', 'resolved')),
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(linked_deliverable_id) REFERENCES professional_team_deliverables(id),
        FOREIGN KEY(responsible_member_id) REFERENCES users(id),
        FOREIGN KEY(created_by) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_team_risk_register
    ON professional_team_risk_register(team_id, status, severity, due_date);

    CREATE TABLE IF NOT EXISTS professional_team_governance_items (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        category TEXT NOT NULL CHECK(category IN ('Ethics review', 'Protocol and preregistration', 'Participant information and consent', 'Data protection and access', 'Data sharing and transfer', 'Safety monitoring', 'Institutional permissions', 'Dissemination and authorship')),
        title TEXT NOT NULL CHECK(length(title) BETWEEN 3 AND 160),
        status TEXT NOT NULL DEFAULT 'not_started'
            CHECK(status IN ('not_started', 'in_progress', 'awaiting_review', 'complete', 'not_applicable')),
        responsible_member_id TEXT,
        due_date TEXT,
        non_sensitive_note TEXT NOT NULL DEFAULT '',
        updated_by TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(responsible_member_id) REFERENCES users(id),
        FOREIGN KEY(updated_by) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_team_governance_items
    ON professional_team_governance_items(team_id, status, due_date);

    CREATE TABLE IF NOT EXISTS professional_team_data_access_requests (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        requester_id TEXT NOT NULL,
        resource_label TEXT NOT NULL CHECK(length(resource_label) BETWEEN 3 AND 160),
        purpose TEXT NOT NULL CHECK(length(purpose) BETWEEN 5 AND 1200),
        access_scope TEXT NOT NULL CHECK(access_scope IN ('View metadata only', 'View de-identified data', 'Edit project documentation', 'Other limited access')),
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'declined', 'revoked')),
        reviewer_id TEXT,
        reviewer_note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(requester_id) REFERENCES users(id),
        FOREIGN KEY(reviewer_id) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_team_data_access_requests
    ON professional_team_data_access_requests(team_id, status, created_at);

    CREATE TABLE IF NOT EXISTS professional_team_data_transfer_register (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        partner_org_id TEXT,
        requester_id TEXT NOT NULL,
        resource_label TEXT NOT NULL CHECK(length(resource_label) BETWEEN 3 AND 160),
        transfer_purpose TEXT NOT NULL CHECK(length(transfer_purpose) BETWEEN 5 AND 1200),
        source_country TEXT NOT NULL CHECK(length(source_country) BETWEEN 2 AND 80),
        destination_country TEXT NOT NULL CHECK(length(destination_country) BETWEEN 2 AND 80),
        agreement_reference TEXT NOT NULL DEFAULT '' CHECK(length(agreement_reference) <= 160),
        planned_date TEXT,
        status TEXT NOT NULL DEFAULT 'pending_review'
            CHECK(status IN ('pending_review', 'approved', 'completed', 'declined', 'cancelled')),
        reviewer_id TEXT,
        review_note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(partner_org_id) REFERENCES professional_team_partner_organisations(id),
        FOREIGN KEY(requester_id) REFERENCES users(id),
        FOREIGN KEY(reviewer_id) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_team_data_transfer_register
    ON professional_team_data_transfer_register(team_id, status, planned_date);

    CREATE TABLE IF NOT EXISTS professional_team_deliverables (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        partner_org_id TEXT,
        title TEXT NOT NULL CHECK(length(title) BETWEEN 3 AND 160),
        description TEXT NOT NULL DEFAULT '',
        assigned_to TEXT,
        due_date TEXT,
        status TEXT NOT NULL DEFAULT 'not_started'
            CHECK(status IN ('not_started', 'in_progress', 'blocked', 'completed')),
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(partner_org_id) REFERENCES professional_team_partner_organisations(id),
        FOREIGN KEY(assigned_to) REFERENCES users(id),
        FOREIGN KEY(created_by) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_team_deliverables
    ON professional_team_deliverables(team_id, status, due_date);

    CREATE TABLE IF NOT EXISTS professional_project_updates (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        task_id TEXT,
        author_id TEXT NOT NULL,
        entry_type TEXT NOT NULL DEFAULT 'progress'
            CHECK(entry_type IN ('progress', 'contribution', 'decision', 'risk')),
        body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 2000),
        created_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(task_id) REFERENCES professional_project_tasks(id),
        FOREIGN KEY(author_id) REFERENCES users(id)
    );

    CREATE INDEX IF NOT EXISTS idx_professional_project_updates_team
    ON professional_project_updates(team_id, created_at);

    CREATE TABLE IF NOT EXISTS professional_team_knowledge_outputs (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        output_type TEXT NOT NULL CHECK(output_type IN ('manuscript','publication','preprint','dataset','protocol','poster','software','report','other')),
        title TEXT NOT NULL CHECK(length(title) BETWEEN 3 AND 200),
        description TEXT NOT NULL DEFAULT '' CHECK(length(description) <= 2000),
        status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned','in_progress','submitted','accepted','published','archived')),
        external_url TEXT NOT NULL DEFAULT '',
        doi TEXT NOT NULL DEFAULT '',
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(created_by) REFERENCES users(id)
    );
    CREATE INDEX IF NOT EXISTS idx_professional_team_knowledge_outputs
    ON professional_team_knowledge_outputs(team_id, status, output_type);

    CREATE TABLE IF NOT EXISTS professional_team_output_reviews (
        id TEXT PRIMARY KEY,
        output_id TEXT NOT NULL,
        team_id TEXT NOT NULL,
        requested_by TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','needs_info','verified','not_verified')),
        reviewer_note TEXT NOT NULL DEFAULT '' CHECK(length(reviewer_note) <= 1500),
        reviewed_by TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(output_id) REFERENCES professional_team_knowledge_outputs(id),
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(requested_by) REFERENCES users(id),
        FOREIGN KEY(reviewed_by) REFERENCES users(id)
    );
    CREATE UNIQUE INDEX IF NOT EXISTS idx_output_review_pending
    ON professional_team_output_reviews(output_id) WHERE status IN ('pending','needs_info');

    CREATE TABLE IF NOT EXISTS professional_project_discovery (
        team_id TEXT PRIMARY KEY,
        enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0, 1)),
        updated_by TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(updated_by) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS professional_project_join_requests (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        requester_id TEXT NOT NULL,
        message TEXT NOT NULL DEFAULT '' CHECK(length(message) <= 1000),
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK(status IN ('pending', 'accepted', 'declined', 'cancelled')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(team_id) REFERENCES professional_project_teams(id),
        FOREIGN KEY(requester_id) REFERENCES users(id)
    );

    CREATE INDEX IF NOT EXISTS idx_project_join_requests_team
    ON professional_project_join_requests(team_id, status, created_at);

    CREATE UNIQUE INDEX IF NOT EXISTS idx_project_join_requests_pending
    ON professional_project_join_requests(team_id, requester_id)
    WHERE status = 'pending';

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
    """)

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
    except sqlite3.Error as exc:
        st.error(f"Database operation failed: {exc}")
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
    identifier = identifier.strip().lower()

    user = db_fetch_one(
        """
        SELECT * FROM users
        WHERE lower(username) = ?
           OR lower(email) = ?
        """,
        (identifier, identifier)
    )

    if not user:
        return None

    if not user["active"]:
        return None

    valid = verify_secret(
        password,
        user["password_salt"],
        user["password_hash"]
    )

    if not valid:
        return None

    return {
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "display_name": user["display_name"],
        "role": user["role"]
    }


# ============================================================
# CURRENT USER ACCESS
# ============================================================

def current_user():
    if not st.session_state.authenticated:
        return None

    return {
        "id": st.session_state.user_id,
        **(st.session_state.user or {})
    }


def clear_account_scoped_session_data():
    """Remove transient personal drafts before another account uses this session."""
    for key in (
        "ai_messages",
        "health_log",
        "ai_requests",
        "private_ayna_messages",
        "neurosocial_drafts",
        "forum_notes",
        "ayna_chat_messages",
        "rga_appraisals",
        "rmb_draft",
        "rmb_evidence_records",
        "rmb_evidence_base",
        "mb_evidence_traceability",
        "daw_manuscript_results_summary",
        "daw_results_preview",
        "mb_stat_result_type",
        "mb_stat_test",
        "mb_stat_estimate",
        "mb_stat_ci",
        "mb_stat_p",
        "mb_stat_effect_size",
        "mb_stat_missing_data",
        "mb_stat_deviations",
        "mb_reporting_guideline",
        "mb_guideline_checked",
        "mb_table_title",
        "mb_table_headers",
        "mb_table_rows",
        "mb_figure_legends",
        "mb_reference_entries",
        "mb_crossref_metadata",
        "mb_pubmed_metadata",
        "mb_reference_import_pending",
        "mb_pubmed_pmid",
        "mb_crossref_doi",
        "mb_in_text_identifiers",
        "rpw_plan",
        "healing_checkins",
        "healing_reflections",
        "latest_self_reflection",
        "ayna_conversation_id",
        "healing_prompt_answer",
        "mood_behaviour_summary",
        "mood_behaviour_context",
        "research_summary_text",
        "memory_sequence",
        "memory_started",
        "memory_submitted",
        "attention_grid",
        "attention_target",
        "pattern_task",
        "stroop_word",
        "stroop_ink",
        "challenge_results",
        "pfr_records",
        "aesm_events",
        "rme_milestones",
        "rme_indicators",
        "rdkt_activities",
        "rgfp_workpackages",
        "rgfp_budget",
        "rrg_report_draft",
    ):
        st.session_state.pop(key, None)

    clear_private_session()


def require_login():
    authenticated = bool(st.session_state.get("authenticated", False))
    user = st.session_state.get("user")
    user_id = st.session_state.get("user_id")

    # A valid session must carry one consistent authenticated identity.
    if (
        not authenticated
        or not isinstance(user, dict)
        or not user_id
        or user.get("id") != user_id
    ):
        clear_account_scoped_session_data()
        st.session_state.authenticated = False
        st.session_state.user = None
        st.session_state.user_id = None
        st.session_state.pop("account_login_password", None)
        st.warning("Your session is invalid or expired. Please login again.")
        return False

    return True


def user_data_query(table):
    allowed_tables = {
        "challenge_results",
        "journal_entries",
        "research_bookmarks",
        "appointment_requests"
    }

    if table not in allowed_tables:
        raise ValueError("Table is not permitted.")

    if not require_login():
        return []

    user_id = st.session_state.user_id

    # Keep the selected columns fixed; never interpolate caller-provided SQL.
    return db_fetch_all(
        f"""
        SELECT *
        FROM {table}
        WHERE user_id = ?
        ORDER BY created_at DESC
        """,
        (user_id,)
    )


# ============================================================
# ACCOUNT LOGIN / SIGNUP PAGE
# ============================================================

def page_account():
    if st.session_state.get("authenticated") and not require_login():
        return

    render_brand_header()

    st.title("Your NeuroLens Account")

    if st.session_state.authenticated:
        user = current_user()

        st.success(
            f"Welcome, {user['display_name']}!"
        )

        st.write(f"Username: {user['username']}")
        st.write(f"Email: {user['email']}")
        st.write(f"Account role: {user['role']}")

        st.divider()
        st.subheader("Profile identity")
        st.caption(
            "Update the display name shown inside your NeuroLens account. "
            "Your login username and email remain unchanged."
        )
        with st.form("neurolens_profile_identity_form"):
            updated_display_name = st.text_input(
                "Display name",
                value=user.get("display_name", ""),
                max_chars=80,
            ).strip()
            save_profile = st.form_submit_button("Save profile name")

        if save_profile:
            if len(updated_display_name) < 2:
                st.error("Display name must contain at least 2 characters.")
            else:
                changed = db_execute(
                    "UPDATE users SET display_name = ? WHERE id = ?",
                    (updated_display_name, st.session_state.user_id),
                )
                if changed:
                    st.session_state.user["display_name"] = updated_display_name
                    create_audit_log(
                        st.session_state.user_id,
                        "profile_display_name_updated",
                    )
                    st.success("Your profile name has been updated.")
                    st.rerun()

        if st.button("Logout", use_container_width=True):
            create_audit_log(
                st.session_state.user_id,
                "logout"
            )

            clear_account_scoped_session_data()

            st.session_state.authenticated = False
            st.session_state.user = None
            st.session_state.user_id = None
            st.session_state.pop("account_login_password", None)

            st.rerun()

        return

    login_tab, signup_tab = st.tabs([
        "Login",
        "Create Account"
    ])

    with login_tab:
        st.subheader("Login to NeuroLens")

        identifier = st.text_input(
            "Username or email",
            key="account_login_identifier"
        )

        password = st.text_input(
            "Password",
            type="password",
            key="account_login_password"
        )

        if st.button(
            "Login",
            key="account_login_button",
            use_container_width=True
        ):
            user = authenticate_user(
                identifier,
                password
            )

            if user:
                # Start with a clean transient workspace when an account signs in.
                clear_account_scoped_session_data()
                st.session_state.authenticated = True
                st.session_state.user = user
                st.session_state.user_id = user["id"]
                # Do not retain the plaintext password in Streamlit session state.
                st.session_state.pop("account_login_password", None)

                create_audit_log(
                    user["id"],
                    "login"
                )

                st.success("Login successful.")
                st.rerun()
            else:
                st.error(
                    "Login failed. Check your details."
                )

    with signup_tab:
        st.subheader("Create your account")

        display_name = st.text_input(
            "Display name",
            key="signup_display_name"
        )

        username = st.text_input(
            "Username",
            key="signup_username"
        )

        email = st.text_input(
            "Email address",
            key="signup_email"
        )

        new_password = st.text_input(
            "Password",
            type="password",
            key="signup_password"
        )

        confirm_password = st.text_input(
            "Confirm password",
            type="password",
            key="signup_confirm_password"
        )

        st.caption(
            "Use at least 10 characters with uppercase, "
            "lowercase and a number."
        )

        if st.button(
            "Create Account",
            key="signup_button",
            use_container_width=True
        ):
            if new_password != confirm_password:
                st.error("Passwords do not match.")

            else:
                success, message = register_user(
                    username,
                    email,
                    new_password,
                    display_name
                )

                if success:
                    st.success(message)
                    st.info(
                        "You can now login using your username "
                        "or email."
                    )
                else:
                    st.error(message)


# ============================================================
# USER-SPECIFIC ACTIVITY STORAGE
# ============================================================

def save_challenge_result(
    challenge_type,
    score,
    details=None
):
    if not require_login():
        return False

    return db_execute(
        """
        INSERT INTO challenge_results (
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
            secrets.token_hex(16),
            st.session_state.user_id,
            challenge_type,
            float(score),
            json.dumps(details or {}),
            datetime.now().isoformat()
        )
    )


def save_research_bookmark(title, article_url=""):
    if not require_login():
        return False, "Please login to save publications."

    title = str(title or "").strip()
    article_url = str(article_url or "").strip()

    if not title:
        return False, "Publication title is missing."

    if article_url and not re.fullmatch(
        r"https?://[^\s]+",
        article_url,
        flags=re.IGNORECASE
    ):
        return False, "Publication link is invalid."

    user_id = st.session_state.user_id

    if article_url:
        duplicate = db_fetch_one(
            """
            SELECT id FROM research_bookmarks
            WHERE user_id = ? AND article_url = ?
            LIMIT 1
            """,
            (user_id, article_url)
        )
    else:
        duplicate = db_fetch_one(
            """
            SELECT id FROM research_bookmarks
            WHERE user_id = ? AND LOWER(TRIM(title)) = LOWER(?)
            LIMIT 1
            """,
            (user_id, title)
        )

    if duplicate:
        return False, "This publication is already in your bookmarks."

    success = db_execute(
        """
        INSERT INTO research_bookmarks (
            id, user_id, title, article_url, created_at
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            secrets.token_hex(16),
            user_id,
            title,
            article_url,
            datetime.now().isoformat()
        )
    )

    if not success:
        return False, "Could not save the bookmark. Please try again."

    create_audit_log(user_id, "research_bookmark_saved")
    return True, "Publication bookmarked."


def delete_research_bookmark(bookmark_id):
    """Delete only a bookmark owned by the authenticated account."""
    if not require_login():
        return False, "Please login to manage bookmarks."

    bookmark_id = str(bookmark_id or "").strip()
    if not bookmark_id:
        return False, "Bookmark identifier is missing."

    user_id = st.session_state.user_id
    success = db_execute(
        """
        DELETE FROM research_bookmarks
        WHERE id = ? AND user_id = ?
        """,
        (bookmark_id, user_id)
    )

    if not success:
        return False, "Could not delete this bookmark. Please try again."

    create_audit_log(user_id, "research_bookmark_deleted")
    return True, "Bookmark deleted."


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
    "NeuroWorld",
    "Social World",
    "Professional World",
    "Healing World",
    "Research World",
    "Brain World",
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
    render_brand_header()

    st.markdown(
        """
        <div class="neuro-hero">
            <h1>Welcome to NeuroLens</h1>
            <h3>Explore the science behind your mind.</h3>
            <p>
                Discover cognition, behavior, brain circuits,
                learning, memory and artificial intelligence
                through interactive neuroscience experiences.
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    left, right = st.columns([1.1, 1])

    with left:
        render_neural_animation()

    with right:
        st.markdown("### Meet Ayna AI")

        st.write(
            "Hello! I am Ayna, your NeuroLens AI learning "
            "companion. Let's explore the brain, behavior "
            "and cognition together."
        )

        st.caption(
            "Educational AI assistant — not a medical professional."
        )

        if st.button(
            "Start Exploring",
            use_container_width=True,
            type="primary"
        ):
            navigate_to("Brain Explorer")

        if st.button(
            "Talk to Ayna AI",
            use_container_width=True
        ):
            navigate_to("Ask Ayna AI")

    st.divider()

    st.markdown("## Explore NeuroLens")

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
                item[0],
                item[1],
                item[0]
            )

    st.divider()

    st.markdown("## Your Learning Journey")

    journey_steps = [
        "Discover the brain",
        "Understand neural circuits",
        "Explore cognitive processes",
        "Practice interactive challenges",
        "Read scientific research",
        "Track your learning progress"
    ]

    for index, step in enumerate(journey_steps, 1):
        st.markdown(f"**{index}.** {step}")

    st.divider()

    st.markdown(
        """
        <div class="neuro-card">
            <h3>Advanced Stage</h3>
            <p>
                Future extensions will include advanced
                NeuroSocial, 3D brain simulations, hardware
                integrations, research tools and expanded
                Ayna AI capabilities.
            </p>
            <p><b>Status: Planned / Preview</b></p>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.caption(
        "NeuroLens | Created by Ayna Jaffri | "
        "Explore cognition, behavior & the brain"
    )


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

# Legacy startup removed: the consolidated router at the end of this file is the sole entry point.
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

    st.title("Interactive Brain Explorer")

    st.write(
        "Explore selected brain structures, their functions "
        "and their connections with cognitive processes."
    )

    selected_region = st.selectbox(
        "Select a brain region",
        list(BRAIN_REGIONS.keys())
    )

    data = BRAIN_REGIONS[selected_region]

    st.markdown(
        f"""
        <div class="neuro-card">
            <h2>{selected_region}</h2>
            <p><b>Location:</b> {data['location']}</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    left, right = st.columns(2)

    with left:
        st.subheader("Main functions")

        for function in data["functions"]:
            st.markdown(f"- {function}")

    with right:
        st.subheader("Scientific explanation")
        st.write(data["explanation"])

        st.subheader("Neural connections")
        st.write(data["connection"])

    st.divider()

    st.subheader("Explore cognitive roles")

    for function in data["functions"]:
        with st.expander(function):
            st.write(
                f"{function} is one of the processes "
                f"associated with the {selected_region}. "
                "Its performance depends on distributed "
                "brain networks rather than one isolated region."
            )

    st.caption(
        "Educational overview. Brain functions are distributed "
        "and should not be interpreted as one-region-one-function."
    )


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

    pathway = CSTC_PATHWAYS[pathway_name]

    st.markdown(f"### {pathway_name}")

    st.write(pathway["summary"])

    st.markdown("**Circuit direction:**")

    st.code(
        pathway["direction"],
        language="text"
    )

    st.markdown("**Step-by-step circuit nodes:**")

    for index, step in enumerate(pathway["steps"]):

        node, explanation = step

        st.markdown(
            f"""
            <div class="neuro-card">
                <h4>{index + 1}. {node}</h4>
                <p>{explanation}</p>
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

    st.title("CSTC Circuit Learning")

    st.write(
        "Cortico-Striato-Thalamo-Cortical circuits "
        "connect cortical regions, basal ganglia structures "
        "and thalamic nuclei."
    )

    st.info(
        "This section focuses on structural circuit organization. "
        "Functional and molecular explanations can be explored "
        "as separate learning layers."
    )

    selected_pathway = st.radio(
        "Choose a circuit",
        [
            "Direct Pathway",
            "Indirect Pathway",
            "Hyperdirect Pathway"
        ],
        horizontal=False
    )

    render_cstc_pathway(selected_pathway)

    st.divider()

    st.subheader("Important structures")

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

        with st.expander(structure):

            st.write(description)

    st.warning(
        "Simplified teaching diagrams do not represent every "
        "collateral projection, feedback connection or "
        "cell-type-specific pathway."
    )
# ============================================================
# REGISTER PART 4 PAGES
# ============================================================

# These functions are now available to the main router.
# ============================================================
# PART 5 — INTERACTIVE NEUROSCIENCE LAB
# ============================================================

def save_experiment_result(name, score, details=None):
    if st.session_state.authenticated:
        return save_challenge_result(
            name,
            score,
            details or {}
        )

    st.session_state.challenge_results.append({
        "challenge": name,
        "score": score,
        "details": details or {},
        "date": datetime.now().isoformat()
    })

    return True


def page_lab():

    render_brand_header()

    st.title("Interactive Neuroscience Lab")

    st.write(
        "Welcome to your interactive cognitive learning lab. "
        "Choose an experiment and explore your task performance."
    )

    st.markdown(
        """
        <div class="neuro-card">
            <h3>Neuroscience Learning Environment</h3>
            <p>
                These experiments measure task performance,
                such as response accuracy and completion time.
                They do not directly measure brain activity.
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    experiment = st.selectbox(
        "Select your experiment",
        [
            "Memory Sequence",
            "Attention Detection",
            "Stroop Control",
            "Decision and Reward",
            "Pattern Recognition"
        ]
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

    st.subheader("Memory Sequence")

    if "memory_sequence" not in st.session_state:
        st.session_state.memory_sequence = None

    if "memory_started" not in st.session_state:
        st.session_state.memory_started = False

    if "memory_submitted" not in st.session_state:
        st.session_state.memory_submitted = False

    if st.button("Start Memory Experiment"):

        sequence = [
            random.randint(0, 9)
            for _ in range(6)
        ]

        st.session_state.memory_sequence = sequence
        st.session_state.memory_started = True
        st.session_state.memory_submitted = False
        st.rerun()

    if st.session_state.memory_started:

        st.info(
            "Memorize this sequence. When you are ready, "
            "press Hide Sequence."
        )

        if not st.session_state.memory_submitted:
            st.markdown(
                "### " + "  —  ".join(
                    map(
                        str,
                        st.session_state.memory_sequence
                    )
                )
            )

            if st.button("Hide Sequence"):
                st.session_state.memory_submitted = True
                st.rerun()

        else:
            answer = st.text_input(
                "Enter the six digits in the same order",
                max_chars=6
            )

            if st.button("Submit Memory Answer"):

                correct = "".join(
                    map(
                        str,
                        st.session_state.memory_sequence
                    )
                )

                submitted = answer.strip()

                if len(submitted) != 6 or not submitted.isdigit():
                    st.error("Enter exactly six digits.")

                else:
                    score = sum(
                        a == b
                        for a, b in zip(correct, submitted)
                    )

                    percentage = score / 6 * 100

                    save_experiment_result(
                        "Memory Sequence",
                        percentage,
                        {
                            "correct_positions": score,
                            "total_positions": 6
                        }
                    )

                    st.success(
                        f"Correct positions: {score}/6"
                    )

                    st.metric(
                        "Position accuracy",
                        f"{percentage:.1f}%"
                    )

                    st.session_state.memory_started = False
                    st.session_state.memory_submitted = False
                    st.session_state.memory_sequence = None


# ============================================================
# ATTENTION EXPERIMENT
# ============================================================

def attention_experiment():

    st.subheader("Attention Detection")

    st.write(
        "Find the target letter X among distractors."
    )

    if "attention_grid" not in st.session_state:
        st.session_state.attention_grid = None

    if "attention_target" not in st.session_state:
        st.session_state.attention_target = None

    if st.button("Generate Attention Task"):

        letters = [
            random.choice(["O", "Q", "C", "G"])
            for _ in range(24)
        ]

        target_index = random.randint(0, 23)
        letters[target_index] = "X"

        st.session_state.attention_grid = letters
        st.session_state.attention_target = target_index

    if st.session_state.attention_grid is not None:

        st.markdown("### Find X")

        grid = st.columns(6)

        for index, letter in enumerate(
            st.session_state.attention_grid
        ):

            with grid[index % 6]:

                st.markdown(
                    f"<div class='neuro-card' "
                    f"style='text-align:center'>"
                    f"<h2>{letter}</h2></div>",
                    unsafe_allow_html=True
                )

        selected = st.number_input(
            "Enter the position of X (1–24)",
            min_value=1,
            max_value=24,
            step=1
        )

        if st.button("Check Attention Answer"):

            correct = (
                selected - 1
                == st.session_state.attention_target
            )

            score = 100 if correct else 0

            save_experiment_result(
                "Attention Detection",
                score,
                {
                    "correct": correct,
                    "target_position":
                        st.session_state.attention_target + 1
                }
            )

            if correct:
                st.success("Correct target detected!")

            else:
                st.error(
                    "Not quite. The target was at position "
                    f"{st.session_state.attention_target + 1}."
                )

            st.session_state.attention_grid = None
            st.session_state.attention_target = None


# ============================================================
# STROOP CONTROL EXPERIMENT
# ============================================================

def stroop_experiment():

    st.subheader("Stroop Control Task")

    st.write(
        "Select the ink color, not the written word."
    )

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

    if st.button("Start Stroop Trial"):

        word = random.choice(list(colors.keys()))
        ink = random.choice(list(colors.keys()))

        st.session_state.stroop_word = word
        st.session_state.stroop_ink = ink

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
                {st.session_state.stroop_word}
            </div>
            """,
            unsafe_allow_html=True
        )

        answer = st.radio(
            "What is the ink color?",
            list(colors.keys()),
            horizontal=True
        )

        if st.button("Submit Stroop Answer"):

            correct = (
                answer == st.session_state.stroop_ink
            )

            score = 100 if correct else 0

            save_experiment_result(
                "Stroop Control",
                score,
                {
                    "correct": correct,
                    "word": st.session_state.stroop_word,
                    "ink": st.session_state.stroop_ink
                }
            )

            if correct:
                st.success("Correct ink color!")

            else:
                st.error(
                    "Incorrect. The ink color was "
                    f"{st.session_state.stroop_ink}."
                )

            st.session_state.stroop_word = None
            st.session_state.stroop_ink = None


# ============================================================
# DECISION AND REWARD EXPERIMENT
# ============================================================

def decision_experiment():

    st.subheader("Decision and Reward")

    st.write(
        "Choose between two hypothetical reward options."
    )

    st.markdown(
        """
        <div class="neuro-card">
            <h3>Option A</h3>
            <p>Receive Rs. 1,000 today.</p>
        </div>

        <div class="neuro-card">
            <h3>Option B</h3>
            <p>Receive Rs. 1,500 after 30 days.</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    choice = st.radio(
        "Which option would you choose?",
        [
            "Option A — Rs. 1,000 today",
            "Option B — Rs. 1,500 after 30 days"
        ]
    )

    reason = st.text_area(
        "Why did you choose this option?",
        max_chars=500
    )

    if st.button("Save My Decision"):

        save_experiment_result(
            "Decision and Reward",
            0,
            {
                "choice": choice,
                "reason": reason
            }
        )

        st.success("Your decision has been recorded.")

        st.info(
            "Reflection: Your choice may involve time "
            "preference, perceived uncertainty, immediate "
            "reward and future value. One choice cannot "
            "identify your personality or brain activity."
        )


# ============================================================
# PATTERN RECOGNITION EXPERIMENT
# ============================================================

def pattern_experiment():

    st.subheader("Pattern Recognition")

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

    if st.button("Generate Pattern"):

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
            "Enter the next number",
            min_value=0,
            max_value=10000,
            step=1
        )

        if st.button("Check Pattern"):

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
                st.success("Correct pattern!")

            else:
                st.error(
                    f"The correct answer was {task['answer']}."
                )

            st.info(task["explanation"])

            st.session_state.pattern_task = None


# ============================================================
# COGNITIVE CHALLENGES PAGE
# ============================================================

def page_cognitive_challenges():

    render_brand_header()

    st.title("Cognitive Challenges")

    st.write(
        "Practice five cognitive task categories and "
        "review your task performance."
    )

    st.markdown(
        """
        <div class="neuro-card">
            <h3>Learning and Self-Observation</h3>
            <p>
                Results describe performance on these specific
                tasks only. They are not clinical assessments,
                IQ tests or direct measurements of brain activity.
            </p>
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
        "Choose a cognitive challenge",
        challenge_names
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

    if not pin.isdigit() or not 6 <= len(pin) <= 12:
        return (
            False,
            "PIN must contain 6 to 12 digits.",
            None
        )

    user_id = st.session_state.user_id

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

    except sqlite3.Error as exc:
        return False, str(exc), None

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

def unlock_private_vault(pin):

    if not require_login():
        return False

    if Fernet is None:
        st.error("Encryption library is unavailable.")
        return False

    user_id = st.session_state.user_id

    lock_until = st.session_state.private_lock_until

    if lock_until:
        if datetime.now() < lock_until:
            st.error(
                "Too many attempts. Please wait before trying again."
            )
            return False

        st.session_state.private_lock_until = None
        st.session_state.private_failed_attempts = 0

    vault = db_fetch_one(
        """
        SELECT * FROM journal_vault
        WHERE user_id = ?
        """,
        (user_id,)
    )

    if not vault:
        st.error("Create your private journal first.")
        return False

    if not verify_secret(
        pin,
        vault["pin_salt"],
        vault["pin_hash"]
    ):

        st.session_state.private_failed_attempts += 1

        if st.session_state.private_failed_attempts >= 5:

            st.session_state.private_lock_until = (
                datetime.now() + timedelta(minutes=5)
            )

            st.error(
                "Five incorrect attempts. Vault locked for 5 minutes."
            )

        else:
            st.error("Incorrect PIN.")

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
        st.error("Vault could not be unlocked.")
        return False

    st.session_state.private_master_key = (
        base64.urlsafe_b64encode(master_key).decode("utf-8")
    )

    st.session_state.private_unlocked = True
    st.session_state.private_session_user_id = user_id
    st.session_state.private_last_activity = datetime.now()
    st.session_state.private_failed_attempts = 0

    create_audit_log(
        user_id,
        "private_vault_unlocked"
    )

    return True


# ============================================================
# RECOVER VAULT USING RECOVERY CODE
# ============================================================

def recover_private_vault(recovery_code, new_pin):

    if not require_login():
        return False, "Please login first."

    if Fernet is None:
        return False, "Encryption library is unavailable."

    if not new_pin.isdigit() or not 6 <= len(new_pin) <= 12:
        return False, "New PIN must contain 6 to 12 digits."

    lock_until = st.session_state.private_lock_until

    if lock_until:
        if datetime.now() < lock_until:
            return False, "Too many attempts. Please wait before trying again."

        st.session_state.private_lock_until = None
        st.session_state.private_failed_attempts = 0

    user_id = st.session_state.user_id

    vault = db_fetch_one(
        """
        SELECT * FROM journal_vault
        WHERE user_id = ?
        """,
        (user_id,)
    )

    if not vault:
        return False, "Private vault does not exist."

    if not verify_secret(
        recovery_code,
        vault["recovery_salt"],
        vault["recovery_hash"]
    ):
        st.session_state.private_failed_attempts += 1

        if st.session_state.private_failed_attempts >= 5:
            st.session_state.private_lock_until = (
                datetime.now() + timedelta(minutes=5)
            )

        return False, "Incorrect recovery code."

    recovery_key = derive_encryption_key(
        recovery_code,
        vault["recovery_salt"]
    )

    try:
        master_key = Fernet(
            recovery_key
        ).decrypt(
            vault["recovery_wrapped_key"].encode("utf-8")
        )

    except Exception:
        st.session_state.private_failed_attempts += 1
        if st.session_state.private_failed_attempts >= 5:
            st.session_state.private_lock_until = (
                datetime.now() + timedelta(minutes=5)
            )
        return False, "Recovery failed."

    new_salt, new_hash = hash_secret(new_pin)

    new_key = derive_encryption_key(
        new_pin,
        new_salt
    )

    wrapped_key = Fernet(
        new_key
    ).encrypt(master_key).decode("utf-8")

    success = db_execute(
        """
        UPDATE journal_vault
        SET pin_salt = ?,
            pin_hash = ?,
            pin_wrapped_key = ?
        WHERE user_id = ?
        """,
        (
            new_salt,
            new_hash,
            wrapped_key,
            user_id
        )
    )

    if not success:
        return False, "Could not update the vault. Please try again."

    st.session_state.private_failed_attempts = 0
    st.session_state.private_lock_until = None
    clear_private_session()

    create_audit_log(
        user_id,
        "private_vault_pin_recovered"
    )

    return True, "PIN changed successfully."


# ============================================================
# SAVE ENCRYPTED JOURNAL ENTRY
# ============================================================

def save_private_journal_entry(content):

    if not require_login():
        return False

    if st.session_state.get("private_session_user_id") != st.session_state.get("user_id"):
        clear_private_session()
        st.error("Your private journal session belongs to a different account. Unlock your own vault.")
        return False

    if not private_session_active():
        st.error("Unlock your journal first.")
        return False

    content = content.strip()

    if not content:
        st.warning("Write something before saving.")
        return False

    master_key = base64.urlsafe_b64decode(
        st.session_state.private_master_key
    )

    encrypted = encrypt_private_data(
        content,
        master_key
    )

    entry_id = secrets.token_hex(16)

    now = datetime.now().isoformat()

    success = db_execute(
        """
        INSERT INTO journal_entries (
            id,
            user_id,
            encrypted_content,
            created_at,
            updated_at
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            entry_id,
            st.session_state.user_id,
            encrypted,
            now,
            now
        )
    )

    if success:
        create_audit_log(
            st.session_state.user_id,
            "private_journal_entry_saved"
        )

    return success


# ============================================================
# READ PRIVATE JOURNAL ENTRIES
# ============================================================

def get_private_journal_entries():

    if not require_login():
        return []

    if st.session_state.get("private_session_user_id") != st.session_state.get("user_id"):
        clear_private_session()
        return []

    if not private_session_active():
        return []

    master_key = base64.urlsafe_b64decode(
        st.session_state.private_master_key
    )

    entries = db_fetch_all(
        """
        SELECT id, encrypted_content, created_at
        FROM journal_entries
        WHERE user_id = ?
        ORDER BY created_at DESC
        """,
        (st.session_state.user_id,)
    )

    decrypted_entries = []

    for entry in entries:

        try:
            content = decrypt_private_data(
                entry["encrypted_content"],
                master_key
            )

            decrypted_entries.append({
                "id": entry["id"],
                "content": content,
                "created_at": entry["created_at"]
            })

        except Exception:
            decrypted_entries.append({
                "id": entry["id"],
                "content": "[Unable to decrypt entry]",
                "created_at": entry["created_at"]
            })

    return decrypted_entries


# ============================================================
# DELETE PRIVATE JOURNAL ENTRY
# ============================================================

def delete_private_journal_entry(entry_id):

    if not require_login():
        return False

    if st.session_state.get("private_session_user_id") != st.session_state.get("user_id"):
        clear_private_session()
        return False

    if not private_session_active():
        return False

    success = db_execute(
        """
        DELETE FROM journal_entries
        WHERE id = ? AND user_id = ?
        """,
        (
            entry_id,
            st.session_state.user_id
        )
    )

    if success:
        create_audit_log(
            st.session_state.user_id,
            "private_journal_entry_deleted"
        )

    return success


# ============================================================
# PERSONAL JOURNAL PAGE
# ============================================================

def page_private_journal():

    render_brand_header()

    st.title("Private Journal")
    st.caption("Your personal space. Private by default.")

    if not require_login():
        return

    if Fernet is None:
        st.error(
            "Private encryption is unavailable. "
            "Install cryptography before using this feature."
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

        st.subheader("Create your private vault")

        pin = st.text_input(
            "Create a 6–12 digit PIN",
            type="password",
            key="journal_new_pin"
        )

        confirm = st.text_input(
            "Confirm PIN",
            type="password",
            key="journal_confirm_pin"
        )

        if st.button("Create Private Journal"):

            if pin != confirm:
                st.error("PINs do not match.")

            else:
                success, message, recovery = (
                    create_private_vault(pin)
                )

                if success:

                    st.success(message)

                    st.warning(
                        "Save this recovery code somewhere safe. "
                        "It will not be shown again."
                    )

                    st.code(recovery)

                    st.info(
                        "After saving the recovery code, unlock "
                        "your journal using your PIN."
                    )

                else:
                    st.error(message)

        return

    if not private_session_active():

        st.subheader("Unlock Private Journal")

        pin = st.text_input(
            "Enter your PIN",
            type="password",
            key="journal_unlock_pin"
        )

        if st.button("Unlock Journal"):

            if unlock_private_vault(pin):
                st.success("Journal unlocked.")
                st.rerun()

        with st.expander("Forgot your PIN?"):

            recovery_code = st.text_input(
                "Recovery code",
                type="password",
                key="journal_recovery_code"
            )

            new_pin = st.text_input(
                "New PIN",
                type="password",
                key="journal_recovery_new_pin"
            )

            if st.button("Recover and Change PIN"):

                success, message = recover_private_vault(
                    recovery_code,
                    new_pin
                )

                if success:
                    st.success(message)
                else:
                    st.error(message)

        return

    st.success("Your private journal is unlocked.")

    st.subheader("Write a private entry")

    content = st.text_area(
        "Your thoughts",
        height=180,
        placeholder="Write your private reflection here..."
    )

    if st.button("Save Private Entry"):

        if save_private_journal_entry(content):
            st.success("Your encrypted entry has been saved.")
            st.rerun()

    st.divider()

    st.subheader("Your saved entries")

    entries = get_private_journal_entries()

    if not entries:
        st.info("No journal entries yet.")

    for entry in entries:

        with st.expander(
            entry["created_at"][:16]
        ):

            st.write(entry["content"])

            if st.button(
                "Delete this entry",
                key=f"delete_journal_{entry['id']}"
            ):

                if delete_private_journal_entry(
                    entry["id"]
                ):
                    st.success("Entry deleted.")
                    st.rerun()

    st.divider()

    if st.button("Lock My Journal"):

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
    if not require_login():
        return


    render_brand_header()

    st.title("Personal Healing Journey")

    st.write(
        "A supportive space for reflection, emotional "
        "awareness and gentle self-care."
    )

    st.info(
        "Ayna AI provides educational and supportive guidance. "
        "It is not a therapist, medical professional or "
        "replacement for mental-health treatment."
    )

    st.subheader("Personal check-in")

    mood = st.select_slider(
        "How are you feeling right now?",
        options=[
            "Very difficult",
            "Difficult",
            "Neutral",
            "Okay",
            "Good"
        ],
        value="Neutral"
    )

    energy = st.select_slider(
        "How is your energy?",
        options=[
            "Very low",
            "Low",
            "Moderate",
            "High",
            "Very high"
        ],
        value="Moderate"
    )

    reflection = st.text_area(
        "Would you like to write what is on your mind?",
        placeholder="Share only what you feel comfortable sharing."
    )

    if st.button("Save Check-in"):

        st.session_state.setdefault(
            "healing_checkins",
            []
        )

        st.session_state.healing_checkins.append({
            "mood": mood,
            "energy": energy,
            "reflection": reflection,
            "date": datetime.now().isoformat()
        })

        st.success("Your check-in is saved in this session.")

        st.caption(
            "This check-in is currently session-only, "
            "not permanently stored."
        )

    st.divider()

    st.subheader("Choose a supportive exercise")

    exercise_name = st.selectbox(
        "Select an exercise",
        list(HEALING_EXERCISES.keys())
    )

    exercise = HEALING_EXERCISES[exercise_name]

    st.write(exercise["description"])

    for index, step in enumerate(
        exercise["steps"],
        1
    ):
        st.markdown(f"**{index}.** {step}")

    st.divider()

    st.subheader("Reflection prompts")

    prompt = random.choice([
        "What is one thing you handled today?",
        "What would you say to a friend feeling this way?",
        "What is one small thing you can control today?",
        "What do you need more of right now?",
        "What helped you feel safe or supported recently?"
    ])

    st.markdown(
        f"<div class='neuro-card'><h3>{prompt}</h3></div>",
        unsafe_allow_html=True
    )

    answer = st.text_area(
        "Your reflection",
        key="healing_prompt_answer"
    )

    if st.button("Save Reflection"):

        st.session_state.setdefault(
            "healing_reflections",
            []
        )

        st.session_state.healing_reflections.append({
            "prompt": prompt,
            "answer": answer,
            "date": datetime.now().isoformat()
        })

        st.success(
            "Reflection saved in this session."
        )

    st.divider()

    st.subheader("Need additional support?")

    st.write(
        "If distress feels overwhelming, consider speaking "
        "with a trusted person or qualified mental-health "
        "professional. If you may hurt yourself or someone "
        "else, seek immediate local emergency support and "
        "stay with someone you trust."
    )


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

    query = query.strip()

    if not query:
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
        with urlopen(request, timeout=20) as response:
            data = json.loads(
                response.read().decode("utf-8")
            )

        return data.get("resultList", {}).get("result", [])

    except Exception as exc:
        st.error(f"Research search failed: {exc}")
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


def page_research_library():

    render_brand_header()

    st.title("NeuroLens Research Library")

    st.write(
        "Search scientific publications in neuroscience, "
        "mental health, cognition, behavior and related fields."
    )

    st.caption(
        "Research records are retrieved from Europe PMC. "
        "Full-text availability depends on publisher and access rights."
    )

    query = st.text_input(
        "Search research publications",
        placeholder=(
            "Example: cognitive neuroscience, CSTC circuits, "
            "consciousness, memory, addiction"
        )
    )

    max_results = st.selectbox(
        "Number of results",
        [5, 10, 20],
        index=1
    )

    if st.button("Search Research"):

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

            with st.expander(
                f"{index + 1}. {title}"
            ):

                st.write(f"**Authors:** {authors}")
                st.write(f"**Journal:** {journal}")
                st.write(f"**Publication date:** {year}")
                st.write(f"**DOI:** {doi}")

                st.markdown("**Abstract**")
                st.write(abstract)

                if article_url:
                    st.markdown(
                        f"[Open publication]({article_url})"
                    )

                if st.button(
                    "Bookmark Publication",
                    key=f"research_bookmark_{index}"
                ):

                    if require_login():

                        success, message = save_research_bookmark(
                            title,
                            article_url
                        )

                        if success:
                            st.success(message)
                        else:
                            st.warning(message)

                if st.button(
                    "Prepare AI Summary",
                    key=f"research_summary_{index}"
                ):

                    st.session_state.research_summary_text = (
                        f"Title: {title}\n"
                        f"Authors: {authors}\n"
                        f"Journal: {journal}\n"
                        f"Date: {year}\n"
                        f"DOI: {doi}\n"
                        f"Abstract: {abstract}"
                    )

                    st.session_state.page = "Ask Ayna AI"
                    st.rerun()

    elif query:
        st.info(
            "No results loaded yet. Press Search Research."
        )

    st.divider()

    st.subheader("My Research Bookmarks")

    if require_login():

        bookmarks = user_data_query(
            "research_bookmarks"
        )

        if bookmarks:

            for item in bookmarks:

                st.markdown(
                    f"**{item['title']}**"
                )

                if item.get("article_url"):
                    st.markdown(
                        f"[Open article]({item['article_url']})"
                    )

                st.caption(item["created_at"])

                if st.button(
                    "Delete Bookmark",
                    key=f"delete_research_bookmark_{item['id']}"
                ):
                    deleted, message = delete_research_bookmark(
                        item["id"]
                    )
                    if deleted:
                        st.success(message)
                        st.rerun()
                    else:
                        st.warning(message)

        else:
            st.info("You have not saved any publications yet.")
# ============================================================
# PART 7B — PERSONAL EBOOK DATABASE
# ============================================================

def initialize_ebook_database():

    connection = get_local_db()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS ebook_chapters (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            chapter_title TEXT NOT NULL,
            category TEXT DEFAULT 'Personal Writing',
            encrypted_content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    connection.commit()
    connection.close()


initialize_ebook_database()


# ============================================================
# SAVE PRIVATE EBOOK CHAPTER
# ============================================================

def save_ebook_chapter(title, category, content):

    if not require_login():
        return False

    if not private_session_active():
        return False

    title = title.strip()
    content = content.strip()

    if not title or not content:
        return False

    master_key = base64.urlsafe_b64decode(
        st.session_state.private_master_key
    )

    encrypted_content = encrypt_private_data(
        content,
        master_key
    )

    now = datetime.now().isoformat()

    return db_execute(
        """
        INSERT INTO ebook_chapters (
            id,
            user_id,
            chapter_title,
            category,
            encrypted_content,
            created_at,
            updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            secrets.token_hex(16),
            st.session_state.user_id,
            title,
            category,
            encrypted_content,
            now,
            now
        )
    )


# ============================================================
# LOAD PRIVATE EBOOK CHAPTERS
# ============================================================

def load_ebook_chapters():

    if not require_login():
        return []

    if not private_session_active():
        return []

    master_key = base64.urlsafe_b64decode(
        st.session_state.private_master_key
    )

    chapters = db_fetch_all(
        """
        SELECT *
        FROM ebook_chapters
        WHERE user_id = ?
        ORDER BY created_at DESC
        """,
        (st.session_state.user_id,)
    )

    output = []

    for chapter in chapters:

        try:
            content = decrypt_private_data(
                chapter["encrypted_content"],
                master_key
            )

            output.append({
                "id": chapter["id"],
                "title": chapter["chapter_title"],
                "category": chapter["category"],
                "content": content,
                "created_at": chapter["created_at"]
            })

        except Exception:
            continue

    return output


# ============================================================
# DELETE EBOOK CHAPTER
# ============================================================

def delete_ebook_chapter(chapter_id):

    if not require_login():
        return False

    if not private_session_active():
        return False

    return db_execute(
        """
        DELETE FROM ebook_chapters
        WHERE id = ? AND user_id = ?
        """,
        (
            chapter_id,
            st.session_state.user_id
        )
    )


# ============================================================
# EBOOK EXPORT
# ============================================================

def create_ebook_pdf(title, chapters):

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import (
            SimpleDocTemplate,
            Paragraph,
            Spacer,
            PageBreak
        )
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import inch

    except ImportError:
        return None

    output = io.BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=0.7 * inch,
        leftMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch
    )

    styles = getSampleStyleSheet()

    story = [
        Paragraph(title, styles["Title"]),
        Spacer(1, 20),
        Paragraph(
            f"Created in NeuroLens by "
            f"{st.session_state.user['display_name']}",
            styles["Normal"]
        ),
        Spacer(1, 30)
    ]

    for chapter in chapters:

        story.append(
            Paragraph(
                chapter["title"],
                styles["Heading1"]
            )
        )

        story.append(Spacer(1, 12))

        safe_content = (
            chapter["content"]
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br/>")
        )

        story.append(
            Paragraph(
                safe_content,
                styles["BodyText"]
            )
        )

        story.append(Spacer(1, 25))

    document.build(story)

    output.seek(0)

    return output.getvalue()


# ============================================================
# PERSONAL EBOOK PAGE
# ============================================================

def page_personal_ebook():

    render_brand_header()

    st.title("Personal eBook Studio")

    st.write(
        "Create your own digital book with chapters, "
        "research notes, personal stories and reflections."
    )

    if not require_login():
        return

    if Fernet is None:
        st.error("Encryption library is required.")
        return

    vault = db_fetch_one(
        """
        SELECT user_id FROM journal_vault
        WHERE user_id = ?
        """,
        (st.session_state.user_id,)
    )

    if not vault:
        st.warning(
            "Create your Private Journal vault first."
        )
        return

    if not private_session_active():

        st.info(
            "Unlock your Private Journal to access "
            "your encrypted eBook."
        )

        pin = st.text_input(
            "Enter your private PIN",
            type="password",
            key="ebook_unlock_pin"
        )

        if st.button("Unlock eBook Studio"):

            if unlock_private_vault(pin):
                st.rerun()

        return

    st.subheader("Create a new chapter")

    title = st.text_input(
        "Chapter title",
        placeholder="My First Chapter"
    )

    category = st.selectbox(
        "Category",
        [
            "Personal Writing",
            "Research Notes",
            "Neuroscience",
            "Thoughts and Reflections",
            "Stories",
            "Learning Journal"
        ]
    )

    content = st.text_area(
        "Chapter content",
        height=260,
        placeholder="Start writing your chapter..."
    )

    if st.button("Save Chapter"):

        success = save_ebook_chapter(
            title,
            category,
            content
        )

        if success:
            st.success(
                "Chapter saved in encrypted form."
            )
            st.rerun()

        else:
            st.error("Chapter could not be saved.")

    st.divider()

    st.subheader("My eBook Chapters")

    chapters = load_ebook_chapters()

    if not chapters:

        st.info("Your eBook is currently empty.")

    for chapter in chapters:

        with st.expander(
            chapter["title"]
        ):

            st.caption(chapter["category"])
            st.write(chapter["content"])

            if st.button(
                "Delete Chapter",
                key=f"ebook_delete_{chapter['id']}"
            ):

                if delete_ebook_chapter(chapter["id"]):
                    st.success("Chapter deleted.")
                    st.rerun()

    st.divider()

    if chapters:

        ebook_title = st.text_input(
            "Your book title",
            value="My NeuroLens eBook"
        )

        if st.button("Prepare PDF eBook"):

            pdf_data = create_ebook_pdf(
                ebook_title,
                chapters
            )

            if pdf_data:

                st.download_button(
                    "Download My eBook PDF",
                    data=pdf_data,
                    file_name="my_neurolens_ebook.pdf",
                    mime="application/pdf"
                )

            else:
                st.error(
                    "PDF export unavailable. Install reportlab."
                )

    st.caption(
        "Your eBook chapters are encrypted at rest. "
        "PDF exports are downloaded as readable documents."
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
    st.title("✨ Cute Studio")
    st.caption("Create your own photo aesthetic with NeuroLens.")

    st.info(
        "Photo filters are visual editing effects. "
        "They do not identify personality, emotions, or mental health."
    )

    uploaded = st.file_uploader(
        "Upload a photo from your device",
        type=["jpg", "jpeg", "png", "webp"],
        key="studio_photo_upload"
    )

    if uploaded is None:
        st.markdown("### Choose a photo to begin")
        st.write(
            "Upload a portrait, selfie, or any image. "
            "Your original image is kept unchanged in this editing session."
        )
        return

    try:
        original = Image.open(uploaded).convert("RGB")
    except Exception:
        st.error("Image open nahi ho saki. Please another image try karein.")
        return

    st.markdown("### 1. Choose your style")

    filter_names = [
        "Lavender Sparkle",
        "Cute Cat",
        "Butterfly Dream",
        "Clean Portrait",
        "Blue Cyber",
        "Cinematic Vintage"
    ]

    selected_filter = st.selectbox(
        "Photo filter",
        filter_names,
        key="studio_selected_filter"
    )

    st.markdown("### 2. Adjust your photo")

    brightness = st.slider(
        "Brightness",
        min_value=50,
        max_value=150,
        value=100,
        key="studio_brightness"
    )

    contrast = st.slider(
        "Contrast",
        min_value=50,
        max_value=150,
        value=100,
        key="studio_contrast"
    )

    text_overlay = st.text_input(
        "Add your own caption (optional)",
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

    st.markdown("### 3. Before and after")

    left, right = st.columns(2)

    with left:
        st.image(
            original,
            caption="Original photo",
            use_container_width=True
        )

    with right:
        st.image(
            edited,
            caption=selected_filter,
            use_container_width=True
        )

    st.markdown("### 4. Save your edited photo")

    output = io.BytesIO()
    edited.save(output, format="PNG")
    output.seek(0)

    st.download_button(
        "⬇️ Download edited photo",
        data=output.getvalue(),
        file_name="neurolens_photo.png",
        mime="image/png",
        use_container_width=True
    )

    st.caption(
        "Note: Cute Cat and Butterfly Dream currently apply color effects; "
        "automatic cat-ear placement, butterfly stickers, face tracking "
        "and background cutout are Advanced Stage features."
    )
# ============================================================
# PART 9 — NEUROLENS PROGRESS DASHBOARD
# ============================================================

def page_progress_dashboard():
    if not require_login():
        return

    st.title("📊 My Progress")
    st.caption("Your learning journey and activity overview")

    user = st.session_state.get("user")

    if not user:
        st.info("Apni progress dekhne ke liye pehle login karein.")
        if st.button("Go to Account"):
            st.session_state.page = "Account"
            st.rerun()
        return

    user_id = user.get("id")

    st.markdown("### 🧠 Your NeuroLens Journey")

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
        journal_rows = db_fetch_all(
            """
            SELECT *
            FROM journal_entries
            WHERE user_id = ?
            """,
            (user_id,)
        )
    except Exception:
        journal_rows = []

    total_challenges = len(challenge_rows)
    total_bookmarks = len(bookmark_rows)
    total_journal_entries = len(journal_rows)

    col1, col2, col3 = st.columns(3)

    col1.metric("Challenges", total_challenges)
    col2.metric("Research Saved", total_bookmarks)
    col3.metric("Journal Entries", total_journal_entries)

    st.divider()

    st.markdown("### 🎯 Cognitive Challenge History")

    if challenge_rows:
        progress_data = []

        for item in challenge_rows:
            progress_data.append({
                "Challenge": item.get("challenge_name", "Challenge"),
                "Score": item.get("score", 0),
                "Date": item.get("created_at", "")
            })

        progress_df = pd.DataFrame(progress_data)

        st.dataframe(
            progress_df,
            use_container_width=True,
            hide_index=True
        )

        if "Score" in progress_df.columns:
            numeric_scores = pd.to_numeric(
                progress_df["Score"],
                errors="coerce"
            ).dropna()

            if not numeric_scores.empty:
                st.markdown("#### Score overview")
                st.line_chart(numeric_scores.reset_index(drop=True))

                st.metric(
                    "Average recorded score",
                    round(float(numeric_scores.mean()), 2)
                )

    else:
        st.info(
            "Abhi koi saved challenge result nahi hai. "
            "Interactive Lab ya Cognitive Challenges try karein."
        )

    st.divider()

    st.markdown("### 📚 Research Activity")

    if bookmark_rows:
        for item in bookmark_rows[:10]:
            title = item.get("title", "Saved research")
            st.write("•", title)
    else:
        st.write("Aapne abhi tak koi research article bookmark nahi kiya.")

    st.divider()

    st.markdown("### 🌱 Personal Journey")

    st.metric(
        "Saved journal entries",
        total_journal_entries
    )

    st.caption(
        "Private Journal content yahan display nahi hota. "
        "Dashboard sirf entry count dikhata hai."
    )

    st.divider()

    st.markdown("### 💜 Self-Reflection")

    st.write(
        "Aap apni daily experience ko reflect kar sakte hain. "
        "Yeh self-reported information hai, brain measurement nahi."
    )

    with st.form("neurolens_self_reflection"):
        sleep_quality = st.slider(
            "How was your sleep quality?",
            1, 10, 5
        )

        attention = st.slider(
            "How focused did you feel?",
            1, 10, 5
        )

        mental_load = st.slider(
            "How mentally overloaded did you feel?",
            1, 10, 5
        )

        memory_confidence = st.slider(
            "How confident did you feel about your memory?",
            1, 10, 5
        )

        submitted = st.form_submit_button(
            "Save reflection",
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
        st.markdown("#### Your latest self-reflection")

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

    st.markdown("### 🚀 Keep Exploring")
# ============================================================
# PART 10 — NEUROLENS AYNA AI
# ============================================================

def ayna_system_prompt():
    return """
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
9. Use the user's selected language.
10. Be supportive, respectful and scientifically cautious.
"""


def ayna_generate_response(user_message, conversation_history=None, quota_reserved=False, quota_reservation_id=None):
    if genai is None or not GEMINI_API_KEY:
        return (
            "Ayna AI is not connected yet. Please add GEMINI_API_KEY "
            "to your Streamlit Secrets."
        )

    limit = int(globals().get("AI_SESSION_LIMIT", 20))
    user = st.session_state.get("user") or {}
    user_id = user.get("id") or st.session_state.get("user_id")
    reservation_id = quota_reservation_id if quota_reserved else None

    if user_id and not quota_reserved:
        reservation_id = ayna_reserve_daily_request(user_id, limit)
        if reservation_id is None:
            return (
                "Your daily Ayna AI request limit has been reached, "
                "or usage storage is temporarily unavailable. "
                "Please try again later."
            )
    elif not user_id and not quota_reserved:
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

    research_context = st.session_state.get("research_summary_text", "")
    prompt = f"""
{ayna_system_prompt()}

Preferred language:
{st.session_state.get("language", "English")}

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
            if reservation_id:
                ayna_release_daily_request(reservation_id)
            return "Ayna could not generate a response right now."

        if reservation_id:
            if not ayna_finalize_daily_request(reservation_id):
                return (
                    "Ayna generated a response, but usage could not be "
                    "confirmed safely. Please retry later."
                )
        else:
            st.session_state.ai_requests = (
                st.session_state.get("ai_requests", 0) + 1
            )
        return answer

    except Exception:
        if reservation_id:
            ayna_release_daily_request(reservation_id)
        return (
            "Ayna is temporarily unavailable. Please check your "
            "Gemini API key, model settings and internet connection."
        )
def ayna_speak_button(text_value, label="🔊 Listen to Ayna"):
    safe_value = json.dumps(str(text_value))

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
            {label}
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

            speech.rate = 0.95;
            speech.pitch = 1.0;

            window.speechSynthesis.speak(speech);
        }}
        </script>
        """,
        height=58
    )


def ayna_save_message(user_id, conversation_id, role, content):
    """Save a message only when the conversation belongs to the signed-in user."""
    try:
        db_execute(
            """
            INSERT INTO ai_messages
            (conversation_id, user_id, role, content, created_at)
            SELECT c.id, c.user_id, ?, ?, ?
            FROM ai_conversations AS c
            WHERE c.id = ? AND c.user_id = ?
            """,
            (
                role,
                content,
                datetime.now().isoformat(),
                conversation_id,
                user_id
            )
        )
        return True
    except Exception:
        return False


def ayna_load_messages(user_id, conversation_id):
    """Load messages only from the signed-in user's own conversation."""
    try:
        return db_fetch_all(
            """
            SELECT m.role, m.content, m.created_at
            FROM ai_messages AS m
            INNER JOIN ai_conversations AS c
                ON c.id = m.conversation_id
            WHERE c.id = ? AND c.user_id = ?
              AND m.user_id = ?
            ORDER BY m.created_at ASC
            """,
            (conversation_id, user_id, user_id)
        )
    except Exception:
        return []


def ayna_create_conversation(user_id, title):
    try:
        db_execute(
            """
            INSERT INTO ai_conversations
            (user_id, title, created_at)
            VALUES (?, ?, ?)
            """,
            (
                user_id,
                title[:100],
                datetime.now().isoformat()
            )
        )

        row = db_fetch_one(
            """
            SELECT id
            FROM ai_conversations
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (user_id,)
        )

        return row["id"] if row else None

    except Exception:
        return None


def page_ayna_ai():
    if not require_login():
        return

    st.title("🤖 Ask Ayna AI")
    st.caption(
        "Explore cognition, behavior, neuroscience and research with Ayna."
    )

    user = st.session_state.get("user")

    if not user:
        st.warning("Please login to use your personal AI workspace.")
        return

    user_id = user.get("id")

    if "ayna_conversation_id" not in st.session_state:
        st.session_state.ayna_conversation_id = None

    if "ayna_chat_messages" not in st.session_state:
        st.session_state.ayna_chat_messages = []

    st.markdown("### 💜 Your AI Research Companion")

    if st.session_state.get("research_summary_text"):
        with st.expander("📚 Research context attached", expanded=True):
            st.write(st.session_state.research_summary_text)
            if st.button("Clear research context"):
                st.session_state.research_summary_text = ""
                st.rerun()

    col1, col2 = st.columns(2)

    with col1:
        if st.button("＋ New Conversation", use_container_width=True):
            st.session_state.ayna_conversation_id = None
            st.session_state.ayna_chat_messages = []
            st.rerun()

    with col2:
        st.metric(
            "AI requests this session",
            st.session_state.get("ai_requests", 0)
        )

    conversation_id = st.session_state.ayna_conversation_id

    if conversation_id:
        saved_messages = ayna_load_messages(user_id, conversation_id)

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
                    "🔊 Listen to this answer"
                )

    user_message = st.chat_input(
        "Ask Ayna about the brain, cognition or research..."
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
                user_id,
                conversation_id,
                "user",
                user_message
            )

        with st.chat_message("user"):
            st.markdown(user_message)

        with st.chat_message("assistant"):
            with st.spinner("Ayna is thinking..."):
                answer = ayna_generate_response(
                    user_message,
                    st.session_state.ayna_chat_messages[:-1]
                )

            st.markdown(answer)

            ayna_speak_button(answer)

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

    st.markdown("### 🎙️ Ask Ayna using your voice")

    voice_input = st.audio_input(
        "Record your question",
        key="ayna_voice_question"
    )

    if voice_input:
        audio_bytes = voice_input.getvalue()
        st.audio(audio_bytes)
        if len(audio_bytes) > 10 * 1024 * 1024:
            st.error("Voice recording must be 10 MB or smaller.")
        elif st.button(
            "Send voice question to Ayna",
            use_container_width=True
        ):
            voice_quota_reserved = None
            voice_quota_reservation_id = None
            try:
                if genai is None or not GEMINI_API_KEY:
                    st.error("Gemini API is not configured.")
                    return

                voice_quota_reserved = ayna_reserve_daily_request(
                    user_id,
                    int(globals().get("AI_SESSION_LIMIT", 20))
                )
                if voice_quota_reserved is None:
                    st.error("Daily Ayna AI request limit reached or usage storage unavailable.")
                    return

                from google.genai import types
                client = genai.Client(api_key=GEMINI_API_KEY)
                audio_part = types.Part.from_bytes(
                    data=audio_bytes,
                    mime_type=voice_input.type or "audio/wav"
                )
                transcription = client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=[
                        "Return only the words spoken by the user. "
                        "Do not answer the question or add commentary.",
                        audio_part
                    ]
                )
                spoken_question = (getattr(transcription, "text", None) or "").strip()
                if not spoken_question:
                    ayna_release_daily_request(voice_quota_reserved)
                    voice_quota_reserved = None
                    st.warning("No clear speech was transcribed. Please try again.")
                    return
                if len(spoken_question) > 4000:
                    ayna_release_daily_request(voice_quota_reserved)
                    voice_quota_reserved = None
                    st.error("The transcribed question is too long. Please record a shorter question.")
                    return

                if not st.session_state.ayna_conversation_id:
                    st.session_state.ayna_conversation_id = ayna_create_conversation(
                        user_id, spoken_question
                    )
                conversation_id = st.session_state.ayna_conversation_id
                st.session_state.ayna_chat_messages.append({
                    "role": "user",
                    "content": spoken_question
                })
                if conversation_id:
                    ayna_save_message(user_id, conversation_id, "user", spoken_question)

                st.markdown("**You said:** " + spoken_question)
                voice_quota_reservation_id = voice_quota_reserved
                answer = ayna_generate_response(
                    spoken_question,
                    st.session_state.ayna_chat_messages[:-1],
                    quota_reserved=True,
                    quota_reservation_id=voice_quota_reservation_id
                )
                voice_quota_reserved = None

                st.session_state.ayna_chat_messages.append({
                    "role": "assistant",
                    "content": answer
                })
                if conversation_id:
                    ayna_save_message(user_id, conversation_id, "assistant", answer)

                st.success("Ayna has processed your voice question.")
                st.markdown(answer)
                ayna_speak_button(answer)
                st.rerun()

            except Exception:
                if voice_quota_reserved:
                    voice_quota_reservation_id = voice_quota_reserved
                    ayna_release_daily_request(voice_quota_reservation_id)
                st.error(
                    "Voice processing failed. Try a shorter recording "
                    "or check your Gemini configuration."
                )

    st.caption(
        "AI responses are educational assistance, not medical diagnosis "
        "or a substitute for professional advice."
    )
    if st.button("Open Interactive Lab", use_container_width=True):
        st.session_state.page = "Interactive Lab"
        st.rerun()

    if st.button("Explore the Brain", use_container_width=True):
        st.session_state.page = "Explore Brain"
        st.rerun()
# ============================================================
# PART 11 — APPOINTMENTS & CONSULTATION REQUESTS
# ============================================================

def initialize_appointment_table():
    db_execute("""
        CREATE TABLE IF NOT EXISTS appointment_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            purpose TEXT NOT NULL,
            preferred_date TEXT NOT NULL,
            preferred_time TEXT NOT NULL,
            contact_method TEXT NOT NULL,
            message TEXT,
            fee TEXT,
            payment_status TEXT DEFAULT 'Not paid',
            appointment_status TEXT DEFAULT 'Pending',
            created_at TEXT NOT NULL
        )
    """)


def create_appointment_request(
    user_id,
    purpose,
    preferred_date,
    preferred_time,
    contact_method,
    message,
    fee
):
    try:
        db_execute(
            """
            INSERT INTO appointment_requests
            (
                user_id,
                purpose,
                preferred_date,
                preferred_time,
                contact_method,
                message,
                fee,
                payment_status,
                appointment_status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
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
        )
        return True

    except Exception:
        return False


def get_user_appointments(user_id):
    try:
        return db_fetch_all(
            """
            SELECT *
            FROM appointment_requests
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,)
        )
    except Exception:
        return []


def page_appointments():
    if not require_login():
        return

    initialize_appointment_table()

    st.title("📅 Appointments & Consultation")
    st.caption("Appointment requests with Ayna Jaffri")

    user = st.session_state.get("user")

    if not user:
        st.warning("Please login before requesting an appointment.")
        return

    user_id = user.get("id")

    st.info(
        "Submit your preferred date and time. Your request will remain "
        "pending until availability is checked and confirmed."
    )

    st.markdown("### 1. Select your appointment purpose")

    purposes = [
        "NeuroLens Discussion",
        "Cognitive Neuroscience Research Guidance",
        "Research Collaboration",
        "Research Methodology Discussion",
        "General Consultation"
    ]

    purpose = st.selectbox(
        "Purpose",
        purposes,
        key="appointment_purpose"
    )

    st.markdown("### 2. Preferred date and time")

    preferred_date = st.date_input(
        "Preferred date",
        min_value=date.today(),
        key="appointment_date"
    )

    preferred_time = st.selectbox(
        "Preferred time",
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
        "These are requested time preferences, not confirmed available slots. "
        "All times are interpreted as Pakistan Standard Time."
    )

    st.markdown("### 3. Contact preference")

    contact_method = st.radio(
        "How would you prefer to communicate?",
        [
            "Text / Email",
            "Video meeting (if mutually arranged)",
            "Call (if mutually arranged)"
        ],
        index=0,
        key="appointment_contact"
    )

    message = st.text_area(
        "Tell Ayna briefly what you would like to discuss",
        max_chars=1500,
        key="appointment_message"
    )

    configured_fee = str(
        globals().get("CONSULTATION_FEE", "")
    ).strip()

    if configured_fee:
        st.markdown("### 4. Consultation fee")
        st.write(f"Configured consultation fee: {configured_fee}")
        st.caption(
            "Confirm the applicable fee and payment instructions before "
            "making any payment."
        )
    else:
        st.markdown("### 4. Consultation fee")
        st.info(
            "No consultation fee has been configured. "
            "Please confirm the terms before proceeding."
        )

    st.divider()

    if st.button(
        "📩 Submit Appointment Request",
        type="primary",
        use_container_width=True
    ):
        if preferred_date < date.today():
            st.error("Please choose a future date.")
        elif not message.strip():
            st.error("Please briefly describe the purpose of your request.")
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
                    "Your appointment request has been submitted. "
                    "Its status is Pending, not Confirmed."
                )
                st.rerun()
            else:
                st.error(
                    "Your request could not be saved. "
                    "Please try again later."
                )

    st.divider()

    st.markdown("### 5. My appointment requests")

    requests = get_user_appointments(user_id)

    if not requests:
        st.info("You have not submitted an appointment request yet.")

    for request in requests:
        with st.expander(
            f"{request.get('purpose', 'Appointment')} — "
            f"{request.get('preferred_date', '')}"
        ):
            st.write("**Preferred date:**", request.get("preferred_date"))
            st.write("**Preferred time:**", request.get("preferred_time"))
            st.write("**Contact preference:**", request.get("contact_method"))
            st.write("**Request:**", request.get("message"))
            st.write("**Fee:**", request.get("fee"))
            st.write("**Payment:**", request.get("payment_status"))
            st.write("**Status:**", request.get("appointment_status"))

    st.caption(
        "Ayna Jaffri is the human creator/consultation contact. "
        "Ayna AI is a separate educational AI assistant. "
        "Submitting this form does not automatically book a meeting."
    )

# ============================================================
# PART 12 — NEUROLENS OWNER CONTROL CENTER
# ============================================================

def get_owner_email():
    return str(get_secret("OWNER_EMAIL", "") or "").strip().lower()


def is_neurolens_owner():
    user = st.session_state.get("user")

    if not isinstance(user, dict):
        return False

    owner_email = get_owner_email()
    user_email = str(user.get("email", "") or "").strip().lower()

    return bool(owner_email and user_email and user_email == owner_email)


def owner_safe_count(table_name):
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
            ORDER BY created_at DESC
            LIMIT ?
        """,
    }

    if table_name not in allowed_queries:
        return []

    try:
        return db_fetch_all(allowed_queries[table_name], (limit,)) or []
    except Exception:
        return []


def page_owner_control_center():
    if not require_neurolens_permission(
        "manage_platform",
        "Access denied. Owner permission required.",
    ):
        return

    st.title("🛡️ NeuroLens Owner Control Center")
    st.caption("Platform overview, operational monitoring and management")

    if not st.session_state.get("user"):
        st.warning("Please login first.")
        return

    if not is_neurolens_owner():
        st.error("Access denied. Owner permission required.")
        return

    st.success("Owner access verified.")

    st.markdown("### Platform Overview")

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
                st.metric(label, owner_safe_count(table))

    st.divider()

    tab_users, tab_appointments, tab_research, tab_ai, tab_security, tab_moderation, tab_verification, tab_output_review, tab_roadmap = st.tabs([
        "Users",
        "Appointments",
        "Research",
        "AI Activity",
        "Security",
        "Message Moderation",
        "Partner Verification",
        "Research Output Review",
        "Advanced Stage"
    ])

    with tab_users:
        st.subheader("Registered Users")

        users = owner_recent_records("users", 30)

        if users:
            st.dataframe(
                pd.DataFrame(users),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No user records available.")

        st.caption(
            "This view shows basic account information only. "
            "It does not provide access to private journal entries."
        )

    with tab_appointments:
        st.subheader("Appointment Requests")

        appointments = owner_recent_records("appointments", 50)

        if appointments:
            st.dataframe(
                pd.DataFrame(appointments),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No appointment requests available.")

        st.warning(
            "Requests shown here are not automatically confirmed. "
            "Payment and appointment status must be verified separately."
        )

    with tab_research:
        st.subheader("Research Activity")

        bookmarks = owner_recent_records("bookmarks", 30)

        if bookmarks:
            st.dataframe(
                pd.DataFrame(bookmarks),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No research bookmarks available.")

    with tab_ai:
        st.subheader("AI Activity Overview")

        messages = owner_recent_records("ai_usage", 30)

        if messages:
            st.dataframe(
                pd.DataFrame(messages),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No AI activity records available.")

        st.caption(
            "This is operational metadata, not a private conversation viewer. "
            "Private Ayna conversations must remain protected."
        )

    with tab_security:
        st.subheader("Security and Audit Overview")

        st.write("Audit records:", owner_safe_count("audit_logs"))

        audit_records = owner_recent_records("audit", 30)

        if audit_records:
            st.dataframe(
                pd.DataFrame(audit_records),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No audit records available.")

        st.warning(
            "This dashboard does not replace database-level security, "
            "Supabase RLS policies, server-side authorization or security audits."
        )

    with tab_moderation:
        st.subheader("Reported direct messages")
        st.caption(
            "Only the platform owner can review messages explicitly reported by a participant. "
            "Use message content only to assess the report; private journals and Ayna AI chats are excluded."
        )
        reports = owner_list_world_message_reports(100)
        if not reports:
            st.info("No reported messages.")
        else:
            for report in reports:
                with st.container(border=True):
                    st.markdown(f"**{report['world'].title()} World · {report['status'].title()}**")
                    st.caption(
                        f"Reported by {report.get('reporter_name') or 'Member'} · "
                        f"Sender: {report.get('sender_name') or 'Member'} · {report['reported_at']}"
                    )
                    st.write(report["message_text"])
                    st.caption(f"Reason: {report['reason']}")
                    if report["status"] == "submitted":
                        reviewed_col, closed_col = st.columns(2)
                        if reviewed_col.button("Mark reviewed", key=f"review_report_{report['report_id']}"):
                            ok, message = owner_update_world_report_status(report["report_id"], "reviewed")
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()
                        if closed_col.button("Close report", key=f"close_report_{report['report_id']}"):
                            ok, message = owner_update_world_report_status(report["report_id"], "closed")
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()

    with tab_verification:
        st.subheader("Institutional affiliation evidence review")
        st.caption("Review public evidence links only. A verified label means the submitted evidence was reviewed; it is not institutional endorsement or a guarantee of identity.")
        verification_requests = owner_list_partner_verification_requests(100)
        if not verification_requests:
            st.info("No partner verification requests awaiting review.")
        for verification in verification_requests:
            with st.container(border=True):
                st.markdown(f"**{verification['display_name']} · {verification['organisation_name']}**")
                st.caption(f"{verification['country']} · {verification['professional_role']} · Submitted {verification['created_at']}")
                st.write("Evidence type: " + verification["evidence_type"])
                st.write("Organisation website: " + verification["organisation_url"])
                st.write("Supporting public page: " + verification["evidence_url"])
                if verification.get("applicant_note"):
                    st.write("Applicant context: " + verification["applicant_note"])
                reviewer_note = st.text_area("Reviewer note", max_chars=1500, key="partner_review_note_" + verification["id"])
                review_cols = st.columns(3)
                if review_cols[0].button("Mark evidence reviewed", key="partner_verified_" + verification["id"]):
                    ok, message = owner_review_partner_verification(verification["id"], "verified", reviewer_note)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                if review_cols[1].button("Request more information", key="partner_more_info_" + verification["id"]):
                    ok, message = owner_review_partner_verification(verification["id"], "needs_info", reviewer_note)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                if review_cols[2].button("Unable to verify", key="partner_unverified_" + verification["id"]):
                    ok, message = owner_review_partner_verification(verification["id"], "not_verified", reviewer_note)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()

    with tab_output_review:
        st.subheader("Research output and DOI evidence review")
        st.caption("Owner review is a manual evidence check. NeuroLens does not automatically query Crossref, PubMed or publisher systems. A verified label means the submitted public evidence was reviewed, not that authorship, peer review or institutional endorsement is guaranteed.")
        output_reviews = owner_list_professional_output_reviews(100)
        if not output_reviews:
            st.info("No research output review requests are pending.")
        for output_review in output_reviews:
            with st.container(border=True):
                st.markdown("**" + output_review["title"] + "** · " + output_review["output_type"].title())
                st.caption("Project: " + output_review["project_title"] + " · Requested by: " + output_review["requester_name"] + " · " + output_review["requested_at"])
                st.write("Claimed status: " + output_review["output_status"].replace("_", " ").title())
                if output_review.get("doi"):
                    st.write("DOI: " + output_review["doi"])
                    if st.button("Look up DOI metadata", key="crossref_lookup_" + output_review["review_id"]):
                        metadata = lookup_crossref_doi_metadata(output_review["doi"])
                        st.session_state["crossref_result_" + output_review["review_id"]] = metadata
                    metadata = st.session_state.get("crossref_result_" + output_review["review_id"])
                    if metadata:
                        if metadata.get("ok"):
                            st.success("Crossref metadata retrieved" + (" (cached)" if metadata.get("cached") else ""))
                            st.write("**Registered title:** " + (metadata.get("title") or "Not supplied"))
                            st.write("**Authors listed in metadata:** " + ("; ".join(metadata.get("authors") or []) or "Not supplied"))
                            st.caption("Journal: " + (metadata.get("journal") or "Not supplied") + " · Publisher: " + (metadata.get("publisher") or "Not supplied"))
                            st.caption("Publication date: " + (metadata.get("published") or "Not supplied") + " · Record type: " + (metadata.get("type") or "Not supplied"))
                            st.caption("Crossref citation count: " + str(metadata.get("indexed_citations", 0)))
                            st.caption("Metadata record: " + (metadata.get("url") or "Not supplied"))
                            st.info("Compare the returned title, authors and publication details with the submitted evidence. A registry record confirms metadata registration only; it does not establish that the requester is an author or that peer review, publication status or institutional affiliation is genuine.")
                        else:
                            st.warning(metadata.get("message", "Metadata unavailable."))
                    if st.button("Try DataCite registry", key="datacite_lookup_" + output_review["review_id"]):
                        datacite_result = lookup_datacite_doi_metadata(output_review["doi"])
                        st.session_state["datacite_result_" + output_review["review_id"]] = datacite_result
                    datacite_result = st.session_state.get("datacite_result_" + output_review["review_id"])
                    if datacite_result:
                        if datacite_result.get("ok"):
                            st.success("DataCite metadata retrieved" + (" (cached)" if datacite_result.get("cached") else ""))
                            st.write("**Registered title:** " + (datacite_result.get("title") or "Not supplied"))
                            st.write("**Creators listed in metadata:** " + ("; ".join(datacite_result.get("authors") or []) or "Not supplied"))
                            st.caption("Container: " + (datacite_result.get("journal") or "Not supplied") + " · Publisher: " + (datacite_result.get("publisher") or "Not supplied"))
                            st.caption("Publication year: " + (datacite_result.get("published") or "Not supplied") + " · Resource type: " + (datacite_result.get("type") or "Not supplied"))
                            st.caption("Record state: " + (datacite_result.get("state") or "Not supplied") + " · Metadata URL: " + (datacite_result.get("url") or "Not supplied"))
                            st.info("DataCite metadata helps identify a registered research object, dataset or other output. It does not verify the submitter's identity, authorship, peer review or institutional endorsement.")
                        else:
                            st.warning(datacite_result.get("message", "DataCite metadata unavailable."))
                if output_review.get("external_url"):
                    st.markdown("[Open submitted evidence](" + output_review["external_url"] + ")")
                if output_review.get("description"):
                    st.write(output_review["description"])
                note = st.text_area("Review note", max_chars=1500, key="output_review_note_" + output_review["review_id"])
                review_cols = st.columns(3)
                if review_cols[0].button("Mark evidence reviewed", key="output_verified_" + output_review["review_id"]):
                    ok, message = owner_review_professional_output(output_review["review_id"], "verified", note)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                if review_cols[1].button("Request more information", key="output_more_info_" + output_review["review_id"]):
                    ok, message = owner_review_professional_output(output_review["review_id"], "needs_info", note)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                if review_cols[2].button("Unable to verify", key="output_not_verified_" + output_review["review_id"]):
                    ok, message = owner_review_professional_output(output_review["review_id"], "not_verified", note)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()

    with tab_roadmap:
        st.subheader("Advanced Stage — Preview")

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
            st.markdown(f"- 🔒 Planned: {feature}")

        st.info(
            "These features are roadmap previews, not claims that "
            "the Advanced Stage is already operational."
        )

    st.divider()

    if st.button("Refresh Owner Dashboard", use_container_width=True):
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
        "view_projects",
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
    db_execute("""
        CREATE TABLE IF NOT EXISTS staff_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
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
            assigned_to INTEGER,
            status TEXT DEFAULT 'Pending',
            created_by INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    db_execute("""
        CREATE TABLE IF NOT EXISTS research_projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            status TEXT DEFAULT 'Planning',
            created_by INTEGER,
            created_at TEXT NOT NULL
        )
    """)


def get_staff_record(user_id):
    initialize_staff_tables()

    return db_fetch_one(
        """
        SELECT staff_members.*, users.email
        FROM staff_members
        JOIN users ON users.id = staff_members.user_id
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
        return record.get("role")

    return None


def staff_has_permission(user_id, permission):
    role = get_staff_role(user_id)

    if not role:
        return False

    return permission in STAFF_ROLES.get(role, [])


# Central permission map for NeuroWorld and account-level routes.
# Staff-specific permissions continue to be sourced from STAFF_ROLES.
NEUROLENS_ROLE_PERMISSIONS = {
    "user": {
        "access_brain_world", "access_social_world", "access_healing_world",
        "access_professional_world", "access_research_world",
        "access_research_learning", "edit_own_profile", "manage_own_privacy",
    },
    "researcher": {
        "access_brain_world", "access_social_world", "access_healing_world",
        "access_professional_world", "access_research_world",
        "access_research_learning", "edit_own_profile", "manage_own_privacy",
        "use_research_workspace", "use_staff_workspace",
    },
    "staff": {
        "access_brain_world", "access_social_world", "access_healing_world",
        "access_professional_world", "access_research_world",
        "access_research_learning", "edit_own_profile", "manage_own_privacy",
        "use_staff_workspace",
    },
    "owner": {
        "access_brain_world", "access_social_world", "access_healing_world",
        "access_professional_world", "access_research_world",
        "access_research_learning", "edit_own_profile", "manage_own_privacy",
        "use_research_workspace", "use_staff_workspace", "manage_platform",
    },
}


def get_neurolens_access_role(user_id=None):
    """Resolve privileges from the authenticated account and current DB records."""
    if not st.session_state.get("authenticated") or not require_login():
        return None

    active_user_id = st.session_state.user_id
    if user_id is not None and user_id != active_user_id:
        return None

    if is_neurolens_owner():
        return "owner"

    staff_role = get_staff_role(active_user_id)
    if staff_role:
        if staff_role == "Researcher":
            return "researcher"
        return "staff"

    account = db_fetch_one(
        "SELECT role, active FROM users WHERE id = ?",
        (active_user_id,),
    )
    if not account or not account.get("active"):
        return None

    role = str(account.get("role") or "user").strip().lower()
    return role if role in NEUROLENS_ROLE_PERMISSIONS else "user"


def has_neurolens_permission(permission, user_id=None):
    """Check a named permission against the current authoritative account role."""
    role = get_neurolens_access_role(user_id)
    if not role:
        return False

    allowed = NEUROLENS_ROLE_PERMISSIONS.get(role, set())
    if permission in allowed:
        return True

    # Keep existing granular staff permissions authoritative and compatible.
    if role in ("staff", "researcher"):
        return staff_has_permission(st.session_state.user_id, permission)

    return False


def require_neurolens_permission(permission, message=None):
    if not require_login():
        return False

    if not has_neurolens_permission(permission):
        st.error(message or "You do not have permission to access this area.")
        create_audit_log(
            st.session_state.user_id,
            "permission_denied:" + str(permission),
        )
        return False

    return True


def get_world_privacy_preferences(profile_owner_id):
    """Return privacy settings for one account, defaulting to private."""
    if not profile_owner_id:
        return {
            "profile_visibility": "Private",
            "social_discoverable": False,
            "professional_discoverable": False,
            "healing_private": True,
        }

    saved = db_fetch_one(
        """
        SELECT profile_visibility, social_discoverable,
               professional_discoverable, healing_private
        FROM world_preferences
        WHERE user_id = ?
        """,
        (profile_owner_id,),
    ) or {}

    visibility = saved.get("profile_visibility", "Private")
    if visibility not in ("Private", "Public"):
        visibility = "Private"

    return {
        "profile_visibility": visibility,
        "social_discoverable": bool(saved.get("social_discoverable", 0)),
        "professional_discoverable": bool(saved.get("professional_discoverable", 0)),
        # Healing privacy is an invariant, not a user-toggle or role override.
        "healing_private": True,
    }


def can_view_world_profile(viewer_id, profile_owner_id, world):
    """Evaluate future directory visibility without exposing healing data."""
    if not viewer_id or not profile_owner_id:
        return False

    if viewer_id == profile_owner_id:
        return True

    world_key = str(world or "").strip().lower()
    if world_key not in ("social", "professional"):
        return False

    preferences = get_world_privacy_preferences(profile_owner_id)
    if preferences["profile_visibility"] != "Public":
        return False

    if world_key == "social":
        return preferences["social_discoverable"]

    return preferences["professional_discoverable"]


def send_world_connection_request(recipient_id, world):
    """Create a consent-based request only for an opted-in public profile."""
    if not require_login():
        return False, "Please sign in first."

    requester_id = st.session_state.user_id
    recipient_id = str(recipient_id or "").strip()
    world_key = str(world or "").strip().lower()

    if world_key not in ("social", "professional"):
        return False, "Connection requests are unavailable for this world."
    if not recipient_id or recipient_id == requester_id:
        return False, "Choose another member to connect with."

    recipient = db_fetch_one(
        "SELECT id FROM users WHERE id = ? AND active = 1",
        (recipient_id,),
    )
    if not recipient:
        return False, "This member is unavailable."

    if not can_view_world_profile(requester_id, recipient_id, world_key):
        return False, "This member has not enabled discovery in this world."

    existing = db_fetch_one(
        """
        SELECT status FROM world_connection_requests
        WHERE requester_id = ? AND recipient_id = ? AND world = ?
          AND status IN ('pending', 'accepted')
        ORDER BY created_at DESC LIMIT 1
        """,
        (requester_id, recipient_id, world_key),
    )
    if existing:
        return False, (
            "A request is already pending."
            if existing["status"] == "pending"
            else "You are already connected in this world."
        )

    request_id = secrets.token_hex(16)
    now = datetime.now().isoformat()
    saved = db_execute(
        """
        INSERT INTO world_connection_requests
        (id, requester_id, recipient_id, world, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'pending', ?, ?)
        """,
        (request_id, requester_id, recipient_id, world_key, now, now),
    )
    if not saved:
        return False, "The request could not be saved. Please try again."

    create_audit_log(requester_id, f"world_connection_request_sent:{world_key}")
    return True, "Connection request sent."


def respond_world_connection_request(request_id, decision):
    """Only the intended recipient may accept or decline a pending request."""
    if not require_login():
        return False, "Please sign in first."

    decision_key = str(decision or "").strip().lower()
    if decision_key not in ("accepted", "declined"):
        return False, "Choose accept or decline."

    user_id = st.session_state.user_id
    request_id = str(request_id or "").strip()
    request = db_fetch_one(
        """
        SELECT id, world FROM world_connection_requests
        WHERE id = ? AND recipient_id = ? AND status = 'pending'
        """,
        (request_id, user_id),
    )
    if not request:
        return False, "Request not found or no longer pending."

    updated = db_execute(
        """
        UPDATE world_connection_requests
        SET status = ?, updated_at = ?
        WHERE id = ? AND recipient_id = ? AND status = 'pending'
        """,
        (decision_key, datetime.now().isoformat(), request_id, user_id),
    )
    if updated:
        create_audit_log(user_id, f"world_connection_request_{decision_key}:{request['world']}")
        return True, f"Request {decision_key}."
    return False, "The request could not be updated."


def cancel_world_connection_request(request_id):
    """Only the original requester may cancel their own pending request."""
    if not require_login():
        return False, "Please sign in first."

    user_id = st.session_state.user_id
    request_id = str(request_id or "").strip()
    request = db_fetch_one(
        """
        SELECT id, world FROM world_connection_requests
        WHERE id = ? AND requester_id = ? AND status = 'pending'
        """,
        (request_id, user_id),
    )
    if not request:
        return False, "Request not found or no longer pending."

    updated = db_execute(
        """
        UPDATE world_connection_requests
        SET status = 'cancelled', updated_at = ?
        WHERE id = ? AND requester_id = ? AND status = 'pending'
        """,
        (datetime.now().isoformat(), request_id, user_id),
    )
    if updated:
        create_audit_log(user_id, f"world_connection_request_cancelled:{request['world']}")
        return True, "Request cancelled."
    return False, "The request could not be cancelled."


def list_my_world_connection_requests(direction="incoming", world=None):
    """Return only the signed-in account's own request records."""
    if not require_login():
        return []

    direction_key = str(direction or "").strip().lower()
    if direction_key not in ("incoming", "outgoing"):
        return []

    world_key = str(world or "").strip().lower()
    if world_key and world_key not in ("social", "professional"):
        return []

    user_id = st.session_state.user_id
    owner_column = "recipient_id" if direction_key == "incoming" else "requester_id"
    other_column = "requester_id" if direction_key == "incoming" else "recipient_id"
    query = f"""
        SELECT r.id, r.world, r.status, r.created_at, r.updated_at,
               u.id AS other_user_id,
               u.display_name AS other_display_name
        FROM world_connection_requests AS r
        INNER JOIN users AS u ON u.id = r.{other_column}
        WHERE r.{owner_column} = ?
          AND u.active = 1
    """
    values = [user_id]
    if world_key:
        query += " AND r.world = ?"
        values.append(world_key)
    query += " ORDER BY r.created_at DESC LIMIT 100"
    return db_fetch_all(query, tuple(values))


def world_members_are_connected(user_a, user_b, world):
    """Require an accepted connection in the exact world before messaging."""
    world_key = str(world or "").strip().lower()
    if not user_a or not user_b or user_a == user_b or world_key not in ("social", "professional"):
        return False
    connection = db_fetch_one(
        """
        SELECT id FROM world_connection_requests
        WHERE world = ? AND status = 'accepted'
          AND ((requester_id = ? AND recipient_id = ?)
            OR (requester_id = ? AND recipient_id = ?))
        LIMIT 1
        """,
        (world_key, user_a, user_b, user_b, user_a),
    )
    return bool(connection)


def world_members_blocked(user_a, user_b, world):
    world_key = str(world or "").strip().lower()
    if not user_a or not user_b or world_key not in ("social", "professional"):
        return True
    return bool(db_fetch_one(
        """
        SELECT id FROM world_member_blocks
        WHERE world = ?
          AND ((blocker_id = ? AND blocked_id = ?)
            OR (blocker_id = ? AND blocked_id = ?))
        LIMIT 1
        """,
        (world_key, user_a, user_b, user_b, user_a),
    ))


def block_world_member(other_user_id, world):
    if not require_login():
        return False, "Please sign in first."
    blocker_id = st.session_state.user_id
    other_user_id = str(other_user_id or "").strip()
    world_key = str(world or "").strip().lower()
    if world_key not in ("social", "professional") or not other_user_id or other_user_id == blocker_id:
        return False, "Choose a valid member and world."
    if not world_members_are_connected(blocker_id, other_user_id, world_key):
        return False, "You can block members only from an existing connection."
    saved = db_execute(
        """
        INSERT OR IGNORE INTO world_member_blocks
        (id, blocker_id, blocked_id, world, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (secrets.token_hex(16), blocker_id, other_user_id, world_key, datetime.now().isoformat()),
    )
    if saved:
        create_audit_log(blocker_id, f"world_member_blocked:{world_key}")
        return True, "Member blocked in this world. Messaging is disabled between both accounts."
    return False, "Block action could not be saved."


def list_my_world_blocks(world=None):
    if not require_login():
        return []
    world_key = str(world or "").strip().lower()
    if world_key and world_key not in ("social", "professional"):
        return []
    query = """
        SELECT b.id, b.blocked_id, b.world, b.created_at,
               u.display_name AS blocked_display_name
        FROM world_member_blocks AS b
        JOIN users AS u ON u.id = b.blocked_id
        WHERE b.blocker_id = ?
    """
    values = [st.session_state.user_id]
    if world_key:
        query += " AND b.world = ?"
        values.append(world_key)
    query += " ORDER BY b.created_at DESC LIMIT 100"
    return db_fetch_all(query, tuple(values)) or []


def unblock_world_member(block_id):
    if not require_login():
        return False, "Please sign in first."
    result = db_fetch_one(
        "SELECT id FROM world_member_blocks WHERE id = ? AND blocker_id = ?",
        (str(block_id or ""), st.session_state.user_id),
    )
    if not result:
        return False, "Block record not found."
    deleted = db_execute(
        "DELETE FROM world_member_blocks WHERE id = ? AND blocker_id = ?",
        (result["id"], st.session_state.user_id),
    )
    if deleted:
        create_audit_log(st.session_state.user_id, "world_member_unblocked")
        return True, "Member unblocked. They may be able to contact you again if connection rules permit."
    return False, "Could not remove block."


def owner_list_world_message_reports(limit=100):
    if not require_neurolens_permission("manage_platform"):
        return []
    safe_limit = max(1, min(int(limit or 100), 200))
    return db_fetch_all(
        """
        SELECT r.id AS report_id, r.reason, r.status, r.created_at AS reported_at,
               m.id AS message_id, m.world, m.message_text, m.created_at AS message_created_at,
               reporter.display_name AS reporter_name,
               sender.display_name AS sender_name
        FROM world_message_reports AS r
        JOIN world_direct_messages AS m ON m.id = r.message_id
        JOIN users AS reporter ON reporter.id = r.reporter_id
        JOIN users AS sender ON sender.id = m.sender_id
        ORDER BY CASE r.status WHEN 'submitted' THEN 0 WHEN 'reviewed' THEN 1 ELSE 2 END,
                 r.created_at DESC
        LIMIT ?
        """,
        (safe_limit,),
    ) or []


def owner_update_world_report_status(report_id, status):
    if not require_neurolens_permission("manage_platform"):
        return False, "Owner permission required."
    status_key = str(status or "").strip().lower()
    if status_key not in ("reviewed", "closed"):
        return False, "Choose a valid moderation status."
    changed = db_execute(
        """
        UPDATE world_message_reports
        SET status = ?
        WHERE id = ? AND status = 'submitted'
        """,
        (status_key, str(report_id or "")),
    )
    if changed:
        create_audit_log(st.session_state.user_id, f"world_report_status:{status_key}")
        return True, f"Report marked {status_key}."
    return False, "Report was not updated; it may already have been handled."


def report_world_message(message_id, reason):
    if not require_login():
        return False, "Please sign in first."
    reporter_id = st.session_state.user_id
    message_id = str(message_id or "").strip()
    reason_text = str(reason or "").strip()
    if len(reason_text) < 3 or len(reason_text) > 500:
        return False, "Please provide a reason between 3 and 500 characters."
    message = db_fetch_one(
        """
        SELECT id, sender_id, recipient_id, world
        FROM world_direct_messages
        WHERE id = ? AND (sender_id = ? OR recipient_id = ?)
        """,
        (message_id, reporter_id, reporter_id),
    )
    if not message or message["sender_id"] == reporter_id:
        return False, "Only a received message can be reported."
    saved = db_execute(
        """
        INSERT OR IGNORE INTO world_message_reports
        (id, message_id, reporter_id, reason, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (secrets.token_hex(16), message_id, reporter_id, reason_text, datetime.now().isoformat()),
    )
    if saved:
        create_audit_log(reporter_id, f"world_message_reported:{message['world']}")
        return True, "Report submitted for review."
    return False, "This message may already have been reported."


def count_unread_world_messages(other_user_id, world):
    if not require_login():
        return 0
    viewer_id = st.session_state.user_id
    other_user_id = str(other_user_id or "").strip()
    world_key = str(world or "").strip().lower()
    if world_key not in ("social", "professional") or not other_user_id:
        return 0
    if not world_members_are_connected(viewer_id, other_user_id, world_key) or world_members_blocked(viewer_id, other_user_id, world_key):
        return 0
    row = db_fetch_one(
        """
        SELECT COUNT(*) AS unread_count
        FROM world_direct_messages AS m
        LEFT JOIN world_message_reads AS rd
          ON rd.message_id = m.id AND rd.user_id = ?
        WHERE m.world = ? AND m.sender_id = ? AND m.recipient_id = ?
          AND rd.message_id IS NULL
        """,
        (viewer_id, world_key, other_user_id, viewer_id),
    )
    return int(row["unread_count"]) if row else 0


def mark_world_messages_read(other_user_id, world):
    if not require_login():
        return False
    viewer_id = st.session_state.user_id
    other_user_id = str(other_user_id or "").strip()
    world_key = str(world or "").strip().lower()
    if world_key not in ("social", "professional") or not other_user_id:
        return False
    if not world_members_are_connected(viewer_id, other_user_id, world_key) or world_members_blocked(viewer_id, other_user_id, world_key):
        return False
    return db_execute(
        """
        INSERT OR IGNORE INTO world_message_reads (message_id, user_id, read_at)
        SELECT m.id, ?, ?
        FROM world_direct_messages AS m
        WHERE m.world = ? AND m.sender_id = ? AND m.recipient_id = ?
        """,
        (viewer_id, datetime.now().isoformat(), world_key, other_user_id, viewer_id),
    )


def send_world_direct_message(recipient_id, world, message_text):
    """Save a short message only between accepted connections in one world."""
    if not require_login():
        return False, "Please sign in first."
    sender_id = st.session_state.user_id
    recipient_id = str(recipient_id or "").strip()
    world_key = str(world or "").strip().lower()
    message = str(message_text or "").strip()

    if world_key not in ("social", "professional"):
        return False, "Messaging is unavailable in this world."
    if not recipient_id or recipient_id == sender_id:
        return False, "Choose a valid connection."
    if not message:
        return False, "Write a message first."
    if len(message) > 2000:
        return False, "Messages must be 2,000 characters or fewer."

    recipient = db_fetch_one(
        "SELECT id FROM users WHERE id = ? AND active = 1",
        (recipient_id,),
    )
    if not recipient or not world_members_are_connected(sender_id, recipient_id, world_key):
        return False, "Messaging is available only with accepted connections in this world."
    if world_members_blocked(sender_id, recipient_id, world_key):
        return False, "Messaging is disabled because one member has blocked the other."

    message_id = secrets.token_hex(16)
    saved = db_execute(
        """
        INSERT INTO world_direct_messages
        (id, world, sender_id, recipient_id, message_text, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (message_id, world_key, sender_id, recipient_id, message, datetime.now().isoformat()),
    )
    if not saved:
        return False, "Message could not be saved."
    create_audit_log(sender_id, f"world_direct_message_sent:{world_key}")
    return True, "Message sent."


def get_world_direct_messages(other_user_id, world, limit=100):
    """Return a private conversation only to either connected participant."""
    if not require_login():
        return []
    viewer_id = st.session_state.user_id
    other_user_id = str(other_user_id or "").strip()
    world_key = str(world or "").strip().lower()
    if world_key not in ("social", "professional") or not other_user_id:
        return []
    if not world_members_are_connected(viewer_id, other_user_id, world_key):
        return []
    if world_members_blocked(viewer_id, other_user_id, world_key):
        return []

    safe_limit = max(1, min(int(limit or 100), 100))
    return db_fetch_all(
        """
        SELECT id, sender_id, recipient_id, message_text, created_at
        FROM world_direct_messages
        WHERE world = ?
          AND ((sender_id = ? AND recipient_id = ?)
            OR (sender_id = ? AND recipient_id = ?))
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (world_key, viewer_id, other_user_id, other_user_id, viewer_id, safe_limit),
    ) or []


def create_staff_member(user_id, role):
    if role not in STAFF_ROLES:
        return False

    initialize_staff_tables()

    db_execute(
        """
        INSERT INTO staff_members
        (user_id, role, status, created_at)
        VALUES (?, ?, 'active', ?)
        ON CONFLICT(user_id)
        DO UPDATE SET role = excluded.role, status = 'active'
        """,
        (user_id, role, datetime.now().isoformat())
    )

    return True


def create_staff_task(title, description, category, assigned_to, created_by):
    initialize_staff_tables()

    db_execute(
        """
        INSERT INTO staff_tasks
        (title, description, category, assigned_to,
         status, created_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'Pending', ?, ?, ?)
        """,
        (
            title,
            description,
            category,
            assigned_to,
            created_by,
            datetime.now().isoformat(),
            datetime.now().isoformat(),
        )
    )


def get_staff_tasks(user_id, role=None):
    initialize_staff_tables()

    # Never trust a role supplied by the caller; reload the active DB role.
    actual_role = get_staff_role(user_id)
    if not actual_role or not staff_has_permission(user_id, "view_tasks"):
        return []

    if actual_role == "Admin":
        return db_fetch_all(
            """
            SELECT staff_tasks.*, users.email AS assigned_email
            FROM staff_tasks
            LEFT JOIN users ON users.id = staff_tasks.assigned_to
            ORDER BY staff_tasks.id DESC
            """
        ) or []

    return db_fetch_all(
        """
        SELECT *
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

    if status not in allowed_statuses:
        return False

    initialize_staff_tables()

    # Re-check permission and role from the database at action time.
    actual_role = get_staff_role(user_id)
    if not actual_role or not staff_has_permission(user_id, "update_tasks"):
        return False

    if actual_role == "Admin":
        return db_execute(
            """
            UPDATE staff_tasks
            SET status = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, datetime.now().isoformat(), task_id)
        )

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
    if not staff_has_permission(user_id, "view_projects"):
        return []

    return db_fetch_all(
        """
        SELECT id, title, description, status, created_at
        FROM research_projects
        ORDER BY id DESC
        """
    ) or []


def get_staff_directory(user_id):
    if not staff_has_permission(user_id, "view_staff"):
        return []

    return db_fetch_all(
        """
        SELECT staff_members.id,
               users.email,
               staff_members.role,
               staff_members.status,
               staff_members.created_at
        FROM staff_members
        JOIN users ON users.id = staff_members.user_id
        WHERE staff_members.status = 'active'
        ORDER BY staff_members.id DESC
        """
    ) or []


def page_staff_workspace():
    if not require_neurolens_permission(
        "use_staff_workspace",
        "Staff workspace access has not been assigned to this account.",
    ):
        return

    st.title("👥 NeuroLens Staff Workspace")
    st.caption("Role-based workspace for platform operations")

    user = st.session_state.get("user")

    if not user:
        st.warning("Please login first.")
        return

    user_id = user.get("id")

    if not user_id:
        st.error("User account ID is unavailable.")
        return

    initialize_staff_tables()

    if is_neurolens_owner():
        st.info(
            "Owner account detected. Staff management access "
            "can be configured through the Owner Control Center."
        )

    role = get_staff_role(user_id)

    if not role:
        st.error(
            "Staff access has not been assigned to this account. "
            "Please contact the platform owner."
        )
        return

    st.success(f"Staff role: {role}")

    permissions = STAFF_ROLES.get(role, [])

    st.markdown("### Your Permissions")

    for permission in permissions:
        st.markdown(f"- ✅ {permission.replace('_', ' ').title()}")

    tab_tasks, tab_projects, tab_team = st.tabs([
        "My Tasks",
        "Research Projects",
        "Team"
    ])

    with tab_tasks:
        st.subheader("Assigned Tasks")

        tasks = get_staff_tasks(user_id, role)

        if tasks:
            for task in tasks:
                if not isinstance(task, dict):
                    continue

                with st.expander(
                    f"{task.get('title', 'Task')} — {task.get('status', 'Pending')}"
                ):
                    st.write(task.get("description", ""))
                    st.caption(
                        f"Category: {task.get('category', 'General')}"
                    )

                    current_status = task.get("status", "Pending")

                    statuses = [
                        "Pending",
                        "In Progress",
                        "Completed",
                        "On Hold",
                    ]

                    selected_status = st.selectbox(
                        "Update status",
                        statuses,
                        index=statuses.index(current_status)
                        if current_status in statuses else 0,
                        key=f"staff_task_{task.get('id')}"
                    )

                    if st.button(
                        "Save Task Status",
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
                                st.success("Task status updated.")
                                st.rerun()
                            else:
                                st.error(
                                    "Task was not updated. Your permission may have "
                                    "changed, or the task may no longer be assigned to you."
                                )
                        else:
                            st.error("You do not have permission.")
        else:
            st.info("No tasks assigned yet.")

    with tab_projects:
        st.subheader("Research Projects")

        if "view_projects" in permissions:
            projects = get_staff_projects(user_id)

            if projects:
                st.dataframe(
                    pd.DataFrame(projects),
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info("No research projects available.")
        else:
            st.info("Your role does not include project access.")

    with tab_team:
        st.subheader("Team Directory")

        if "view_staff" in permissions:
            members = get_staff_directory(user_id)

            if members:
                st.dataframe(
                    pd.DataFrame(members),
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info("No staff members found.")
        else:
            st.info("Team directory access is restricted.")

    st.divider()

    st.caption(
        "Staff workspace does not provide access to private journals, "
        "healing reflections, passwords or private AI conversations."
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
    st.title("🚀 NeuroLens Advanced Stage")
    st.caption("Future expansion modules and research technology roadmap")

    initialize_extension_registry()

    st.info(
        "Advanced Stage is a planned expansion. "
        "The Initial Stage remains separate and independent."
    )

    extensions = get_extension_registry()

    if not extensions:
        st.info("No extension modules registered.")
        return

    for extension in extensions:
        if not isinstance(extension, dict):
            continue

        with st.container(border=True):
            st.subheader(extension.get("display_name", "Extension"))
            st.write(extension.get("description", ""))

            status = extension.get("status", "Planned")

            if status == "Available":
                st.success("Available")
            elif status == "Preview":
                st.info("Preview")
            else:
                st.caption(f"Status: {status}")

            st.caption(
                "Extension key: "
                + str(extension.get("extension_key", ""))
            )

    st.divider()

    st.subheader("Architecture Principles")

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
        st.markdown(f"- ✅ {principle}")

    st.caption(
        f"Current database migration version: {get_schema_version()}"
    )

# ============================================================
# PART 15 — FINAL NAVIGATION, PAGE ROUTER & APP STARTUP
# Replace the OLD sidebar, router and footer section with this.
# ============================================================

def page_research_planning_workspace():
    """Structured, session-local scaffold for planning a research study."""
    st.title("🔬 Research Planning Workspace")
    st.caption("Turn a broad topic into a structured, reviewable research plan.")
    st.info(
        "Planning workspace only. It does not validate a research protocol, "
        "replace a literature review, or provide ethics approval. Drafts remain "
        "in this Streamlit session and are not yet saved to an account."
    )

    topic = st.text_input(
        "Research topic",
        placeholder="Example: CSTC circuits and conscious awareness",
        key="rpw_topic",
        max_chars=240,
    )
    background = st.text_area(
        "Background / what is already known",
        key="rpw_background",
        max_chars=2500,
    )
    gap = st.text_area(
        "Potential research gap",
        key="rpw_gap",
        max_chars=1800,
    )
    question = st.text_area(
        "Proposed research question",
        key="rpw_question",
        max_chars=1000,
    )
    aim = st.text_area(
        "Aim and objectives",
        key="rpw_aim",
        max_chars=1800,
    )
    design = st.selectbox(
        "Proposed study design",
        [
            "Scoping review",
            "Systematic review",
            "Cross-sectional observational study",
            "Longitudinal observational study",
            "Experimental study",
            "Qualitative study",
            "Mixed-methods study",
            "Not decided",
        ],
        key="rpw_design",
    )
    methods = st.text_area(
        "Methods / data sources",
        key="rpw_methods",
        max_chars=2500,
    )
    limitations = st.text_area(
        "Expected limitations and uncertainties",
        key="rpw_limitations",
        max_chars=1500,
    )
    ethics = st.text_area(
        "Ethics, consent, privacy and data-protection considerations",
        key="rpw_ethics",
        max_chars=1500,
    )

    if st.button("Generate research plan preview", key="rpw_generate"):
        if not topic.strip() or not question.strip():
            st.warning("Add at least a research topic and a research question.")
        else:
            st.session_state.rpw_plan = {
                "topic": topic.strip(),
                "background": background.strip(),
                "gap": gap.strip(),
                "question": question.strip(),
                "aim": aim.strip(),
                "design": design,
                "methods": methods.strip(),
                "limitations": limitations.strip(),
                "ethics": ethics.strip(),
            }

    plan = st.session_state.get("rpw_plan")
    if plan:
        st.divider()
        st.subheader("Research plan preview")
        st.markdown(f"### {plan['topic']}")
        sections = [
            ("Background", "background"),
            ("Potential gap", "gap"),
            ("Research question", "question"),
            ("Aim and objectives", "aim"),
            ("Study design", "design"),
            ("Methods / data sources", "methods"),
            ("Limitations", "limitations"),
            ("Ethics and data protection", "ethics"),
        ]
        for heading, key in sections:
            st.markdown(f"**{heading}**")
            st.write(plan[key] or "Not specified yet.")
        export_text = "\n\n".join(
            [f"# {plan['topic']}"] +
            [f"## {heading}\n{plan[key] or 'Not specified yet.'}"
             for heading, key in sections]
        )
        st.download_button(
            "Download plan as Markdown",
            data=export_text,
            file_name="neurolens_research_plan.md",
            mime="text/markdown",
            key="rpw_download",
        )
        st.caption(
            "Before proceeding, verify the gap against current peer-reviewed "
            "literature and obtain the required institutional ethics review."
        )


def page_literature_review_matrix():
    """Build a transparent literature matrix from loaded Europe PMC records."""
    st.title("📑 Literature Review Matrix")
    st.caption("Compare retrieved publications and record your own critical notes.")
    st.info(
        "The matrix uses publication metadata and abstracts returned by Europe PMC. "
        "Methods, findings and limitations must be checked against the full paper; "
        "an abstract alone may not contain enough detail."
    )

    articles = st.session_state.get("research_results", [])
    if not articles:
        st.warning("First search for papers in Research Library, then return here.")
        if st.button("Open Research Library", key="lrm_open_library"):
            st.session_state.page = "Research Library"
            st.rerun()
        return

    st.write(f"**Loaded publications:** {len(articles)}")
    matrix_rows = []
    for index, article in enumerate(articles):
        title = str(article.get("title") or "Title unavailable")
        authors = str(article.get("authorString") or "Authors unavailable")
        year = str(
            article.get("firstPublicationDate")
            or article.get("pubYear")
            or "Date unavailable"
        )
        journal = str(article.get("journalTitle") or "Journal unavailable")
        doi = str(article.get("doi") or "")
        abstract = str(
            article.get("abstractText")
            or "Abstract not available in this record."
        )
        url = research_article_url(article)

        with st.expander(f"{index + 1}. {title}", expanded=(index == 0)):
            st.write(f"**Authors:** {authors}")
            st.write(f"**Year:** {year}")
            st.write(f"**Journal:** {journal}")
            st.write(f"**DOI:** {doi or 'Not available'}")
            st.markdown("**Abstract / reported summary**")
            st.write(abstract)
            if url:
                st.markdown(f"[Open publication]({url})")

            method = st.text_area(
                "Study design / methods (verify from full text)",
                key=f"lrm_method_{index}",
                max_chars=1200,
            )
            finding = st.text_area(
                "Main findings",
                key=f"lrm_finding_{index}",
                max_chars=1200,
            )
            limitation = st.text_area(
                "Limitations / uncertainties",
                key=f"lrm_limitation_{index}",
                max_chars=1200,
            )
            relevance = st.text_area(
                "Relevance to your research question",
                key=f"lrm_relevance_{index}",
                max_chars=1000,
            )
            evidence_pattern = st.selectbox(
                "Relationship to findings in other reviewed studies",
                ["Not compared", "Broadly consistent", "Partially consistent", "Conflicting", "Not directly comparable"],
                key=f"lrm_evidence_pattern_{index}",
            )
            comparison_note = st.text_area(
                "Cross-study comparison note (record the specific papers compared)",
                key=f"lrm_comparison_{index}",
                max_chars=1200,
            )

        matrix_rows.append({
            "title": title,
            "authors": authors,
            "year": year,
            "journal": journal,
            "doi": doi,
            "method": method,
            "finding": finding,
            "limitation": limitation,
            "relevance": relevance,
            "evidence_pattern": evidence_pattern,
            "comparison_note": comparison_note,
            "url": url,
        })

    st.divider()
    st.subheader("Cross-study evidence synthesis")
    st.caption(
        "Synthesis is researcher-authored. Compare study contexts and methods "
        "before interpreting agreement; do not count papers as votes."
    )
    synthesis_consistency = st.text_area(
        "Overall pattern across findings (agreement, disagreement or mixed evidence)",
        key="lrm_synthesis_consistency", max_chars=1800,
    )
    synthesis_heterogeneity = st.text_area(
        "Differences in populations, settings, measures or study designs",
        key="lrm_synthesis_heterogeneity", max_chars=1800,
    )
    synthesis_gaps = st.text_area(
        "Evidence limitations and under-represented populations or contexts",
        key="lrm_synthesis_gaps", max_chars=1800,
    )
    synthesis_conclusion = st.text_area(
        "Provisional synthesis and what still needs verification",
        key="lrm_synthesis_conclusion", max_chars=1800,
    )

    def markdown_cell(value):
        return str(value or "Not recorded").replace("|", "\\|").replace("\n", " ")

    headers = [
        "Publication", "Authors", "Year", "Journal", "DOI",
        "Methods", "Findings", "Limitations", "Relevance",
        "Cross-study relationship", "Comparison note", "Link"
    ]
    lines = [
        "# NeuroLens Literature Review Matrix",
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for item in matrix_rows:
        values = [
            item["title"], item["authors"], item["year"], item["journal"],
            item["doi"], item["method"], item["finding"], item["limitation"],
            item["relevance"], item["evidence_pattern"],
            item["comparison_note"], item["url"],
        ]
        lines.append("| " + " | ".join(markdown_cell(v) for v in values) + " |")

    lines.extend([
        "",
        "## Cross-study evidence synthesis",
        "",
        f"**Overall pattern:** {markdown_cell(synthesis_consistency)}",
        f"**Heterogeneity:** {markdown_cell(synthesis_heterogeneity)}",
        f"**Evidence limitations / coverage:** {markdown_cell(synthesis_gaps)}",
        f"**Provisional synthesis:** {markdown_cell(synthesis_conclusion)}",
    ])
    st.download_button(
        "Download literature matrix",
        data="\n".join(lines),
        file_name="neurolens_literature_review_matrix.md",
        mime="text/markdown",
        key="lrm_download",
    )
    st.caption(
        "Critical review reminder: distinguish what each paper measured from "
        "what its authors infer, and do not treat an abstract-only record as "
        "a verified full-text appraisal."
    )


def page_research_gap_analyzer():
    """Evidence-aware worksheet for documenting, not auto-inventing, research gaps."""
    st.title("🔎 Research Gap Analyzer")
    st.caption("Organise evidence and identify questions that still need verification.")
    st.warning(
        "This is a structured critical-appraisal worksheet, not an automated "
        "gap detector. A missing detail in an abstract does not prove that a "
        "research gap exists. Verify every proposed gap against full papers "
        "and current literature."
    )

    articles = st.session_state.get("research_results", [])
    if not articles:
        st.info("Search for publications in Research Library first.")
        return

    st.write(f"**Publications available for review:** {len(articles)}")
    selected = st.selectbox(
        "Select a publication to appraise",
        options=list(range(len(articles))),
        format_func=lambda i: str(
            articles[i].get("title") or f"Publication {i + 1}"
        )[:180],
        key="rga_selected_article",
    )
    article = articles[selected]
    title = str(article.get("title") or "Title unavailable")
    abstract = str(article.get("abstractText") or "Abstract unavailable.")
    st.markdown(f"**Selected paper:** {title}")
    st.write(abstract)

    known = st.text_area("What does this paper establish?", key=f"rga_known_{selected}", max_chars=1800)
    limitations = st.text_area("Limitations explicitly reported by the authors", key=f"rga_limitations_{selected}", max_chars=1800)
    uncertainty = st.text_area("What remains uncertain or was not answered?", key=f"rga_uncertainty_{selected}", max_chars=1800)
    population = st.text_area("Population, context or setting that may be under-represented", key=f"rga_population_{selected}", max_chars=1200)
    methods = st.text_area("Methodological issue or alternative method to investigate", key=f"rga_methods_{selected}", max_chars=1200)
    contradiction = st.text_area("Contradictions with other papers (add citations in your notes)", key=f"rga_contradiction_{selected}", max_chars=1500)
    source_identifier = st.text_input(
        "Evidence source identifier (DOI, PMID or stable publication URL)",
        value=str(article.get("doi") or article.get("id") or ""),
        key=f"rga_source_identifier_{selected}",
        max_chars=300,
    )
    gap_statement = st.text_area(
        "Proposed research-gap statement (specific and evidence-based)",
        key=f"rga_gap_statement_{selected}", max_chars=1600,
    )
    research_plan = st.session_state.get("rmb_draft", {})
    plan_question = str(research_plan.get("question") or "").strip()
    plan_objectives = str(research_plan.get("objectives") or "").strip()
    plan_topic = str(research_plan.get("topic") or "").strip()
    if plan_question or plan_objectives:
        st.info(
            "Connected methodology draft"
            + (f" — {plan_topic}" if plan_topic else "")
            + ". Check that this paper's evidence genuinely informs the plan."
        )
    else:
        st.caption(
            "Tip: create a Research Methodology Builder draft to connect "
            "your evidence appraisal with a planned question and objectives."
        )

    linked_question = st.text_area(
        "Research question this evidence informs",
        value=plan_question,
        key=f"rga_linked_question_{selected}", max_chars=1200,
    )
    linked_objective = st.text_area(
        "Research objective linked to this evidence",
        value=plan_objectives,
        key=f"rga_linked_objective_{selected}", max_chars=1200,
    )
    evidence_role = st.selectbox(
        "Role of this source in the gap argument",
        ["Not classified", "Supports the gap", "Contradicts the gap", "Provides context", "Shows an existing solution"],
        key=f"rga_evidence_role_{selected}",
    )

    synthesis_parts = [
        ("Overall pattern", st.session_state.get("lrm_synthesis_consistency", "")),
        ("Study/context differences", st.session_state.get("lrm_synthesis_heterogeneity", "")),
        ("Evidence limitations / coverage", st.session_state.get("lrm_synthesis_gaps", "")),
        ("Provisional synthesis", st.session_state.get("lrm_synthesis_conclusion", "")),
    ]
    synthesis_context = "\n".join(
        f"{label}: {value.strip()}"
        for label, value in synthesis_parts
        if str(value or "").strip()
    )
    if synthesis_context:
        st.markdown("**Cross-study synthesis available from Literature Review Matrix**")
        st.caption(
            "Use this as researcher-authored context only. Re-check the underlying "
            "papers and do not treat synthesis notes as proof of a research gap."
        )
    linked_synthesis = st.text_area(
        "Cross-study synthesis relevant to this proposed gap",
        value=synthesis_context,
        key=f"rga_linked_synthesis_{selected}",
        max_chars=5000,
    )

    confidence = st.selectbox(
        "How confident are you that this is a genuine gap?",
        ["Not assessed", "Low — needs more searching", "Moderate — some supporting evidence", "High — checked across multiple full-text sources"],
        key=f"rga_confidence_{selected}",
    )
    next_step = st.text_area("Next verification step", key=f"rga_next_{selected}", max_chars=1200)

    if st.button("Save appraisal to this session", key="rga_save"):
        st.session_state.setdefault("rga_appraisals", {})
        st.session_state.rga_appraisals[str(selected)] = {
            "title": title, "known": known.strip(),
            "limitations": limitations.strip(), "uncertainty": uncertainty.strip(),
            "population": population.strip(), "methods": methods.strip(),
            "contradiction": contradiction.strip(), "confidence": confidence,
            "next_step": next_step.strip(),
            "source_identifier": source_identifier.strip(),
            "gap_statement": gap_statement.strip(),
            "linked_question": linked_question.strip(),
            "linked_objective": linked_objective.strip(),
            "methodology_topic": plan_topic,
            "linked_synthesis": linked_synthesis.strip(),
            "evidence_role": evidence_role,
        }
        st.success("Appraisal saved in this session.")

    saved = st.session_state.get("rga_appraisals", {})
    if saved:
        st.divider()
        st.subheader("Saved appraisals")
        export_lines = ["# NeuroLens Research Gap Notes", ""]
        for item in saved.values():
            export_lines.extend([
                f"## {item['title']}",
                f"**Confidence:** {item['confidence']}",
                f"**What is established:** {item['known'] or 'Not recorded'}",
                f"**Reported limitations:** {item['limitations'] or 'Not recorded'}",
                f"**Unanswered questions:** {item['uncertainty'] or 'Not recorded'}",
                f"**Population / context:** {item['population'] or 'Not recorded'}",
                f"**Methods:** {item['methods'] or 'Not recorded'}",
                f"**Contradictions:** {item['contradiction'] or 'Not recorded'}",
                f"**Next step:** {item['next_step'] or 'Not recorded'}",
                f"**Source identifier:** {item.get('source_identifier') or 'Not recorded'}",
                f"**Proposed gap:** {item.get('gap_statement') or 'Not recorded'}",
                f"**Linked research question:** {item.get('linked_question') or 'Not recorded'}",
                f"**Linked objective:** {item.get('linked_objective') or 'Not recorded'}",
                f"**Methodology topic:** {item.get('methodology_topic') or 'Not linked'}",
                f"**Cross-study synthesis:** {item.get('linked_synthesis') or 'Not recorded'}",
                f"**Evidence role:** {item.get('evidence_role') or 'Not classified'}", "",
            ])
        st.download_button(
            "Download research gap notes",
            data="\n\n".join(export_lines),
            file_name="neurolens_research_gap_notes.md",
            mime="text/markdown",
            key="rga_download",
        )
    st.caption(
        "A defensible gap should be specific, supported by multiple relevant "
        "sources, and distinguished from a simple lack of information in one abstract."
    )


def page_research_methodology_builder():
    """Session-local checklist for designing a research methodology."""
    st.title("🧪 Research Methodology Builder")
    st.caption("Translate a research question into a transparent methods outline.")
    st.warning(
        "This tool creates a planning draft only. It does not determine the "
        "correct design automatically, calculate a justified sample size, "
        "validate instruments, or grant ethics approval."
    )

    def _evidence_traceability_warnings(draft):
        """Identify missing source-level links in imported gap appraisals."""
        records = draft.get("evidence_records") or []
        if not records:
            return ["No saved Research Gap Analyzer appraisals are linked to this methodology draft."]
        warnings = []
        missing_identifiers = sum(1 for record in records if not str(record.get("source_identifier") or "").strip())
        missing_gaps = sum(1 for record in records if not str(record.get("gap_statement") or "").strip())
        unclassified = sum(1 for record in records if record.get("evidence_role", "Not classified") == "Not classified")
        if missing_identifiers:
            warnings.append(str(missing_identifiers) + " linked appraisal(s) lack a DOI, PMID or stable source URL.")
        if missing_gaps:
            warnings.append(str(missing_gaps) + " linked appraisal(s) lack a specific proposed research-gap statement.")
        if unclassified:
            warnings.append(str(unclassified) + " linked appraisal(s) still need an evidence role classification.")
        if not str(draft.get("question") or "").strip():
            warnings.append("The methodology research question is missing.")
        if not str(draft.get("objectives") or "").strip():
            warnings.append("The methodology research objectives are missing.")
        return warnings

    def _missing_question_components(draft):
        missing = []
        if not str(draft.get("objectives") or "").strip():
            missing.append("Research objectives")
        quantitative_designs = {
            "Cross-sectional observational", "Longitudinal observational",
            "Case-control", "Cohort study",
            "Randomised / controlled experiment",
        }
        if draft.get("design") in quantitative_designs and not str(
            draft.get("hypotheses") or ""
        ).strip():
            missing.append("Hypotheses (consider whether a formal hypothesis is appropriate)")
        return missing

    def _missing_methodology_sections(draft):
        required_sections = (
            ("Design rationale", "rationale"),
            ("Target population and setting", "population"),
            ("Sampling and recruitment", "sampling"),
            ("Sample-size rationale", "sample"),
            ("Inclusion criteria", "inclusion"),
            ("Exclusion criteria", "exclusion"),
            ("Objective-to-variable mapping", "objective_variable_map"),
            ("Variables and operational definitions", "variables"),
            ("Measures and validation evidence", "measures"),
            ("Data collection and timeline", "collection"),
            ("Analysis plan", "analysis"),
            ("Bias and mitigation", "bias"),
            ("Ethics and data protection", "ethics"),
        )
        return [
            label for label, key in required_sections
            if not str(draft.get(key) or "").strip()
        ]

    def _protocol_alignment_warnings(draft):
        """Flag missing links between question, objectives, outcomes and methods."""
        design = str(draft.get("design") or "")
        warnings = []
        if not str(draft.get("question") or "").strip():
            warnings.append("State the research question before reviewing protocol alignment.")
        if not str(draft.get("objectives") or "").strip():
            warnings.append("Add objectives that directly address the research question.")
        if not str(draft.get("objective_variable_map") or "").strip():
            warnings.append("Map each objective to its construct, outcome or evidence source.")
        quantitative_designs = {
            "Cross-sectional observational", "Longitudinal observational",
            "Case-control", "Cohort study",
            "Randomised / controlled experiment",
        }
        if design in quantitative_designs:
            if not str(draft.get("primary_outcome") or "").strip():
                warnings.append("Specify a primary outcome and its measurement time point.")
            if not str(draft.get("analysis") or "").strip():
                warnings.append("Describe the analysis that will address the primary outcome.")
            if not str(draft.get("independent_variables") or "").strip():
                warnings.append("Link the main exposure / predictor to the research question, where applicable.")
        elif design == "Qualitative":
            if not str(draft.get("analysis") or "").strip():
                warnings.append("Specify a qualitative analysis approach aligned with the question and data.")
            if not str(draft.get("qualitative_quality_plan") or "").strip():
                warnings.append("Explain how the qualitative data-collection approach supports the study objectives.")
        elif design == "Mixed methods":
            if not str(draft.get("analysis") or "").strip():
                warnings.append("Specify analysis for both strands and how findings will be integrated.")
        if not str(draft.get("sampling") or "").strip():
            warnings.append("Explain why the sampling and recruitment strategy can reach the target population.")
        return warnings

    def _ethics_data_governance_warnings(draft):
        """Prompt explicit ethics, consent, risk and data-governance planning."""
        design = str(draft.get("design") or "")
        review_designs = {
            "Cross-sectional observational", "Longitudinal observational",
            "Case-control", "Cohort study",
            "Randomised / controlled experiment", "Qualitative", "Mixed methods",
        }
        warnings = []
        if design in review_designs:
            if not str(draft.get("ethics_approval_plan") or "").strip():
                warnings.append("Record the responsible ethics review body, submission/approval status, or a documented determination that review is not required.")
            if not str(draft.get("consent_plan") or "").strip():
                warnings.append("Describe the consent process, including capacity, voluntariness, withdrawal and any applicable waiver rationale.")
            if not str(draft.get("risk_safeguarding_plan") or "").strip():
                warnings.append("Assess foreseeable participant risks and describe proportionate mitigation, referral and safeguarding procedures.")
        if not str(draft.get("privacy_security_plan") or "").strip():
            warnings.append("Specify data minimisation, de-identification, access controls, secure storage and any transfer arrangements.")
        if not str(draft.get("retention_deletion_plan") or "").strip():
            warnings.append("State the data-retention period, responsible custodian and secure deletion or archival process.")
        if not str(draft.get("vulnerable_groups_plan") or "").strip():
            warnings.append("Consider whether participants may be vulnerable or have reduced autonomy; document additional protections or why this is not applicable.")
        return warnings

    def _measurement_quality_warnings(draft):
        """Prompt design-appropriate documentation of measurement quality."""
        design = str(draft.get("design") or "")
        quantitative_designs = {
            "Cross-sectional observational", "Longitudinal observational",
            "Case-control", "Cohort study",
            "Randomised / controlled experiment",
        }
        warnings = []
        if not str(draft.get("instrument_details") or "").strip():
            warnings.append("Identify each instrument, construct measured, scoring approach and measurement time point.")
        if design in quantitative_designs:
            if not str(draft.get("validity_evidence") or "").strip():
                warnings.append("Document relevant validity evidence for the population, language and intended interpretation.")
            if not str(draft.get("reliability_evidence") or "").strip():
                warnings.append("Document relevant reliability evidence (for example, internal consistency or test–retest where appropriate).")
        elif design == "Qualitative":
            if not str(draft.get("qualitative_quality_plan") or "").strip():
                warnings.append("Describe how interview / observation guides and qualitative trustworthiness will be addressed.")
        if not str(draft.get("adaptation_pilot_plan") or "").strip():
            warnings.append("State whether translation, cultural adaptation or piloting is needed; explain if not applicable.")
        return warnings

    def _missing_data_attrition_warnings(draft):
        """Prompt a prespecified missing-data and participant-retention plan."""
        quantitative_designs = {
            "Cross-sectional observational", "Longitudinal observational",
            "Case-control", "Cohort study",
            "Randomised / controlled experiment",
        }
        design = str(draft.get("design") or "")
        warnings = []
        if design in quantitative_designs:
            if not str(draft.get("missing_data_plan") or "").strip():
                warnings.append("Specify how missing values will be assessed and handled; do not assume data are missing at random.")
            if not str(draft.get("attrition_plan") or "").strip():
                warnings.append("Describe how withdrawals, loss to follow-up and incomplete assessments will be documented and reported.")
        if design in {"Longitudinal observational", "Cohort study", "Randomised / controlled experiment"}:
            if not str(draft.get("retention_plan") or "").strip():
                warnings.append("Add a proportionate participant-retention and follow-up plan, including contact preferences and withdrawal rights.")
        return warnings

    def _sample_size_planning_warnings(draft):
        """Check whether quantitative sample-size assumptions are documented."""
        quantitative_designs = {
            "Cross-sectional observational", "Longitudinal observational",
            "Case-control", "Cohort study",
            "Randomised / controlled experiment",
        }
        if draft.get("design") not in quantitative_designs:
            return []
        warnings = []
        if not str(draft.get("sample_size_target") or "").strip():
            warnings.append("Record the planned sample-size target, or explain why it cannot yet be estimated.")
        assumptions = str(draft.get("power_assumptions") or "").strip().lower()
        if not assumptions:
            warnings.append("Document the sample-size method and relevant assumptions (for example effect size, alpha, power, allocation and attrition where applicable).")
        if assumptions and not any(term in assumptions for term in ("power", "precision", "confidence", "effect size", "feasibility", "census", "saturation")):
            warnings.append("Clarify the statistical or feasibility basis for the sample-size estimate.")
        return warnings

    def _outcome_analysis_intent_warnings(draft):
        """Prompt explicit outcome prioritisation and analysis intent in quantitative plans."""
        quantitative_designs = {
            "Cross-sectional observational", "Longitudinal observational",
            "Case-control", "Cohort study",
            "Randomised / controlled experiment",
        }
        if draft.get("design") not in quantitative_designs:
            return []
        warnings = []
        if not str(draft.get("primary_outcome") or "").strip():
            warnings.append("Name the primary outcome and how/when it will be measured.")
        intent = str(draft.get("analysis_intent") or "Not specified")
        if intent == "Not specified":
            warnings.append("Classify the analysis as confirmatory, exploratory, or both.")
        if intent == "Confirmatory" and not str(draft.get("hypotheses") or "").strip():
            warnings.append("A confirmatory analysis usually needs a pre-specified hypothesis or estimand; document the rationale if no formal hypothesis applies.")
        if intent == "Both":
            plan = str(draft.get("analysis") or "").lower()
            if "confirmatory" not in plan or "exploratory" not in plan:
                warnings.append("Separate the confirmatory and exploratory components in the analysis plan.")
        return warnings

    def _analysis_variable_alignment_warnings(draft):
        """Check whether quantitative plans explicitly name predictors and outcomes."""
        design = str(draft.get("design") or "")
        quantitative_designs = {
            "Cross-sectional observational", "Longitudinal observational",
            "Case-control", "Cohort study",
            "Randomised / controlled experiment",
        }
        if design not in quantitative_designs:
            return []
        warnings = []
        if not str(draft.get("independent_variables") or "").strip():
            warnings.append("Specify the independent variable(s), exposure(s), or predictor(s), where applicable.")
        if not str(draft.get("dependent_variables") or "").strip():
            warnings.append("Specify the dependent variable(s) or primary outcome(s).")
        if not str(draft.get("covariates") or "").strip():
            warnings.append("State planned covariates/confounders, or explicitly record that none are planned and why.")
        return warnings

    def _analysis_plan_consistency_warnings(draft):
        """Flag obvious design/analysis mismatches for researcher review."""
        design = str(draft.get("design") or "").lower()
        analysis = str(draft.get("analysis") or "").lower()
        warnings = []
        qualitative_terms = ("thematic", "content analysis", "framework analysis", "phenomenolog", "narrative analysis", "coding")
        quantitative_terms = ("regression", "t-test", "anova", "chi-square", "correlation", "descriptive statistics", "statistical")
        has_qualitative = any(term in analysis for term in qualitative_terms)
        has_quantitative = any(term in analysis for term in quantitative_terms)
        if not analysis.strip():
            return warnings
        if design == "qualitative" and has_quantitative and not has_qualitative:
            warnings.append("The design is qualitative, but the analysis plan appears mainly quantitative. Confirm that this is intentional.")
        elif design in {
            "cross-sectional observational", "longitudinal observational",
            "case-control", "cohort study",
            "randomised / controlled experiment",
        } and has_qualitative and not has_quantitative:
            warnings.append("The design is quantitative, but the analysis plan appears mainly qualitative. Confirm that this is intentional.")
        elif design == "mixed methods" and not (has_qualitative and has_quantitative):
            warnings.append("A mixed-methods design normally needs both qualitative and quantitative analysis components. Specify how both strands will be analysed.")
        return warnings


    plan = st.session_state.get("rpw_plan")
    if plan:
        if st.button("Import Research Planning Draft", key="rmb_import_plan"):
            # Transfer only the planning fields that map directly to methodology inputs.
            st.session_state["rmb_topic"] = plan.get("topic", "")
            st.session_state["rmb_question"] = plan.get("question", "")
            st.session_state["rmb_design"] = (
                plan.get("design", "Other / undecided")
                if plan.get("design") in {
                    "Scoping review", "Systematic review",
                    "Cross-sectional observational", "Longitudinal observational",
                    "Case-control", "Cohort study",
                    "Randomised / controlled experiment", "Qualitative",
                    "Mixed methods", "Other / undecided",
                } else "Other / undecided"
            )
            st.session_state["rmb_rationale"] = "\n\n".join(
                part for part in (
                    plan.get("background", ""),
                    plan.get("gap", ""),
                    plan.get("aim", ""),
                ) if part
            )
            st.session_state["rmb_collection"] = plan.get("methods", "")
            st.session_state["rmb_bias"] = plan.get("limitations", "")
            st.session_state["rmb_ethics"] = plan.get("ethics", "")
            st.session_state.pop("rmb_draft", None)
            st.success("Planning draft imported. Review every field before creating the methodology.")
            st.rerun()

    saved_gap_appraisals = st.session_state.get("rga_appraisals", {})
    if saved_gap_appraisals:
        st.caption(
            "Import saved Research Gap Analyzer appraisals. Select only evidence "
            "you have reviewed; imported notes remain researcher-authored."
        )
        if st.button("Import saved research-gap evidence", key="rmb_import_gap_evidence"):
            evidence_blocks = []
            linked_questions = []
            linked_objectives = []
            for appraisal in saved_gap_appraisals.values():
                evidence_blocks.append("\n".join([
                    f"Source: {appraisal.get('title') or 'Title unavailable'}",
                    f"Source identifier: {appraisal.get('source_identifier') or 'Not recorded'}",
                    f"Proposed gap: {appraisal.get('gap_statement') or 'Not recorded'}",
                    f"Evidence role: {appraisal.get('evidence_role') or 'Not classified'}",
                    f"What the paper establishes: {appraisal.get('known') or 'Not recorded'}",
                    f"Reported limitations: {appraisal.get('limitations') or 'Not recorded'}",
                    f"Unanswered questions: {appraisal.get('uncertainty') or 'Not recorded'}",
                    f"Population / context: {appraisal.get('population') or 'Not recorded'}",
                    f"Methods issue: {appraisal.get('methods') or 'Not recorded'}",
                    f"Contradictions: {appraisal.get('contradiction') or 'Not recorded'}",
                    f"Cross-study synthesis: {appraisal.get('linked_synthesis') or 'Not recorded'}",
                    f"Confidence: {appraisal.get('confidence') or 'Not assessed'}",
                    f"Next verification step: {appraisal.get('next_step') or 'Not recorded'}",
                ]))
                if appraisal.get("linked_question"):
                    linked_questions.append(appraisal["linked_question"])
                if appraisal.get("linked_objective"):
                    linked_objectives.append(appraisal["linked_objective"])
            st.session_state["rmb_evidence_base"] = "\n\n---\n\n".join(evidence_blocks)
            st.session_state["rmb_evidence_records"] = list(saved_gap_appraisals.values())
            if linked_questions and not st.session_state.get("rmb_question"):
                st.session_state["rmb_question"] = linked_questions[0]
            if linked_objectives and not st.session_state.get("rmb_objectives"):
                st.session_state["rmb_objectives"] = linked_objectives[0]
            st.session_state.pop("rmb_draft", None)
            st.success("Saved gap evidence imported. Review and verify each source before protocol use.")
            st.rerun()

    evidence_base = st.text_area(
        "Evidence base and research-gap rationale (imported notes; verify against source papers)",
        key="rmb_evidence_base", max_chars=8000,
    )
    topic = st.text_input("Research topic", key="rmb_topic", max_chars=240)
    question = st.text_area("Research question", key="rmb_question", max_chars=1200)
    objectives = st.text_area("Research objectives", key="rmb_objectives", max_chars=1600)
    objective_variable_map = st.text_area(
        "Objective-to-variable mapping (link each objective to its construct or outcome)",
        key="rmb_objective_variable_map", max_chars=1800,
    )
    hypotheses = st.text_area("Hypotheses (if applicable)", key="rmb_hypotheses", max_chars=1200)
    design = st.selectbox(
        "Study design",
        [
            "Scoping review", "Systematic review", "Cross-sectional observational",
            "Longitudinal observational", "Case-control", "Cohort study",
            "Randomised / controlled experiment", "Qualitative",
            "Mixed methods", "Other / undecided",
        ],
        key="rmb_design",
    )
    rationale = st.text_area("Why is this design suitable for the question?", key="rmb_rationale", max_chars=1600)
    population = st.text_area("Target population and setting", key="rmb_population", max_chars=1200)
    sampling = st.text_area("Sampling strategy and recruitment", key="rmb_sampling", max_chars=1400)
    sample = st.text_area("Sample-size rationale (include assumptions or calculation source)", key="rmb_sample", max_chars=1400)
    sample_size_target = st.text_input("Planned sample-size target (N)", key="rmb_sample_size_target", max_chars=80)
    power_assumptions = st.text_area(
        "Sample-size method and assumptions (effect size, alpha, power, precision, attrition, or feasibility basis)",
        key="rmb_power_assumptions",
        max_chars=1400,
    )
    inclusion = st.text_area("Inclusion criteria", key="rmb_inclusion", max_chars=1000)
    exclusion = st.text_area("Exclusion criteria", key="rmb_exclusion", max_chars=1000)
    variables = st.text_area("Key constructs / variables and operational definitions", key="rmb_variables", max_chars=1800)
    independent_variables = st.text_area("Independent variables / exposures / predictors (if applicable)", key="rmb_independent_variables", max_chars=1200)
    dependent_variables = st.text_area("Dependent variables / primary outcomes", key="rmb_dependent_variables", max_chars=1200)
    covariates = st.text_area("Covariates / potential confounders (or explain none planned)", key="rmb_covariates", max_chars=1200)
    measures = st.text_area("Measures, instruments and their validation evidence", key="rmb_measures", max_chars=1600)
    instrument_details = st.text_area(
        "Instrument details (name, construct, scoring and time point)",
        key="rmb_instrument_details",
        max_chars=1200,
    )
    validity_evidence = st.text_area(
        "Validity evidence and population / language fit (quantitative, if applicable)",
        key="rmb_validity_evidence",
        max_chars=1200,
    )
    reliability_evidence = st.text_area(
        "Reliability evidence (quantitative, if applicable)",
        key="rmb_reliability_evidence",
        max_chars=1200,
    )
    qualitative_quality_plan = st.text_area(
        "Qualitative guide quality and trustworthiness plan (if applicable)",
        key="rmb_qualitative_quality_plan",
        max_chars=1200,
    )
    adaptation_pilot_plan = st.text_area(
        "Translation, cultural adaptation and pilot testing (or explain not applicable)",
        key="rmb_adaptation_pilot_plan",
        max_chars=1200,
    )
    collection = st.text_area("Data-collection procedure and timeline", key="rmb_collection", max_chars=1600)
    missing_data_plan = st.text_area(
        "Missing-data plan (assessment, reasons, handling and sensitivity analysis where appropriate)",
        key="rmb_missing_data_plan",
        max_chars=1400,
    )
    attrition_plan = st.text_area(
        "Attrition / withdrawal plan (tracking, reasons and reporting)",
        key="rmb_attrition_plan",
        max_chars=1200,
    )
    retention_plan = st.text_area(
        "Participant retention and follow-up plan (if applicable)",
        key="rmb_retention_plan",
        max_chars=1200,
    )
    analysis = st.text_area("Analysis plan (qualitative / quantitative / mixed)", key="rmb_analysis", max_chars=1800)
    primary_outcome = st.text_area("Primary outcome and measurement time point", key="rmb_primary_outcome", max_chars=1000)
    secondary_outcomes = st.text_area("Secondary outcomes (if applicable)", key="rmb_secondary_outcomes", max_chars=1000)
    analysis_intent = st.selectbox(
        "Analysis intent",
        ["Not specified", "Confirmatory", "Exploratory", "Both"],
        key="rmb_analysis_intent",
    )
    bias = st.text_area("Potential bias, confounding and mitigation", key="rmb_bias", max_chars=1400)
    ethics = st.text_area("Ethics, consent, privacy, security and data retention", key="rmb_ethics", max_chars=1800)
    ethics_approval_plan = st.text_area(
        "Ethics review / approval (committee, submission status or documented exemption)",
        key="rmb_ethics_approval_plan", max_chars=1200,
    )
    consent_plan = st.text_area(
        "Informed consent (process, capacity, voluntariness, withdrawal and waiver if relevant)",
        key="rmb_consent_plan", max_chars=1400,
    )
    risk_safeguarding_plan = st.text_area(
        "Participant risks, mitigation, distress response and safeguarding / referral plan",
        key="rmb_risk_safeguarding_plan", max_chars=1400,
    )
    privacy_security_plan = st.text_area(
        "Privacy and security (data minimisation, de-identification, access, storage and transfers)",
        key="rmb_privacy_security_plan", max_chars=1400,
    )
    retention_deletion_plan = st.text_area(
        "Data retention, custodianship, archival and secure deletion",
        key="rmb_retention_deletion_plan", max_chars=1200,
    )
    vulnerable_groups_plan = st.text_area(
        "Additional protections for vulnerable groups / reduced autonomy, or why not applicable",
        key="rmb_vulnerable_groups_plan", max_chars=1200,
    )

    if st.button("Create methodology draft", key="rmb_create"):
        if not topic.strip() or not question.strip():
            st.warning("Research topic aur research question dono fill karein.")
        else:
            st.session_state.rmb_draft = {
                "topic": topic.strip(), "question": question.strip(),
                "evidence_base": evidence_base.strip(),
                "evidence_records": list(st.session_state.get("rmb_evidence_records", [])),
                "objectives": objectives.strip(),
                "objective_variable_map": objective_variable_map.strip(),
                "hypotheses": hypotheses.strip(),
                "design": design, "rationale": rationale, "population": population,
                "sampling": sampling, "sample": sample,
                "sample_size_target": sample_size_target.strip(),
                "power_assumptions": power_assumptions.strip(), "inclusion": inclusion,
                "exclusion": exclusion, "variables": variables,
                "independent_variables": independent_variables,
                "dependent_variables": dependent_variables, "covariates": covariates,
                "measures": measures,
                "instrument_details": instrument_details.strip(),
                "validity_evidence": validity_evidence.strip(),
                "reliability_evidence": reliability_evidence.strip(),
                "qualitative_quality_plan": qualitative_quality_plan.strip(),
                "adaptation_pilot_plan": adaptation_pilot_plan.strip(),
                "collection": collection,
                "missing_data_plan": missing_data_plan.strip(),
                "attrition_plan": attrition_plan.strip(),
                "retention_plan": retention_plan.strip(),
                "analysis": analysis,
                "primary_outcome": primary_outcome, "secondary_outcomes": secondary_outcomes,
                "analysis_intent": analysis_intent, "bias": bias,
                "ethics": ethics,
                "ethics_approval_plan": ethics_approval_plan.strip(),
                "consent_plan": consent_plan.strip(),
                "risk_safeguarding_plan": risk_safeguarding_plan.strip(),
                "privacy_security_plan": privacy_security_plan.strip(),
                "retention_deletion_plan": retention_deletion_plan.strip(),
                "vulnerable_groups_plan": vulnerable_groups_plan.strip(),
            }

    draft = st.session_state.get("rmb_draft")
    if draft:
        evidence_traceability_warnings = _evidence_traceability_warnings(draft)
        st.subheader("Evidence traceability review")
        st.caption(
            "Linked source appraisals: " + str(len(draft.get("evidence_records") or [])) +
            ". This checks documentation completeness, not whether the evidence proves the proposed gap."
        )
        for warning in evidence_traceability_warnings:
            st.warning("Evidence traceability: " + warning)
        if not evidence_traceability_warnings:
            st.success("Linked appraisals contain source identifiers, gap statements and evidence roles. Verify every claim against the original papers.")
        question_components_missing = _missing_question_components(draft)
        if question_components_missing:
            st.warning("Research question alignment needs review: " + "; ".join(question_components_missing))
        else:
            st.info("Objectives are recorded. Check manually that each objective addresses the research question; hypotheses are design-dependent.")
        consistency_warnings = _analysis_plan_consistency_warnings(draft)
        variable_alignment_warnings = _analysis_variable_alignment_warnings(draft)
        alignment_warnings = _protocol_alignment_warnings(draft)
        for warning in alignment_warnings:
            st.warning("Protocol alignment: " + warning)
        ethics_warnings = _ethics_data_governance_warnings(draft)
        for warning in ethics_warnings:
            st.warning("Ethics / data governance: " + warning)
        measurement_warnings = _measurement_quality_warnings(draft)
        for warning in measurement_warnings:
            st.warning("Measurement quality: " + warning)
        missing_data_warnings = _missing_data_attrition_warnings(draft)
        for warning in missing_data_warnings:
            st.warning("Missing data / attrition: " + warning)
        sample_size_warnings = _sample_size_planning_warnings(draft)
        for warning in sample_size_warnings:
            st.warning("Sample-size planning: " + warning)
        outcome_intent_warnings = _outcome_analysis_intent_warnings(draft)
        for warning in outcome_intent_warnings:
            st.warning("Outcome / analysis intent: " + warning)
        for warning in variable_alignment_warnings:
            st.warning("Variable alignment: " + warning)
        for warning in consistency_warnings:
            st.warning("Analysis-plan consistency: " + warning)
        if not consistency_warnings and str(draft.get("analysis") or "").strip():
            st.caption("No obvious design/analysis keyword mismatch detected. This is a prompt for review, not a validation of the statistical method.")
        missing_sections = _missing_methodology_sections(draft)
        if missing_sections:
            st.warning(
                f"Methodology draft has {len(missing_sections)} sections to review "
                "before it is ready for supervisor feedback."
            )
            for section in missing_sections:
                st.write(f"• {section}: not specified yet.")
        else:
            st.success(
                "All methodology planning sections contain text. "
                "This is a completeness check, not scientific or ethics validation."
            )
        headings = [
            ("Evidence base and research-gap rationale", "evidence_base"),
            ("Research question", "question"), ("Research objectives", "objectives"),
            ("Objective-to-variable mapping", "objective_variable_map"),
            ("Hypotheses (if applicable)", "hypotheses"), ("Study design", "design"),
            ("Design rationale", "rationale"), ("Population and setting", "population"),
            ("Sampling and recruitment", "sampling"), ("Sample-size rationale", "sample"),
            ("Planned sample-size target (N)", "sample_size_target"),
            ("Sample-size method and assumptions", "power_assumptions"),
            ("Inclusion criteria", "inclusion"), ("Exclusion criteria", "exclusion"),
            ("Variables and definitions", "variables"),
            ("Independent variables / exposures", "independent_variables"),
            ("Dependent variables / outcomes", "dependent_variables"),
            ("Covariates / confounders", "covariates"),
            ("Measures and instruments", "measures"),
            ("Data collection", "collection"),
            ("Missing-data plan", "missing_data_plan"),
            ("Attrition / withdrawal plan", "attrition_plan"),
            ("Participant retention and follow-up", "retention_plan"),
            ("Analysis plan", "analysis"),
            ("Primary outcome", "primary_outcome"),
            ("Secondary outcomes", "secondary_outcomes"),
            ("Analysis intent", "analysis_intent"),
            ("Bias and mitigation", "bias"),
            ("Ethics and data protection", "ethics"),
            ("Protocol alignment review", "objective_variable_map"),
            ("Ethics review / approval", "ethics_approval_plan"),
            ("Informed consent", "consent_plan"),
            ("Participant risk and safeguarding", "risk_safeguarding_plan"),
            ("Privacy and security", "privacy_security_plan"),
            ("Retention and secure deletion", "retention_deletion_plan"),
            ("Vulnerable groups and additional protections", "vulnerable_groups_plan"),
        ]
        export = [f"# Methodology draft: {draft['topic']}", ""]
        evidence_records = draft.get("evidence_records") or []
        if evidence_records:
            export.extend(["## Linked evidence appraisal register", ""])
            for index, record in enumerate(evidence_records, start=1):
                export.extend([
                    "### Source appraisal " + str(index) + ": " + str(record.get("title") or "Title unavailable"),
                    "Source identifier: " + str(record.get("source_identifier") or "Not recorded"),
                    "Evidence role: " + str(record.get("evidence_role") or "Not classified"),
                    "Proposed gap: " + str(record.get("gap_statement") or "Not recorded"),
                    "Linked question: " + str(record.get("linked_question") or "Not recorded"),
                    "Linked objective: " + str(record.get("linked_objective") or "Not recorded"),
                    "Cross-study synthesis: " + str(record.get("linked_synthesis") or "Not recorded"),
                    "",
                ])
        for heading, key in headings:
            export.extend([f"## {heading}", str(draft.get(key) or "Not specified yet."), ""])
        st.divider()
        st.subheader("Methodology draft preview")
        for heading, key in headings:
            st.markdown(f"**{heading}**")
            st.write(draft.get(key) or "Not specified yet.")
        st.download_button(
            "Download methodology draft",
            data="\n".join(export),
            file_name="neurolens_methodology_draft.md",
            mime="text/markdown",
            key="rmb_download",
        )
    st.caption(
        "Before data collection, confirm the design with a qualified supervisor, "
        "justify sample size and measures, and obtain required ethics approval."
    )


def _store_descriptive_results_for_manuscript(summary):
    """Keep only aggregate descriptive text for the current signed-in session."""
    st.session_state["daw_manuscript_results_summary"] = str(summary or "")


def page_data_analysis_workspace():
    """Session-only exploratory analysis for a user-supplied CSV dataset."""
    st.title("📊 Data Analysis & Results Workspace")
    st.caption("Explore dataset structure and produce transparent descriptive summaries.")
    st.warning(
        "Exploratory support only: do not upload identifiable or confidential "
        "participant data. The uploaded CSV is processed in this session and "
        "is not saved by this module. Results do not establish causation or "
        "replace a prespecified statistical analysis plan."
    )
    uploaded = st.file_uploader(
        "Upload a CSV dataset",
        type=["csv"],
        key="daw_csv_upload",
        help="Use de-identified data. Maximum file size: 10 MB.",
    )
    if uploaded is None:
        st.info("Upload a de-identified CSV file to begin.")
        return
    if uploaded.size > 10 * 1024 * 1024:
        st.error("File is larger than 10 MB. Please upload a smaller CSV.")
        return
    try:
        frame = pd.read_csv(uploaded)
    except Exception as exc:
        st.error(f"Could not read this CSV: {exc}")
        return
    if frame.empty or len(frame.columns) == 0:
        st.warning("The CSV has no data rows or columns.")
        return
    if len(frame) > 100000 or len(frame.columns) > 200:
        st.error("For this workspace, datasets are limited to 100,000 rows and 200 columns.")
        return

    st.subheader("Dataset overview")
    c1, c2, c3 = st.columns(3)
    c1.metric("Rows", f"{len(frame):,}")
    c2.metric("Columns", f"{len(frame.columns):,}")
    c3.metric("Duplicate rows", f"{int(frame.duplicated().sum()):,}")
    st.dataframe(frame.head(100), use_container_width=True)
    st.caption("Preview limited to the first 100 rows.")

    st.subheader("Data quality")
    quality = pd.DataFrame({
        "Column": frame.columns.astype(str),
        "Data type": [str(dtype) for dtype in frame.dtypes],
        "Missing values": [int(frame[col].isna().sum()) for col in frame.columns],
        "Missing (%)": [round(float(frame[col].isna().mean() * 100), 2) for col in frame.columns],
        "Unique values": [int(frame[col].nunique(dropna=True)) for col in frame.columns],
    })
    st.dataframe(quality, use_container_width=True)

    numeric = frame.select_dtypes(include="number")
    if numeric.empty:
        st.info("No numeric columns were detected. Review the data types in the overview.")
    else:
        st.subheader("Descriptive statistics")
        st.dataframe(numeric.describe().T.round(3), use_container_width=True)
        selected = st.multiselect(
            "Choose numeric variables for a distribution summary",
            options=list(numeric.columns),
            default=list(numeric.columns[:min(3, len(numeric.columns))]),
            key="daw_numeric_columns",
        )
        if selected:
            st.bar_chart(numeric[selected].mean(), use_container_width=True)
            st.caption("Bars show variable means only; scales may differ across variables.")
        if len(numeric.columns) >= 2:
            st.subheader("Exploratory correlations")
            st.dataframe(numeric.corr().round(3), use_container_width=True)
            st.caption(
                "Pearson correlations describe linear association and can be "
                "misleading with outliers, non-linear patterns or unsuitable data."
            )

    categorical = frame.select_dtypes(exclude="number")
    if not categorical.empty:
        st.subheader("Categorical variable summary")
        column = st.selectbox(
            "Choose a categorical column",
            options=list(categorical.columns),
            key="daw_category_column",
        )
        counts = frame[column].fillna("[Missing]").astype(str).value_counts().head(20)
        st.dataframe(counts.rename("Count").to_frame(), use_container_width=True)

    if st.button("Prepare descriptive results summary for manuscript", key="daw_prepare_manuscript_results"):
        result_lines = [
            "Exploratory descriptive summary (generated from the uploaded session-only CSV)",
            "Dataset rows: " + str(len(frame)),
            "Dataset columns: " + str(len(frame.columns)),
            "Duplicate rows: " + str(int(frame.duplicated().sum())),
            "",
            "Missingness by variable:",
        ]
        for column in frame.columns:
            missing_count = int(frame[column].isna().sum())
            result_lines.append(
                str(column) + ": " + str(missing_count) + " missing ("
                + str(round(float(frame[column].isna().mean() * 100), 2)) + "%)"
            )
        if not numeric.empty:
            result_lines.extend(["", "Numeric descriptive statistics (mean, SD, min, quartiles, max):"])
            result_lines.append(numeric.describe().T.round(3).to_string())
        result_lines.extend([
            "",
            "Interpretation note: descriptive output only; no causal or inferential conclusion is implied.",
            "Verify variable definitions, units, exclusions, assumptions and analysis-plan alignment before reporting.",
        ])
        prepared_summary = "\n".join(result_lines)
        _store_descriptive_results_for_manuscript(prepared_summary)
        st.success("Descriptive summary prepared. Import it into the Manuscript Builder when ready.")
        st.text_area(
            "Prepared manuscript results summary",
            value=prepared_summary,
            height=220,
            key="daw_results_preview",
        )

    st.info(
        "Before reporting: inspect outliers and assumptions, document exclusions "
        "and missing-data handling, use suitable inferential methods, and report "
        "effect sizes and uncertainty where appropriate."
    )



def page_research_data_visualization_studio():
    """Create exploratory, clearly labelled visual summaries from a CSV."""
    st.title("📈 Research Data Visualization Studio")
    st.caption("Create exploratory charts from de-identified research data.")
    st.warning(
        "Do not upload identifiable or confidential participant data. Charts "
        "are descriptive and exploratory; they do not establish causation, "
        "validate a hypothesis or replace a prespecified analysis plan."
    )
    uploaded = st.file_uploader(
        "Upload a CSV dataset", type=["csv"], key="rdvs_csv_upload"
    )
    if uploaded is None:
        st.info("Upload a de-identified CSV file to create visualizations.")
        return
    if uploaded.size > 10 * 1024 * 1024:
        st.error("File is larger than 10 MB.")
        return
    try:
        frame = pd.read_csv(uploaded)
    except Exception as exc:
        st.error(f"Could not read this CSV: {exc}")
        return
    if frame.empty or len(frame.columns) == 0:
        st.warning("The CSV has no data rows or columns.")
        return
    if len(frame) > 100000 or len(frame.columns) > 200:
        st.error("Dataset limit: 100,000 rows and 200 columns.")
        return

    numeric = frame.select_dtypes(include="number")
    if numeric.empty:
        st.info("No numeric columns were detected. Add numeric variables to create these charts.")
        return
    st.write(f"Dataset: **{len(frame):,} rows** · **{len(frame.columns)} columns**")
    chart_type = st.selectbox(
        "Choose visualization",
        ["Histogram / distribution", "Box plot", "Scatter plot", "Group mean comparison"],
        key="rdvs_chart_type",
    )
    figure = None
    if chart_type == "Histogram / distribution":
        variable = st.selectbox("Numeric variable", list(numeric.columns), key="rdvs_hist_variable")
        values = numeric[variable].dropna()
        st.caption(f"{len(values):,} non-missing observations. Histogram bins show the distribution.")
        if go is not None:
            figure = go.Figure(data=[go.Histogram(x=values, nbinsx=30, name=str(variable))])
            figure.update_layout(xaxis_title=str(variable), yaxis_title="Count")
        else:
            st.bar_chart(values.value_counts(bins=20).sort_index())
    elif chart_type == "Box plot":
        variables = st.multiselect(
            "Select numeric variables", list(numeric.columns),
            default=list(numeric.columns[:min(3, len(numeric.columns))]),
            key="rdvs_box_variables",
        )
        if not variables:
            st.info("Select at least one numeric variable.")
            return
        if go is not None:
            figure = go.Figure()
            for variable in variables:
                figure.add_trace(go.Box(y=numeric[variable].dropna(), name=str(variable)))
            figure.update_layout(yaxis_title="Observed values")
        else:
            st.dataframe(numeric[variables].describe().T, use_container_width=True)
    elif chart_type == "Scatter plot":
        if len(numeric.columns) < 2:
            st.info("At least two numeric columns are required for a scatter plot.")
            return
        x_var = st.selectbox("X-axis variable", list(numeric.columns), key="rdvs_scatter_x")
        y_options = [col for col in numeric.columns if col != x_var]
        y_var = st.selectbox("Y-axis variable", y_options, key="rdvs_scatter_y")
        plot_data = numeric[[x_var, y_var]].dropna()
        st.caption(f"{len(plot_data):,} complete pairs shown. Association is not evidence of causation.")
        if go is not None:
            figure = go.Figure(data=[go.Scatter(
                x=plot_data[x_var], y=plot_data[y_var], mode="markers",
                marker={"size": 7, "opacity": 0.65},
            )])
            figure.update_layout(xaxis_title=str(x_var), yaxis_title=str(y_var))
        else:
            st.scatter_chart(plot_data, x=x_var, y=y_var)
    else:
        group_options = list(frame.select_dtypes(exclude="number").columns)
        if not group_options:
            st.info("A categorical column is required for group mean comparison.")
            return
        group_var = st.selectbox("Grouping variable", group_options, key="rdvs_group_variable")
        outcome_var = st.selectbox("Numeric outcome", list(numeric.columns), key="rdvs_group_outcome")
        grouped = frame[[group_var, outcome_var]].dropna().groupby(group_var)[outcome_var].agg(["mean", "count"])
        grouped = grouped.sort_values("mean", ascending=False).head(30)
        st.caption("Descriptive group means only; no adjustment for confounding or group differences.")
        st.dataframe(grouped.round(3), use_container_width=True)
        if go is not None:
            figure = go.Figure(data=[go.Bar(x=[str(x) for x in grouped.index], y=grouped["mean"])])
            figure.update_layout(xaxis_title=str(group_var), yaxis_title=f"Mean {outcome_var}")
        else:
            st.bar_chart(grouped["mean"])
    if figure is not None:
        st.plotly_chart(figure, use_container_width=True)
    st.info(
        "Before publication, verify variable coding, missingness, outliers, "
        "units and axis scales. State the sample size and explain the chart "
        "without implying causation from descriptive patterns."
    )


def page_research_data_quality_validation_center():
    """Profile a de-identified CSV and export a transparent quality report."""
    st.title("🧹 Research Data Quality & Validation Center")
    st.caption("Inspect missingness, duplicates, constant columns and data types.")
    st.warning(
        "Use de-identified data only. Automated checks flag possible issues; "
        "they cannot determine whether a value is scientifically correct or "
        "whether a missing value is legitimate."
    )
    uploaded = st.file_uploader(
        "Upload a CSV dataset", type=["csv"], key="rdq_csv_upload"
    )
    if uploaded is None:
        st.info("Upload a de-identified CSV file to run quality checks.")
        return
    if uploaded.size > 10 * 1024 * 1024:
        st.error("File is larger than 10 MB.")
        return
    try:
        frame = pd.read_csv(uploaded)
    except Exception as exc:
        st.error(f"Could not read this CSV: {exc}")
        return
    if frame.empty or len(frame.columns) == 0:
        st.warning("The CSV has no data rows or columns.")
        return
    if len(frame) > 100000 or len(frame.columns) > 200:
        st.error("Dataset limit: 100,000 rows and 200 columns.")
        return

    missing = frame.isna().sum()
    quality = pd.DataFrame({
        "Column": [str(col) for col in frame.columns],
        "Data type": [str(frame[col].dtype) for col in frame.columns],
        "Missing count": [int(missing[col]) for col in frame.columns],
        "Missing percent": [round(float(missing[col] / len(frame) * 100), 2) for col in frame.columns],
        "Unique non-missing": [int(frame[col].nunique(dropna=True)) for col in frame.columns],
        "Constant column": [bool(frame[col].nunique(dropna=True) <= 1) for col in frame.columns],
    })
    duplicate_count = int(frame.duplicated().sum())
    total_missing = int(missing.sum())
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Rows", f"{len(frame):,}")
    m2.metric("Columns", f"{len(frame.columns):,}")
    m3.metric("Duplicate rows", f"{duplicate_count:,}")
    m4.metric("Missing cells", f"{total_missing:,}")
    st.subheader("Column-level quality report")
    st.dataframe(quality, use_container_width=True)
    st.subheader("Potential issues to review")
    issue_columns = quality[
        (quality["Missing count"] > 0) | quality["Constant column"]
    ]
    if issue_columns.empty and duplicate_count == 0:
        st.success("No missing cells, constant columns or exact duplicate rows were detected by these checks.")
    else:
        if not issue_columns.empty:
            st.warning("Review columns with missing values or no variation.")
            st.dataframe(issue_columns, use_container_width=True)
        if duplicate_count:
            st.warning(f"{duplicate_count:,} exact duplicate rows detected. Do not remove them without checking the study protocol and source records.")
            st.dataframe(frame[frame.duplicated(keep=False)].head(100), use_container_width=True)
    st.subheader("Optional numeric range checks")
    numeric_columns = list(frame.select_dtypes(include="number").columns)
    if numeric_columns:
        variable = st.selectbox("Numeric variable", numeric_columns, key="rdq_range_variable")
        lower_col, upper_col = st.columns(2)
        lower_text = lower_col.text_input("Expected minimum (optional)", key="rdq_lower")
        upper_text = upper_col.text_input("Expected maximum (optional)", key="rdq_upper")
        try:
            lower = float(lower_text) if lower_text.strip() else None
            upper = float(upper_text) if upper_text.strip() else None
            if lower is not None and upper is not None and lower > upper:
                st.error("Minimum cannot be greater than maximum.")
            else:
                out_of_range = pd.Series(False, index=frame.index)
                if lower is not None:
                    out_of_range |= frame[variable].notna() & (frame[variable] < lower)
                if upper is not None:
                    out_of_range |= frame[variable].notna() & (frame[variable] > upper)
                st.write(f"Values outside your entered range: **{int(out_of_range.sum()):,}**")
                if out_of_range.any():
                    st.dataframe(frame.loc[out_of_range, [variable]].head(100), use_container_width=True)
        except ValueError:
            st.error("Enter valid numeric minimum and maximum values.")
    else:
        st.info("No numeric columns are available for range checks.")
    report_csv = quality.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download column quality report (.csv)",
        data=report_csv,
        file_name="neurolens_data_quality_report.csv",
        mime="text/csv",
        key="rdq_download",
    )
    st.caption(
        "Checks are rule-based and session-only. Confirm anomalies against "
        "the data dictionary, case report forms and source records before editing data."
    )


def page_research_statistics_hypothesis_workspace():
    """Provide descriptive statistics and limited, optional inferential tests."""
    st.title("📊 Research Statistics & Hypothesis Testing Workspace")
    st.caption("Explore descriptive summaries and selected two-group tests.")
    st.warning(
        "Use de-identified data only. Statistical tests require a justified "
        "design, valid measurement, appropriate assumptions and a prespecified "
        "analysis plan. A p-value does not prove a hypothesis or causation."
    )
    uploaded = st.file_uploader(
        "Upload a CSV dataset", type=["csv"], key="rshw_csv_upload"
    )
    if uploaded is None:
        st.info("Upload a de-identified CSV file to begin.")
        return
    if uploaded.size > 10 * 1024 * 1024:
        st.error("File is larger than 10 MB.")
        return
    try:
        frame = pd.read_csv(uploaded)
    except Exception as exc:
        st.error(f"Could not read this CSV: {exc}")
        return
    if frame.empty or len(frame.columns) == 0:
        st.warning("The CSV has no data rows or columns.")
        return
    if len(frame) > 100000 or len(frame.columns) > 200:
        st.error("Dataset limit: 100,000 rows and 200 columns.")
        return

    numeric = frame.select_dtypes(include="number")
    if numeric.empty:
        st.info("No numeric variables were detected.")
        return
    st.subheader("Descriptive statistics")
    st.dataframe(numeric.describe().T.round(4), use_container_width=True)
    st.caption("These summaries describe the uploaded sample; they do not establish population estimates without an appropriate sampling design.")
    st.subheader("Optional hypothesis test")
    test_name = st.selectbox(
        "Select an analysis",
        [
            "Descriptive only",
            "Independent-groups t-test",
            "Mann–Whitney U test",
            "Pearson correlation",
        ],
        key="rshw_test",
    )
    if test_name == "Descriptive only":
        st.info("Descriptive summaries displayed above. No inferential test has been run.")
        return
    if scipy_stats is None:
        st.error("Inferential tests require SciPy. Install scipy in the app environment; descriptive statistics remain available.")
        return

    if test_name in ("Independent-groups t-test", "Mann–Whitney U test"):
        categorical = list(frame.select_dtypes(exclude="number").columns)
        if not categorical:
            st.info("A categorical grouping column is required.")
            return
        group_var = st.selectbox("Grouping variable", categorical, key="rshw_group")
        outcome_var = st.selectbox("Numeric outcome", list(numeric.columns), key="rshw_outcome")
        groups = list(frame[group_var].dropna().unique())
        if len(groups) != 2:
            st.warning(f"Exactly two observed groups are required; found {len(groups)}. Filter or recode the data according to your protocol.")
            return
        st.write(f"Groups: **{groups[0]}** and **{groups[1]}**")
        first = pd.to_numeric(frame.loc[frame[group_var] == groups[0], outcome_var], errors="coerce").dropna()
        second = pd.to_numeric(frame.loc[frame[group_var] == groups[1], outcome_var], errors="coerce").dropna()
        if min(len(first), len(second)) < 2:
            st.warning("Each group needs at least two non-missing observations for this calculation.")
            return
        st.write({
            str(groups[0]): {"n": int(len(first)), "mean": float(first.mean()), "sd": float(first.std())},
            str(groups[1]): {"n": int(len(second)), "mean": float(second.mean()), "sd": float(second.std())},
        })
        if test_name == "Independent-groups t-test":
            equal_var = st.checkbox("Assume equal variances (Student t-test)", value=False, key="rshw_equal_var")
            result = scipy_stats.ttest_ind(first, second, equal_var=equal_var, nan_policy="omit")
            method = "Independent-samples t-test"
        else:
            result = scipy_stats.mannwhitneyu(first, second, alternative="two-sided")
            method = "Mann–Whitney U test (two-sided)"
        st.write(f"**Method:** {method}")
        st.metric("Test statistic", f"{float(result.statistic):.4f}")
        st.metric("p-value", f"{float(result.pvalue):.6g}")
        st.caption("Report the group summaries, test statistic, degrees of freedom where applicable, p-value, effect size and confidence interval. This workspace does not automatically calculate all reporting quantities or adjust for confounders.")
    else:
        if len(numeric.columns) < 2:
            st.info("At least two numeric variables are required.")
            return
        x_var = st.selectbox("Variable X", list(numeric.columns), key="rshw_corr_x")
        y_choices = [col for col in numeric.columns if col != x_var]
        y_var = st.selectbox("Variable Y", y_choices, key="rshw_corr_y")
        paired = numeric[[x_var, y_var]].dropna()
        if len(paired) < 3:
            st.warning("At least three complete pairs are required.")
            return
        result = scipy_stats.pearsonr(paired[x_var], paired[y_var])
        st.write(f"Complete pairs: **{len(paired):,}**")
        st.metric("Pearson r", f"{float(result.statistic):.4f}")
        st.metric("p-value", f"{float(result.pvalue):.6g}")
        st.caption("Pearson correlation assesses linear association and is sensitive to outliers. Correlation does not establish causation.")
    st.info(
        "Treat results as exploratory unless the test and assumptions were "
        "prespecified. Consider multiple-testing correction, effect sizes, "
        "confidence intervals, missing-data mechanisms and study design."
    )


def page_research_evidence_synthesis_workspace():
    """Organize study screening and evidence extraction for a review."""
    st.title("📚 Research Evidence Synthesis & Systematic Review Workspace")
    st.caption("Record screening decisions and extract comparable study findings.")
    st.warning(
        "This is a manual review-planning workspace, not an automated systematic "
        "review. It does not search all databases, deduplicate records, verify "
        "full texts, assess risk of bias with a validated instrument, or certify "
        "PRISMA compliance. Follow a registered protocol where applicable."
    )
    state_key = "ayna_evidence_review_records"
    if state_key not in st.session_state:
        st.session_state[state_key] = []
    st.subheader("Review protocol notes")
    review_question = st.text_area("Review question", key="ers_question")
    databases = st.text_input("Databases searched (record exact platform names)", key="ers_databases")
    search_date = st.date_input("Search date", value=date.today(), key="ers_search_date")
    criteria_in = st.text_area("Inclusion criteria", key="ers_inclusion")
    criteria_out = st.text_area("Exclusion criteria", key="ers_exclusion")
    st.subheader("Add a study record")
    with st.form("ers_add_study_form"):
        title = st.text_input("Study title")
        authors_year = st.text_input("Authors and year")
        doi_url = st.text_input("DOI or stable URL (optional)")
        design = st.text_input("Study design")
        population = st.text_input("Population / setting")
        screening = st.selectbox("Screening decision", ["Awaiting review", "Include", "Exclude", "Seek full text"])
        reason = st.text_input("Reason for exclusion / decision")
        findings = st.text_area("Main findings")
        limitations = st.text_area("Limitations reported by the study")
        bias = st.selectbox("Preliminary quality / bias note", ["Not assessed", "Low concern", "Some concerns", "High concern", "Unclear"])
        add = st.form_submit_button("Add study to review")
    if add:
        if not title.strip():
            st.error("Enter a study title before adding the record.")
        else:
            st.session_state[state_key].append({
                "title": title.strip(),
                "authors_year": authors_year.strip(),
                "doi_url": doi_url.strip(),
                "design": design.strip(),
                "population": population.strip(),
                "screening": screening,
                "reason": reason.strip(),
                "findings": findings.strip(),
                "limitations": limitations.strip(),
                "bias_note": bias,
            })
            st.success("Study record added to this session.")
    records = st.session_state[state_key]
    st.subheader("Screening flow counts")
    st.caption("Enter counts from your actual search and screening log; these are not inferred from the study table.")
    c1, c2, c3 = st.columns(3)
    identified = c1.number_input("Records identified", min_value=0, step=1, key="ers_identified")
    duplicates = c2.number_input("Duplicates removed", min_value=0, step=1, key="ers_duplicates")
    screened = c3.number_input("Records screened", min_value=0, step=1, key="ers_screened")
    c4, c5, c6 = st.columns(3)
    excluded = c4.number_input("Records excluded", min_value=0, step=1, key="ers_excluded")
    full_text = c5.number_input("Full texts assessed", min_value=0, step=1, key="ers_fulltext")
    included = c6.number_input("Studies included", min_value=0, step=1, key="ers_included")
    if duplicates > identified:
        st.error("Duplicates removed cannot exceed records identified.")
    if screened + duplicates > identified:
        st.warning("Check your counts: screened records plus duplicates removed exceed records identified.")
    if excluded + full_text > screened:
        st.warning("Check your counts: excluded records plus full texts assessed exceed records screened.")
    if included > full_text:
        st.warning("Included studies cannot exceed full texts assessed.")
    st.subheader(f"Study records ({len(records)})")
    if records:
        st.dataframe(pd.DataFrame(records), use_container_width=True)
        summary = pd.DataFrame(records)
        st.download_button(
            "Download study extraction table (.csv)",
            data=summary.to_csv(index=False).encode("utf-8"),
            file_name="neurolens_evidence_extraction.csv",
            mime="text/csv",
            key="ers_download_csv",
        )
    else:
        st.info("No study records have been added in this session yet.")
    protocol = (
        "# Evidence synthesis review notes\n\n"
        f"## Review question\n{review_question}\n\n"
        f"## Databases searched\n{databases}\n\n"
        f"## Search date\n{search_date}\n\n"
        f"## Inclusion criteria\n{criteria_in}\n\n"
        f"## Exclusion criteria\n{criteria_out}\n\n"
        "## Screening counts\n"
        f"- Records identified: {identified}\n"
        f"- Duplicates removed: {duplicates}\n"
        f"- Records screened: {screened}\n"
        f"- Records excluded: {excluded}\n"
        f"- Full texts assessed: {full_text}\n"
        f"- Studies included: {included}\n\n"
        "## Interpretation reminder\n"
        "Synthesize findings in light of study design, population, methods, "
        "limitations and risk of bias. Do not treat vote-counting or p-values "
        "alone as a synthesis. Verify every citation and full text."
    )
    st.download_button(
        "Download review protocol notes (.md)",
        data=protocol.encode("utf-8"),
        file_name="neurolens_review_protocol_notes.md",
        mime="text/markdown",
        key="ers_download_notes",
    )
    if st.button("Clear session study records", key="ers_clear_records"):
        st.session_state[state_key] = []
        st.rerun()
    st.caption("Records and notes are stored in the current Streamlit session only; they are not a shared team review database.")


def page_research_reference_citation_manager():
    """Maintain manually verified research references and export citation data."""
    st.title("🔖 Research Reference & Citation Manager")
    st.caption("Create a structured reference library and export citation records.")
    st.warning(
        "References are entered manually. This tool does not verify authors, "
        "publication details, DOI ownership, journal quality, or citation accuracy. "
        "Check every record against the publisher or a trusted bibliographic database."
    )
    state_key = "ayna_reference_library_records"
    if state_key not in st.session_state:
        st.session_state[state_key] = []
    with st.form("reference_manager_add_form"):
        st.subheader("Add a reference")
        ref_type = st.selectbox(
            "Source type",
            ["Journal article", "Book", "Book chapter", "Conference paper", "Report", "Webpage", "Thesis / dissertation", "Other"],
        )
        title = st.text_input("Title *")
        authors = st.text_input("Authors (e.g., Surname, A. B.; Surname, C.)")
        year = st.text_input("Publication year")
        journal = st.text_input("Journal / publisher / website")
        editor = st.text_input("Editor(s) (for edited books / chapters)")
        container_title = st.text_input("Book title / proceedings title")
        conference_name = st.text_input("Conference name")
        publisher_place = st.text_input("Publisher location")
        edition = st.text_input("Edition")
        isbn_issn = st.text_input("ISBN / ISSN", help="For multiple identifiers, separate values with semicolons, |, and, or &.")
        volume = st.text_input("Volume")
        issue = st.text_input("Issue")
        pages = st.text_input("Pages")
        doi = st.text_input("DOI")
        url = st.text_input("Stable URL")
        accessed = st.text_input("Access date (for webpages, if required)")
        notes = st.text_area("Personal notes / relevance")
        submitted = st.form_submit_button("Save reference")
    def _normalise_doi(value):
        doi_value = str(value or "").strip()
        doi_value = re.sub(
            r"^(?:https?://)?(?:www\.)?doi\.org/|^doi:\s*",
            "",
            doi_value,
            flags=re.IGNORECASE,
        )
        return doi_value.rstrip(" .;,")

    if submitted:
        if not title.strip():
            st.error("A title is required.")
        elif doi.strip() and not (
            _normalise_doi(doi).startswith("10.")
            and "/" in _normalise_doi(doi)
        ):
            st.error("Enter a DOI beginning with 10. and containing a slash, or a doi.org resolver link.")
        elif url.strip() and not url.strip().lower().startswith(("http://", "https://")):
            st.error("URL must begin with http:// or https://.")
        else:
            record = {
                "source_type": ref_type,
                "title": title.strip(),
                "authors": authors.strip(),
                "year": year.strip(),
                "journal_publisher": journal.strip(),
                "editor": editor.strip(),
                "container_title": container_title.strip(),
                "conference_name": conference_name.strip(),
                "publisher_place": publisher_place.strip(),
                "edition": edition.strip(),
                "isbn_issn": isbn_issn.strip(),
                "volume": volume.strip(),
                "issue": issue.strip(),
                "pages": pages.strip(),
                "doi": doi.strip(),
                "url": url.strip(),
                "access_date": accessed.strip(),
                "notes": notes.strip(),
            }
            existing = st.session_state[state_key]
            duplicate = any(
                item.get("title", "").casefold() == record["title"].casefold()
                and item.get("year", "").casefold() == record["year"].casefold()
                and item.get("authors", "").casefold() == record["authors"].casefold()
                for item in existing
            )
            entered_doi = _normalise_doi(record["doi"])
            duplicate_doi = bool(entered_doi) and any(
                _normalise_doi(item.get("doi")) == entered_doi
                for item in existing
            )
            if duplicate:
                st.warning("A reference with the same title, authors and year is already saved.")
            elif duplicate_doi:
                st.warning("This DOI is already assigned to a saved reference. Check whether the new record is a duplicate.")
            else:
                existing.append(record)
                st.success("Reference saved in this session.")
    records = st.session_state[state_key]

    if records:
        st.subheader("Reference metadata quality review")
        incomplete_records = []
        for index, item in enumerate(records, start=1):
            missing_fields = [
                label for label, key in (
                    ("Authors", "authors"),
                    ("Publication year", "year"),
                    ("Journal / publisher / website", "journal_publisher"),
                )
                if not str(item.get(key, "")).strip()
            ]
            if not str(item.get("doi", "")).strip() and not str(item.get("url", "")).strip():
                missing_fields.append("DOI or stable URL")
            if missing_fields:
                incomplete_records.append((index, item.get("title", "Untitled"), missing_fields))

        if incomplete_records:
            st.warning(
                f"{len(incomplete_records)} of {len(records)} references have "
                "missing bibliographic details. Review the fields below."
            )
            for index, title_text, missing_fields in incomplete_records:
                st.write(f"{index}. {title_text}: Missing " + ", ".join(missing_fields))
        else:
            st.success(
                "All saved references contain the basic metadata fields checked here. "
                "This does not verify citation accuracy or DOI ownership."
            )

    def _reference_apa_text(item):
        author_text = item.get("authors") or "Author not entered"
        year_text = f"({item.get('year')})." if item.get("year") else "(n.d.)."
        text_line = f"{author_text} {year_text} {item.get('title', '')}."
        source = item.get("journal_publisher", "")
        if source:
            text_line += f" {source}."
        volume_text = item.get("volume", "")
        issue_text = item.get("issue", "")
        if volume_text:
            text_line += f" {volume_text}"
        if issue_text:
            text_line += f"({issue_text})"
        if item.get("pages"):
            text_line += f", {item.get('pages')}"
        if volume_text or issue_text or item.get("pages"):
            text_line += "."
        if item.get("doi"):
            doi_value = str(item["doi"]).strip()
            lower_doi = doi_value.lower()
            for resolver in ("https://doi.org/", "http://doi.org/"):
                if lower_doi.startswith(resolver):
                    doi_value = doi_value[len(resolver):]
                    break
            doi_value = doi_value.rstrip(" .;,")
            if doi_value.lower().startswith("10."):
                doi_value = "https://doi.org/" + doi_value
            text_line += f" {doi_value}"
        elif item.get("url"):
            text_line += f" {item['url']}"
        return text_line

    st.subheader(f"Saved references ({len(records)})")
    if records:
        search_text = st.text_input("Filter by title, author, year or source", key="reference_filter")
        filtered = [
            item for item in records
            if search_text.casefold() in " ".join(str(value) for value in item.values()).casefold()
        ]
        for index, item in enumerate(filtered):
            with st.expander(f"{item.get('title', 'Untitled')} — {item.get('year', 'n.d.')}"):
                st.write(_reference_apa_text(item))
                st.caption(f"{item.get('source_type', 'Other')} · {item.get('authors', 'Author not entered')}")
                if item.get("notes"):
                    st.write(item["notes"])
                original_index = next(i for i, saved in enumerate(records) if saved is item)
                with st.form(f"edit_reference_form_{original_index}"):
                    st.caption("Edit bibliographic metadata")
                    source_types = ["Journal article", "Book", "Book chapter", "Conference paper", "Report", "Webpage", "Thesis / dissertation", "Other"]
                    edit_type = st.selectbox("Source type", source_types, index=source_types.index(item.get("source_type", "Other")) if item.get("source_type", "Other") in source_types else len(source_types) - 1, key=f"edit_ref_type_{original_index}")
                    edit_title = st.text_input("Title *", value=item.get("title", ""), key=f"edit_ref_title_{original_index}")
                    edit_authors = st.text_input("Authors", value=item.get("authors", ""), key=f"edit_ref_authors_{original_index}")
                    edit_year = st.text_input("Publication year", value=item.get("year", ""), key=f"edit_ref_year_{original_index}")
                    edit_journal = st.text_input("Journal / publisher / website", value=item.get("journal_publisher", ""), key=f"edit_ref_journal_{original_index}")
                    edit_editor = st.text_input("Editor(s)", value=item.get("editor", ""), key=f"edit_ref_editor_{original_index}")
                    edit_container_title = st.text_input("Book title / proceedings title", value=item.get("container_title", ""), key=f"edit_ref_container_title_{original_index}")
                    edit_conference_name = st.text_input("Conference name", value=item.get("conference_name", ""), key=f"edit_ref_conference_name_{original_index}")
                    edit_publisher_place = st.text_input("Publisher location", value=item.get("publisher_place", ""), key=f"edit_ref_publisher_place_{original_index}")
                    edit_edition = st.text_input("Edition", value=item.get("edition", ""), key=f"edit_ref_edition_{original_index}")
                    edit_isbn_issn = st.text_input("ISBN / ISSN", value=item.get("isbn_issn", ""), help="For multiple identifiers, separate values with semicolons, |, and, or &.", key=f"edit_ref_isbn_issn_{original_index}")
                    edit_volume = st.text_input("Volume", value=item.get("volume", ""), key=f"edit_ref_volume_{original_index}")
                    edit_issue = st.text_input("Issue", value=item.get("issue", ""), key=f"edit_ref_issue_{original_index}")
                    edit_pages = st.text_input("Pages", value=item.get("pages", ""), key=f"edit_ref_pages_{original_index}")
                    edit_doi = st.text_input("DOI", value=item.get("doi", ""), key=f"edit_ref_doi_{original_index}")
                    edit_url = st.text_input("Stable URL", value=item.get("url", ""), key=f"edit_ref_url_{original_index}")
                    edit_accessed = st.text_input("Access date", value=item.get("access_date", ""), key=f"edit_ref_accessed_{original_index}")
                    edit_notes = st.text_area("Personal notes / relevance", value=item.get("notes", ""), key=f"edit_ref_notes_{original_index}")
                    update_reference = st.form_submit_button("Save reference changes")
                if update_reference:
                    updated_record = {
                        "source_type": edit_type, "title": edit_title.strip(),
                        "authors": edit_authors.strip(), "year": edit_year.strip(),
                        "journal_publisher": edit_journal.strip(),
                        "editor": edit_editor.strip(),
                        "container_title": edit_container_title.strip(),
                        "conference_name": edit_conference_name.strip(),
                        "publisher_place": edit_publisher_place.strip(),
                        "edition": edit_edition.strip(),
                        "isbn_issn": edit_isbn_issn.strip(),
                        "volume": edit_volume.strip(),
                        "issue": edit_issue.strip(), "pages": edit_pages.strip(),
                        "doi": edit_doi.strip(), "url": edit_url.strip(),
                        "access_date": edit_accessed.strip(), "notes": edit_notes.strip(),
                    }
                    normalised_edit_doi = _normalise_doi(updated_record["doi"])
                    duplicate_edit_doi = bool(normalised_edit_doi) and any(
                        saved is not item and _normalise_doi(saved.get("doi")) == normalised_edit_doi
                        for saved in records
                    )
                    duplicate_edit_record = any(
                        saved is not item
                        and saved.get("title", "").casefold() == updated_record["title"].casefold()
                        and saved.get("year", "").casefold() == updated_record["year"].casefold()
                        and saved.get("authors", "").casefold() == updated_record["authors"].casefold()
                        for saved in records
                    )
                    if not updated_record["title"]:
                        st.error("A title is required.")
                    elif updated_record["doi"] and not (updated_record["doi"].startswith("10.") or updated_record["doi"].lower().startswith(("https://doi.org/", "http://doi.org/"))):
                        st.error("Enter a DOI beginning with 10. or a DOI resolver link.")
                    elif updated_record["url"] and not updated_record["url"].lower().startswith(("http://", "https://")):
                        st.error("URL must begin with http:// or https://.")
                    elif duplicate_edit_doi or duplicate_edit_record:
                        st.warning("These details match another saved reference. Check for a duplicate.")
                    else:
                        st.session_state[state_key][original_index] = updated_record
                        st.success("Reference updated in this session.")
                        st.rerun()
                if st.button("Delete this reference", key=f"delete_reference_{index}_{item.get('title', '')[:24]}"):
                    st.session_state[state_key] = [saved for saved in records if saved is not item]
                    st.rerun()
        st.download_button(
            "Download references as CSV",
            data=pd.DataFrame(records).to_csv(index=False).encode("utf-8"),
            file_name="neurolens_references.csv",
            mime="text/csv",
            key="reference_manager_csv",
        )
        def _bibtex_escape(value):
            text_value = str(value or "")
            replacements = {
                "\\": r"\textbackslash{}",
                "{": r"\{",
                "}": r"\}",
                "&": r"\&",
                "%": r"\%",
                "$": r"\$",
                "#": r"\#",
                "_": r"\_",
            }
            return "".join(replacements.get(char, char) for char in text_value)

        bibtex_lines = []
        for index, item in enumerate(records, start=1):
            safe_key = "reference" + str(index)
            bibtex_lines.extend([
                f"@misc{{{safe_key},",
                f"  title = {{{_bibtex_escape(item.get('title', ''))}}},",
                f"  author = {{{_bibtex_escape(item.get('authors', ''))}}},",
                f"  year = {{{_bibtex_escape(item.get('year', ''))}}},",
                f"  howpublished = {{{_bibtex_escape(item.get('journal_publisher', ''))}}},",
                f"  doi = {{{_bibtex_escape(item.get('doi', ''))}}},",
                f"  url = {{{_bibtex_escape(item.get('url', ''))}}}",
                "}",
                "",
            ])
        ris_library_data, ris_library_error = _format_reference_library_ris(records)
        if ris_library_error:
            st.warning(ris_library_error)
        else:
            st.download_button(
                "Download RIS file (source types preserved)",
                data=ris_library_data.encode("utf-8"),
                file_name="neurolens_references.ris",
                mime="application/x-research-info-systems",
                key="reference_manager_ris",
            )
        st.download_button(
            "Download BibTeX file",
            data="\n".join(bibtex_lines).encode("utf-8"),
            file_name="neurolens_references.bib",
            mime="application/x-bibtex",
            key="reference_manager_bib",
        )
        st.subheader("Formatted reference list (APA-style draft)")
        st.text("\n\n".join(_reference_apa_text(item) for item in records))
    else:
        st.info("Your reference library is empty. Add a source using the form above.")
    st.caption("APA-style output is a formatting draft only; source-type-specific rules and missing metadata may require manual correction. Records are session-only, not permanently synced.")


def page_research_knowledge_graph():
    """Build a session-local map of research concepts and their relationships."""
    st.title("🕸️ Research Knowledge Graph & Concept Mapping")
    st.caption("Connect research papers, concepts, brain regions, methods and evidence gaps.")
    st.warning(
        "This is a manually curated concept map, not an automatically generated "
        "or scientifically validated knowledge graph. Check every relationship "
        "against primary sources and record uncertainty where appropriate."
    )
    node_key = "ayna_research_graph_nodes"
    edge_key = "ayna_research_graph_edges"
    if node_key not in st.session_state:
        st.session_state[node_key] = []
    if edge_key not in st.session_state:
        st.session_state[edge_key] = []
    nodes = st.session_state[node_key]
    edges = st.session_state[edge_key]

    st.subheader("1. Add a concept or source")
    with st.form("research_graph_add_node"):
        node_name = st.text_input("Concept / paper / brain region name *")
        node_type = st.selectbox(
            "Category",
            ["Concept", "Brain region", "Neural circuit", "Research paper", "Method", "Population", "Research gap", "Theory", "Other"],
        )
        node_source = st.text_input("Supporting source / citation")
        node_notes = st.text_area("Definition or notes")
        add_node = st.form_submit_button("Add to concept map")
    if add_node:
        if not node_name.strip():
            st.error("Enter a name for the concept or source.")
        elif any(n["name"].casefold() == node_name.strip().casefold() and n["category"] == node_type for n in nodes):
            st.warning("This category already contains a concept with the same name.")
        else:
            nodes.append({
                "id": "N" + str(len(nodes) + 1),
                "name": node_name.strip(),
                "category": node_type,
                "source": node_source.strip(),
                "notes": node_notes.strip(),
            })
            st.success("Concept added.")
    st.subheader("2. Connect two concepts")
    if len(nodes) >= 2:
        node_options = {f'{n["id"]} · {n["name"]}': n["id"] for n in nodes}
        with st.form("research_graph_add_edge"):
            source_label = st.selectbox("From", list(node_options.keys()), key="rg_from")
            relation = st.text_input("Relationship (e.g., modulates, associated with, measured by)")
            target_label = st.selectbox("To", list(node_options.keys()), key="rg_to")
            evidence_note = st.text_input("Evidence note / citation for this relationship")
            add_edge = st.form_submit_button("Connect concepts")
        if add_edge:
            source_id = node_options[source_label]
            target_id = node_options[target_label]
            if source_id == target_id:
                st.error("Choose two different concepts.")
            elif not relation.strip():
                st.error("Describe the relationship.")
            elif any(e["source_id"] == source_id and e["target_id"] == target_id and e["relation"].casefold() == relation.strip().casefold() for e in edges):
                st.warning("This relationship is already recorded.")
            else:
                edges.append({
                    "source_id": source_id,
                    "relation": relation.strip(),
                    "target_id": target_id,
                    "evidence_note": evidence_note.strip(),
                })
                st.success("Relationship added.")
    else:
        st.info("Add at least two concepts to create a relationship.")
    st.subheader("3. Concept map")
    if nodes:
        def _rg_dot_escape(value):
            return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
        dot_lines = ["digraph ResearchMap {", "rankdir=LR;", 'node [shape=box, style="rounded"];']
        for node in nodes:
            label = _rg_dot_escape(node["name"] + "\n(" + node["category"] + ")")
            dot_lines.append(f'{node["id"]} [label="{label}"];')
        node_ids = {node["id"] for node in nodes}
        for edge in edges:
            if edge["source_id"] in node_ids and edge["target_id"] in node_ids:
                label = _rg_dot_escape(edge["relation"])
                dot_lines.append(f'{edge["source_id"]} -> {edge["target_id"]} [label="{label}"];')
        dot_lines.append("}")
        st.graphviz_chart("\n".join(dot_lines), use_container_width=True)
        st.write("**Concepts**")
        st.dataframe(pd.DataFrame(nodes), use_container_width=True)
        st.write("**Relationships**")
        if edges:
            st.dataframe(pd.DataFrame(edges), use_container_width=True)
        else:
            st.caption("No relationships recorded yet.")
        st.download_button(
            "Export concepts (CSV)",
            data=pd.DataFrame(nodes).to_csv(index=False).encode("utf-8"),
            file_name="neurolens_knowledge_graph_concepts.csv",
            mime="text/csv",
            key="rg_nodes_export",
        )
        if edges:
            st.download_button(
                "Export relationships (CSV)",
                data=pd.DataFrame(edges).to_csv(index=False).encode("utf-8"),
                file_name="neurolens_knowledge_graph_relationships.csv",
                mime="text/csv",
                key="rg_edges_export",
            )
        with st.expander("Remove a concept"):
            remove_label = st.selectbox(
                "Select concept to remove",
                [f'{n["id"]} · {n["name"]}' for n in nodes],
                key="rg_remove_node",
            )
            if st.button("Remove selected concept and its links", key="rg_remove_node_button"):
                remove_id = remove_label.split(" · ", 1)[0]
                st.session_state[node_key] = [n for n in nodes if n["id"] != remove_id]
                st.session_state[edge_key] = [
                    e for e in edges if e["source_id"] != remove_id and e["target_id"] != remove_id
                ]
                st.rerun()
    else:
        st.info("Your concept map is empty. Add a concept to begin.")
    st.caption("The map is stored in the current Streamlit session only; it is not yet a persistent collaborative graph.")


def page_research_protocol_preregistration_builder():
    """Prepare a structured research protocol and preregistration draft."""
    st.title("🧾 Research Protocol & Preregistration Builder")
    st.caption("Organize study decisions before data collection and analysis.")
    st.warning(
        "This creates a planning draft only. It does not register a study, "
        "timestamp or lock a protocol, approve ethics, validate a design, or "
        "replace a registry's required fields. Do not enter confidential or "
        "identifiable participant information."
    )
    st.subheader("Study identity")
    title = st.text_input("Study title", key="prereg_title")
    short_title = st.text_input("Short title / acronym", key="prereg_short_title")
    lead = st.text_input("Lead researcher / team label", key="prereg_lead")
    version = st.text_input("Protocol version", value="1.0", key="prereg_version")
    date_prepared = st.date_input("Draft preparation date", value=date.today(), key="prereg_date")
    st.subheader("Background and objectives")
    rationale = st.text_area("Background and rationale", key="prereg_rationale")
    objective = st.text_area("Primary objective", key="prereg_objective")
    secondary = st.text_area("Secondary objectives", key="prereg_secondary")
    hypothesis = st.text_area("Primary hypothesis / research question", key="prereg_hypothesis")
    st.subheader("Methods")
    design = st.selectbox(
        "Study design",
        ["Randomized trial", "Non-randomized intervention", "Cohort study", "Case-control study", "Cross-sectional study", "Qualitative study", "Mixed methods", "Systematic review", "Other / not yet decided"],
        key="prereg_design",
    )
    setting = st.text_area("Setting and study context", key="prereg_setting")
    population = st.text_area("Target population", key="prereg_population")
    eligibility = st.text_area("Inclusion and exclusion criteria", key="prereg_eligibility")
    recruitment = st.text_area("Recruitment and sampling strategy", key="prereg_recruitment")
    sample_size = st.text_area("Sample size and justification", key="prereg_sample_size")
    intervention = st.text_area("Intervention / exposure / phenomenon of interest", key="prereg_intervention")
    comparator = st.text_area("Comparator / control (if applicable)", key="prereg_comparator")
    st.subheader("Outcomes and analysis")
    primary_outcome = st.text_area("Primary outcome: definition, measure and time point", key="prereg_primary_outcome")
    secondary_outcomes = st.text_area("Secondary outcomes: definitions, measures and time points", key="prereg_secondary_outcomes")
    analysis = st.text_area("Statistical / qualitative analysis plan", key="prereg_analysis")
    missing_data = st.text_area("Missing data and attrition handling", key="prereg_missing")
    deviations = st.text_area("Protocol deviations and amendments plan", key="prereg_deviations")
    st.subheader("Bias, ethics and transparency")
    blinding = st.text_area("Randomization / allocation / blinding (if relevant)", key="prereg_blinding")
    confounding = st.text_area("Potential bias, confounding and mitigation", key="prereg_confounding")
    ethics = st.text_area("Ethics review, consent and participant safeguards", key="prereg_ethics")
    privacy = st.text_area("Data management, privacy and sharing plan", key="prereg_privacy")
    funding = st.text_area("Funding and conflicts of interest", key="prereg_funding")
    dissemination = st.text_area("Dissemination and reporting plan", key="prereg_dissemination")
    registry = st.selectbox(
        "Intended registry / repository (if known)",
        ["Not selected", "ClinicalTrials.gov", "ISRCTN", "OSF Registries", "PROSPERO", "Other"],
        key="prereg_registry",
    )
    registry_id = st.text_input("Registration ID / link (leave blank until genuinely registered)", key="prereg_registry_id")
    sections = {
        "Study title": title,
        "Lead researcher / team label": lead,
        "Primary objective": objective,
        "Primary hypothesis / research question": hypothesis,
        "Study design": design if design != "Other / not yet decided" else "",
        "Target population": population,
        "Eligibility criteria": eligibility,
        "Sample size and justification": sample_size,
        "Primary outcome": primary_outcome,
        "Analysis plan": analysis,
        "Ethics and safeguards": ethics,
        "Data management and privacy": privacy,
    }
    completed = sum(bool(str(value).strip()) for value in sections.values())
    st.subheader("Draft completeness check")
    st.progress(completed / len(sections))
    st.write(f"{completed} of {len(sections)} core planning fields have content.")
    missing = [name for name, value in sections.items() if not str(value).strip()]
    if missing:
        st.caption("Still to complete: " + ", ".join(missing))
    protocol = f"""# Research protocol / preregistration draft

- **Study title:** {title}
- **Short title:** {short_title}
- **Lead researcher / team:** {lead}
- **Protocol version:** {version}
- **Draft date:** {date_prepared}
- **Intended registry:** {registry}
- **Registration ID / link:** {registry_id or "Not registered / not provided"}

## Background and objectives
### Rationale
{rationale}

### Primary objective
{objective}

### Secondary objectives
{secondary}

### Primary hypothesis / research question
{hypothesis}

## Methods
- **Design:** {design}
- **Setting:** {setting}
- **Target population:** {population}
- **Eligibility criteria:** {eligibility}
- **Recruitment and sampling:** {recruitment}
- **Sample size justification:** {sample_size}
- **Intervention / exposure / phenomenon:** {intervention}
- **Comparator:** {comparator}

## Outcomes and analysis
### Primary outcome
{primary_outcome}

### Secondary outcomes
{secondary_outcomes}

### Analysis plan
{analysis}

### Missing data and attrition
{missing_data}

### Protocol deviations and amendments
{deviations}

## Bias and safeguards
### Randomization / allocation / blinding
{blinding}

### Bias and confounding
{confounding}

### Ethics and participant safeguards
{ethics}

### Data management, privacy and sharing
{privacy}

### Funding and conflicts of interest
{funding}

### Dissemination
{dissemination}

---
**Draft status:** Planning document only. This file is not proof of registration, ethics approval, or protocol validation. Submit the final protocol to the appropriate registry and ethics body, and retain the registry's official timestamp and version history.
"""
    st.download_button(
        "Download protocol / preregistration draft (.md)",
        data=protocol.encode("utf-8"),
        file_name="neurolens_protocol_preregistration_draft.md",
        mime="text/markdown",
        key="prereg_download",
    )


def page_research_quality_appraisal_center():
    """Record transparent, tool-specific study quality and risk-of-bias judgments."""
    st.title("⚖️ Research Quality Appraisal & Risk of Bias Center")
    st.caption("Document study-level judgments, supporting evidence and reviewer rationale.")
    st.warning(
        "This workspace is a recording aid, not a validated appraisal instrument. "
        "Choose the tool appropriate to the study design and follow its official "
        "handbook. Do not calculate an overall risk score by simply adding domain "
        "ratings. Independent review and consensus may be required."
    )
    state_key = "ayna_quality_appraisal_records"
    if state_key not in st.session_state:
        st.session_state[state_key] = []
    st.subheader("Appraisal record")
    with st.form("quality_appraisal_add_form"):
        study = st.text_input("Study title / reference *")
        design = st.selectbox(
            "Study design",
            ["Randomized controlled trial", "Non-randomized intervention", "Cohort", "Case-control", "Cross-sectional", "Diagnostic accuracy", "Qualitative", "Systematic review", "Other"],
        )
        tool = st.selectbox(
            "Appraisal framework / tool",
            ["Cochrane RoB 2", "ROBINS-I", "Newcastle–Ottawa Scale", "JBI Critical Appraisal", "QUADAS-2", "CASP", "AMSTAR 2", "Other / locally defined"],
        )
        reviewer = st.text_input("Reviewer label / initials")
        st.caption("Record each domain judgment with a reason and evidence location. Domain names should follow the selected official tool.")
        domains = []
        for i in range(1, 6):
            st.markdown(f"**Domain {i}**")
            domain_name = st.text_input(f"Domain {i} name", key=f"qa_domain_name_{i}")
            judgment = st.selectbox(
                f"Domain {i} judgment",
                ["Not assessed", "Low risk / Yes", "Some concerns / Unclear", "High risk / No", "Not applicable"],
                key=f"qa_judgment_{i}",
            )
            rationale = st.text_area(f"Domain {i} rationale and supporting evidence", key=f"qa_rationale_{i}")
            domains.append((domain_name, judgment, rationale))
        overall = st.selectbox(
            "Overall judgment (only if permitted by the selected framework)",
            ["Not assigned", "Low", "Some concerns / Moderate", "High", "Critical", "Unclear"],
        )
        reviewer_note = st.text_area("Reviewer notes / disagreements / consensus plan")
        save = st.form_submit_button("Save appraisal record")
    if save:
        if not study.strip():
            st.error("Enter the study title or reference.")
        elif not any(name.strip() for name, _, _ in domains):
            st.error("Enter at least one domain name.")
        else:
            st.session_state[state_key].append({
                "study": study.strip(),
                "design": design,
                "framework": tool,
                "reviewer": reviewer.strip(),
                "domains": [
                    {"domain": name.strip(), "judgment": judgment, "rationale": rationale.strip()}
                    for name, judgment, rationale in domains if name.strip()
                ],
                "overall_judgment": overall,
                "reviewer_notes": reviewer_note.strip(),
            })
            st.success("Appraisal record saved in this session.")
    records = st.session_state[state_key]
    st.subheader(f"Saved appraisals ({len(records)})")
    if records:
        rows = []
        for record in records:
            for domain in record["domains"]:
                rows.append({
                    "study": record["study"],
                    "design": record["design"],
                    "framework": record["framework"],
                    "reviewer": record["reviewer"],
                    "domain": domain["domain"],
                    "judgment": domain["judgment"],
                    "rationale": domain["rationale"],
                    "overall_judgment": record["overall_judgment"],
                    "reviewer_notes": record["reviewer_notes"],
                })
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
        st.download_button(
            "Export appraisal records (.csv)",
            data=pd.DataFrame(rows).to_csv(index=False).encode("utf-8"),
            file_name="neurolens_quality_appraisals.csv",
            mime="text/csv",
            key="qa_export_csv",
        )
        for i, record in enumerate(records):
            with st.expander(f'{record["study"]} — {record["framework"]}'):
                st.write(f'**Design:** {record["design"]}')
                st.write(f'**Reviewer:** {record["reviewer"] or "Not entered"}')
                for domain in record["domains"]:
                    st.write(f'- **{domain["domain"]}:** {domain["judgment"]}')
                    if domain["rationale"]:
                        st.caption(domain["rationale"])
                st.write(f'**Overall:** {record["overall_judgment"]}')
                if record["reviewer_notes"]:
                    st.write(record["reviewer_notes"])
                if st.button("Delete appraisal", key=f"qa_delete_{i}"):
                    st.session_state[state_key] = [r for j, r in enumerate(records) if j != i]
                    st.rerun()
        st.download_button(
            "Export detailed appraisal notes (.json)",
            data=json.dumps(records, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="neurolens_quality_appraisals.json",
            mime="application/json",
            key="qa_export_json",
        )
    else:
        st.info("No appraisal records have been added yet.")
    st.caption("Appraisal records are session-only. They are not independently verified or shared with other reviewers.")


def page_research_data_dictionary_builder():
    """Build a structured data dictionary and variable codebook."""
    st.title("📖 Research Data Dictionary & Variable Codebook Builder")
    st.caption("Define variables, coding rules, units, missing values and measurement sources.")
    st.warning(
        "This codebook documents your dataset; it does not verify whether variables "
        "are measured correctly or whether a scale is validated. Avoid entering "
        "participant identifiers or confidential data."
    )
    state_key = "ayna_data_dictionary_records"
    if state_key not in st.session_state:
        st.session_state[state_key] = []
    st.subheader("Dataset details")
    dataset_name = st.text_input("Dataset / study name", key="dd_dataset_name")
    dataset_version = st.text_input("Dataset version", key="dd_dataset_version")
    study_reference = st.text_input("Protocol / study reference", key="dd_study_reference")
    st.subheader("Add variable definition")
    with st.form("data_dictionary_add_variable"):
        variable = st.text_input("Variable name *")
        label = st.text_input("Human-readable label")
        description = st.text_area("Definition / what does it represent?")
        data_type = st.selectbox("Data type", ["Integer", "Decimal / continuous", "Text", "Date", "Datetime", "Boolean", "Categorical"])
        role = st.selectbox("Variable role", ["Exposure / predictor", "Outcome", "Confounder", "Covariate", "Demographic", "Identifier (do not store actual identifiers here)", "Derived variable", "Other"])
        unit = st.text_input("Unit / scale (e.g., years, ms, score points)")
        allowed_values = st.text_area("Allowed values / category codes (e.g., 0=No, 1=Yes)")
        missing_codes = st.text_input("Missing-value codes (e.g., blank, NA, 999)")
        source = st.text_input("Measurement source / instrument")
        timepoint = st.text_input("Time point / collection window")
        validation = st.text_area("Validation rules / acceptable range")
        notes = st.text_area("Notes and coding decisions")
        add = st.form_submit_button("Add variable")
    if add:
        if not variable.strip():
            st.error("Variable name is required.")
        elif any(v["variable"].casefold() == variable.strip().casefold() for v in st.session_state[state_key]):
            st.warning("A variable with this name already exists.")
        else:
            st.session_state[state_key].append({
                "variable": variable.strip(),
                "label": label.strip(),
                "definition": description.strip(),
                "data_type": data_type,
                "role": role,
                "unit_scale": unit.strip(),
                "allowed_values_codes": allowed_values.strip(),
                "missing_value_codes": missing_codes.strip(),
                "measurement_source": source.strip(),
                "timepoint": timepoint.strip(),
                "validation_rules": validation.strip(),
                "notes": notes.strip(),
            })
            st.success("Variable added to the codebook.")
    records = st.session_state[state_key]
    st.subheader(f"Variable codebook ({len(records)} variables)")
    if records:
        filter_text = st.text_input("Filter variables", key="dd_filter")
        filtered = [v for v in records if filter_text.casefold() in " ".join(str(x) for x in v.values()).casefold()]
        st.dataframe(pd.DataFrame(filtered), use_container_width=True)
        st.download_button(
            "Download data dictionary (.csv)",
            data=pd.DataFrame(records).to_csv(index=False).encode("utf-8"),
            file_name="neurolens_data_dictionary.csv",
            mime="text/csv",
            key="dd_export_csv",
        )
        dictionary_md = (
            f"# Data dictionary: {dataset_name}\n\n"
            f"- **Dataset version:** {dataset_version}\n"
            f"- **Study reference:** {study_reference}\n\n"
            + "\n\n".join(
                f"## {v['variable']}\n"
                f"- **Label:** {v['label']}\n"
                f"- **Definition:** {v['definition']}\n"
                f"- **Type:** {v['data_type']}\n"
                f"- **Role:** {v['role']}\n"
                f"- **Unit / scale:** {v['unit_scale']}\n"
                f"- **Allowed values / codes:** {v['allowed_values_codes']}\n"
                f"- **Missing codes:** {v['missing_value_codes']}\n"
                f"- **Measurement source:** {v['measurement_source']}\n"
                f"- **Time point:** {v['timepoint']}\n"
                f"- **Validation rules:** {v['validation_rules']}\n"
                f"- **Notes:** {v['notes']}"
                for v in records
            )
        )
        st.download_button(
            "Download detailed codebook (.md)",
            data=dictionary_md.encode("utf-8"),
            file_name="neurolens_data_codebook.md",
            mime="text/markdown",
            key="dd_export_md",
        )
        with st.expander("Remove a variable"):
            remove_name = st.selectbox("Variable to remove", [v["variable"] for v in records], key="dd_remove_name")
            if st.button("Delete selected variable", key="dd_remove_button"):
                st.session_state[state_key] = [v for v in records if v["variable"] != remove_name]
                st.rerun()
    else:
        st.info("No variables defined yet. Add your first variable above.")
    st.caption("Codebook records are stored in this Streamlit session only; export a copy for durable project records.")


def page_research_survey_questionnaire_designer():
    """Design a transparent survey instrument draft without collecting responses."""
    st.title("🧾 Research Survey & Questionnaire Designer")
    st.caption("Draft participant-facing questions, response options and administration notes.")
    st.warning(
        "This workspace designs a questionnaire; it does not validate a scale, "
        "provide ethics approval, collect participant responses or guarantee "
        "translation equivalence. Avoid entering personal or identifiable data."
    )
    state_key = "ayna_survey_questionnaire_items"
    if state_key not in st.session_state:
        st.session_state[state_key] = []
    st.subheader("Study and administration details")
    study_title = st.text_input("Study / survey title", key="sqd_title")
    purpose = st.text_area("Purpose and what the survey aims to understand", key="sqd_purpose")
    target_group = st.text_input("Intended participant group (describe broadly)", key="sqd_group")
    mode = st.selectbox("Administration mode", ["Self-administered online", "Paper questionnaire", "Interviewer-administered", "Other / undecided"], key="sqd_mode")
    estimated_minutes = st.number_input("Estimated completion time (minutes)", min_value=1, max_value=240, value=10, key="sqd_minutes")
    language = st.text_input("Questionnaire language(s)", key="sqd_language")
    consent_note = st.text_area("Participant information / consent wording (draft)", key="sqd_consent")
    st.subheader("Add a question")
    with st.form("sqd_add_question"):
        question_text = st.text_area("Question wording *")
        question_type = st.selectbox("Response format", ["Single choice", "Multiple choice", "Likert agreement (1–5)", "Numeric response", "Short text", "Long text", "Yes / No", "Date"])
        options_text = st.text_area("Response options (one per line; for choice questions)")
        required = st.checkbox("Response is required")
        construct = st.text_input("Construct / variable measured")
        rationale = st.text_input("Why is this question included? (optional)")
        submitted = st.form_submit_button("Add question")
    if submitted:
        if not question_text.strip():
            st.error("Please enter the question wording.")
        else:
            options = [item.strip() for item in options_text.splitlines() if item.strip()]
            if question_type in ("Single choice", "Multiple choice") and len(options) < 2:
                st.error("Choice questions need at least two response options.")
            elif any(item["question"].casefold() == question_text.strip().casefold() for item in st.session_state[state_key]):
                st.warning("A question with the same wording already exists.")
            else:
                st.session_state[state_key].append({
                    "question": question_text.strip(), "type": question_type,
                    "options": options, "required": required,
                    "construct": construct.strip(), "rationale": rationale.strip(),
                })
                st.success("Question added to this session.")
    items = st.session_state[state_key]
    st.subheader("Questionnaire preview")
    if items:
        for index, item in enumerate(items, start=1):
            st.markdown(f"**Q{index}. {item['question']}**")
            st.caption(f"{item['type']} · {'Required' if item['required'] else 'Optional'}")
            if item["options"]:
                st.write("Options: " + " | ".join(item["options"]))
            if item["construct"]:
                st.caption("Construct: " + item["construct"])
            if item["rationale"]:
                st.caption("Rationale: " + item["rationale"])
        export_lines = [
            f"# {study_title or 'Survey questionnaire draft'}",
            f"**Purpose:** {purpose or 'Not supplied'}",
            f"**Target group:** {target_group or 'Not supplied'}",
            f"**Mode:** {mode} · **Estimated time:** {estimated_minutes} minutes",
            f"**Language(s):** {language or 'Not supplied'}",
            f"**Participant information / consent draft:** {consent_note or 'Not supplied'}",
            "", "## Questions",
        ]
        for index, item in enumerate(items, start=1):
            export_lines.extend([
                f"### Q{index}. {item['question']}",
                f"- Response format: {item['type']}",
                f"- Required: {'Yes' if item['required'] else 'No'}",
                f"- Options: {'; '.join(item['options']) if item['options'] else 'Not applicable'}",
                f"- Construct: {item['construct'] or 'Not supplied'}",
                f"- Rationale: {item['rationale'] or 'Not supplied'}", "",
            ])
        draft = "\n".join(export_lines)
        st.download_button("Download questionnaire draft (.md)", data=draft.encode("utf-8"), file_name="neurolens_questionnaire_draft.md", mime="text/markdown", key="sqd_download")
        with st.expander("Remove a question"):
            remove_index = st.selectbox("Question to remove", list(range(len(items))), format_func=lambda i: f"Q{i + 1}: {items[i]['question'][:70]}", key="sqd_remove_index")
            if st.button("Delete selected question", key="sqd_delete"):
                st.session_state[state_key] = [item for i, item in enumerate(items) if i != remove_index]
                st.rerun()
    else:
        st.info("No questions added yet. Add a question above to build the draft.")
    st.subheader("Pre-fieldwork quality checklist")
    st.markdown(
        "- Check every item against the research question and study objectives.\n"
        "- Use neutral, clear wording and avoid double-barrelled or leading questions.\n"
        "- Check response options for balance, completeness and mutual exclusivity where relevant.\n"
        "- Pilot the questionnaire with an appropriate group and document revisions.\n"
        "- Confirm consent, privacy, accessibility, translation and ethics requirements before recruitment.\n"
        "- Use validated instruments where required and follow their licensing/scoring instructions."
    )
    st.caption("Questions and study details are stored in this Streamlit session only; export a copy for durable records.")


def page_research_instrument_scoring_documentation():
    """Document instrument structure and scoring rules without calculating clinical scores."""
    st.title("📐 Research Instrument Scoring & Scale Documentation")
    st.caption("Record scale structure, response anchors, item direction and scoring references.")
    st.warning(
        "This is a documentation aid, not a validated scoring engine. Follow the official "
        "instrument manual, licensing terms and population-specific validation evidence. "
        "Do not use this workspace to diagnose or make clinical decisions."
    )
    state_key = "ayna_instrument_scoring_records"
    if state_key not in st.session_state:
        st.session_state[state_key] = []
    st.subheader("Instrument details")
    instrument = st.text_input("Instrument / scale name", key="isd_name")
    version = st.text_input("Version / language", key="isd_version")
    construct = st.text_input("Construct measured", key="isd_construct")
    population = st.text_input("Validated / intended population", key="isd_population")
    reference = st.text_area("Source, DOI, manual or validation reference", key="isd_reference")
    st.subheader("Add a scale item")
    with st.form("isd_add_item"):
        item_label = st.text_input("Item label / number *")
        item_text = st.text_area("Item wording or short description")
        response_type = st.selectbox("Response format", [
            "Likert scale", "Binary", "Numeric", "Frequency", "Other"
        ])
        min_value = st.number_input("Minimum response value", value=0, step=1)
        max_value = st.number_input("Maximum response value", value=4, step=1)
        anchors = st.text_area("Response anchors / coding (one per line)")
        direction = st.selectbox("Item direction", [
            "Forward scored", "Reverse scored", "Not applicable / unknown"
        ])
        missing_rule = st.text_input("Missing-response rule (from official manual)")
        added = st.form_submit_button("Add scale item")
    if added:
        if not item_label.strip():
            st.error("Enter an item label or number.")
        elif max_value < min_value:
            st.error("Maximum response value must be at least the minimum.")
        elif any(x["label"].casefold() == item_label.strip().casefold()
                 for x in st.session_state[state_key]):
            st.warning("That item label already exists.")
        else:
            st.session_state[state_key].append({
                "label": item_label.strip(), "wording": item_text.strip(),
                "format": response_type, "minimum": int(min_value),
                "maximum": int(max_value),
                "anchors": [x.strip() for x in anchors.splitlines() if x.strip()],
                "direction": direction, "missing_rule": missing_rule.strip(),
            })
            st.success("Scale item documented in this session.")
    records = st.session_state[state_key]
    st.subheader("Instrument item register")
    if records:
        for index, item in enumerate(records, start=1):
            st.markdown(f"**{item['label']} — {item['wording'] or 'No wording supplied'}**")
            st.caption(
                f"{item['format']} · range {item['minimum']}–{item['maximum']} · "
                f"{item['direction']}"
            )
            if item["anchors"]:
                st.write("Anchors: " + " | ".join(item["anchors"]))
            if item["missing_rule"]:
                st.caption("Missing rule: " + item["missing_rule"])
        lines = [
            f"# {instrument or 'Instrument documentation'}",
            f"**Version / language:** {version or 'Not supplied'}",
            f"**Construct:** {construct or 'Not supplied'}",
            f"**Population:** {population or 'Not supplied'}",
            f"**Reference:** {reference or 'Not supplied'}",
            "", "## Item register",
        ]
        for item in records:
            lines.extend([
                f"### {item['label']}",
                f"- Wording: {item['wording'] or 'Not supplied'}",
                f"- Format: {item['format']}",
                f"- Response range: {item['minimum']} to {item['maximum']}",
                f"- Anchors: {'; '.join(item['anchors']) or 'Not supplied'}",
                f"- Direction: {item['direction']}",
                f"- Missing-response rule: {item['missing_rule'] or 'Not supplied'}",
                "",
            ])
        draft = "\n".join(lines)
        st.download_button(
            "Download instrument documentation (.md)",
            data=draft.encode("utf-8"),
            file_name="neurolens_instrument_scoring_documentation.md",
            mime="text/markdown", key="isd_download",
        )
        with st.expander("Remove an item"):
            remove_index = st.selectbox(
                "Item to remove", list(range(len(records))),
                format_func=lambda i: records[i]["label"], key="isd_remove_index",
            )
            if st.button("Delete selected item", key="isd_delete"):
                st.session_state[state_key] = [
                    x for i, x in enumerate(records) if i != remove_index
                ]
                st.rerun()
    else:
        st.info("No scale items documented yet.")
    st.subheader("Scoring documentation checklist")
    st.markdown(
        "- Confirm the exact instrument version and permitted use.\n"
        "- Copy scoring rules from the official manual; do not infer them.\n"
        "- Verify reverse-coded items and missing-data rules independently.\n"
        "- Record subscale composition and score interpretation thresholds with citations.\n"
        "- Check language and population validation before research use."
    )
    st.caption(
        "Documentation is session-only. This module does not calculate participant scores, "
        "validate a scale, or establish clinical cut-offs."
    )




def page_research_data_management_sharing_plan():
    """Create a researcher-authored data management and sharing plan draft."""
    st.title("🗄️ Research Data Management & Sharing Plan")
    st.caption("Plan responsible data collection, storage, access, retention and sharing.")
    st.warning(
        "This is a planning template, not legal advice or ethics approval. Never enter "
        "participant names, contact details, medical records, passwords or raw identifiable "
        "data. Follow institutional policy, applicable law, consent terms and funder rules."
    )
    st.subheader("Study overview")
    title = st.text_input("Study / project title", key="dmp_title")
    lead = st.text_input("Lead researcher / team label", key="dmp_lead")
    summary = st.text_area("Brief description of data to be created", key="dmp_summary")
    data_types = st.multiselect(
        "Data types expected",
        ["Survey responses", "Interview transcripts", "Clinical / health data",
         "Behavioural task data", "Imaging / biosignal data", "Administrative data",
         "Literature / secondary data", "Other"],
        key="dmp_data_types",
    )
    st.subheader("Data lifecycle plan")
    collection = st.text_area("Collection / acquisition method", key="dmp_collection")
    format_plan = st.text_area("File formats, structure and documentation", key="dmp_formats")
    quality = st.text_area("Data quality checks and version control", key="dmp_quality")
    storage = st.text_area("Approved storage location and backup approach", key="dmp_storage")
    access = st.text_area("Who may access the data and under what permissions?", key="dmp_access")
    security = st.text_area("Security controls (encryption, access logs, transfer)", key="dmp_security")
    deid = st.text_area("De-identification / pseudonymisation approach", key="dmp_deid")
    retention = st.text_area("Retention period and secure destruction process", key="dmp_retention")
    sharing = st.text_area("What may be shared, with whom and under what conditions?", key="dmp_sharing")
    repository = st.text_input("Approved repository / controlled-access route (if known)", key="dmp_repository")
    metadata = st.text_area("Metadata, codebook and documentation to accompany shared data", key="dmp_metadata")
    consent = st.text_area("Consent, ethics, legal and data-use restrictions", key="dmp_consent")
    risks = st.text_area("Risks, mitigations and responsible contact / governance route", key="dmp_risks")
    st.subheader("Plan completeness")
    fields = {
        "Study overview": bool(title.strip() and summary.strip()),
        "Data types and collection": bool(data_types and collection.strip()),
        "Formats and quality": bool(format_plan.strip() and quality.strip()),
        "Storage and access": bool(storage.strip() and access.strip()),
        "Security and de-identification": bool(security.strip() and deid.strip()),
        "Retention and destruction": bool(retention.strip()),
        "Sharing conditions": bool(sharing.strip()),
        "Consent and governance": bool(consent.strip()),
    }
    completed = sum(fields.values())
    st.progress(completed / len(fields))
    st.caption(f"{completed} of {len(fields)} core planning areas completed.")
    for label, done in fields.items():
        st.write(("✓ " if done else "○ ") + label)
    sections = [
        ("Project", [("Title", title), ("Lead researcher / team", lead), ("Summary", summary)]),
        ("Data types", [("Expected types", ", ".join(data_types))]),
        ("Collection and quality", [("Collection", collection), ("Formats", format_plan), ("Quality / version control", quality)]),
        ("Storage and access", [("Storage / backups", storage), ("Access permissions", access), ("Security controls", security)]),
        ("Privacy and retention", [("De-identification", deid), ("Retention / destruction", retention)]),
        ("Sharing and documentation", [("Sharing conditions", sharing), ("Repository", repository), ("Metadata", metadata)]),
        ("Governance", [("Consent / ethics / legal restrictions", consent), ("Risks / mitigations", risks)]),
    ]
    lines = ["# " + (title or "Research Data Management & Sharing Plan"), ""]
    for heading, entries in sections:
        lines.extend(["## " + heading, ""])
        for label, value in entries:
            lines.extend([f"**{label}:** {value.strip() or 'Not supplied'}", ""])
    lines.extend([
        "## Review checklist",
        "- Confirm the plan with the institution / data controller and ethics committee.",
        "- Check that consent and approvals permit the proposed data use and sharing.",
        "- Use approved secure storage, least-privilege access and documented backups.",
        "- Remove direct identifiers and assess re-identification risk before sharing.",
        "- Confirm repository requirements, licences, retention and destruction rules.",
        "",
        "This is a researcher-authored draft and requires institutional review.",
    ])
    draft = "\n".join(lines)
    st.download_button(
        "Download data management plan (.md)",
        data=draft.encode("utf-8"),
        file_name="neurolens_research_data_management_plan.md",
        mime="text/markdown", key="dmp_download",
    )
    st.caption("Plan fields are held in the current Streamlit session; download a copy for durable records.")




def page_research_participant_recruitment_workspace():
    """Plan participant eligibility and recruitment without collecting identities."""
    st.title("👥 Research Participant Recruitment & Eligibility Workspace")
    st.caption("Draft inclusion/exclusion criteria, recruitment routes and screening procedures.")
    st.warning(
        "Planning aid only; it does not recruit, screen or enrol participants and is not "
        "ethics approval. Do not enter names, contact details, medical record numbers or "
        "other identifiable participant information. Obtain required approvals before recruitment."
    )
    st.subheader("Study overview")
    study = st.text_input("Study / protocol title", key="prw_study")
    question = st.text_area("Research question and participant-related objective", key="prw_question")
    design = st.selectbox("Study design", [
        "Cross-sectional", "Case-control", "Cohort", "Randomised trial",
        "Qualitative", "Mixed methods", "Other / undecided"
    ], key="prw_design")
    setting = st.text_input("Study setting / broad location", key="prw_setting")
    population = st.text_area("Target population (broad description only)", key="prw_population")
    st.subheader("Eligibility criteria")
    inclusion_text = st.text_area("Inclusion criteria (one criterion per line)", key="prw_inclusion")
    exclusion_text = st.text_area("Exclusion criteria (one criterion per line)", key="prw_exclusion")
    age_min = st.number_input("Minimum age (years)", min_value=0, max_value=120, value=18, key="prw_age_min")
    age_max = st.number_input("Maximum age (years)", min_value=0, max_value=120, value=65, key="prw_age_max")
    language = st.text_input("Language / communication requirements", key="prw_language")
    safeguards = st.text_area("Safeguards for vulnerable groups / equitable access", key="prw_safeguards")
    st.subheader("Recruitment and screening plan")
    source = st.text_area("Recruitment sources / channels", key="prw_sources")
    approach = st.text_area("How potential participants will be approached", key="prw_approach")
    sampling = st.selectbox("Sampling approach", [
        "Convenience", "Purposive", "Random / probability", "Consecutive",
        "Snowball", "Other / undecided"
    ], key="prw_sampling")
    target_n = st.number_input("Target sample size (planned)", min_value=0, max_value=1000000, value=0, key="prw_target_n")
    rationale = st.text_area("Sample size rationale / source", key="prw_sample_rationale")
    screening = st.text_area("Screening steps and who is authorised to conduct them", key="prw_screening")
    consent = st.text_area("Consent process, capacity and withdrawal arrangements", key="prw_consent")
    compensation = st.text_area("Reimbursement / compensation and safeguards against undue influence", key="prw_compensation")
    privacy = st.text_area("Privacy, confidentiality and secure handling of screening information", key="prw_privacy")
    referral = st.text_area("Support / referral pathway if distress or risk is identified", key="prw_referral")
    st.subheader("Recruitment readiness checklist")
    checks = {
        "Eligibility criteria are objective and justified": bool(inclusion_text.strip() and exclusion_text.strip()),
        "Age range is logically valid": age_min <= age_max,
        "Recruitment channels and approach are defined": bool(source.strip() and approach.strip()),
        "Sample size has a rationale": bool(target_n > 0 and rationale.strip()),
        "Screening roles and steps are defined": bool(screening.strip()),
        "Consent and withdrawal are addressed": bool(consent.strip()),
        "Privacy safeguards are documented": bool(privacy.strip()),
        "Support / referral route is considered": bool(referral.strip()),
    }
    complete = sum(checks.values())
    st.progress(complete / len(checks))
    st.caption(f"{complete} of {len(checks)} planning checks completed.")
    for label, done in checks.items():
        st.write(("✓ " if done else "○ ") + label)
    lines = [
        f"# {study or 'Participant recruitment and eligibility plan'}", "",
        f"**Research question:** {question or 'Not supplied'}",
        f"**Design:** {design}", f"**Setting:** {setting or 'Not supplied'}",
        f"**Target population:** {population or 'Not supplied'}",
        "", "## Eligibility", "",
        f"**Inclusion criteria:**\n{inclusion_text or 'Not supplied'}",
        f"**Exclusion criteria:**\n{exclusion_text or 'Not supplied'}",
        f"**Age range:** {age_min}–{age_max}",
        f"**Language / communication:** {language or 'Not supplied'}",
        f"**Equity and vulnerable-group safeguards:** {safeguards or 'Not supplied'}",
        "", "## Recruitment and screening", "",
        f"**Recruitment sources:** {source or 'Not supplied'}",
        f"**Approach:** {approach or 'Not supplied'}",
        f"**Sampling:** {sampling}", f"**Target sample size:** {target_n}",
        f"**Sample size rationale:** {rationale or 'Not supplied'}",
        f"**Screening:** {screening or 'Not supplied'}",
        f"**Consent / withdrawal:** {consent or 'Not supplied'}",
        f"**Compensation:** {compensation or 'Not supplied'}",
        f"**Privacy:** {privacy or 'Not supplied'}",
        f"**Support / referral:** {referral or 'Not supplied'}",
        "", "## Before recruitment",
        "- Obtain institutional / ethics approvals and site permissions.",
        "- Verify that recruitment materials and consent documents match approved versions.",
        "- Train authorised staff and use a consistent screening procedure.",
        "- Keep screening records in approved secure systems, separate from analysis data.",
        "- Monitor equitable access, safety and voluntary participation.",
        "",
        "This is a planning draft; it does not authorise participant recruitment.",
    ]
    draft = "\n".join(lines)
    st.download_button(
        "Download recruitment and eligibility plan (.md)",
        data=draft.encode("utf-8"),
        file_name="neurolens_participant_recruitment_plan.md",
        mime="text/markdown", key="prw_download",
    )
    st.caption("Plan fields are session-only. Do not use this page to record participant identities.")




def page_research_participant_information_consent_builder():
    """Draft participant information and consent content for institutional review."""
    st.title("📄 Research Participant Information & Consent Builder")
    st.caption("Prepare a clear participant-facing information sheet and consent checklist.")
    st.warning(
        "Template only: it is not an approved consent form or legal advice. Adapt it to "
        "the study, local language, participant group and institutional requirements, then "
        "obtain ethics review before use. Do not enter participant names or signatures here."
    )
    st.subheader("Study and researcher information")
    study = st.text_input("Study title", key="pic_study")
    researcher = st.text_input("Researcher / study team contact label", key="pic_researcher")
    institution = st.text_input("Institution / organisation", key="pic_institution")
    supervisor = st.text_input("Supervisor / independent contact (if applicable)", key="pic_supervisor")
    purpose = st.text_area("Why is this research being done?", key="pic_purpose")
    invitation = st.text_area("Why has the person been invited?", key="pic_invitation")
    procedures = st.text_area("What will participation involve?", key="pic_procedures")
    duration = st.text_input("Expected time and number of visits", key="pic_duration")
    voluntary = st.text_area("Voluntary participation and withdrawal", key="pic_voluntary")
    risks = st.text_area("Foreseeable risks, discomfort or distress", key="pic_risks")
    benefits = st.text_area("Potential benefits (avoid promising direct benefit)", key="pic_benefits")
    alternatives = st.text_area("Alternatives to participation (if relevant)", key="pic_alternatives")
    costs = st.text_area("Costs, reimbursement or compensation", key="pic_costs")
    privacy = st.text_area("Confidentiality, data use, storage and retention", key="pic_privacy")
    sharing = st.text_area("Data sharing, future use and limits to confidentiality", key="pic_sharing")
    results = st.text_area("Whether and how study results may be shared", key="pic_results")
    contacts = st.text_area("Questions, complaints or participant support contact route", key="pic_contacts")
    language = st.text_input("Document language / translation plan", key="pic_language")
    audience = st.selectbox("Intended participant group", [
        "Adults", "Adolescents / minors", "Caregivers / legally authorised representatives",
        "Mixed / other"
    ], key="pic_audience")
    st.subheader("Consent statements")
    statements = [
        "I have read or had explained the participant information.",
        "I had the opportunity to ask questions.",
        "I understand participation is voluntary and I may withdraw as described.",
        "I understand how my information will be used and protected.",
        "I understand any limits to confidentiality and data sharing.",
        "I agree to take part in this study.",
    ]
    selected = []
    for index, statement in enumerate(statements):
        if st.checkbox(statement, key=f"pic_consent_{index}"):
            selected.append(statement)
    additional = st.text_area("Optional separate consent (audio, images, future data use)", key="pic_additional")
    st.subheader("Document readiness checklist")
    checks = {
        "Study purpose and invitation are explained": bool(study.strip() and purpose.strip() and invitation.strip()),
        "Procedures and time are clear": bool(procedures.strip() and duration.strip()),
        "Voluntary participation and withdrawal are covered": bool(voluntary.strip()),
        "Risks and benefits are described": bool(risks.strip() and benefits.strip()),
        "Privacy and data use are explained": bool(privacy.strip() and sharing.strip()),
        "Contacts and language are specified": bool(contacts.strip() and language.strip()),
        "Appropriate review and approval route identified": bool(institution.strip() and researcher.strip()),
    }
    done = sum(checks.values())
    st.progress(done / len(checks))
    st.caption(f"{done} of {len(checks)} document readiness checks completed.")
    for label, passed in checks.items():
        st.write(("✓ " if passed else "○ ") + label)
    sections = [
        ("Study information", [("Study title", study), ("Institution", institution),
         ("Researcher", researcher), ("Supervisor / independent contact", supervisor),
         ("Purpose", purpose), ("Invitation", invitation)]),
        ("Participation", [("Procedures", procedures), ("Time / visits", duration),
         ("Voluntary participation / withdrawal", voluntary)]),
        ("Risks and benefits", [("Risks / discomfort", risks), ("Potential benefits", benefits),
         ("Alternatives", alternatives), ("Costs / reimbursement", costs)]),
        ("Privacy and results", [("Confidentiality / storage / retention", privacy),
         ("Sharing / future use", sharing), ("Results", results)]),
        ("Contacts and accessibility", [("Questions / complaints / support", contacts),
         ("Language / translation", language), ("Participant group", audience)]),
    ]
    lines = [f"# Participant Information Sheet: {study or 'Study title'}", ""]
    for heading, fields in sections:
        lines.extend([f"## {heading}", ""])
        for label, value in fields:
            lines.extend([f"**{label}:** {value.strip() or 'To be completed'}", ""])
    lines.extend(["## Consent checklist", ""])
    lines.extend([f"- [ ] {item}" for item in statements])
    lines.extend(["", f"**Separate optional consent:** {additional or 'Not supplied'}", "",
                  "## Review note",
                  "This draft must be checked for comprehension, accessibility, translation, "
                  "local requirements and ethics approval before participant use."])
    draft = "\n".join(lines)
    st.download_button(
        "Download participant information and consent draft (.md)",
        data=draft.encode("utf-8"),
        file_name="neurolens_participant_information_consent_draft.md",
        mime="text/markdown", key="pic_download",
    )
    st.caption(
        "The document is a draft only. Do not collect consent signatures in this workspace; "
        "use the approved institutional process."
    )




def page_research_participant_followup_retention_planner():
    """Create a privacy-conscious, session-only participant follow-up plan."""
    st.title("📆 Research Participant Follow-up & Retention Planner")
    st.caption("Plan study contacts and visits without storing participant identities.")
    st.warning(
        "Use a coded study ID only. Do not enter names, phone numbers, email addresses, "
        "addresses or other identifying details. This is a planning aid: it does not send "
        "reminders, contact participants or replace an approved study protocol."
    )
    st.subheader("Study follow-up settings")
    study = st.text_input("Study title", key="pfr_study")
    cadence = st.text_area(
        "Planned follow-up schedule (for example, baseline, week 2, month 3)",
        key="pfr_cadence"
    )
    contact_mode = st.selectbox(
        "Approved contact mode",
        ["In-person visit", "Telephone", "Email", "Secure study platform", "Other / protocol-defined"],
        key="pfr_contact_mode"
    )
    responsible = st.text_input(
        "Responsible team role (not a person's private contact details)",
        key="pfr_responsible"
    )
    st.subheader("Add a coded follow-up record")
    with st.form("pfr_add_form"):
        code = st.text_input("Participant study code *")
        visit = st.text_input("Visit / follow-up point *")
        due = st.date_input("Planned date", value=date.today())
        status = st.selectbox(
            "Follow-up status",
            ["Planned", "Contact attempted", "Completed", "Rescheduled", "Unable to contact",
             "Participant withdrew", "Not applicable"]
        )
        outcome = st.text_area("Brief non-identifying outcome / next action")
        submitted = st.form_submit_button("Add follow-up record")
    if submitted:
        if not code.strip() or not visit.strip():
            st.error("Enter a coded study ID and visit label.")
        elif len(code.strip()) > 40:
            st.error("Study code must be 40 characters or fewer.")
        else:
            records = st.session_state.setdefault("pfr_records", [])
            records.append({
                "Study code": code.strip(),
                "Visit": visit.strip(),
                "Planned date": due.isoformat(),
                "Status": status,
                "Outcome / next action": outcome.strip(),
            })
            st.success("Follow-up record added to this session.")
    records = st.session_state.get("pfr_records", [])
    st.subheader("Follow-up tracker")
    if records:
        frame = pd.DataFrame(records)
        st.dataframe(frame, use_container_width=True, hide_index=True)
        completed = sum(item["Status"] == "Completed" for item in records)
        withdrawn = sum(item["Status"] == "Participant withdrew" for item in records)
        st.metric("Completed follow-ups", completed)
        st.metric("Recorded withdrawals", withdrawn)
        st.download_button(
            "Download follow-up tracker (.csv)",
            data=frame.to_csv(index=False).encode("utf-8"),
            file_name="neurolens_participant_followup_tracker.csv",
            mime="text/csv",
            key="pfr_download",
        )
        if st.button("Clear session follow-up records", key="pfr_clear"):
            st.session_state["pfr_records"] = []
            st.rerun()
    else:
        st.info("No follow-up records have been added in this session.")
    st.subheader("Retention and participant-care checklist")
    checks = [
        "Contact schedule matches the approved protocol",
        "Preferred contact mode and contact windows were agreed during consent",
        "Reminder wording is neutral and does not disclose sensitive study details",
        "Missed-visit and rescheduling procedures are defined",
        "Withdrawal is respected without pressure or repeated unwanted contact",
        "Distress, safeguarding and referral pathways are available where relevant",
        "Access to the coded participant key is restricted to authorised staff",
        "Retention reporting uses aggregate, non-identifying data",
    ]
    selected = [st.checkbox(item, key=f"pfr_check_{i}") for i, item in enumerate(checks)]
    ready = sum(selected)
    st.progress(ready / len(checks))
    st.caption(f"{ready} of {len(checks)} retention safeguards reviewed.")
    plan = f"""# Participant Follow-up & Retention Plan

## Study
{study.strip() or "To be completed"}

## Planned schedule
{cadence.strip() or "To be completed"}

## Approved contact mode
{contact_mode}

## Responsible team role
{responsible.strip() or "To be completed"}

## Retention and participant-care checklist
""" + "\n".join(f"- [{'x' if value else ' '}] {item}" for item, value in zip(checks, selected))
    st.download_button(
        "Download follow-up and retention plan (.md)",
        data=plan.encode("utf-8"),
        file_name="neurolens_participant_followup_retention_plan.md",
        mime="text/markdown",
        key="pfr_plan_download",
    )
    st.caption(
        "Tracker entries and checklist selections are session-only. They are not a secure "
        "participant database, automated reminder system, or validated retention analysis."
    )



def page_research_adverse_event_safety_monitoring():
    """Record non-identifying safety event notes for protocol-led review."""
    st.title("🛡️ Research Adverse Events & Safety Monitoring Workspace")
    st.caption("Organise coded safety-event records and reporting follow-up.")
    st.error(
        "This workspace is not an emergency service or clinical decision tool. "
        "For an immediate danger or urgent medical concern, follow the study's emergency "
        "procedure and contact qualified local emergency/clinical services now."
    )
    st.warning(
        "Enter coded study IDs only. Never enter names, contact details, medical record "
        "numbers or other identifying information. Follow the approved protocol and "
        "institutional reporting timelines; do not use this session-only tool as the official "
        "safety reporting system."
    )
    st.subheader("Study safety oversight")
    study = st.text_input("Study title", key="aesm_study")
    protocol = st.text_input("Protocol / version reference", key="aesm_protocol")
    safety_contact_role = st.text_input(
        "Safety escalation contact role (no personal details)",
        key="aesm_contact_role"
    )
    st.subheader("Add a coded event record")
    with st.form("aesm_event_form"):
        code = st.text_input("Participant study code *")
        event_date = st.date_input("Event date", value=date.today())
        event_type = st.selectbox(
            "Event category",
            ["Adverse event", "Serious adverse event (reported classification)",
             "Protocol deviation with safety implications", "Other safety concern"]
        )
        description = st.text_area(
            "Non-identifying event description *",
            help="Describe facts only. Do not include names or identifying details."
        )
        seriousness = st.selectbox(
            "Seriousness assessment status",
            ["Not yet assessed", "Not classified as serious by authorised reviewer",
             "Classified as serious by authorised reviewer"]
        )
        expectedness = st.selectbox(
            "Expectedness review status",
            ["Not yet assessed", "Expected per reference information",
             "Unexpected per reference information", "Not applicable / pending"]
        )
        relatedness = st.selectbox(
            "Study relationship assessment",
            ["Not yet assessed", "Unrelated", "Unlikely", "Possible", "Probable",
             "Related", "Unable to determine"]
        )
        action = st.text_area("Action taken / immediate safeguards (non-identifying)")
        reporting = st.selectbox(
            "Reporting status",
            ["Not yet reviewed", "Escalated according to protocol",
             "Submitted to required oversight body", "Follow-up pending", "Closed by authorised reviewer"]
        )
        submitted = st.form_submit_button("Add safety event record")
    if submitted:
        if not code.strip() or not description.strip():
            st.error("A coded study ID and factual event description are required.")
        elif len(code.strip()) > 40:
            st.error("Study code must be 40 characters or fewer.")
        else:
            records = st.session_state.setdefault("aesm_events", [])
            records.append({
                "Study code": code.strip(),
                "Event date": event_date.isoformat(),
                "Category": event_type,
                "Description": description.strip(),
                "Seriousness status": seriousness,
                "Expectedness status": expectedness,
                "Relatedness status": relatedness,
                "Action taken": action.strip(),
                "Reporting status": reporting,
            })
            st.success("Coded safety event added to this session.")
    records = st.session_state.get("aesm_events", [])
    st.subheader("Safety event register")
    if records:
        frame = pd.DataFrame(records)
        st.dataframe(frame, use_container_width=True, hide_index=True)
        st.metric("Events recorded", len(records))
        st.metric(
            "Awaiting review / follow-up",
            sum(item["Reporting status"] in ["Not yet reviewed", "Follow-up pending"] for item in records)
        )
        st.download_button(
            "Download safety event register (.csv)",
            data=frame.to_csv(index=False).encode("utf-8"),
            file_name="neurolens_safety_event_register.csv",
            mime="text/csv",
            key="aesm_csv_download",
        )
        if st.button("Clear session safety records", key="aesm_clear"):
            st.session_state["aesm_events"] = []
            st.rerun()
    else:
        st.info("No safety events have been entered in this session.")
    st.subheader("Safety reporting readiness checklist")
    checklist = [
        "The event is documented using factual, non-identifying information",
        "The approved protocol's seriousness criteria were reviewed by an authorised person",
        "Expectedness and relatedness were assessed by an authorised reviewer where required",
        "Immediate participant-care and safeguarding actions followed the protocol",
        "Required investigator, ethics committee and sponsor notifications were checked",
        "Reporting deadlines and evidence of submission are recorded in the official system",
        "Follow-up information and outcome are tracked without unnecessary identifiers",
        "Confidential records are stored only in an approved access-controlled system",
    ]
    checked = [st.checkbox(item, key=f"aesm_check_{i}") for i, item in enumerate(checklist)]
    complete = sum(checked)
    st.progress(complete / len(checklist))
    st.caption(f"{complete} of {len(checklist)} reporting safeguards reviewed.")
    plan = f"""# Research Safety Monitoring Notes

## Study
{study.strip() or "To be completed"}

## Protocol / version
{protocol.strip() or "To be completed"}

## Safety escalation contact role
{safety_contact_role.strip() or "To be completed"}

## Reporting readiness checklist
""" + "\n".join(f"- [{'x' if value else ' '}] {item}" for item, value in zip(checklist, checked))
    st.download_button(
        "Download safety monitoring checklist (.md)",
        data=plan.encode("utf-8"),
        file_name="neurolens_safety_monitoring_checklist.md",
        mime="text/markdown",
        key="aesm_plan_download",
    )
    st.caption(
        "Records and checklist selections are session-only. This tool does not determine "
        "causality, seriousness or expectedness, notify oversight bodies, or replace formal "
        "pharmacovigilance / institutional safety procedures."
    )


def page_research_monitoring_evaluation_dashboard():
    """Track study milestones and non-identifying monitoring indicators."""
    st.title("📊 Research Monitoring, Evaluation & Study Progress Dashboard")
    st.caption("Track milestones, indicators, implementation risks and evaluation notes.")
    st.warning(
        "This is a session-only planning and monitoring workspace. Use coded project "
        "labels only; do not enter participant identifiers or confidential records. "
        "It does not verify study quality, calculate validated impact, or replace sponsor, "
        "institutional or ethics oversight."
    )
    study = st.text_input("Study / project title", key="rme_study")
    objective = st.text_area("Overall objective", key="rme_objective")
    review_date = st.date_input("Monitoring review date", value=date.today(), key="rme_review_date")

    st.subheader("Add a study milestone")
    with st.form("rme_milestone_form"):
        milestone = st.text_input("Milestone / deliverable *")
        owner = st.text_input("Responsible role or coded team label")
        due_date = st.date_input("Target date", value=date.today())
        status = st.selectbox(
            "Milestone status",
            ["Not started", "In progress", "Completed", "Delayed", "On hold", "Cancelled"]
        )
        evidence = st.text_area("Evidence / progress note (non-confidential)")
        milestone_submit = st.form_submit_button("Add milestone")
    if milestone_submit:
        if not milestone.strip():
            st.error("Enter a milestone name.")
        elif len(milestone.strip()) > 160:
            st.error("Milestone name must be 160 characters or fewer.")
        else:
            items = st.session_state.setdefault("rme_milestones", [])
            items.append({
                "Milestone": milestone.strip(),
                "Owner role": owner.strip(),
                "Target date": due_date.isoformat(),
                "Status": status,
                "Evidence / progress note": evidence.strip(),
            })
            st.success("Milestone added to this session.")

    milestones = st.session_state.get("rme_milestones", [])
    st.subheader("Milestone overview")
    if milestones:
        frame = pd.DataFrame(milestones)
        completed = sum(item["Status"] == "Completed" for item in milestones)
        delayed = sum(
            item["Status"] != "Completed" and item["Status"] != "Cancelled"
            and date.fromisoformat(item["Target date"]) < review_date
            for item in milestones
        )
        st.metric("Milestones", len(milestones))
        st.metric("Completed", completed)
        st.metric("Potentially overdue", delayed)
        st.progress(completed / len(milestones))
        st.caption(f"{completed} of {len(milestones)} active records marked completed.")
        st.dataframe(frame, use_container_width=True, hide_index=True)
        st.download_button(
            "Download milestone tracker (.csv)",
            data=frame.to_csv(index=False).encode("utf-8"),
            file_name="neurolens_study_milestones.csv",
            mime="text/csv",
            key="rme_milestone_csv",
        )
        if st.button("Clear session milestones", key="rme_clear_milestones"):
            st.session_state["rme_milestones"] = []
            st.rerun()
    else:
        st.info("No milestones recorded yet.")

    st.subheader("Monitoring indicators")
    with st.form("rme_indicator_form"):
        indicator = st.text_input("Indicator name *")
        definition = st.text_area("Operational definition / what is measured")
        target = st.text_input("Target or expected value")
        observed = st.text_input("Observed value / current status")
        source = st.text_input("Data source / verification method")
        indicator_submit = st.form_submit_button("Add monitoring indicator")
    if indicator_submit:
        if not indicator.strip():
            st.error("Enter an indicator name.")
        else:
            indicators = st.session_state.setdefault("rme_indicators", [])
            indicators.append({
                "Indicator": indicator.strip(),
                "Definition": definition.strip(),
                "Target": target.strip(),
                "Observed value": observed.strip(),
                "Verification source": source.strip(),
            })
            st.success("Monitoring indicator added to this session.")
    indicators = st.session_state.get("rme_indicators", [])
    if indicators:
        indicator_frame = pd.DataFrame(indicators)
        st.dataframe(indicator_frame, use_container_width=True, hide_index=True)
        st.download_button(
            "Download indicator register (.csv)",
            data=indicator_frame.to_csv(index=False).encode("utf-8"),
            file_name="neurolens_monitoring_indicators.csv",
            mime="text/csv",
            key="rme_indicator_csv",
        )
        if st.button("Clear session indicators", key="rme_clear_indicators"):
            st.session_state["rme_indicators"] = []
            st.rerun()
    else:
        st.info("No monitoring indicators recorded yet.")

    st.subheader("Evaluation and review notes")
    findings = st.text_area("What is progressing well?", key="rme_findings")
    barriers = st.text_area("Delays, barriers or unintended issues", key="rme_barriers")
    actions = st.text_area("Corrective actions, owner roles and target dates", key="rme_actions")
    learning = st.text_area("Lessons learned / next review priorities", key="rme_learning")
    milestone_lines = "\n".join(
        f"- {item['Milestone']}: {item['Status']} (target {item['Target date']})"
        for item in milestones
    ) or "- No milestones recorded"
    indicator_lines = "\n".join(
        f"- {item['Indicator']}: target {item['Target'] or 'not set'}; "
        f"observed {item['Observed value'] or 'not entered'}"
        for item in indicators
    ) or "- No indicators recorded"
    report = f"""# Study Monitoring & Evaluation Review

## Study / project
{study.strip() or "To be completed"}

## Overall objective
{objective.strip() or "To be completed"}

## Review date
{review_date.isoformat()}

## Milestones
{milestone_lines}

## Monitoring indicators
{indicator_lines}

## Review notes
### Progress and positive findings
{findings.strip() or "Not entered"}

### Barriers and unintended issues
{barriers.strip() or "Not entered"}

### Corrective actions
{actions.strip() or "Not entered"}

### Lessons and next review priorities
{learning.strip() or "Not entered"}

---
Session-only working document. Verify all values against source records and the approved study plan.
"""
    st.download_button(
        "Download monitoring & evaluation review (.md)",
        data=report.encode("utf-8"),
        file_name="neurolens_monitoring_evaluation_review.md",
        mime="text/markdown",
        key="rme_report_download",
    )
    st.caption(
        "Overdue status is a simple date comparison, not a risk judgement. "
        "Indicators and review notes are user-entered and require source verification."
    )


def page_research_dissemination_knowledge_translation_planner():
    """Plan responsible dissemination and knowledge translation of research."""
    st.title("📣 Research Dissemination & Knowledge Translation Planner")
    st.caption("Plan how verified findings will reach research, practice and public audiences.")
    st.warning(
        "This is a planning workspace, not a publication, media or policy approval system. "
        "Share only verified findings consistent with ethics approval, consent, data-use "
        "agreements and institutional requirements. Do not enter confidential information."
    )
    study = st.text_input("Study / project title", key="rdkt_study")
    findings = st.text_area(
        "Key verified finding or message",
        help="Use cautious wording and distinguish evidence from interpretation.",
        key="rdkt_finding",
    )
    evidence_limitations = st.text_area(
        "Evidence limitations / uncertainty to communicate", key="rdkt_limitations"
    )
    st.subheader("Audience and dissemination activity")
    with st.form("rdkt_activity_form"):
        audience = st.selectbox(
            "Target audience",
            ["Researchers / academics", "Healthcare professionals",
             "Participants / community", "Policy makers", "Students / educators",
             "General public", "Funders / institutional partners", "Other"]
        )
        channel = st.selectbox(
            "Output / channel",
            ["Journal article", "Conference presentation / poster",
             "Policy brief", "Community meeting / workshop",
             "Public explainer / infographic", "Webinar / podcast",
             "Institutional report", "Educational resource", "Other"]
        )
        purpose = st.text_area("Purpose and intended audience action")
        owner = st.text_input("Responsible role / coded team label")
        target_date = st.date_input("Planned release / activity date", value=date.today())
        status = st.selectbox(
            "Activity status",
            ["Idea", "In preparation", "Under review / approval",
             "Approved for release", "Published / delivered", "Postponed", "Cancelled"]
        )
        accessibility = st.text_area(
            "Accessibility, language and inclusion plan",
            help="Consider plain language, translation, captions and accessible formats."
        )
        activity_submit = st.form_submit_button("Add dissemination activity")
    if activity_submit:
        if not purpose.strip():
            st.error("Add the purpose of this activity.")
        else:
            activities = st.session_state.setdefault("rdkt_activities", [])
            activities.append({
                "Audience": audience,
                "Output / channel": channel,
                "Purpose": purpose.strip(),
                "Owner role": owner.strip(),
                "Planned date": target_date.isoformat(),
                "Status": status,
                "Accessibility plan": accessibility.strip(),
            })
            st.success("Dissemination activity added to this session.")

    activities = st.session_state.get("rdkt_activities", [])
    st.subheader("Dissemination plan")
    if activities:
        frame = pd.DataFrame(activities)
        st.metric("Planned activities", len(activities))
        st.metric(
            "Delivered",
            sum(item["Status"] == "Published / delivered" for item in activities)
        )
        st.dataframe(frame, use_container_width=True, hide_index=True)
        st.download_button(
            "Download dissemination activity register (.csv)",
            data=frame.to_csv(index=False).encode("utf-8"),
            file_name="neurolens_dissemination_activities.csv",
            mime="text/csv",
            key="rdkt_activity_csv",
        )
        if st.button("Clear session dissemination activities", key="rdkt_clear"):
            st.session_state["rdkt_activities"] = []
            st.rerun()
    else:
        st.info("No dissemination activities have been added yet.")

    st.subheader("Responsible communication safeguards")
    safeguards = [
        "All reported findings have been checked against the final analysis and source records",
        "Limitations, uncertainty and alternative explanations are stated clearly",
        "No causal claim is made from correlational or otherwise non-causal evidence",
        "Participant privacy, consent and approved data-sharing restrictions are respected",
        "Authorship, acknowledgements, funder disclosures and conflicts are reviewed",
        "Institutional, ethics, sponsor and communications approvals are obtained where required",
        "Plain-language and accessible formats are considered for the intended audience",
        "Community or participant feedback routes are appropriate and non-coercive",
    ]
    checked = [st.checkbox(item, key=f"rdkt_safeguard_{i}") for i, item in enumerate(safeguards)]
    st.progress(sum(checked) / len(safeguards))
    st.caption(f"{sum(checked)} of {len(safeguards)} communication safeguards reviewed.")

    st.subheader("Feedback and evaluation")
    feedback_method = st.text_area("How will audience feedback be gathered?")
    success_measure = st.text_area("How will reach, understanding or use be evaluated?")
    follow_up = st.text_area("Follow-up actions / learning")
    activity_lines = "\n".join(
        f"- {item['Audience']} | {item['Output / channel']} | "
        f"{item['Planned date']} | {item['Status']}"
        for item in activities
    ) or "- No activities recorded"
    report = f"""# Research Dissemination & Knowledge Translation Plan

## Study / project
{study.strip() or "To be completed"}

## Key verified finding / message
{findings.strip() or "To be completed"}

## Limitations and uncertainty
{evidence_limitations.strip() or "To be completed"}

## Planned activities
{activity_lines}

## Responsible communication safeguards
""" + "\n".join(
        f"- [{'x' if value else ' '}] {item}"
        for item, value in zip(safeguards, checked)
    ) + f"""

## Feedback and evaluation
### Feedback method
{feedback_method.strip() or "To be completed"}

### Measures of reach, understanding or use
{success_measure.strip() or "To be completed"}

### Follow-up actions
{follow_up.strip() or "To be completed"}

---
Planning draft only. Confirm all approvals and evidence before public release.
"""
    st.download_button(
        "Download dissemination & knowledge translation plan (.md)",
        data=report.encode("utf-8"),
        file_name="neurolens_dissemination_knowledge_translation_plan.md",
        mime="text/markdown",
        key="rdkt_plan_download",
    )
    st.caption(
        "This workspace does not publish content, contact audiences, measure real-world impact "
        "or grant institutional / ethics approval. All activity records are session-only."
    )


def page_research_grant_funding_proposal_builder():
    """Prepare a structured research funding proposal and budget draft."""
    st.title("💡 Research Grant & Funding Proposal Builder")
    st.caption("Organise a funding concept, work packages, impact pathway and draft budget.")
    st.warning(
        "This workspace creates an editable planning draft only. It does not identify "
        "open grants, assess eligibility, guarantee funding, validate costs or submit "
        "applications. Check each funder's current guidance, institutional rules and "
        "currency requirements before submission."
    )
    st.subheader("Funding opportunity")
    project = st.text_input("Project / proposal title", key="rgfp_project")
    funder = st.text_input("Funder / scheme name", key="rgfp_funder")
    call_reference = st.text_input("Call reference / URL", key="rgfp_call")
    deadline = st.date_input("Application deadline", value=date.today(), key="rgfp_deadline")
    currency = st.text_input("Budget currency (e.g. PKR, USD, EUR)", value="PKR", key="rgfp_currency")

    st.subheader("Scientific case and impact")
    summary = st.text_area("Plain-language project summary", key="rgfp_summary")
    need = st.text_area("Problem, evidence gap and importance", key="rgfp_need")
    aims = st.text_area("Research question, aims and objectives", key="rgfp_aims")
    methods = st.text_area("Study design and methods overview", key="rgfp_methods")
    impact = st.text_area("Expected outputs, outcomes and potential impact", key="rgfp_impact")
    team = st.text_area("Team expertise, roles and relevant experience", key="rgfp_team")
    ethics = st.text_area("Ethics, safeguarding, data governance and approvals plan", key="rgfp_ethics")

    st.subheader("Work packages and milestones")
    with st.form("rgfp_workpackage_form"):
        wp_title = st.text_input("Work package / activity *")
        wp_lead = st.text_input("Lead role / coded team label")
        wp_start = st.date_input("Planned start", value=date.today())
        wp_end = st.date_input("Planned end", value=date.today())
        wp_output = st.text_area("Deliverable / success measure")
        wp_submit = st.form_submit_button("Add work package")
    if wp_submit:
        if not wp_title.strip():
            st.error("Enter a work package name.")
        elif wp_end < wp_start:
            st.error("Planned end date cannot be earlier than start date.")
        else:
            work = st.session_state.setdefault("rgfp_workpackages", [])
            work.append({
                "Work package": wp_title.strip(),
                "Lead role": wp_lead.strip(),
                "Start": wp_start.isoformat(),
                "End": wp_end.isoformat(),
                "Deliverable": wp_output.strip(),
            })
            st.success("Work package added to this session.")
    work = st.session_state.get("rgfp_workpackages", [])
    if work:
        work_frame = pd.DataFrame(work)
        st.dataframe(work_frame, use_container_width=True, hide_index=True)
        st.download_button(
            "Download work package schedule (.csv)",
            data=work_frame.to_csv(index=False).encode("utf-8"),
            file_name="neurolens_grant_work_packages.csv",
            mime="text/csv",
            key="rgfp_work_csv",
        )
        if st.button("Clear session work packages", key="rgfp_clear_work"):
            st.session_state["rgfp_workpackages"] = []
            st.rerun()
    else:
        st.info("No work packages added yet.")

    st.subheader("Budget Intelligence & Cost Justification")
    st.caption("Use one currency for every line. NeuroLens does not convert currencies or verify market prices; confirm eligible cost categories and rates with the funder and your institution.")
    currency_code = currency.strip().upper()
    if currency_code and (len(currency_code) < 3 or len(currency_code) > 12 or not currency_code.isalnum()):
        st.warning("Use a clear currency code or label such as PKR, USD or EUR.")
    with st.form("rgfp_budget_form"):
        category = st.selectbox(
            "Budget category",
            ["Personnel", "Equipment", "Software / computing", "Travel",
             "Participant reimbursement", "Training", "Data collection",
             "Dissemination", "Indirect / institutional costs", "Other"]
        )
        item_name = st.text_input("Cost item and justification *", max_chars=240)
        quantity = st.number_input("Quantity / units / months", min_value=0.0, value=1.0, step=1.0)
        unit_cost = st.number_input("Cost per unit", min_value=0.0, value=0.0, step=100.0)
        budget_submit = st.form_submit_button("Add justified budget line")
    if budget_submit:
        if not item_name.strip():
            st.error("Enter the cost item and why it is needed.")
        elif quantity <= 0:
            st.error("Quantity must be greater than zero.")
        elif not currency_code:
            st.error("Enter the budget currency before adding costs.")
        else:
            budget = st.session_state.setdefault("rgfp_budget", [])
            budget.append({
                "Category": category,
                "Cost item / justification": item_name.strip(),
                "Quantity": float(quantity),
                "Unit cost": float(unit_cost),
                "Line total": float(quantity) * float(unit_cost),
            })
            st.success("Budget line added to this session.")
    budget = st.session_state.get("rgfp_budget", [])
    direct_total = sum(float(item["Line total"]) for item in budget)
    st.markdown("**Indirect costs and funder ceiling**")
    overhead_cols = st.columns(2)
    overhead_rate = overhead_cols[0].number_input(
        "Indirect cost rate (%)", min_value=0.0, max_value=100.0, value=0.0, step=1.0,
        help="Use only the rate permitted by the funder or your institution.",
        key="rgfp_overhead_rate",
    )
    funding_cap = overhead_cols[1].number_input(
        "Maximum requested amount (optional)", min_value=0.0, value=0.0, step=1000.0,
        help="Enter zero if the call does not specify a ceiling.",
        key="rgfp_funding_cap",
    )
    indirect_total = direct_total * float(overhead_rate) / 100.0
    grand_total = direct_total + indirect_total
    if budget:
        budget_frame = pd.DataFrame(budget)
        st.dataframe(budget_frame, use_container_width=True, hide_index=True)
        st.markdown("**Category subtotals**")
        category_totals = budget_frame.groupby("Category", as_index=False)["Line total"].sum().sort_values("Line total", ascending=False)
        category_totals["Line total"] = category_totals["Line total"].map(lambda value: f"{value:,.2f} {currency_code}")
        st.dataframe(category_totals, use_container_width=True, hide_index=True)
        metric_cols = st.columns(3)
        metric_cols[0].metric("Direct costs", f"{direct_total:,.2f} {currency_code}")
        metric_cols[1].metric("Indirect costs", f"{indirect_total:,.2f} {currency_code}")
        metric_cols[2].metric("Estimated request", f"{grand_total:,.2f} {currency_code}")
        if funding_cap > 0:
            if grand_total > funding_cap:
                st.error(f"Estimated request exceeds the entered ceiling by {grand_total - funding_cap:,.2f} {currency_code}.")
            else:
                st.success(f"Estimated request is within the entered ceiling ({funding_cap:,.2f} {currency_code}).")
        budget_export = budget_frame.copy()
        budget_export["Currency"] = currency_code
        st.download_button(
            "Download itemised budget (.csv)",
            data=budget_export.to_csv(index=False).encode("utf-8"),
            file_name="neurolens_grant_itemised_budget.csv",
            mime="text/csv",
            key="rgfp_budget_csv",
        )
        if st.button("Clear session budget", key="rgfp_clear_budget"):
            st.session_state["rgfp_budget"] = []
            st.rerun()
    else:
        st.info("No budget lines added yet. Add justified items to calculate category subtotals.")
    st.caption("Indirect costs are calculated as the entered percentage of direct costs. This is a planning estimate, not an approved overhead rate or a currency conversion.")

    st.subheader("Application readiness checklist")
    checklist = [
        "The funding call, eligibility rules and deadline were checked on the funder's official site",
        "The research question and aims match the funding scheme priorities",
        "Methods, recruitment and analysis are feasible within the proposed timeline",
        "Budget costs are justified, allowable and checked against institutional rules",
        "Team roles, partner contributions and authorship expectations are agreed",
        "Ethics, safeguarding, privacy and data governance requirements are addressed",
        "Risks, dependencies and mitigation plans are documented",
        "Required institutional approvals and supporting documents are identified",
        "Dissemination, sustainability and impact claims are realistic and evidence-based",
    ]
    checked = [st.checkbox(item, key=f"rgfp_check_{i}") for i, item in enumerate(checklist)]
    st.progress(sum(checked) / len(checklist))
    st.caption(f"{sum(checked)} of {len(checklist)} readiness checks reviewed.")

    work_lines = "\n".join(
        f"- {item['Work package']}: {item['Start']} to {item['End']} — {item['Deliverable']}"
        for item in work
    ) or "- No work packages recorded"
    budget_lines = "\n".join(
        f"- {item['Category']}: {item['Cost item / justification']} — "
        f"{item['Quantity']} × {item['Unit cost']:,.2f} = {item['Line total']:,.2f} "
        f"{currency_code}"
        for item in budget
    ) or "- No budget lines recorded"
    funding_cap_label = f"{funding_cap:,.2f} {currency_code}" if funding_cap > 0 else "Not specified"
    proposal = f"""# Research Grant / Funding Proposal Draft

## Opportunity
- Funder / scheme: {funder.strip() or "To be completed"}
- Call reference: {call_reference.strip() or "To be completed"}
- Deadline: {deadline.isoformat()}
- Currency: {currency.strip() or "To be specified"}

## Project
### Title
{project.strip() or "To be completed"}

### Plain-language summary
{summary.strip() or "To be completed"}

### Problem and evidence gap
{need.strip() or "To be completed"}

### Research question, aims and objectives
{aims.strip() or "To be completed"}

### Methods overview
{methods.strip() or "To be completed"}

### Expected outputs, outcomes and impact
{impact.strip() or "To be completed"}

### Team and expertise
{team.strip() or "To be completed"}

### Ethics, safeguarding and data governance
{ethics.strip() or "To be completed"}

## Work packages
{work_lines}

## Draft budget ({currency.strip() or "currency not set"})
{budget_lines}

**Direct costs:** {direct_total:,.2f} {currency_code}

**Indirect costs ({overhead_rate:.2f}%):** {indirect_total:,.2f} {currency_code}

**Estimated total request:** {grand_total:,.2f} {currency_code}

**Entered funding ceiling:** {funding_cap_label}

## Application readiness
""" + "\n".join(
        f"- [{'x' if value else ' '}] {item}"
        for item, value in zip(checklist, checked)
    ) + """

---
Planning draft only. Verify all costs, eligibility, deadlines and institutional approvals before submission.
"""
    st.subheader("Save a private proposal snapshot")
    st.caption("Saved drafts are tied to your signed-in account. Only your account can list, download or delete them. This stores a planning snapshot, not a submitted application.")
    if require_login():
        if st.button("Save current proposal to my account", key="rgfp_save_private_draft"):
            ok, message = save_grant_proposal_draft(
                project.strip() or "Untitled grant proposal", funder, deadline.isoformat(),
                currency, proposal, work, budget,
                [{"item": item, "checked": bool(value)} for item, value in zip(checklist, checked)],
            )
            (st.success if ok else st.error)(message)
            if ok:
                st.rerun()
        saved_drafts = list_my_grant_proposal_drafts()
        if saved_drafts:
            st.markdown("**My saved proposal drafts**")
            for saved_draft in saved_drafts:
                with st.container(border=True):
                    st.markdown(f"**{saved_draft['title']}**")
                    st.caption(f"{saved_draft['funder'] or 'Funder not specified'} · Deadline: {saved_draft['deadline']} · Updated: {saved_draft['updated_at']}")
                    stored = get_my_grant_proposal_draft(saved_draft["id"])
                    if stored:
                        st.download_button(
                            "Download saved snapshot (.md)",
                            data=stored["proposal_markdown"].encode("utf-8"),
                            file_name="neurolens_grant_draft_" + saved_draft["id"][:8] + ".md",
                            mime="text/markdown",
                            key="rgfp_saved_download_" + saved_draft["id"],
                        )
                    if st.button("Delete saved draft", key="rgfp_saved_delete_" + saved_draft["id"]):
                        ok, message = delete_my_grant_proposal_draft(saved_draft["id"])
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
    else:
        st.info("Sign in to save proposal snapshots privately to your account.")

    st.download_button(
        "Download grant proposal draft (.md)",
        data=proposal.encode("utf-8"),
        file_name="neurolens_research_grant_proposal_draft.md",
        mime="text/markdown",
        key="rgfp_proposal_download",
    )
    st.caption(
        "Work packages and itemised budget lines are session-only until you save a private proposal snapshot. "
        "Currency conversion, tax, inflation, exchange-rate risk and funder-specific allowability are not calculated."
    )


def page_results_report_generator():
    """Create a transparent, user-authored scientific results report draft."""
    st.title("📝 Results Interpretation & Scientific Report Generator")
    st.caption("Turn verified research notes into a structured, downloadable draft.")
    st.warning(
        "This tool does not generate or verify scientific findings. Enter only "
        "results you have checked against your analysis output and source data. "
        "Do not include identifiable participant information."
    )

    methodology = st.session_state.get("rmb_draft")
    if methodology:
        if st.button("Import Methodology Draft", key="rrg_import_methodology"):
            st.session_state["rrg_title"] = methodology.get("topic", "")
            st.session_state["rrg_question"] = methodology.get("question", "")
            st.session_state["rrg_design"] = methodology.get("design", "")
            st.session_state["rrg_sample"] = methodology.get("population", "")
            st.session_state["rrg_analysis"] = methodology.get("analysis", "")
            st.session_state["rrg_limitations"] = methodology.get("bias", "")
            st.session_state.pop("rrg_results", None)
            st.session_state.pop("rrg_interpretation", None)
            st.session_state.pop("rrg_comparison", None)
            st.session_state.pop("rrg_implications", None)
            st.session_state.pop("rrg_conclusion", None)
            st.success(
                "Methodology imported. Add your verified results and review all report fields."
            )
            st.rerun()

    title = st.text_input("Study / report title", key="rrg_title")
    research_question = st.text_area("Research question", key="rrg_question")
    design = st.text_input("Study design and setting", key="rrg_design")
    sample = st.text_area("Sample / data description", key="rrg_sample")
    analysis = st.text_area(
        "Analysis methods used (include software or tests where relevant)",
        key="rrg_analysis",
    )
    results = st.text_area(
        "Verified results (include denominators, units and uncertainty where available)",
        key="rrg_results",
        height=180,
    )
    interpretation = st.text_area(
        "Interpretation: what do the results mean in relation to the question?",
        key="rrg_interpretation",
        height=150,
    )
    comparison = st.text_area(
        "Comparison with previous literature (add citations)",
        key="rrg_comparison",
        height=120,
    )
    limitations = st.text_area(
        "Limitations, bias and alternative explanations",
        key="rrg_limitations",
        height=120,
    )
    implications = st.text_area(
        "Implications and recommended next research steps",
        key="rrg_implications",
        height=120,
    )
    conclusion = st.text_area("Conclusion", key="rrg_conclusion")
    references = st.text_area(
        "References (full citations / DOI / URLs)",
        key="rrg_references",
        height=100,
    )

    required = [title.strip(), research_question.strip(), results.strip()]
    if not all(required):
        st.info("Title, research question and verified results are required to build the draft.")
        return

    methodology_detail_labels = (
        ("Population and setting", "population"),
        ("Sampling and recruitment", "sampling"),
        ("Sample-size rationale", "sample"),
        ("Inclusion criteria", "inclusion"),
        ("Exclusion criteria", "exclusion"),
        ("Variables and definitions", "variables"),
        ("Measures and instruments", "measures"),
        ("Data-collection procedure", "collection"),
    )
    methodology_details = "\n\n".join(
        f"{label}:\n{methodology.get(key, '').strip()}"
        for label, key in methodology_detail_labels
        if methodology and methodology.get(key, "").strip()
    )
    st.session_state.rrg_report_draft = {
        "title": title.strip(),
        "question": research_question.strip(),
        "design": design.strip(),
        "sample": sample.strip(),
        "methods": analysis.strip(),
        "methodology_details": methodology_details,
        "results": results.strip(),
        "interpretation": interpretation.strip(),
        "comparison": comparison.strip(),
        "limitations": limitations.strip(),
        "implications": implications.strip(),
        "conclusion": conclusion.strip(),
        "references": references.strip(),
    }

    report = f"""# {title.strip()}

## Research question
{research_question.strip()}

## Study design and setting
{design.strip() or "Not supplied."}

## Sample and data
{sample.strip() or "Not supplied."}

## Analysis methods
{analysis.strip() or "Not supplied."}

## Results
{results.strip()}

## Interpretation
{interpretation.strip() or "Not supplied."}

## Comparison with previous literature
{comparison.strip() or "Not supplied."}

## Limitations and alternative explanations
{limitations.strip() or "Not supplied."}

## Implications and next research steps
{implications.strip() or "Not supplied."}

## Conclusion
{conclusion.strip() or "Not supplied."}

## References
{references.strip() or "Not supplied."}

## Structured reference register
{reference_register or "No structured references supplied."}

## Formatted reference preview ({reference_style})
{styled_references or "No formatted references supplied."}

## Citation cross-check
{citation_audit}

## Statistical results reporting
{statistical_report or "No structured statistical reporting details supplied."}

## Evidence traceability register
{evidence_traceability.strip() or "No linked appraisal register imported."}

---
Draft prepared in NeuroLens. Verify all values, citations, statistical assumptions,
and interpretations against the original dataset and full-text sources before
submission or publication.
"""
    st.subheader("Report preview")
    st.markdown(report)
    st.download_button(
        "Download scientific report draft (.md)",
        data=report.encode("utf-8"),
        file_name="neurolens_scientific_report_draft.md",
        mime="text/markdown",
        key="rrg_download",
    )
    st.caption("Draft content is generated in this session and is not saved to your account.")


def _build_manuscript_table_markdown(title, headers_text, rows_text):
    """Build a Markdown table from researcher-entered values; never calculate results."""
    headers = [cell.strip() for cell in str(headers_text or "").split(";") if cell.strip()]
    if not title or not str(title).strip():
        return "", "Add a descriptive table title."
    if len(headers) < 2:
        return "", "Provide at least two column headings separated by semicolons."
    rows = []
    for line_number, line in enumerate(str(rows_text or "").splitlines(), start=1):
        if not line.strip():
            continue
        cells = [cell.strip() for cell in line.split(";")]
        if len(cells) != len(headers):
            return "", "Row " + str(line_number) + " has " + str(len(cells)) + " cells; expected " + str(len(headers)) + "."
        rows.append(cells)
    if not rows:
        return "", "Add at least one data row."
    def safe(value):
        return str(value).replace("|", "\\|").replace("\n", " ")
    output = [
        "**" + safe(title.strip()) + "**",
        "| " + " | ".join(safe(value) for value in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    output.extend("| " + " | ".join(safe(value) for value in row) + " |" for row in rows)
    return "\n".join(output), ""


def _build_reference_manager_markdown(entries_text):
    """Format researcher-entered references and flag duplicate identifiers."""
    records = []
    seen = set()
    for line_number, line in enumerate(str(entries_text or "").splitlines(), start=1):
        if not line.strip():
            continue
        fields = [part.strip() for part in line.split(";")]
        if len(fields) != 5 or not all(fields):
            return "", "Reference line " + str(line_number) + " must contain exactly five non-empty fields: authors; year; title; journal/source; DOI/PMID/URL."
        authors, year, title, source, identifier = fields
        normalized = identifier.lower().rstrip("/")
        if normalized in seen:
            return "", "Duplicate source identifier on line " + str(line_number) + ": " + identifier
        seen.add(normalized)
        records.append(
            "- " + authors + " (" + year + "). " + title + ". "
            + source + ". Identifier: " + identifier
        )
    if not records:
        return "", "Add at least one reference record to create the formatted register."
    return "\n".join(records), ""


def _audit_manuscript_citations(reference_entries, in_text_identifiers):
    """Compare manually supplied citation identifiers with the structured reference register."""
    references = {}
    for line in str(reference_entries or "").splitlines():
        if not line.strip():
            continue
        fields = [part.strip() for part in line.split(";")]
        if len(fields) == 5 and all(fields):
            identifier = _normalise_reference_identifier(fields[4])
            references[identifier] = fields[2]
    citations = []
    for line in str(in_text_identifiers or "").splitlines():
        identifier = line.strip().lower().rstrip("/")
        if identifier and identifier not in citations:
            citations.append(identifier)
    normalized_citations = {
        identifier: _normalise_reference_identifier(identifier)
        for identifier in citations
    }
    matched = [identifier for identifier in citations if normalized_citations[identifier] in references]
    unmatched = [identifier for identifier in citations if normalized_citations[identifier] not in references]
    cited_reference_ids = set(normalized_citations.values())
    uncited = [identifier for identifier in references if identifier not in cited_reference_ids]
    report = [
        "Citation identifier audit (manual identifier comparison only)",
        "Matched in-text identifiers: " + (", ".join(matched) if matched else "None"),
        "Unmatched in-text identifiers: " + (", ".join(unmatched) if unmatched else "None"),
        "Reference records not listed among in-text identifiers: " + (", ".join(uncited) if uncited else "None"),
        "This check does not parse citation styles, verify source metadata, or establish that a citation supports a claim.",
    ]
    return "\n".join(report), unmatched, uncited


def _build_reference_entry_from_metadata(metadata, identifier):
    """Build one safe five-field reference line from a reviewed metadata preview."""
    if not isinstance(metadata, dict) or metadata.get("error"):
        return "", "Fetch a valid metadata preview first."
    fields = [
        metadata.get("authors", ""),
        metadata.get("year", ""),
        metadata.get("title", ""),
        metadata.get("journal_or_source", ""),
        identifier,
    ]
    cleaned = []
    for field in fields:
        value = re.sub(r"[\r\n;]+", " ", str(field or ""))
        value = re.sub(r"\s+", " ", value).strip()
        cleaned.append(value)
    if not all(cleaned):
        return "", "The metadata preview is missing one or more required fields. Complete them manually before importing."
    return "; ".join(cleaned), ""


def _normalise_reference_identifier(identifier):
    """Canonicalize DOI and PMID identifiers for duplicate comparison."""
    value = str(identifier or "").strip().lower()
    value = re.sub(r"^doi\s*:\s*", "", value)
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value)
    value = re.sub(r"^pmid\s*:\s*", "pmid:", value)
    return value.rstrip(" .;,/")


def _append_reference_entry(entries_text, entry):
    """Append a metadata-derived reference unless its source identifier already exists."""
    fields = [part.strip() for part in str(entry or "").split(";")]
    if len(fields) != 5 or not all(fields):
        return str(entries_text or ""), "Reference import requires five non-empty fields."
    identifier = _normalise_reference_identifier(fields[4])
    for line in str(entries_text or "").splitlines():
        existing = [part.strip() for part in line.split(";")]
        if len(existing) == 5 and _normalise_reference_identifier(existing[4]) == identifier:
            return str(entries_text or ""), "This source identifier is already in the reference register."
    current = str(entries_text or "").rstrip()
    return (current + "\n" if current else "") + "; ".join(fields), ""


def _fetch_pubmed_metadata(pmid):
    """Retrieve a PubMed summary preview for a numeric PMID; never edits user records."""
    from urllib.parse import urlencode

    value = str(pmid or "").strip()
    if value.lower().startswith("pmid:"):
        value = value[5:].strip()
    if not value.isdigit():
        return {"error": "Enter a numeric PMID, for example 12345678."}
    params = urlencode({"db": "pubmed", "id": value, "retmode": "json"})
    request = Request(
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?" + params,
        headers={
            "Accept": "application/json",
            "User-Agent": "NeuroLens/1.0 (bibliographic metadata preview)",
        },
    )
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        result = payload.get("result", {})
        record = result.get(value)
        if not record:
            return {"error": "PubMed did not return a record for this PMID."}
    except Exception as exc:
        return {"error": "PubMed lookup failed: " + str(exc)[:200]}

    authors = []
    for author in record.get("authors", []):
        name = author.get("name", "")
        if name:
            authors.append(name)
    pubdate = record.get("pubdate", "")
    year_match = re.search(r"\b(19|20)\d{2}\b", pubdate)
    return {
        "title": record.get("title", ""),
        "authors": "; ".join(authors),
        "publication_date": pubdate,
        "year": year_match.group(0) if year_match else "",
        "journal_or_source": record.get("fulljournalname") or record.get("source", ""),
        "PMID": value,
        "DOI": record.get("elocationid", ""),
        "volume": record.get("volume", ""),
        "issue": record.get("issue", ""),
        "pages": record.get("pages", ""),
        "publication_type": record.get("pubtype", []),
        "source": "PubMed E-utilities summary; verify against the publisher record.",
    }


def _fetch_crossref_metadata(doi):
    """Retrieve a Crossref-deposited metadata preview for a DOI; never edits user records."""
    from urllib.parse import quote

    value = str(doi or "").strip()
    value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value, flags=re.IGNORECASE)
    if not (value.lower().startswith("10.") and "/" in value):
        return {"error": "Enter a DOI in the form 10.xxxx/xxxxx."}
    request_url = "https://api.crossref.org/works/" + quote(value, safe="")
    request = Request(
        request_url,
        headers={
            "Accept": "application/json",
            "User-Agent": "NeuroLens/1.0 (bibliographic metadata preview)",
        },
    )
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        message = payload["message"]
    except Exception as exc:
        return {"error": "Crossref lookup failed: " + str(exc)[:200]}

    def first(item):
        return item[0] if isinstance(item, list) and item else ""

    authors = []
    for author in message.get("author", []):
        name = " ".join(
            part for part in [author.get("given", ""), author.get("family", "")]
            if part
        ).strip()
        if name:
            authors.append(name)
    year = ""
    for key in ["published-print", "published-online", "issued", "created"]:
        date_parts = message.get(key, {}).get("date-parts", [])
        if date_parts and date_parts[0]:
            year = str(date_parts[0][0])
            break
    return {
        "title": first(message.get("title")),
        "authors": "; ".join(authors),
        "year": year,
        "journal_or_source": first(message.get("container-title")),
        "DOI": message.get("DOI", value),
        "type": message.get("type", ""),
        "publisher": message.get("publisher", ""),
        "landing_page": message.get("URL", ""),
        "source": "Crossref-deposited metadata; verify against the publisher record.",
    }


def _audit_reference_completeness(entries_text):
    """Check manually entered reference fields and identifier shapes without fetching metadata."""
    incomplete = []
    invalid_identifiers = []
    valid_records = 0
    for line_number, line in enumerate(str(entries_text or "").splitlines(), start=1):
        if not line.strip():
            continue
        fields = [part.strip() for part in line.split(";")]
        if len(fields) != 5 or not all(fields):
            incomplete.append(line_number)
            continue
        authors, year, title, source, identifier = fields
        if not (len(year) == 4 and year.isdigit()):
            incomplete.append(line_number)
        value = identifier.lower()
        is_doi = (value.startswith("10.") and "/" in value) or value.startswith("https://doi.org/") or value.startswith("http://doi.org/")
        is_pmid = value.startswith("pmid:") and value[5:].strip().isdigit()
        is_url = value.startswith("https://") or value.startswith("http://")
        if not (is_doi or is_pmid or is_url):
            invalid_identifiers.append(line_number)
        valid_records += 1
    messages = [
        "Reference completeness audit (manual field and identifier-shape checks)",
        "Records with missing fields or a non-four-digit year: " + (", ".join(map(str, incomplete)) if incomplete else "None"),
        "Records with an unrecognised DOI/PMID/URL shape: " + (", ".join(map(str, invalid_identifiers)) if invalid_identifiers else "None"),
        "Records with five populated fields: " + str(valid_records),
        "This audit does not retrieve or verify bibliographic metadata or resolve identifiers.",
    ]
    return "\n".join(messages), incomplete, invalid_identifiers


def _audit_reference_metadata_consistency(entries_text):
    """Flag suspicious author-list formatting and implausible publication years."""
    author_format_lines = []
    implausible_year_lines = []
    for line_number, line in enumerate(str(entries_text or "").splitlines(), start=1):
        if not line.strip():
            continue
        fields = [part.strip() for part in line.split(";")]
        if len(fields) != 5 or not all(fields):
            continue
        authors, year, title, source, identifier = fields
        author_text = authors.strip()
        if (
            re.search(r"  +", author_text)
            or re.search(r"[,;]\s*[,;]", author_text)
            or author_text.startswith((",", ";"))
            or author_text.endswith((",", ";"))
            or (
                re.search(r"\s+and\s+", author_text, re.I)
                and re.search(r"\s+&\s+", author_text)
            )
        ):
            author_format_lines.append(line_number)
        if year.isdigit() and (int(year) < 1500 or int(year) > 2027):
            implausible_year_lines.append(line_number)
    report = "\n".join([
        "Author and publication-year consistency checks (advisory)",
        "Author-list formatting needs review (spacing/separator patterns): " + (
            ", ".join(map(str, author_format_lines)) if author_format_lines else "None"
        ),
        "Publication years outside the broad 1500–2027 range: " + (
            ", ".join(map(str, implausible_year_lines)) if implausible_year_lines else "None"
        ),
        "These pattern checks cannot determine whether author names or publication dates are factually correct.",
    ])
    return report, author_format_lines, implausible_year_lines



def _audit_reference_quality(entries_text):
    """Flag duplicate source identifiers and records lacking DOI/PMID identifiers."""
    seen = {}
    seen_titles = {}
    duplicate_lines = []
    possible_title_duplicates = []
    missing_doi_pmid_lines = []
    for line_number, line in enumerate(str(entries_text or "").splitlines(), start=1):
        if not line.strip():
            continue
        fields = [part.strip() for part in line.split(";")]
        if len(fields) != 5 or not all(fields):
            continue
        authors, year, title, source, raw_identifier = fields
        identifier = _normalise_reference_identifier(raw_identifier)
        if identifier in seen:
            duplicate_lines.append((seen[identifier], line_number))
        else:
            seen[identifier] = line_number
        title_key = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
        if title_key in seen_titles:
            possible_title_duplicates.append((seen_titles[title_key], line_number))
        else:
            seen_titles[title_key] = line_number
        is_doi_or_pmid = (
            identifier.startswith("10.") and "/" in identifier
        ) or identifier.startswith("pmid:") or "doi.org/" in identifier
        if not is_doi_or_pmid:
            missing_doi_pmid_lines.append(line_number)
    report = "\n".join([
        "Bibliography quality checks (advisory; no external metadata verification)",
        "Duplicate source-identifier line pairs: " + (
            ", ".join(str(first) + "/" + str(second) for first, second in duplicate_lines)
            if duplicate_lines else "None"
        ),
        "Possible duplicate-title line pairs (manual review required): " + (
            ", ".join(str(first) + "/" + str(second) for first, second in possible_title_duplicates)
            if possible_title_duplicates else "None"
        ),
        "Records without a DOI/PMID identifier (URL-only or other): " + (
            ", ".join(map(str, missing_doi_pmid_lines)) if missing_doi_pmid_lines else "None"
        ),
        "Title matches are only candidates; distinct works can share similar titles.",
        "Review author names, publication year, title, source, punctuation and target-journal rules manually.",
    ])
    return report, duplicate_lines, missing_doi_pmid_lines


def _display_reference_identifier(identifier):
    """Render DOI identifiers as canonical resolver links for bibliography previews."""
    raw = str(identifier or "").strip()
    normalised = _normalise_reference_identifier(raw)
    if normalised.startswith("10.") and "/" in normalised:
        return "https://doi.org/" + normalised
    if normalised.startswith("pmid:") and normalised[5:].isdigit():
        return "https://pubmed.ncbi.nlm.nih.gov/" + normalised[5:] + "/"
    return raw


def _format_reference_style(entries_text, style):
    """Create simplified APA-like or Vancouver-like references from user-supplied fields."""
    records = []
    for line in str(entries_text or "").splitlines():
        if not line.strip():
            continue
        fields = [part.strip() for part in line.split(";")]
        if len(fields) != 5 or not all(fields):
            return "", "Correct incomplete reference records before formatting."
        authors, year, title, source, identifier = fields
        if str(style).lower().startswith("vancouver"):
            records.append(str(len(records) + 1) + ". " + authors + ". " + title + ". " + source + ". " + year + ". " + _display_reference_identifier(identifier))
        else:
            records.append(authors + " (" + year + "). " + title + ". " + source + ". " + _display_reference_identifier(identifier))
    if not records:
        return "", "Add structured reference records before formatting."
    return "\n".join(records), ""



def _format_reference_library_ris(records):
    """Export structured reference-manager records using source-specific RIS types."""
    type_map = {
        "journal article": "JOUR",
        "book": "BOOK",
        "book chapter": "CHAP",
        "conference paper": "CPAPER",
        "report": "RPRT",
        "webpage": "ELEC",
        "thesis / dissertation": "THES",
        "other": "GEN",
    }
    def clean(value):
        text_value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", str(value or ""))
        return re.sub(r"\s+", " ", text_value).strip()

    if not records:
        return "", "The reference library is empty."
    output = []
    for item in records:
        title = clean(item.get("title", ""))
        if not title:
            continue
        source_type = clean(item.get("source_type", "Other")) or "Other"
        ris_type = type_map.get(source_type.casefold(), "GEN")
        tags = ["TY  - " + ris_type]
        authors = clean(item.get("authors", ""))
        author_names = [
            re.sub(r"\s+", " ", author).strip()
            for author in re.split(
                r"\s*;\s*|\s*\|\s*|\s+(?:and|&)\s+",
                authors,
                flags=re.IGNORECASE,
            )
            if author.strip()
        ]
        tags.extend("AU  - " + author for author in author_names)
        for key, tag in (("year", "PY"), ("title", "TI"), ("volume", "VL"), ("issue", "IS")):
            value = clean(item.get(key, ""))
            if value:
                tags.append(tag + "  - " + value)
        pages = clean(item.get("pages", ""))
        if pages:
            page_match = re.fullmatch(r"(.+?)\s*[-–—]\s*(.+)", pages)
            if page_match:
                tags.append("SP  - " + page_match.group(1).strip())
                tags.append("EP  - " + page_match.group(2).strip())
            else:
                tags.append("SP  - " + pages)
        source = clean(item.get("journal_publisher", ""))
        container = clean(item.get("container_title", ""))
        conference = clean(item.get("conference_name", ""))
        editor = clean(item.get("editor", ""))
        publisher_place = clean(item.get("publisher_place", ""))
        edition = clean(item.get("edition", ""))
        if source:
            source_tag = "JO" if ris_type == "JOUR" else ("PB" if ris_type in {"BOOK", "RPRT", "THES"} else "T2")
            tags.append(source_tag + "  - " + source)
        if container:
            tags.append("T2  - " + container)
        if conference:
            tags.append("T2  - " + conference)
        if editor:
            editor_names = [
                re.sub(r"\s+", " ", name).strip()
                for name in re.split(
                    r"\s*;\s*|\s*\|\s*|\s+(?:and|&)\s+",
                    editor,
                    flags=re.IGNORECASE,
                )
                if name.strip()
            ]
            tags.extend("A2  - " + name for name in editor_names)
        if publisher_place:
            tags.append("CY  - " + publisher_place)
        if edition:
            tags.append("ET  - " + edition)
        isbn_issn = clean(item.get("isbn_issn", ""))
        if isbn_issn:
            serial_identifiers = []
            seen_serial_identifiers = set()
            for value in re.split(
                r"\s*;\s*|\s*\|\s*|\s+(?:and|&)\s+",
                isbn_issn,
                flags=re.IGNORECASE,
            ):
                identifier = re.sub(r"\s+", " ", value).strip()
                identifier_key = identifier.casefold()
                if identifier and identifier_key not in seen_serial_identifiers:
                    serial_identifiers.append(identifier)
                    seen_serial_identifiers.add(identifier_key)
            tags.extend("SN  - " + value for value in serial_identifiers)
        doi = clean(item.get("doi", ""))
        if doi:
            doi = re.sub(r"^(?:https?://)?(?:www\.)?doi\.org/|^doi:\s*", "", doi, flags=re.IGNORECASE).rstrip(" .;,")
            tags.append("DO  - " + doi)
        url = clean(item.get("url", ""))
        if url:
            tags.append("UR  - " + url)
        access_date = clean(item.get("access_date", ""))
        if access_date:
            tags.append("Y2  - " + access_date)
        tags.append("ER  - ")
        output.extend(tags)
        output.append("")
    if not output:
        return "", "No references with titles were available to export."
    return "\n".join(output), ""

def _format_references_ris(entries_text):
    """Export structured references as conservative RIS records."""
    records = []

    def clean(value):
        return re.sub(r"\s+", " ", str(value or "")).strip()

    for line_number, line in enumerate(str(entries_text or "").splitlines(), start=1):
        if not line.strip():
            continue
        fields = [part.strip() for part in line.split(";")]
        if len(fields) != 5 or not all(fields):
            return "", "Reference line " + str(line_number) + " must contain five non-empty fields."
        authors, year, title, source, identifier = [clean(value) for value in fields]
        normalised = _normalise_reference_identifier(identifier)
        author_names = [
            clean(name)
            for name in re.split(r"\s+(?:and|&)\s+|\s*\|\s*", authors, flags=re.IGNORECASE)
            if clean(name)
        ]
        tags = ["TY  - JOUR"]
        tags.extend("AU  - " + name for name in author_names)
        tags.extend([
            "PY  - " + year,
            "TI  - " + title,
            "JO  - " + source,
        ])
        if normalised.startswith("10.") and "/" in normalised:
            tags.append("DO  - " + normalised)
        elif normalised.startswith("pmid:") and normalised[5:].isdigit():
            tags.append("AN  - " + normalised[5:])
            tags.append("N1  - PubMed PMID")
        elif identifier.lower().startswith(("http://", "https://")):
            tags.append("UR  - " + identifier)
        else:
            tags.append("N1  - Identifier: " + identifier)
        tags.append("ER  - ")
        records.append("\n".join(tags))
    if not records:
        return "", "Add structured reference records before RIS export."
    return "\n".join(records) + "\n", ""


def page_manuscript_builder():
    """Build a user-authored manuscript scaffold for research writing."""
    st.title("📚 Research Publication & Manuscript Builder")
    st.caption("Prepare a structured manuscript draft and a submission-readiness checklist.")
    st.warning(
        "This is a writing scaffold, not a peer review, journal recommendation, "
        "plagiarism check, ethics approval or guarantee of publication. Use only "
        "verified findings and accurate citations. Follow the target journal's "
        "current author instructions."
    )

    report_draft = st.session_state.get("rrg_report_draft")
    if report_draft and st.button(
        "Import Scientific Report Draft", key="mb_import_report"
    ):
        st.session_state["mb_title"] = report_draft.get("title", "")
        method_parts = [
            (
                "Study design and setting:\n"
                + report_draft.get("design", "")
            ) if report_draft.get("design") else "",
            (
                "Sample / data description:\n"
                + report_draft.get("sample", "")
            ) if report_draft.get("sample") else "",
            (
                "Analysis methods:\n"
                + report_draft.get("methods", "")
            ) if report_draft.get("methods") else "",
            (
                "Additional methodology details:\n"
                + report_draft.get("methodology_details", "")
            ) if report_draft.get("methodology_details") else "",
        ]
        st.session_state["mb_methods"] = "\n\n".join(
            part for part in method_parts if part
        )
        st.session_state["mb_introduction"] = (
            "Research question:\n" + report_draft.get("question", "")
            if report_draft.get("question") else ""
        )
        st.session_state["mb_results"] = report_draft.get("results", "")
        discussion_parts = [
            report_draft.get("interpretation", ""),
            (
                "Comparison with previous literature:\n"
                + report_draft.get("comparison", "")
            ) if report_draft.get("comparison") else "",
            (
                "Implications and next research steps:\n"
                + report_draft.get("implications", "")
            ) if report_draft.get("implications") else "",
        ]
        st.session_state["mb_discussion"] = "\n\n".join(
            part for part in discussion_parts if part
        )
        st.session_state["mb_limitations"] = report_draft.get("limitations", "")
        st.session_state["mb_conclusion"] = report_draft.get("conclusion", "")
        st.session_state["mb_references"] = report_draft.get("references", "")
        st.session_state.pop("mb_abstract", None)
        st.success(
            "Scientific report imported. Review every section and complete the manuscript."
        )
        st.rerun()

    methodology_draft = st.session_state.get("rmb_draft")
    if methodology_draft and st.button(
        "Import Methodology Builder Draft", key="mb_import_methodology"
    ):
        st.session_state["mb_title"] = methodology_draft.get("topic", "")
        method_fields = [
            ("Research question", "question"),
            ("Research objectives", "objectives"),
            ("Study design", "design"),
            ("Design rationale", "rationale"),
            ("Population and setting", "population"),
            ("Sampling and recruitment", "sampling"),
            ("Sample-size rationale", "sample"),
            ("Variables and definitions", "variables"),
            ("Measures and instruments", "measures"),
            ("Data collection", "collection"),
            ("Missing-data plan", "missing_data_plan"),
            ("Analysis plan", "analysis"),
            ("Bias and mitigation", "bias"),
            ("Ethics and data protection", "ethics"),
        ]
        method_text = [
            heading + ":\n" + str(methodology_draft.get(key) or "")
            for heading, key in method_fields
            if str(methodology_draft.get(key) or "").strip()
        ]
        st.session_state["mb_methods"] = "\n\n".join(method_text)
        st.session_state["mb_evidence_traceability"] = "\n\n".join(
            [
                "Source: " + str(record.get("title") or "Title unavailable")
                + "\nIdentifier: " + str(record.get("source_identifier") or "Not recorded")
                + "\nEvidence role: " + str(record.get("evidence_role") or "Not classified")
                + "\nProposed gap: " + str(record.get("gap_statement") or "Not recorded")
                + "\nCross-study synthesis: " + str(record.get("linked_synthesis") or "Not recorded")
                for record in methodology_draft.get("evidence_records") or []
            ]
        )
        st.success("Methodology and linked evidence imported. Check details and source citations.")
        st.rerun()

    analysis_results = st.session_state.get("daw_manuscript_results_summary")
    if analysis_results and st.button(
        "Import descriptive results from Data Analysis Workspace",
        key="mb_import_analysis_results",
    ):
        st.session_state["mb_results"] = analysis_results
        st.success("Descriptive summary imported. Check values, units and analysis-plan alignment.")
        st.rerun()

    manuscript_title = st.text_input("Manuscript title", key="mb_title")
    article_type = st.selectbox(
        "Article type",
        ["Original research", "Systematic review", "Scoping review",
         "Narrative review", "Case study / case report", "Short communication",
         "Other"],
        key="mb_article_type",
    )
    target_journal = st.text_input("Target journal (optional)", key="mb_journal")
    abstract = st.text_area("Abstract", key="mb_abstract", height=160)
    keywords = st.text_input("Keywords (separate with semicolons)", key="mb_keywords")
    introduction = st.text_area("1. Introduction", key="mb_introduction", height=180)
    methods = st.text_area("2. Methods", key="mb_methods", height=180)
    results = st.text_area("3. Results", key="mb_results", height=180)
    discussion = st.text_area("4. Discussion", key="mb_discussion", height=180)
    limitations = st.text_area(
        "Limitations and alternative explanations (within Discussion)",
        key="mb_limitations",
        height=140,
    )
    conclusion = st.text_area("5. Conclusion", key="mb_conclusion", height=120)
    declarations = st.text_area(
        "Declarations: ethics approval, consent, funding, conflicts of interest, "
        "data availability and author contributions",
        key="mb_declarations",
        height=150,
    )
    references = st.text_area("References", key="mb_references", height=160)
    st.subheader("Reference manager")
    st.caption(
        "One source per line. Use five semicolon-separated fields: authors; year; "
        "title; journal/source; DOI, PMID or stable URL. Check every detail against the original source."
    )
    pending_reference_import = st.session_state.pop("mb_reference_import_pending", "")
    if pending_reference_import:
        updated_entries, import_error = _append_reference_entry(
            st.session_state.get("mb_reference_entries", ""),
            pending_reference_import,
        )
        if import_error:
            st.warning(import_error)
        else:
            st.session_state["mb_reference_entries"] = updated_entries
            st.success("Reference added. Review its fields and identifier before submission.")
    reference_entries = st.text_area(
        "Structured reference records",
        key="mb_reference_entries",
        height=130,
        placeholder="Smith AB; 2024; Example study title; Journal Name; https://doi.org/xxxxx",
    )
    st.caption(
        "For RIS export, separate multiple authors with ' and ', '&', or '|'. "
        "Each author is written as an individual AU field; commas inside a name are preserved."
    )
    st.markdown("**PMID metadata lookup (PubMed)**")
    pubmed_pmid = st.text_input("PMID to look up", key="mb_pubmed_pmid", placeholder="12345678")
    if st.button("Fetch PubMed metadata", key="mb_fetch_pubmed_metadata"):
        st.session_state["mb_pubmed_metadata"] = _fetch_pubmed_metadata(pubmed_pmid)
    pubmed_metadata = st.session_state.get("mb_pubmed_metadata")
    if pubmed_metadata:
        if pubmed_metadata.get("error"):
            st.warning(pubmed_metadata["error"])
        else:
            st.json(pubmed_metadata)
            st.caption("PubMed metadata is a preview only. Verify names, dates, journal details and DOI against the publisher record before using it.")
            if st.button("Add PubMed record to reference register", key="mb_import_pubmed_reference"):
                identifier = "PMID:" + str(pubmed_metadata.get("PMID", ""))
                entry, entry_error = _build_reference_entry_from_metadata(pubmed_metadata, identifier)
                if entry_error:
                    st.warning(entry_error)
                else:
                    st.session_state["mb_reference_import_pending"] = entry
                    st.rerun()
    st.markdown("**DOI metadata lookup (Crossref)**")
    crossref_doi = st.text_input("DOI to look up", key="mb_crossref_doi", placeholder="10.xxxx/xxxxx")
    if st.button("Fetch Crossref metadata", key="mb_fetch_crossref_metadata"):
        st.session_state["mb_crossref_metadata"] = _fetch_crossref_metadata(crossref_doi)
    crossref_metadata = st.session_state.get("mb_crossref_metadata")
    if crossref_metadata:
        if crossref_metadata.get("error"):
            st.warning(crossref_metadata["error"])
        else:
            st.json(crossref_metadata)
            st.caption("Metadata is a preview only. Crossref records may be incomplete or differ from the publisher's version; verify every field before adding it to your reference list.")
            if st.button("Add Crossref record to reference register", key="mb_import_crossref_reference"):
                identifier = str(crossref_metadata.get("DOI", ""))
                entry, entry_error = _build_reference_entry_from_metadata(crossref_metadata, identifier)
                if entry_error:
                    st.warning(entry_error)
                else:
                    st.session_state["mb_reference_import_pending"] = entry
                    st.rerun()
    reference_register, reference_error = _build_reference_manager_markdown(reference_entries)
    if reference_error:
        st.info(reference_error)
    else:
        st.markdown(reference_register)
    completeness_report, incomplete_reference_lines, invalid_reference_identifiers = _audit_reference_completeness(reference_entries)
    st.markdown("**Reference completeness audit**")
    st.text(completeness_report)
    quality_report, duplicate_reference_pairs, missing_doi_pmid_lines = _audit_reference_quality(reference_entries)
    st.markdown("**Bibliography quality checks**")
    st.text(quality_report)
    consistency_report, author_format_lines, implausible_year_lines = _audit_reference_metadata_consistency(reference_entries)
    st.markdown("**Author and publication-year consistency**")
    st.text(consistency_report)
    reference_style = st.selectbox("Reference output style (simplified)", ["APA-like", "Vancouver-like"], key="mb_reference_style")
    styled_references, style_error = _format_reference_style(reference_entries, reference_style)
    if style_error:
        st.info(style_error)
    else:
        st.markdown("**Formatted reference preview**")
        st.text(styled_references)
        st.caption(
            "Formatting is a simplified template. Verify author punctuation, italics, "
            "capitalisation, DOI details and journal-specific rules before submission."
        )
        reference_export_markdown = "# " + reference_style + " bibliography\\n\\n" + styled_references + "\\n"
        ris_data, ris_error = _format_references_ris(reference_entries)
        export_col_md, export_col_txt, export_col_ris = st.columns(3)
        with export_col_ris:
            if ris_error:
                st.caption(ris_error)
            else:
                st.download_button(
                    "Download references (.ris)",
                    data=ris_data,
                    file_name="neurolens_references.ris",
                    mime="application/x-research-info-systems",
                    key="mb_download_bibliography_ris",
                )
        with export_col_md:
            st.download_button(
                "Download bibliography (.md)",
                data=reference_export_markdown,
                file_name="neurolens_bibliography.md",
                mime="text/markdown",
                key="mb_download_bibliography_md",
            )
        with export_col_txt:
            st.download_button(
                "Download bibliography (.txt)",
                data=styled_references + "\\n",
                file_name="neurolens_bibliography.txt",
                mime="text/plain",
                key="mb_download_bibliography_txt",
            )
    in_text_identifiers = st.text_area(
        "In-text citation identifiers (one DOI, PMID or stable URL per line)",
        key="mb_in_text_identifiers",
        height=110,
        help="List the source identifiers used in your manuscript. This is a manual cross-check, not automatic citation-style parsing.",
    )
    citation_audit, unmatched_citations, uncited_references = _audit_manuscript_citations(
        reference_entries, in_text_identifiers
    )
    st.markdown("**Citation cross-check**")
    st.text(citation_audit)
    st.subheader("Statistical results reporting")
    st.caption(
        "Enter values only from a verified analysis. Leave fields blank when not applicable; "
        "do not treat an empty field as a zero or a non-significant result."
    )
    result_type = st.selectbox(
        "Results type",
        ["Descriptive only", "Inferential analysis", "Both descriptive and inferential"],
        key="mb_stat_result_type",
    )
    statistical_test = st.text_input(
        "Statistical test / model (if applicable)", key="mb_stat_test"
    )
    estimate = st.text_input(
        "Effect estimate and unit (e.g., mean difference, OR, RR, beta)", key="mb_stat_estimate"
    )
    confidence_interval = st.text_input(
        "Confidence interval and level (e.g., 95% CI: 1.2 to 2.4)",
        key="mb_stat_ci",
    )
    p_value = st.text_input(
        "Exact p-value (if reported)", key="mb_stat_p"
    )
    effect_size = st.text_input(
        "Effect size and measure (if applicable)", key="mb_stat_effect_size"
    )
    missing_data_handling = st.text_area(
        "Missing-data handling and number excluded", key="mb_stat_missing_data", height=90
    )
    analysis_deviations = st.text_area(
        "Deviations from prespecified analysis plan (if any)",
        key="mb_stat_deviations", height=90,
    )
    statistical_parts = [
        "Results classification: " + result_type,
        "Statistical test / model: " + statistical_test.strip(),
        "Effect estimate: " + estimate.strip(),
        "Confidence interval: " + confidence_interval.strip(),
        "P-value: " + p_value.strip(),
        "Effect size: " + effect_size.strip(),
        "Missing-data handling: " + missing_data_handling.strip(),
        "Analysis-plan deviations: " + analysis_deviations.strip(),
    ]
    statistical_report = "\n".join(
        part for part in statistical_parts
        if not part.endswith(": ")
    )

    evidence_traceability = st.text_area(
        "Evidence traceability register (imported from reviewed appraisals)",
        key="mb_evidence_traceability", height=180,
        help="Verify each source identifier and claim against the original publication.",
    )
    supplements = st.text_area(
        "Supplementary materials / appendices (optional)",
        key="mb_supplements",
        height=100,
    )

    st.subheader("Tables and figure legends")
    st.caption(
        "Enter only verified values. Separate column headings and cells with semicolons; "
        "enter one table row per line. This builder formats your entries and does not calculate statistics."
    )
    table_title = st.text_input("Table title", key="mb_table_title")
    table_headers = st.text_input(
        "Column headings (separate with semicolons)",
        key="mb_table_headers",
        placeholder="Characteristic; Group A; Group B",
    )
    table_rows = st.text_area(
        "Table rows (one row per line; separate cells with semicolons)",
        key="mb_table_rows",
        height=130,
        placeholder="Age, mean (SD); 34.2 (8.1); 35.0 (7.9)",
    )
    table_markdown, table_error = _build_manuscript_table_markdown(
        table_title, table_headers, table_rows
    )
    if table_error:
        st.info(table_error)
    else:
        st.markdown(table_markdown)
    figure_legends = st.text_area(
        "Figure legends and descriptions (one figure per paragraph)",
        key="mb_figure_legends",
        height=140,
        help="Include figure number, what is shown, abbreviations, units and source/permissions where relevant.",
    )

    st.subheader("Reporting guideline selection")
    guideline = st.selectbox(
        "Select the reporting guideline relevant to your study design",
        [
            "Not selected / determine with journal",
            "CONSORT — randomized trials",
            "STROBE — observational studies",
            "PRISMA — systematic reviews and meta-analyses",
            "PRISMA-ScR — scoping reviews",
            "CARE — case reports",
            "COREQ — qualitative interviews and focus groups",
            "SRQR — qualitative research",
            "STARD — diagnostic accuracy studies",
            "TRIPOD — prediction models",
            "ARRIVE — animal research",
            "SQUIRE — quality improvement",
            "CHEERS — health economic evaluations",
            "Other — verify journal requirements",
        ],
        key="mb_reporting_guideline",
        help="Selection is a prompt only; consult the official current checklist and journal instructions.",
    )
    guideline_checked = st.checkbox(
        "I have checked the current official guideline and target-journal instructions",
        key="mb_guideline_checked",
    )

    st.subheader("Submission-readiness checklist")
    checks = [
        "Research question and article type match",
        "Ethics approval / exemption and consent are accurately reported",
        "Methods are reproducible and analysis choices are documented",
        "All results match the verified analysis output",
        "Tables and figures have titles, units and explanations",
        "Limitations and alternative explanations are discussed",
        "Every in-text citation appears in the reference list",
        "Journal formatting and reporting guideline have been checked",
        "Author contributions, funding and conflicts are disclosed",
        "No identifiable participant data are included without authorization",
    ]
    completed = []
    for i, item in enumerate(checks):
        if st.checkbox(item, key=f"mb_check_{i}"):
            completed.append(item)

    if not manuscript_title.strip():
        st.info("Enter a manuscript title to create the draft.")
        return

    required_sections = {
        "Abstract": abstract,
        "Introduction": introduction,
        "Methods": methods,
        "Results": results,
        "Discussion": discussion,
        "Conclusion": conclusion,
        "References": references,
    }
    missing_sections = [
        section for section, content in required_sections.items()
        if not content.strip()
    ]
    if missing_sections:
        st.warning(
            "Draft completeness check: these sections are still empty: "
            + ", ".join(missing_sections)
            + ". You can still download the draft, but review them before submission."
        )
    else:
        st.success("Draft completeness check: all core manuscript sections contain text.")

    st.subheader("Methods and Results content review")
    st.caption(
        "This is a manual review guide, not an automatic scientific validation."
    )
    st.info(
        "Methods: verify that the study design, setting, population, sampling, "
        "sample-size rationale, eligibility criteria, measures, data-collection "
        "procedures and analysis methods are described where applicable."
    )
    st.info(
        "Results: verify participant or record flow, sample characteristics, "
        "primary and secondary outcomes, missing data, statistical estimates "
        "and uncertainty, and referenced tables or figures where applicable."
    )

    pending_checks = len(checks) - len(completed)
    if pending_checks:
        st.info(
            f"Submission checklist: {pending_checks} of {len(checks)} review items "
            "are still unchecked. Complete or explicitly review each item before submission."
        )
    else:
        st.success("Submission checklist: all review items have been checked.")

    manuscript = f"""# {manuscript_title.strip()}

**Article type:** {article_type}
**Target journal:** {target_journal.strip() or "Not specified"}
**Keywords:** {keywords.strip() or "Not supplied"}

## Abstract
{abstract.strip() or "Draft not supplied."}

## 1. Introduction
{introduction.strip() or "Draft not supplied."}

## 2. Methods
{methods.strip() or "Draft not supplied."}

## 3. Results
{results.strip() or "Draft not supplied."}

## 4. Discussion
{discussion.strip() or "Draft not supplied."}

### Limitations and alternative explanations
{limitations.strip() or "Draft not supplied."}

## 5. Conclusion
{conclusion.strip() or "Draft not supplied."}

## Declarations
{declarations.strip() or "Not supplied."}

## References
{references.strip() or "Not supplied."}

## Statistical results reporting
{statistical_report or "No structured statistical reporting details supplied."}

## Reporting guideline
{guideline}

Official guideline checked: {"Yes" if guideline_checked else "Not confirmed"}

## Tables\n{table_markdown or "No formatted tables supplied."}\n\n## Figure legends\n{figure_legends.strip() or "No figure legends supplied."}\n\n## Supplementary materials
{supplements.strip() or "None supplied."}

## Submission checklist
""" + "\n".join(
        f"- [{'x' if item in completed else ' '}] {item}" for item in checks
    ) + """

---
Prepared with NeuroLens Manuscript Builder. Verify all claims, citations,
statistics, ethics statements and journal requirements before submission.
"""
    st.metric("Checklist completed", f"{len(completed)} / {len(checks)}")
    st.subheader("Manuscript preview")
    st.markdown(manuscript)
    st.download_button(
        "Download manuscript draft (.md)",
        data=manuscript.encode("utf-8"),
        file_name="neurolens_manuscript_draft.md",
        mime="text/markdown",
        key="mb_download",
    )
    st.caption("Draft is session-based and is not automatically saved to your account.")


def page_research_ethics_governance():
    """Create a session-only research ethics and governance planning checklist."""
    st.title("🛡️ Research Ethics & Study Governance Center")
    st.caption("Organize ethics, consent, privacy and data-governance planning.")
    st.warning(
        "This workspace is an educational planning aid only. It does not grant "
        "ethics approval, determine legal compliance or replace review by an "
        "authorized Research Ethics Committee / IRB, institutional officer or "
        "data-protection specialist. Do not enter participant names or identifiers."
    )

    study_title = st.text_input("Study title", key="reg_title")
    institution = st.text_input("Institution / study sponsor (optional)", key="reg_institution")
    study_type = st.selectbox(
        "Study type",
        ["Human participant research", "Secondary / existing data analysis",
         "Systematic or scoping review", "Laboratory / experimental study",
         "Other / not yet decided"],
        key="reg_type",
    )
    population = st.text_area(
        "Participant group / data population (no personal identifiers)",
        key="reg_population",
    )
    purpose = st.text_area("Study purpose and public benefit", key="reg_purpose")
    risks = st.text_area(
        "Foreseeable risks, burdens and sensitive topics",
        key="reg_risks",
    )
    safeguards = st.text_area(
        "Risk minimization, referral and adverse-event response plan",
        key="reg_safeguards",
    )
    consent = st.text_area(
        "Consent process: information provided, voluntariness, withdrawal and documentation",
        key="reg_consent",
    )
    vulnerable = st.text_area(
        "Additional safeguards for potentially vulnerable participants (if applicable)",
        key="reg_vulnerable",
    )
    privacy = st.text_area(
        "Privacy: data minimization, de-identification, access controls and confidentiality",
        key="reg_privacy",
    )
    storage = st.text_area(
        "Data storage, encryption, access roles, retention period and secure deletion",
        key="reg_storage",
    )
    sharing = st.text_area(
        "Data sharing, transfer, reuse, publication and access conditions",
        key="reg_sharing",
    )
    conflicts = st.text_area(
        "Funding, conflicts of interest and researcher responsibilities",
        key="reg_conflicts",
    )
    approvals = st.text_area(
        "Required institutional / ethics reviews and current approval status",
        key="reg_approvals",
    )

    st.subheader("Governance readiness checklist")
    checklist = [
        "Research question and protocol version are documented",
        "Appropriate ethics committee / IRB pathway has been identified",
        "Approval or exemption will be obtained before regulated activities begin",
        "Participant information and consent materials are prepared where required",
        "Risks, benefits and safeguards have been assessed",
        "Privacy and data minimization measures are documented",
        "Data access, storage, retention and deletion responsibilities are assigned",
        "Data sharing and cross-border transfer conditions are reviewed",
        "Vulnerable-population safeguards are considered where relevant",
        "Funding and conflicts of interest are disclosed",
        "Amendment, incident and adverse-event reporting routes are defined",
    ]
    checked = []
    for i, item in enumerate(checklist):
        if st.checkbox(item, key=f"reg_check_{i}"):
            checked.append(item)

    if not study_title.strip():
        st.info("Enter a study title to prepare the governance planning record.")
        return

    record = f"""# Research Ethics & Study Governance Planning Record

**Study:** {study_title.strip()}
**Institution / sponsor:** {institution.strip() or "Not supplied"}
**Study type:** {study_type}

## Participant group / data population
{population.strip() or "Not supplied."}

## Purpose and public benefit
{purpose.strip() or "Not supplied."}

## Risks and burdens
{risks.strip() or "Not supplied."}

## Risk minimization and response
{safeguards.strip() or "Not supplied."}

## Consent process
{consent.strip() or "Not supplied."}

## Additional participant safeguards
{vulnerable.strip() or "Not supplied."}

## Privacy and confidentiality
{privacy.strip() or "Not supplied."}

## Data storage and lifecycle
{storage.strip() or "Not supplied."}

## Data sharing and reuse
{sharing.strip() or "Not supplied."}

## Funding and conflicts
{conflicts.strip() or "Not supplied."}

## Required reviews and approval status
{approvals.strip() or "Not supplied."}

## Governance readiness checklist
""" + "\n".join(
        f"- [{'x' if item in checked else ' '}] {item}" for item in checklist
    ) + """

---
Planning record only. Confirm applicable local law, institutional policy,
ethics requirements and data-governance obligations with the responsible
authorized bodies before starting research or accessing participant data.
"""
    st.metric("Checklist items marked", f"{len(checked)} / {len(checklist)}")
    st.subheader("Planning record preview")
    st.markdown(record)
    st.download_button(
        "Download governance planning record (.md)",
        data=record.encode("utf-8"),
        file_name="neurolens_research_ethics_governance.md",
        mime="text/markdown",
        key="reg_download",
    )
    st.caption("This planning record remains in the current session; it is not saved to your account.")


def page_research_collaboration_workspace():
    """Plan research collaboration locally without exposing private team records."""
    st.title("🤝 Research Collaboration & Team Workspace")
    st.caption("Organize project scope, roles, tasks, milestones and contributions.")
    st.warning(
        "This workspace is a planning aid. Do not enter passwords, private contact "
        "details, participant identifiers or confidential institutional information. "
        "Entries are held in the current Streamlit session and are not a shared "
        "multi-user project database."
    )

    project = st.text_input("Project title", key="rcw_project")
    objective = st.text_area("Project objective and expected output", key="rcw_objective")
    scope = st.text_area("Scope, boundaries and out-of-scope work", key="rcw_scope")
    collaboration_type = st.selectbox(
        "Collaboration type",
        ["Research team", "Mentorship", "Volunteer collaboration",
         "Paid research work", "Institutional partnership", "Other"],
        key="rcw_type",
    )
    agreement = st.text_area(
        "Agreed terms: compensation / volunteer status, credit, authorship, "
        "IP ownership, confidentiality and communication",
        key="rcw_terms",
    )

    st.subheader("Team roles")
    role_rows = st.number_input(
        "Number of role entries", min_value=1, max_value=12,
        value=3, step=1, key="rcw_role_count",
    )
    roles = []
    for i in range(int(role_rows)):
        with st.expander(f"Role {i + 1}", expanded=(i == 0)):
            role = st.text_input("Role / responsibility", key=f"rcw_role_{i}")
            person = st.text_input(
                "Member label (use initials or a non-identifying label)",
                key=f"rcw_person_{i}",
            )
            duties = st.text_area("Responsibilities and deliverables", key=f"rcw_duties_{i}")
            if role.strip() or person.strip() or duties.strip():
                roles.append((role, person, duties))

    st.subheader("Task and milestone planning")
    task_count = st.number_input(
        "Number of tasks", min_value=1, max_value=20,
        value=3, step=1, key="rcw_task_count",
    )
    tasks = []
    for i in range(int(task_count)):
        with st.expander(f"Task {i + 1}", expanded=(i == 0)):
            task = st.text_input("Task / deliverable", key=f"rcw_task_{i}")
            owner = st.text_input("Responsible member label", key=f"rcw_owner_{i}")
            due = st.text_input("Target date (optional)", key=f"rcw_due_{i}")
            status = st.selectbox(
                "Status", ["Not started", "In progress", "Blocked", "Completed"],
                key=f"rcw_status_{i}",
            )
            if task.strip():
                tasks.append((task, owner, due, status))

    st.subheader("Contribution and communication log")
    contributions = st.text_area(
        "Record completed contributions, dates and evidence (avoid personal data)",
        key="rcw_contributions",
        height=120,
    )
    decisions = st.text_area(
        "Key decisions, unresolved questions and next meeting agenda",
        key="rcw_decisions",
        height=120,
    )
    risks = st.text_area(
        "Project risks, dependencies and mitigation actions",
        key="rcw_risks",
        height=100,
    )

    if not project.strip():
        st.info("Enter a project title to create the collaboration plan.")
        return

    role_text = "\n".join(
        f"- {r}: {p or 'Unassigned'} — {d or 'Responsibilities not supplied'}"
        for r, p, d in roles
    ) or "No roles recorded."
    task_text = "\n".join(
        f"- {t} | Owner: {o or 'Unassigned'} | Target: {d or 'Not set'} | Status: {s}"
        for t, o, d, s in tasks
    ) or "No tasks recorded."

    plan = f"""# Research Collaboration Plan

## Project
{project.strip()}

## Objective and expected output
{objective.strip() or "Not supplied."}

## Scope and boundaries
{scope.strip() or "Not supplied."}

## Collaboration type
{collaboration_type}

## Agreed terms
{agreement.strip() or "Not supplied. Clarify before work begins."}

## Team roles
{role_text}

## Tasks and milestones
{task_text}

## Contribution log
{contributions.strip() or "No contributions recorded."}

## Decisions and next agenda
{decisions.strip() or "Not supplied."}

## Risks and dependencies
{risks.strip() or "Not supplied."}

---
Planning document only. Confirm responsibilities, compensation, authorship,
confidentiality and intellectual-property terms in writing with all parties.
"""
    st.subheader("Collaboration plan preview")
    st.markdown(plan)
    st.download_button(
        "Download collaboration plan (.md)",
        data=plan.encode("utf-8"),
        file_name="neurolens_research_collaboration_plan.md",
        mime="text/markdown",
        key="rcw_download",
    )
    st.caption("This draft is session-only; it does not invite members or synchronize team data.")


def render_world_hub(title, subtitle, routes, permission):
    """Render a world hub only when the signed-in role permits entry."""
    if not require_neurolens_permission(
        permission,
        "Please sign in with an account that has access to this NeuroWorld pathway.",
    ):
        return

    st.title(title)
    st.caption(subtitle)
    st.markdown(
        '<div class="neuro-hero"><h3>Your space, your next step</h3>'
        '<p>Choose a workspace below. Features open their existing module; '
        'availability and access rules remain controlled by that module.</p></div>',
        unsafe_allow_html=True,
    )
    columns = st.columns(2)
    for index, (label, description, destination) in enumerate(routes):
        with columns[index % 2]:
            st.markdown(
                f'<div class="neuro-card" style="min-height:145px;">'
                f'<h4>{label}</h4><p>{description}</p></div>',
                unsafe_allow_html=True,
            )
            if st.button(
                f"Open {label}",
                key=f"world_{title}_{index}",
                use_container_width=True,
            ):
                st.session_state.page = destination
                st.rerun()


def render_world_connection_panels(world):
    """Render account-scoped incoming and outgoing request controls."""
    world_key = str(world or "").strip().lower()
    if world_key not in ("social", "professional") or not require_login():
        return

    st.subheader("Connection requests")
    blocked_records = list_my_world_blocks(world_key)
    if blocked_records:
        with st.expander(f"Blocked members ({len(blocked_records)})"):
            for blocked in blocked_records:
                blocked_name = str(blocked.get("blocked_display_name") or "NeuroLens member")
                st.write(f"**{blocked_name}**")
                if st.button("Unblock", key=f"unblock_{world_key}_{blocked['id']}"):
                    ok, message = unblock_world_member(blocked["id"])
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()

    incoming = list_my_world_connection_requests("incoming", world_key)
    outgoing = list_my_world_connection_requests("outgoing", world_key)

    with st.expander(f"Incoming requests ({len([r for r in incoming if r['status'] == 'pending'])})", expanded=True):
        pending_incoming = [r for r in incoming if r["status"] == "pending"]
        if not pending_incoming:
            st.caption("No pending incoming requests.")
        for request in pending_incoming:
            name = str(request.get("other_display_name") or "NeuroLens member")
            st.write(f"**{name}** wants to connect.")
            accept_col, decline_col = st.columns(2)
            if accept_col.button("Accept", key=f"accept_{world_key}_{request['id']}"):
                ok, message = respond_world_connection_request(request["id"], "accepted")
                (st.success if ok else st.error)(message)
                if ok:
                    st.rerun()
            if decline_col.button("Decline", key=f"decline_{world_key}_{request['id']}"):
                ok, message = respond_world_connection_request(request["id"], "declined")
                (st.success if ok else st.error)(message)
                if ok:
                    st.rerun()

    with st.expander(f"Outgoing requests ({len([r for r in outgoing if r['status'] == 'pending'])})"):
        pending_outgoing = [r for r in outgoing if r["status"] == "pending"]
        if not pending_outgoing:
            st.caption("No pending outgoing requests.")
        for request in pending_outgoing:
            name = str(request.get("other_display_name") or "NeuroLens member")
            cancel_col, info_col = st.columns([1, 3])
            cancel_col.write(f"To: **{name}**")
            if info_col.button("Cancel request", key=f"cancel_{world_key}_{request['id']}"):
                ok, message = cancel_world_connection_request(request["id"])
                (st.success if ok else st.error)(message)
                if ok:
                    st.rerun()

    accepted = [r for r in incoming + outgoing if r["status"] == "accepted"]
    if accepted:
        with st.expander(f"Your {label if 'label' in locals() else world_key.title()} connections ({len(accepted)})"):
            seen = set()
            for request in accepted:
                name = str(request.get("other_display_name") or "NeuroLens member")
                identity = (name, request["world"])
                if identity in seen:
                    continue
                seen.add(identity)
                st.write(f"**{name}**")
                st.caption(f"Connected in {request['world'].title()} World")

    accepted = [r for r in incoming + outgoing if r["status"] == "accepted"]
    if accepted:
        with st.expander(f"Messages with connections ({len(accepted)})"):
            seen_pairs = set()
            for request in accepted:
                other_id = request.get("other_user_id")
                pair = (other_id, request["world"])
                if not other_id or pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                name = str(request.get("other_display_name") or "NeuroLens member")
                unread_count = count_unread_world_messages(other_id, world_key)
                st.markdown(f"**{name}**")
                if unread_count:
                    st.caption(f"{unread_count} unread message(s)")
                messages = get_world_direct_messages(other_id, world_key, limit=30)
                mark_world_messages_read(other_id, world_key)
                for message in reversed(messages):
                    sender_label = "You" if message["sender_id"] == st.session_state.user_id else name
                    st.caption(f"{sender_label} · {message['created_at']}")
                    st.write(message["message_text"])
                    if message["sender_id"] != st.session_state.user_id:
                        with st.expander("Report this message"):
                            report_reason = st.text_input(
                                "Reason for report",
                                key=f"report_reason_{world_key}_{message['id']}",
                                max_chars=500,
                            )
                            if st.button("Submit report", key=f"report_message_{world_key}_{message['id']}"):
                                ok, report_message = report_world_message(message["id"], report_reason)
                                (st.success if ok else st.error)(report_message)
                draft_key = f"world_message_draft_{world_key}_{other_id}"
                draft = st.text_area(
                    f"Message to {name}",
                    key=draft_key,
                    max_chars=2000,
                    height=90,
                )
                send_col, block_col = st.columns([2, 1])
                if send_col.button("Send message", key=f"send_world_message_{world_key}_{other_id}"):
                    ok, message = send_world_direct_message(other_id, world_key, draft)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                if block_col.button("Block member", key=f"block_world_member_{world_key}_{other_id}"):
                    ok, message = block_world_member(other_id, world_key)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                st.divider()

    history = [r for r in incoming + outgoing if r["status"] in ("declined", "cancelled")]
    if history:
        with st.expander("Recent request history"):
            for request in history[:20]:
                name = str(request.get("other_display_name") or "NeuroLens member")
                st.caption(f"{name} · {request['status'].title()} · {request['created_at']}")


def send_professional_project_invite(invitee_id, project_title, project_summary=""):
    """Send a project invitation only to an accepted Professional World connection."""
    if not require_login():
        return False, "Please sign in first."
    inviter_id = st.session_state.user_id
    title = str(project_title or "").strip()
    summary = str(project_summary or "").strip()
    if not (3 <= len(title) <= 120) or len(summary) > 1000:
        return False, "Project title must be 3–120 characters; summary must be at most 1,000."
    if not world_members_are_connected(inviter_id, invitee_id, "professional"):
        return False, "A project invitation requires an accepted Professional World connection."
    if world_members_blocked(inviter_id, invitee_id, "professional"):
        return False, "This invitation cannot be sent because a member is blocked."
    prefs = get_world_privacy_preferences(invitee_id)
    if not prefs or not prefs.get("professional_discoverable"):
        return False, "This member is not currently discoverable in Professional World."
    invite_id = secrets.token_hex(16)
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_collaboration_invites
        (id, inviter_id, invitee_id, project_title, project_summary, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)""",
        (invite_id, inviter_id, invitee_id, title, summary, now, now),
    )
    if ok:
        create_audit_log(inviter_id, "professional_project_invite_sent")
        return True, "Project invitation sent."
    return False, "Invitation could not be sent. A matching pending invitation may already exist."


def list_professional_project_invites(direction="incoming", status="pending"):
    if not require_login():
        return []
    user_id = st.session_state.user_id
    direction = str(direction or "").lower()
    if direction not in ("incoming", "outgoing"):
        return []
    owner_col = "invitee_id" if direction == "incoming" else "inviter_id"
    other_col = "inviter_id" if direction == "incoming" else "invitee_id"
    if status not in ("pending", "accepted", "declined", "cancelled", "all"):
        status = "pending"
    status_sql = "" if status == "all" else " AND i.status = ?"
    params = (user_id,) if status == "all" else (user_id, status)
    return db_fetch_all(
        f"""SELECT i.*, u.display_name AS other_display_name
        FROM professional_collaboration_invites AS i
        JOIN users AS u ON u.id = i.{other_col}
        WHERE i.{owner_col} = ? {status_sql}
        ORDER BY i.created_at DESC LIMIT 100""",
        params,
    )


def respond_professional_project_invite(invite_id, response):
    if not require_login():
        return False, "Please sign in first."
    response = str(response or "").lower()
    if response not in ("accepted", "declined"):
        return False, "Invalid invitation response."
    user_id = st.session_state.user_id
    invite = db_fetch_one(
        "SELECT * FROM professional_collaboration_invites WHERE id = ? AND invitee_id = ? AND status = 'pending'",
        (invite_id, user_id),
    )
    if not invite:
        return False, "Pending invitation not found for this account."
    if world_members_blocked(user_id, invite["inviter_id"], "professional"):
        return False, "This invitation cannot be accepted while a member is blocked."
    now = datetime.now().isoformat()
    ok = db_execute(
        "UPDATE professional_collaboration_invites SET status = ?, updated_at = ? WHERE id = ? AND invitee_id = ? AND status = 'pending'",
        (response, now, invite_id, user_id),
    )
    if not ok:
        return False, "Invitation could not be updated."
    if response == "accepted":
        team_id = secrets.token_hex(16)
        team_ok = db_execute(
            """INSERT OR IGNORE INTO professional_project_teams
            (id, source_invite_id, owner_id, title, summary, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'active', ?)""",
            (team_id, invite_id, invite["inviter_id"], invite["project_title"], invite["project_summary"], now),
        )
        saved_team = db_fetch_one(
            "SELECT id FROM professional_project_teams WHERE source_invite_id = ?",
            (invite_id,),
        )
        if not team_ok or not saved_team:
            return False, "Invitation accepted, but team setup needs owner review."
        db_execute(
            """INSERT OR IGNORE INTO professional_project_team_members
            (team_id, user_id, member_role, joined_at) VALUES (?, ?, 'owner', ?)""",
            (saved_team["id"], invite["inviter_id"], now),
        )
        db_execute(
            """INSERT OR IGNORE INTO professional_project_team_members
            (team_id, user_id, member_role, joined_at) VALUES (?, ?, 'contributor', ?)""",
            (saved_team["id"], user_id, now),
        )
    create_audit_log(user_id, "professional_project_invite_" + response)
    return True, "Invitation " + response + ("; project team created." if response == "accepted" else ".")


def list_my_professional_project_teams():
    """Return only teams where the authenticated account is a member."""
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT t.id, t.title, t.summary, t.status, t.created_at,
                  tm.member_role,
                  (SELECT COUNT(*) FROM professional_project_team_members AS m
                   WHERE m.team_id = t.id) AS member_count
        FROM professional_project_teams AS t
        JOIN professional_project_team_members AS tm ON tm.team_id = t.id
        WHERE tm.user_id = ?
        ORDER BY t.created_at DESC LIMIT 100""",
        (st.session_state.user_id,),
    )


def list_professional_project_team_members(team_id):
    if not require_login():
        return []
    user_id = st.session_state.user_id
    membership = db_fetch_one(
        "SELECT team_id FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (team_id, user_id),
    )
    if not membership:
        return []
    return db_fetch_all(
        """SELECT u.id AS user_id, u.display_name, m.member_role, m.joined_at
        FROM professional_project_team_members AS m
        JOIN users AS u ON u.id = m.user_id
        WHERE m.team_id = ? ORDER BY
        CASE m.member_role WHEN 'owner' THEN 0 WHEN 'lead' THEN 1 ELSE 2 END,
        lower(u.display_name)""",
        (team_id,),
    )


def leave_professional_project_team(team_id):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    team = db_fetch_one(
        """SELECT t.id, t.owner_id, m.member_role FROM professional_project_teams t
        JOIN professional_project_team_members m ON m.team_id = t.id
        WHERE t.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id),
    )
    if not team:
        return False, "Active team membership not found."
    if team["owner_id"] == user_id or team["member_role"] == "owner":
        return False, "The project owner cannot leave until ownership transfer is supported."
    db_execute(
        "UPDATE professional_project_tasks SET assigned_to = NULL, updated_at = ? WHERE team_id = ? AND assigned_to = ?",
        (datetime.now().isoformat(), team_id, user_id),
    )
    ok = db_execute(
        "DELETE FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (team_id, user_id),
    )
    if ok:
        create_audit_log(user_id, "professional_project_team_left")
        return True, "You left the project team. Your assigned tasks were returned to the unassigned queue."
    return False, "Could not leave the project team."


def remove_professional_project_member(team_id, member_id):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    owner = db_fetch_one(
        "SELECT id FROM professional_project_teams WHERE id = ? AND owner_id = ? AND status = 'active'",
        (team_id, user_id),
    )
    target = db_fetch_one(
        "SELECT member_role FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (team_id, member_id),
    )
    if not owner or not target or member_id == user_id or target["member_role"] == "owner":
        return False, "Only the active project owner can remove another non-owner member."
    db_execute(
        "UPDATE professional_project_tasks SET assigned_to = NULL, updated_at = ? WHERE team_id = ? AND assigned_to = ?",
        (datetime.now().isoformat(), team_id, member_id),
    )
    ok = db_execute(
        "DELETE FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (team_id, member_id),
    )
    if ok:
        create_audit_log(user_id, "professional_project_member_removed")
        return True, "Member removed. Their assigned tasks are now unassigned."
    return False, "Could not remove this member."


def update_professional_team_member_role(team_id, member_id, new_role):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    role = str(new_role or "").lower()
    if role not in ("lead", "contributor", "observer"):
        return False, "Choose a valid team role."
    owner = db_fetch_one(
        "SELECT id FROM professional_project_teams WHERE id = ? AND owner_id = ? AND status = 'active'",
        (team_id, user_id),
    )
    target = db_fetch_one(
        "SELECT user_id FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (team_id, member_id),
    )
    if not owner or not target or member_id == user_id:
        return False, "Only the project owner can update another member's role."
    ok = db_execute(
        "UPDATE professional_project_team_members SET member_role = ? WHERE team_id = ? AND user_id = ?",
        (role, team_id, member_id),
    )
    if ok:
        create_audit_log(user_id, "professional_team_member_role_updated")
        return True, "Team role updated."
    return False, "Role update failed."


def create_professional_project_task(team_id, title, description="", assigned_to=None, due_date=None):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    title = str(title or "").strip()
    description = str(description or "").strip()
    if not (3 <= len(title) <= 160) or len(description) > 1500:
        return False, "Task title must be 3–160 characters; description up to 1,500."
    team = db_fetch_one(
        """SELECT t.id FROM professional_project_teams AS t
        JOIN professional_project_team_members AS m ON m.team_id = t.id
        WHERE t.id = ? AND m.user_id = ? AND t.status = 'active'
          AND m.member_role IN ('owner', 'lead')""",
        (team_id, user_id),
    )
    if not team:
        return False, "Only the project owner or team lead can create tasks."
    if assigned_to:
        assignee = db_fetch_one(
            "SELECT user_id FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
            (team_id, assigned_to),
        )
        if not assignee:
            return False, "Task assignee must already be a member of this team."
    due = str(due_date or "").strip() or None
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            return False, "Use a valid due date."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_project_tasks
        (id, team_id, title, description, assigned_to, due_date, status, created_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'not_started', ?, ?, ?)""",
        (secrets.token_hex(16), team_id, title, description, assigned_to, due, user_id, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_project_task_created")
        return True, "Task created."
    return False, "Task could not be created."


def list_professional_project_tasks(team_id):
    if not require_login():
        return []
    user_id = st.session_state.user_id
    return db_fetch_all(
        """SELECT t.*, u.display_name AS assignee_name
        FROM professional_project_tasks AS t
        JOIN professional_project_team_members AS viewer
          ON viewer.team_id = t.team_id AND viewer.user_id = ?
        LEFT JOIN users AS u ON u.id = t.assigned_to
        WHERE t.team_id = ?
        ORDER BY CASE t.status WHEN 'blocked' THEN 0 WHEN 'in_progress' THEN 1
             WHEN 'not_started' THEN 2 ELSE 3 END, t.created_at DESC""",
        (user_id, team_id),
    )


def update_professional_project_task_status(task_id, new_status):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    status = str(new_status or "").lower()
    if status not in ("not_started", "in_progress", "blocked", "completed"):
        return False, "Choose a valid task status."
    task = db_fetch_one(
        """SELECT t.id, t.assigned_to, t.team_id
        FROM professional_project_tasks AS t
        JOIN professional_project_team_members AS m ON m.team_id = t.team_id
        WHERE t.id = ? AND m.user_id = ? AND EXISTS (
            SELECT 1 FROM professional_project_teams active_team
            WHERE active_team.id = t.team_id AND active_team.status = 'active'
        )""",
        (task_id, user_id),
    )
    if not task:
        return False, "Task not found in one of your teams."
    role = db_fetch_one(
        "SELECT member_role FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (task["team_id"], user_id),
    )
    if task["assigned_to"] != user_id and role.get("member_role") not in ("owner", "lead"):
        return False, "Only the assignee, project owner or team lead can update this task."
    ok = db_execute(
        "UPDATE professional_project_tasks SET status = ?, updated_at = ? WHERE id = ?",
        (status, datetime.now().isoformat(), task_id),
    )
    if ok:
        create_audit_log(user_id, "professional_project_task_status_updated")
        return True, "Task status updated."
    return False, "Task status could not be updated."


def add_professional_project_update(team_id, body, entry_type="progress", task_id=None):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    body = str(body or "").strip()
    kind = str(entry_type or "").lower()
    if not body or len(body) > 2000:
        return False, "Update must contain 1–2,000 characters."
    if kind not in ("progress", "contribution", "decision", "risk"):
        return False, "Choose a valid update type."
    membership = db_fetch_one(
        "SELECT team_id FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (team_id, user_id),
    )
    if not membership:
        return False, "Only project team members can add updates."
    if task_id:
        task = db_fetch_one(
            "SELECT id FROM professional_project_tasks WHERE id = ? AND team_id = ?",
            (task_id, team_id),
        )
        if not task:
            return False, "Choose a task from this project."
    ok = db_execute(
        """INSERT INTO professional_project_updates
        (id, team_id, task_id, author_id, entry_type, body, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (secrets.token_hex(16), team_id, task_id or None, user_id, kind, body, datetime.now().isoformat()),
    )
    if ok:
        create_audit_log(user_id, "professional_project_update_added")
        return True, "Project update recorded."
    return False, "Update could not be saved."


def list_professional_project_updates(team_id, limit=30):
    if not require_login():
        return []
    user_id = st.session_state.user_id
    return db_fetch_all(
        """SELECT p.entry_type, p.body, p.created_at, u.display_name,
                  t.title AS task_title
        FROM professional_project_updates AS p
        JOIN professional_project_team_members AS viewer
          ON viewer.team_id = p.team_id AND viewer.user_id = ?
        JOIN users AS u ON u.id = p.author_id
        LEFT JOIN professional_project_tasks AS t ON t.id = p.task_id
        WHERE p.team_id = ?
        ORDER BY p.created_at DESC LIMIT ?""",
        (user_id, team_id, max(1, min(int(limit), 100))),
    )


def get_professional_project_progress(team_id):
    if not require_login():
        return None
    user_id = st.session_state.user_id
    membership = db_fetch_one(
        "SELECT team_id FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (team_id, user_id),
    )
    if not membership:
        return None
    result = db_fetch_one(
        """SELECT COUNT(*) AS total,
           SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed,
           SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress,
           SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked
        FROM professional_project_tasks WHERE team_id = ?""",
        (team_id,),
    ) or {}
    total = int(result.get("total") or 0)
    completed = int(result.get("completed") or 0)
    return {
        "total": total,
        "completed": completed,
        "in_progress": int(result.get("in_progress") or 0),
        "blocked": int(result.get("blocked") or 0),
        "percent": round(completed * 100 / total) if total else 0,
    }


def get_professional_team_reporting(team_id):
    """Return a member-scoped summary of tasks, deliverables and milestones."""
    if not require_login():
        return None
    user_id = st.session_state.user_id
    member = db_fetch_one(
        """SELECT t.id, t.title, t.status, m.member_role
        FROM professional_project_teams t
        JOIN professional_project_team_members m ON m.team_id = t.id
        WHERE t.id = ? AND m.user_id = ?""",
        (team_id, user_id),
    )
    if not member:
        return None
    tasks = db_fetch_one(
        """SELECT COUNT(*) AS total,
           SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed,
           SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress,
           SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked
        FROM professional_project_tasks WHERE team_id = ?""", (team_id,)
    ) or {}
    deliverables = db_fetch_one(
        """SELECT COUNT(*) AS total,
           SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed,
           SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress,
           SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked,
           SUM(CASE WHEN due_date IS NOT NULL AND due_date < ? AND status != 'completed' THEN 1 ELSE 0 END) AS overdue
        FROM professional_team_deliverables WHERE team_id = ?""",
        (date.today().isoformat(), team_id),
    ) or {}
    milestones = db_fetch_one(
        """SELECT COUNT(*) AS total,
           SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed,
           SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress,
           SUM(CASE WHEN status = 'at_risk' THEN 1 ELSE 0 END) AS at_risk,
           SUM(CASE WHEN due_date IS NOT NULL AND due_date < ? AND status != 'completed' THEN 1 ELSE 0 END) AS overdue
        FROM professional_team_milestones WHERE team_id = ?""",
        (date.today().isoformat(), team_id),
    ) or {}
    partners = db_fetch_one(
        "SELECT COUNT(*) AS total FROM professional_team_partner_organisations WHERE team_id = ?",
        (team_id,),
    ) or {}
    def number(row, key):
        return int(row.get(key) or 0)
    return {
        "team_id": member["id"],
        "title": member["title"],
        "team_status": member["status"],
        "role": member["member_role"],
        "tasks_total": number(tasks, "total"),
        "tasks_completed": number(tasks, "completed"),
        "tasks_in_progress": number(tasks, "in_progress"),
        "tasks_blocked": number(tasks, "blocked"),
        "deliverables_total": number(deliverables, "total"),
        "deliverables_completed": number(deliverables, "completed"),
        "deliverables_in_progress": number(deliverables, "in_progress"),
        "deliverables_blocked": number(deliverables, "blocked"),
        "deliverables_overdue": number(deliverables, "overdue"),
        "milestones_total": number(milestones, "total"),
        "milestones_completed": number(milestones, "completed"),
        "milestones_in_progress": number(milestones, "in_progress"),
        "milestones_at_risk": number(milestones, "at_risk"),
        "milestones_overdue": number(milestones, "overdue"),
        "partners_total": number(partners, "total"),
    }


def get_professional_team_partner_performance(team_id):
    """Aggregate linked deliverables by partner for current active team members."""
    if not require_login():
        return []
    membership = db_fetch_one(
        """SELECT t.id FROM professional_project_teams t
        JOIN professional_project_team_members m ON m.team_id = t.id
        WHERE t.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, st.session_state.user_id),
    )
    if not membership:
        return []
    rows = db_fetch_all(
        """SELECT p.id AS partner_id, p.organisation_name, p.country,
          COUNT(d.id) AS deliverables_total,
          SUM(CASE WHEN d.status = 'completed' THEN 1 ELSE 0 END) AS completed,
          SUM(CASE WHEN d.status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress,
          SUM(CASE WHEN d.status = 'blocked' THEN 1 ELSE 0 END) AS blocked,
          SUM(CASE WHEN d.due_date IS NOT NULL AND d.due_date < ?
                   AND d.status != 'completed' THEN 1 ELSE 0 END) AS overdue
        FROM professional_team_partner_organisations p
        LEFT JOIN professional_team_deliverables d
          ON d.partner_org_id = p.id AND d.team_id = p.team_id
        WHERE p.team_id = ?
        GROUP BY p.id, p.organisation_name, p.country
        ORDER BY overdue DESC, blocked DESC, p.organisation_name COLLATE NOCASE""",
        (date.today().isoformat(), team_id),
    )
    result = []
    for row in rows:
        total = int(row.get('deliverables_total') or 0)
        completed = int(row.get('completed') or 0)
        result.append({
            'partner_id': row['partner_id'],
            'organisation_name': row['organisation_name'],
            'country': row['country'],
            'deliverables_total': total,
            'completed': completed,
            'in_progress': int(row.get('in_progress') or 0),
            'blocked': int(row.get('blocked') or 0),
            'overdue': int(row.get('overdue') or 0),
            'completion_percent': round(completed * 100 / total) if total else 0,
        })
    return result

def add_professional_team_knowledge_output(team_id, output_type, title, description="", status="planned", external_url="", doi=""):
    """Record a team knowledge output; entries are member-submitted and not externally verified."""
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    membership = db_fetch_one(
        """SELECT m.member_role FROM professional_project_team_members m
        JOIN professional_project_teams t ON t.id = m.team_id
        WHERE m.team_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id),
    )
    if not membership:
        return False, "Only active project members can add knowledge outputs."
    output_type = str(output_type or "").strip().lower()
    title = str(title or "").strip()
    description = str(description or "").strip()
    status = str(status or "").strip().lower()
    external_url = str(external_url or "").strip()
    doi = str(doi or "").strip()
    allowed_types = {"manuscript", "publication", "preprint", "dataset", "protocol", "poster", "software", "report", "other"}
    allowed_statuses = {"planned", "in_progress", "submitted", "accepted", "published", "archived"}
    if output_type not in allowed_types or status not in allowed_statuses or not 3 <= len(title) <= 200 or len(description) > 2000 or len(doi) > 150:
        return False, "Check output type, title, status, description and DOI."
    if external_url and not re.fullmatch(r"https://[^\s]+", external_url, flags=re.IGNORECASE):
        return False, "External links must use HTTPS."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_knowledge_outputs
        (id, team_id, output_type, title, description, status, external_url, doi, created_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (secrets.token_hex(16), team_id, output_type, title, description, status, external_url, doi, user_id, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_knowledge_output_added")
        return True, "Research output record added."
    return False, "Could not save the research output."


def list_professional_team_knowledge_outputs(team_id):
    if not require_login():
        return []
    membership = db_fetch_one(
        """SELECT 1 AS allowed FROM professional_project_team_members m
        JOIN professional_project_teams t ON t.id = m.team_id
        WHERE m.team_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, st.session_state.user_id),
    )
    if not membership:
        return []
    return db_fetch_all(
        """SELECT o.id, o.output_type, o.title, o.description, o.status, o.external_url, o.doi,
        o.created_at, o.updated_at, u.display_name AS submitted_by,
        (SELECT r.status FROM professional_team_output_reviews r
         WHERE r.output_id = o.id ORDER BY r.updated_at DESC LIMIT 1) AS review_status,
        (SELECT r.reviewer_note FROM professional_team_output_reviews r
         WHERE r.output_id = o.id ORDER BY r.updated_at DESC LIMIT 1) AS review_note
        FROM professional_team_knowledge_outputs o
        JOIN users u ON u.id = o.created_by
        WHERE o.team_id = ? ORDER BY o.updated_at DESC LIMIT 100""",
        (team_id,),
    )


def lookup_crossref_doi_metadata(doi):
    """Fetch a single DOI record from Crossref; this is metadata retrieval, not authorship verification."""
    doi_text = str(doi or "").strip()
    doi_text = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi_text, flags=re.IGNORECASE)
    doi_text = re.sub(r"^doi:\s*", "", doi_text, flags=re.IGNORECASE).strip()
    if not re.fullmatch(r"10\.\d{4,9}/[^\s]+", doi_text, flags=re.IGNORECASE):
        return {"ok": False, "message": "Enter a valid DOI such as 10.xxxx/example."}
    cache = st.session_state.setdefault("crossref_doi_cache", {})
    cache_key = doi_text.lower()
    if cache_key in cache:
        cached = dict(cache[cache_key])
        cached["cached"] = True
        return cached
    url = "https://api.crossref.org/works/" + quote(doi_text, safe="")
    request = Request(url, headers={"User-Agent": "NeuroLens/1.0 (research metadata lookup)", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        record = payload.get("message", {})
        titles = record.get("title") or []
        authors = record.get("author") or []
        date_parts = (record.get("published-print") or record.get("published-online") or record.get("created") or {}).get("date-parts") or []
        date_text = "-".join(str(part) for part in date_parts[0]) if date_parts else ""
        result = {
            "ok": True,
            "doi": record.get("DOI", doi_text),
            "title": titles[0] if titles else "",
            "authors": [" ".join(part for part in [a.get("given", ""), a.get("family", "")] if part) for a in authors[:20]],
            "journal": (record.get("container-title") or [""])[0],
            "publisher": record.get("publisher", ""),
            "published": date_text,
            "type": record.get("type", ""),
            "url": record.get("URL", ""),
            "indexed_citations": int(record.get("is-referenced-by-count") or 0),
            "source": "Crossref REST API",
            "cached": False,
        }
        cache[cache_key] = result
        return result
    except Exception as exc:
        try:
            from urllib.error import HTTPError, URLError
            if isinstance(exc, HTTPError) and exc.code == 404:
                message = "No Crossref record found for this DOI. It may belong to another registration agency."
            elif isinstance(exc, HTTPError) and exc.code == 429:
                message = "Crossref rate limit reached. Please wait before trying again."
            elif isinstance(exc, URLError):
                message = "Crossref could not be reached. Check the app's network connection and retry later."
            else:
                message = "Crossref metadata lookup failed. Please retry later."
        except Exception:
            message = "Crossref metadata lookup failed. Please retry later."
        return {"ok": False, "message": message}


def lookup_datacite_doi_metadata(doi):
    """Retrieve public DataCite DOI metadata; does not verify authorship or peer review."""
    doi_text = str(doi or "").strip()
    doi_text = re.sub(r"^https?://(dx\\.)?doi\\.org/", "", doi_text, flags=re.IGNORECASE)
    doi_text = re.sub(r"^doi:\\s*", "", doi_text, flags=re.IGNORECASE).strip()
    if not re.fullmatch(r"10\\.\\d{4,9}/[^\\s]+", doi_text, flags=re.IGNORECASE):
        return {"ok": False, "message": "Enter a valid DOI such as 10.xxxx/example."}
    cache = st.session_state.setdefault("datacite_doi_cache", {})
    cache_key = doi_text.lower()
    if cache_key in cache:
        cached = dict(cache[cache_key])
        cached["cached"] = True
        return cached
    url = "https://api.datacite.org/dois/" + quote(doi_text, safe="")
    request = Request(url, headers={"User-Agent": "NeuroLens/1.0 (public DOI metadata lookup)", "Accept": "application/vnd.api+json, application/json"})
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        record = payload.get("data", {})
        attrs = record.get("attributes", {})
        titles = attrs.get("titles") or []
        creators = attrs.get("creators") or []
        creator_names = []
        for creator in creators[:20]:
            name = creator.get("name") or " ".join(part for part in [creator.get("givenName", ""), creator.get("familyName", "")] if part)
            if name:
                creator_names.append(name)
        container = attrs.get("container") or {}
        result = {
            "ok": True,
            "doi": attrs.get("doi") or record.get("id", doi_text),
            "title": (titles[0].get("title", "") if titles else ""),
            "authors": creator_names,
            "journal": container.get("title", ""),
            "publisher": attrs.get("publisher", ""),
            "published": str(attrs.get("publicationYear") or ""),
            "type": ((attrs.get("types") or {}).get("resourceTypeGeneral") or attrs.get("resourceType") or ""),
            "url": attrs.get("url", ""),
            "state": attrs.get("state", ""),
            "source": "DataCite REST API",
            "cached": False,
        }
        cache[cache_key] = result
        return result
    except Exception as exc:
        try:
            from urllib.error import HTTPError, URLError
            if isinstance(exc, HTTPError) and exc.code == 404:
                message = "No public DataCite record found for this DOI. It may be registered with another agency."
            elif isinstance(exc, HTTPError) and exc.code == 429:
                message = "DataCite rate limit reached. Please wait before trying again."
            elif isinstance(exc, URLError):
                message = "DataCite could not be reached. Check the app network connection and retry later."
            else:
                message = "DataCite metadata lookup failed. Please retry later."
        except Exception:
            message = "DataCite metadata lookup failed. Please retry later."
        return {"ok": False, "message": message}


def request_professional_team_output_review(output_id):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    output = db_fetch_one(
        """SELECT o.id, o.team_id FROM professional_team_knowledge_outputs o
        JOIN professional_project_team_members m ON m.team_id = o.team_id
        JOIN professional_project_teams t ON t.id = o.team_id
        WHERE o.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (str(output_id or ""), user_id),
    )
    if not output:
        return False, "Active project membership is required."
    existing = db_fetch_one(
        """SELECT id FROM professional_team_output_reviews
        WHERE output_id = ? AND status IN ('pending','needs_info')""",
        (output["id"],),
    )
    if existing:
        return False, "A review request is already pending or needs more information."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_output_reviews
        (id, output_id, team_id, requested_by, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
        (secrets.token_hex(16), output["id"], output["team_id"], user_id, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_output_review_requested")
        return True, "Research output review request submitted to the owner."
    return False, "Could not submit the review request."


def owner_list_professional_output_reviews(limit=100):
    if not require_neurolens_permission("manage_platform"):
        return []
    return db_fetch_all(
        """SELECT r.id AS review_id, r.status AS review_status, r.reviewer_note,
        r.created_at AS requested_at, o.id AS output_id, o.output_type, o.title,
        o.description, o.status AS output_status, o.external_url, o.doi,
        t.title AS project_title, u.display_name AS requester_name
        FROM professional_team_output_reviews r
        JOIN professional_team_knowledge_outputs o ON o.id = r.output_id
        JOIN professional_project_teams t ON t.id = r.team_id
        JOIN users u ON u.id = r.requested_by
        WHERE r.status IN ('pending','needs_info')
        ORDER BY r.created_at ASC LIMIT ?""",
        (max(1, min(int(limit or 100), 200)),),
    ) or []


def owner_review_professional_output(review_id, decision, note=""):
    if not require_neurolens_permission("manage_platform"):
        return False, "Owner permission required."
    decision = str(decision or "").strip().lower()
    note = str(note or "").strip()
    if decision not in ("verified", "needs_info", "not_verified") or len(note) > 1500:
        return False, "Choose a valid review decision and note."
    changed = db_execute(
        """UPDATE professional_team_output_reviews
        SET status = ?, reviewer_note = ?, reviewed_by = ?, updated_at = ?
        WHERE id = ? AND status IN ('pending','needs_info')""",
        (decision, note, st.session_state.user_id, datetime.now().isoformat(), str(review_id or "")),
    )
    if changed:
        create_audit_log(st.session_state.user_id, "professional_team_output_review:" + decision)
        return True, "Research output review updated."
    return False, "Review was not updated; it may already have been handled."


def get_professional_team_contribution_intelligence(team_id):
    """Summarise recorded activity and assigned work for current active team members."""
    if not require_login():
        return []
    viewer_id = st.session_state.user_id
    membership = db_fetch_one(
        """SELECT t.id FROM professional_project_teams t
        JOIN professional_project_team_members m ON m.team_id = t.id
        WHERE t.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, viewer_id),
    )
    if not membership:
        return []
    rows = db_fetch_all(
        """SELECT m.user_id, u.display_name, m.member_role, m.joined_at,
          (SELECT COUNT(*) FROM professional_project_updates p
           WHERE p.team_id = m.team_id AND p.author_id = m.user_id) AS updates_total,
          (SELECT COUNT(*) FROM professional_project_updates p
           WHERE p.team_id = m.team_id AND p.author_id = m.user_id
             AND p.entry_type = 'contribution') AS contribution_entries,
          (SELECT COUNT(*) FROM professional_project_tasks t
           WHERE t.team_id = m.team_id AND t.assigned_to = m.user_id) AS tasks_assigned,
          (SELECT COUNT(*) FROM professional_project_tasks t
           WHERE t.team_id = m.team_id AND t.assigned_to = m.user_id
             AND t.status = 'completed') AS tasks_completed,
          (SELECT COUNT(*) FROM professional_team_deliverables d
           WHERE d.team_id = m.team_id AND d.assigned_to = m.user_id) AS deliverables_assigned,
          (SELECT COUNT(*) FROM professional_team_deliverables d
           WHERE d.team_id = m.team_id AND d.assigned_to = m.user_id
             AND d.status = 'completed') AS deliverables_completed,
          (SELECT MAX(p.created_at) FROM professional_project_updates p
           WHERE p.team_id = m.team_id AND p.author_id = m.user_id) AS last_update
        FROM professional_project_team_members m
        JOIN users u ON u.id = m.user_id
        WHERE m.team_id = ?
        ORDER BY updates_total DESC, tasks_completed DESC, u.display_name COLLATE NOCASE""",
        (team_id,),
    )
    result = []
    for row in rows:
        result.append({
            'member_id': row['user_id'],
            'display_name': row['display_name'],
            'role': row['member_role'],
            'updates_total': int(row.get('updates_total') or 0),
            'contribution_entries': int(row.get('contribution_entries') or 0),
            'tasks_assigned': int(row.get('tasks_assigned') or 0),
            'tasks_completed': int(row.get('tasks_completed') or 0),
            'deliverables_assigned': int(row.get('deliverables_assigned') or 0),
            'deliverables_completed': int(row.get('deliverables_completed') or 0),
            'last_update': row.get('last_update'),
        })
    return result

def get_my_global_project_reporting():
    if not require_login():
        return []
    reports = []
    for team in list_my_professional_project_teams():
        report = get_professional_team_reporting(team["id"])
        if report is not None:
            reports.append(report)
    return reports


def add_professional_team_partner_organisation(team_id, organisation_name, country, organisation_type, collaboration_scope, coordinator_role=""):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    name, country = str(organisation_name or "").strip(), str(country or "").strip()
    kind = str(organisation_type or "").strip()
    scope = str(collaboration_scope or "").strip()
    role = str(coordinator_role or "").strip()
    membership = db_fetch_one(
        """SELECT m.member_role FROM professional_project_team_members m
        JOIN professional_project_teams t ON t.id = m.team_id
        WHERE m.team_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id),
    )
    if not membership or membership.get("member_role") not in ("owner", "lead"):
        return False, "Only the project owner or team lead can add partner organisations."
    if not (2 <= len(name) <= 160 and 2 <= len(country) <= 80 and 2 <= len(kind) <= 80 and 1 <= len(scope) <= 1500 and len(role) <= 100):
        return False, "Check organisation, country, type, scope and coordinator-role lengths."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_partner_organisations
        (id, team_id, organisation_name, country, organisation_type, collaboration_scope, coordinator_role, created_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (secrets.token_hex(16), team_id, name, country, kind, scope, role, user_id, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_partner_organisation_added")
        return True, "Partner organisation added to the private project record."
    return False, "Partner organisation could not be saved."


def list_professional_team_partner_organisations(team_id):
    if not require_login():
        return []
    user_id = st.session_state.user_id
    return db_fetch_all(
        """SELECT p.organisation_name, p.country, p.organisation_type,
                  p.collaboration_scope, p.coordinator_role, p.created_at
        FROM professional_team_partner_organisations p
        JOIN professional_project_team_members m ON m.team_id = p.team_id
        JOIN professional_project_teams t ON t.id = p.team_id
        WHERE p.team_id = ? AND m.user_id = ? AND t.status IN ('active', 'archived')
        ORDER BY p.created_at DESC""",
        (team_id, user_id),
    )


def add_professional_team_milestone(team_id, title, description="", due_date=None):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    title, description = str(title or "").strip(), str(description or "").strip()
    member = db_fetch_one(
        """SELECT m.member_role FROM professional_project_team_members m
        JOIN professional_project_teams t ON t.id = m.team_id
        WHERE m.team_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id),
    )
    if not member or member.get("member_role") not in ("owner", "lead"):
        return False, "Only the project owner or team lead can create milestones."
    if not (3 <= len(title) <= 160) or len(description) > 1500:
        return False, "Milestone title must be 3–160 characters; description up to 1,500."
    due = str(due_date or "").strip() or None
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            return False, "Use a valid due date in YYYY-MM-DD format."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_milestones
        (id, team_id, title, description, due_date, status, created_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 'planned', ?, ?, ?)""",
        (secrets.token_hex(16), team_id, title, description, due, user_id, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_milestone_created")
        return True, "Project milestone created."
    return False, "Milestone could not be created."


def list_professional_team_milestones(team_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT p.id, p.title, p.description, p.due_date, p.status, p.created_at
        FROM professional_team_milestones p
        JOIN professional_project_team_members m ON m.team_id = p.team_id
        WHERE p.team_id = ? AND m.user_id = ?
        ORDER BY CASE p.status WHEN 'at_risk' THEN 0 WHEN 'in_progress' THEN 1
             WHEN 'planned' THEN 2 ELSE 3 END, p.due_date""",
        (team_id, st.session_state.user_id),
    )


def update_professional_team_milestone(milestone_id, status):
    if not require_login():
        return False, "Please sign in first."
    status = str(status or "").lower()
    if status not in ("planned", "in_progress", "at_risk", "completed"):
        return False, "Choose a valid milestone status."
    user_id = st.session_state.user_id
    milestone = db_fetch_one(
        """SELECT p.team_id FROM professional_team_milestones p
        JOIN professional_project_team_members m ON m.team_id = p.team_id
        JOIN professional_project_teams t ON t.id = p.team_id
        WHERE p.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (milestone_id, user_id),
    )
    if not milestone:
        return False, "Milestone not found in an active team you belong to."
    role = db_fetch_one(
        "SELECT member_role FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (milestone["team_id"], user_id),
    )
    if role.get("member_role") not in ("owner", "lead"):
        return False, "Only the project owner or team lead can change milestone status."
    ok = db_execute(
        "UPDATE professional_team_milestones SET status = ?, updated_at = ? WHERE id = ?",
        (status, datetime.now().isoformat(), milestone_id),
    )
    if ok:
        create_audit_log(user_id, "professional_team_milestone_status_updated")
        return True, "Milestone status updated."
    return False, "Milestone status could not be updated."


def create_professional_team_governance_item(team_id, category, title, responsible_member_id=None, due_date=None, non_sensitive_note=""):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    allowed_categories = (
        "Ethics review", "Protocol and preregistration", "Participant information and consent",
        "Data protection and access", "Data sharing and transfer", "Safety monitoring",
        "Institutional permissions", "Dissemination and authorship",
    )
    title = str(title or "").strip()
    note = str(non_sensitive_note or "").strip()
    category = str(category or "").strip()
    member = db_fetch_one(
        """SELECT m.member_role FROM professional_project_team_members m
        JOIN professional_project_teams t ON t.id = m.team_id
        WHERE m.team_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id),
    )
    if not member or member.get("member_role") not in ("owner", "lead"):
        return False, "Only the project owner or team lead can add governance checklist items."
    if category not in allowed_categories or not (3 <= len(title) <= 160) or len(note) > 1000:
        return False, "Check the category, title (3–160 characters) and note (up to 1,000 characters)."
    if responsible_member_id:
        assigned = db_fetch_one(
            "SELECT user_id FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
            (team_id, responsible_member_id),
        )
        if not assigned:
            return False, "Responsible person must be a current team member."
    due = str(due_date or "").strip() or None
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            return False, "Use a valid due date in YYYY-MM-DD format."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_governance_items
        (id, team_id, category, title, status, responsible_member_id, due_date,
         non_sensitive_note, updated_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'not_started', ?, ?, ?, ?, ?, ?)""",
        (secrets.token_hex(16), team_id, category, title, responsible_member_id or None,
         due, note, user_id, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_governance_item_created")
        return True, "Governance checklist item added to the private project workspace."
    return False, "Governance checklist item could not be saved."


def list_professional_team_governance_items(team_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT g.id, g.category, g.title, g.status, g.due_date,
                  g.non_sensitive_note, g.responsible_member_id,
                  COALESCE(u.display_name, 'Unassigned') AS responsible_name
        FROM professional_team_governance_items g
        JOIN professional_project_team_members m ON m.team_id = g.team_id
        LEFT JOIN users u ON u.id = g.responsible_member_id
        WHERE g.team_id = ? AND m.user_id = ?
        ORDER BY g.category, g.due_date, g.created_at""",
        (team_id, st.session_state.user_id),
    )


def update_professional_team_governance_item(item_id, status):
    if not require_login():
        return False, "Please sign in first."
    allowed = ("not_started", "in_progress", "awaiting_review", "complete", "not_applicable")
    status = str(status or "").strip()
    if status not in allowed:
        return False, "Choose a valid governance status."
    user_id = st.session_state.user_id
    item = db_fetch_one(
        """SELECT g.team_id, g.responsible_member_id, m.member_role
        FROM professional_team_governance_items g
        JOIN professional_project_team_members m ON m.team_id = g.team_id
        JOIN professional_project_teams t ON t.id = g.team_id
        WHERE g.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (item_id, user_id),
    )
    if not item:
        return False, "Checklist item not found in an active team you belong to."
    if item.get("member_role") not in ("owner", "lead") and item.get("responsible_member_id") != user_id:
        return False, "Only the assigned member, project owner or team lead can update this item."
    ok = db_execute(
        """UPDATE professional_team_governance_items
        SET status = ?, updated_by = ?, updated_at = ? WHERE id = ?""",
        (status, user_id, datetime.now().isoformat(), item_id),
    )
    if ok:
        create_audit_log(user_id, "professional_team_governance_item_status_updated")
        return True, "Governance checklist status updated."
    return False, "Governance checklist status could not be updated."


def create_professional_team_data_access_request(team_id, resource_label, purpose, access_scope):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    resource_label = str(resource_label or "").strip()
    purpose = str(purpose or "").strip()
    allowed_scopes = ("View metadata only", "View de-identified data", "Edit project documentation", "Other limited access")
    member = db_fetch_one(
        """SELECT 1 AS allowed FROM professional_project_team_members m
        JOIN professional_project_teams t ON t.id = m.team_id
        WHERE m.team_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id),
    )
    if not member:
        return False, "Only active project team members can request access."
    if not (3 <= len(resource_label) <= 160 and 5 <= len(purpose) <= 1200) or access_scope not in allowed_scopes:
        return False, "Check the resource label, purpose and access scope."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_data_access_requests
        (id, team_id, requester_id, resource_label, purpose, access_scope, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
        (secrets.token_hex(16), team_id, user_id, resource_label, purpose, access_scope, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_data_access_requested")
        return True, "Access request submitted for project owner/lead review."
    return False, "Request could not be saved. Check whether a similar request is already pending."


def list_professional_team_data_access_requests(team_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT r.id, r.requester_id, u.display_name AS requester_name,
                  r.resource_label, r.purpose, r.access_scope, r.status,
                  r.reviewer_note, reviewer.display_name AS reviewer_name,
                  r.created_at, r.updated_at
        FROM professional_team_data_access_requests r
        JOIN professional_project_team_members viewer
          ON viewer.team_id = r.team_id AND viewer.user_id = ?
        JOIN users u ON u.id = r.requester_id
        LEFT JOIN users reviewer ON reviewer.id = r.reviewer_id
        WHERE r.team_id = ?
        ORDER BY CASE r.status WHEN 'pending' THEN 0 ELSE 1 END, r.created_at DESC""",
        (st.session_state.user_id, team_id),
    )


def review_professional_team_data_access_request(request_id, decision, reviewer_note=""):
    if not require_login():
        return False, "Please sign in first."
    decision = str(decision or "").strip()
    note = str(reviewer_note or "").strip()
    if decision not in ("approved", "declined", "revoked") or len(note) > 1000:
        return False, "Choose a valid decision and keep the reviewer note under 1,000 characters."
    user_id = st.session_state.user_id
    request = db_fetch_one(
        """SELECT r.id, r.team_id, r.status, m.member_role
        FROM professional_team_data_access_requests r
        JOIN professional_project_team_members m ON m.team_id = r.team_id
        JOIN professional_project_teams t ON t.id = r.team_id
        WHERE r.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (request_id, user_id),
    )
    if not request or request.get("member_role") not in ("owner", "lead"):
        return False, "Only the project owner or team lead can review access requests."
    if decision == "revoked" and request["status"] != "approved":
        return False, "Only an approved request can be revoked."
    if decision in ("approved", "declined") and request["status"] != "pending":
        return False, "Only pending requests can be approved or declined."
    ok = db_execute(
        """UPDATE professional_team_data_access_requests
        SET status = ?, reviewer_id = ?, reviewer_note = ?, updated_at = ?
        WHERE id = ?""",
        (decision, user_id, note, datetime.now().isoformat(), request_id),
    )
    if ok:
        create_audit_log(user_id, "professional_team_data_access_" + decision)
        return True, "Access request " + decision + ". This records a decision only; it does not grant technical access to files or datasets."
    return False, "Access decision could not be saved."


def create_professional_team_data_transfer(team_id, resource_label, transfer_purpose, source_country, destination_country, partner_org_id=None, agreement_reference="", planned_date=None):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    resource_label = str(resource_label or "").strip()
    purpose = str(transfer_purpose or "").strip()
    source = str(source_country or "").strip()
    destination = str(destination_country or "").strip()
    agreement = str(agreement_reference or "").strip()
    if not (3 <= len(resource_label) <= 160 and 5 <= len(purpose) <= 1200):
        return False, "Resource label must be 3–160 characters and purpose 5–1,200 characters."
    if not (2 <= len(source) <= 80 and 2 <= len(destination) <= 80) or len(agreement) > 160:
        return False, "Check source/destination country and agreement reference."
    member = db_fetch_one(
        """SELECT 1 AS allowed FROM professional_project_team_members m
        JOIN professional_project_teams t ON t.id = m.team_id
        WHERE m.team_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id),
    )
    if not member:
        return False, "Only active project team members can submit a transfer record."
    if partner_org_id:
        partner = db_fetch_one(
            "SELECT id FROM professional_team_partner_organisations WHERE id = ? AND team_id = ?",
            (partner_org_id, team_id),
        )
        if not partner:
            return False, "Select a partner organisation belonging to this project."
    planned = str(planned_date or "").strip() or None
    if planned:
        try:
            date.fromisoformat(planned)
        except ValueError:
            return False, "Use a valid planned date in YYYY-MM-DD format."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_data_transfer_register
        (id, team_id, partner_org_id, requester_id, resource_label, transfer_purpose,
         source_country, destination_country, agreement_reference, planned_date,
         status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_review', ?, ?)""",
        (secrets.token_hex(16), team_id, partner_org_id or None, user_id, resource_label,
         purpose, source, destination, agreement, planned, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_data_transfer_submitted")
        return True, "Transfer record submitted for project owner/lead review."
    return False, "Transfer record could not be saved."


def list_professional_team_data_transfers(team_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT x.id, x.requester_id, x.resource_label, x.transfer_purpose, x.source_country,
                  x.destination_country, x.agreement_reference, x.planned_date,
                  x.status, x.review_note, x.created_at,
                  requester.display_name AS requester_name,
                  reviewer.display_name AS reviewer_name,
                  partner.organisation_name AS partner_name
        FROM professional_team_data_transfer_register x
        JOIN professional_project_team_members viewer
          ON viewer.team_id = x.team_id AND viewer.user_id = ?
        JOIN users requester ON requester.id = x.requester_id
        LEFT JOIN users reviewer ON reviewer.id = x.reviewer_id
        LEFT JOIN professional_team_partner_organisations partner ON partner.id = x.partner_org_id
        WHERE x.team_id = ?
        ORDER BY CASE x.status WHEN 'pending_review' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END,
                 x.planned_date, x.created_at DESC""",
        (st.session_state.user_id, team_id),
    )


def review_professional_team_data_transfer(transfer_id, decision, review_note=""):
    if not require_login():
        return False, "Please sign in first."
    decision = str(decision or "").strip()
    note = str(review_note or "").strip()
    if decision not in ("approved", "declined", "completed", "cancelled") or len(note) > 1000:
        return False, "Choose a valid decision and keep the note under 1,000 characters."
    user_id = st.session_state.user_id
    transfer = db_fetch_one(
        """SELECT x.id, x.team_id, x.status, m.member_role, x.requester_id
        FROM professional_team_data_transfer_register x
        JOIN professional_project_team_members m ON m.team_id = x.team_id
        JOIN professional_project_teams t ON t.id = x.team_id
        WHERE x.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (transfer_id, user_id),
    )
    if not transfer:
        return False, "Transfer record not found in an active team you belong to."
    is_lead = transfer.get("member_role") in ("owner", "lead")
    if decision in ("approved", "declined") and (not is_lead or transfer["status"] != "pending_review"):
        return False, "Only a project owner/lead can approve or decline a pending transfer."
    if decision == "completed" and (not is_lead or transfer["status"] != "approved"):
        return False, "Only a project owner/lead can mark an approved transfer completed."
    if decision == "cancelled" and (transfer["requester_id"] != user_id or transfer["status"] != "pending_review"):
        return False, "Only the requester can cancel a transfer while it is pending review."
    reviewer_id = user_id if decision != "cancelled" else None
    ok = db_execute(
        """UPDATE professional_team_data_transfer_register
        SET status = ?, reviewer_id = COALESCE(?, reviewer_id),
            review_note = ?, updated_at = ? WHERE id = ?""",
        (decision, reviewer_id, note, datetime.now().isoformat(), transfer_id),
    )
    if ok:
        create_audit_log(user_id, "professional_team_data_transfer_" + decision)
        return True, "Transfer register status updated. This is a record only; no data was transmitted."
    return False, "Transfer register status could not be updated."


def create_professional_team_deliverable(team_id, title, description="", partner_org_id=None, assigned_to=None, due_date=None):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    title, description = str(title or "").strip(), str(description or "").strip()
    member = db_fetch_one(
        """SELECT m.member_role FROM professional_project_team_members m
        JOIN professional_project_teams t ON t.id = m.team_id
        WHERE m.team_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id),
    )
    if not member or member.get("member_role") not in ("owner", "lead"):
        return False, "Only the project owner or team lead can create shared deliverables."
    if not (3 <= len(title) <= 160) or len(description) > 1500:
        return False, "Deliverable title must be 3–160 characters; description up to 1,500."
    if partner_org_id:
        partner = db_fetch_one(
            "SELECT id FROM professional_team_partner_organisations WHERE id = ? AND team_id = ?",
            (partner_org_id, team_id),
        )
        if not partner:
            return False, "Choose a partner organisation recorded for this project."
    if assigned_to:
        assignee = db_fetch_one(
            "SELECT user_id FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
            (team_id, assigned_to),
        )
        if not assignee:
            return False, "Assignee must be a current project team member."
    due = str(due_date or "").strip() or None
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            return False, "Use a valid due date in YYYY-MM-DD format."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_deliverables
        (id, team_id, partner_org_id, title, description, assigned_to, due_date,
         status, created_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'not_started', ?, ?, ?)""",
        (secrets.token_hex(16), team_id, partner_org_id or None, title, description,
         assigned_to or None, due, user_id, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_deliverable_created")
        return True, "Shared deliverable created."
    return False, "Deliverable could not be saved."


def list_professional_team_deliverables(team_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT d.id, d.title, d.description, d.due_date, d.status,
                  d.assigned_to, assignee.display_name AS assignee_name,
                  p.organisation_name AS partner_name
        FROM professional_team_deliverables d
        JOIN professional_project_team_members viewer
          ON viewer.team_id = d.team_id AND viewer.user_id = ?
        LEFT JOIN users assignee ON assignee.id = d.assigned_to
        LEFT JOIN professional_team_partner_organisations p ON p.id = d.partner_org_id
        WHERE d.team_id = ?
        ORDER BY CASE d.status WHEN 'blocked' THEN 0 WHEN 'in_progress' THEN 1
             WHEN 'not_started' THEN 2 ELSE 3 END, d.due_date, d.created_at DESC""",
        (st.session_state.user_id, team_id),
    )


def update_professional_team_deliverable(deliverable_id, status):
    if not require_login():
        return False, "Please sign in first."
    status = str(status or "").lower()
    if status not in ("not_started", "in_progress", "blocked", "completed"):
        return False, "Choose a valid deliverable status."
    user_id = st.session_state.user_id
    deliverable = db_fetch_one(
        """SELECT d.team_id, d.assigned_to FROM professional_team_deliverables d
        JOIN professional_project_team_members m ON m.team_id = d.team_id
        JOIN professional_project_teams t ON t.id = d.team_id
        WHERE d.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (deliverable_id, user_id),
    )
    if not deliverable:
        return False, "Deliverable not found in an active project you belong to."
    role = db_fetch_one(
        "SELECT member_role FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (deliverable["team_id"], user_id),
    )
    if deliverable["assigned_to"] != user_id and role.get("member_role") not in ("owner", "lead"):
        return False, "Only the assignee, project owner or team lead can update this deliverable."
    ok = db_execute(
        "UPDATE professional_team_deliverables SET status = ?, updated_at = ? WHERE id = ?",
        (status, datetime.now().isoformat(), deliverable_id),
    )
    if ok:
        create_audit_log(user_id, "professional_team_deliverable_status_updated")
        return True, "Deliverable status updated."
    return False, "Deliverable status could not be updated."


def archive_professional_project(team_id):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    owner = db_fetch_one(
        "SELECT id FROM professional_project_teams WHERE id = ? AND owner_id = ? AND status = 'active'",
        (team_id, user_id),
    )
    if not owner:
        return False, "Only the owner can archive an active project."
    now = datetime.now().isoformat()
    ok = db_execute(
        "UPDATE professional_project_teams SET status = 'archived' WHERE id = ? AND owner_id = ? AND status = 'active'",
        (team_id, user_id),
    )
    if not ok:
        return False, "Project could not be archived."
    db_execute(
        "UPDATE professional_project_discovery SET enabled = 0, updated_by = ?, updated_at = ? WHERE team_id = ?",
        (user_id, now, team_id),
    )
    db_execute(
        "UPDATE professional_project_join_requests SET status = 'cancelled', updated_at = ? WHERE team_id = ? AND status = 'pending'",
        (now, team_id),
    )
    create_audit_log(user_id, "professional_project_archived")
    return True, "Project archived and removed from public discovery. Existing team records remain available to members."


def set_professional_project_discoverable(team_id, enabled):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    owner = db_fetch_one(
        "SELECT id FROM professional_project_teams WHERE id = ? AND owner_id = ? AND status = 'active'",
        (team_id, user_id),
    )
    if not owner:
        return False, "Only the active project owner can change discovery."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_project_discovery (team_id, enabled, updated_by, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(team_id) DO UPDATE SET enabled = excluded.enabled,
            updated_by = excluded.updated_by, updated_at = excluded.updated_at""",
        (team_id, 1 if enabled else 0, user_id, now),
    )
    if ok:
        create_audit_log(user_id, "professional_project_discovery_updated")
        return True, "Project discovery preference updated."
    return False, "Could not update project discovery."


def list_discoverable_professional_projects(limit=30):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT t.id, t.title, t.summary, t.created_at,
                  u.display_name AS owner_name,
                  (SELECT COUNT(*) FROM professional_project_team_members m
                   WHERE m.team_id = t.id) AS member_count
        FROM professional_project_teams t
        JOIN professional_project_discovery d ON d.team_id = t.id AND d.enabled = 1
        JOIN users u ON u.id = t.owner_id AND u.active = 1
        WHERE t.status = 'active' AND t.owner_id != ?
        ORDER BY t.created_at DESC LIMIT ?""",
        (st.session_state.user_id, max(1, min(int(limit), 100))),
    )


def request_professional_project_join(team_id, message=""):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    message = str(message or "").strip()
    if len(message) > 1000:
        return False, "Request message must be at most 1,000 characters."
    project = db_fetch_one(
        """SELECT t.id, t.owner_id FROM professional_project_teams t
        JOIN professional_project_discovery d ON d.team_id = t.id AND d.enabled = 1
        WHERE t.id = ? AND t.status = 'active'""",
        (team_id,),
    )
    if not project:
        return False, "This project is not currently open for discovery."
    if project["owner_id"] == user_id:
        return False, "You already own this project."
    if db_fetch_one(
        "SELECT team_id FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
        (team_id, user_id),
    ):
        return False, "You are already a member of this project."
    if world_members_blocked(user_id, project["owner_id"], "professional"):
        return False, "This request cannot be sent because a member is blocked."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_project_join_requests
        (id, team_id, requester_id, message, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
        (secrets.token_hex(16), team_id, user_id, message, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_project_join_requested")
        return True, "Join request sent to the project owner."
    return False, "A request may already be pending for this project."


def list_my_professional_project_join_requests(status="pending"):
    if not require_login():
        return []
    user_id = st.session_state.user_id
    allowed = ("pending", "accepted", "declined", "cancelled", "all")
    status = status if status in allowed else "pending"
    status_sql = "" if status == "all" else " AND r.status = ?"
    params = (user_id,) if status == "all" else (user_id, status)
    return db_fetch_all(
        f"""SELECT r.id, r.message, r.status, r.created_at, r.updated_at,
                   t.title AS project_title, u.display_name AS owner_name
        FROM professional_project_join_requests r
        JOIN professional_project_teams t ON t.id = r.team_id
        JOIN users u ON u.id = t.owner_id
        WHERE r.requester_id = ? {status_sql}
        ORDER BY r.created_at DESC LIMIT 100""",
        params,
    )


def cancel_professional_project_join_request(request_id):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    ok = db_execute(
        """UPDATE professional_project_join_requests
        SET status = 'cancelled', updated_at = ?
        WHERE id = ? AND requester_id = ? AND status = 'pending'""",
        (datetime.now().isoformat(), request_id, user_id),
    )
    if ok:
        create_audit_log(user_id, "professional_project_join_request_cancelled")
        return True, "Join request cancelled."
    return False, "Pending request not found for this account."


def list_professional_project_join_requests(team_id):
    if not require_login():
        return []
    user_id = st.session_state.user_id
    owner = db_fetch_one(
        "SELECT id FROM professional_project_teams WHERE id = ? AND owner_id = ?",
        (team_id, user_id),
    )
    if not owner:
        return []
    return db_fetch_all(
        """SELECT r.id, r.message, r.created_at, u.display_name
        FROM professional_project_join_requests r
        JOIN users u ON u.id = r.requester_id
        WHERE r.team_id = ? AND r.status = 'pending'
        ORDER BY r.created_at LIMIT 100""",
        (team_id,),
    )


def respond_professional_project_join_request(request_id, response):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    choice = str(response or "").lower()
    if choice not in ("accepted", "declined"):
        return False, "Choose accept or decline."
    request = db_fetch_one(
        """SELECT r.id, r.team_id, r.requester_id
        FROM professional_project_join_requests r
        JOIN professional_project_teams t ON t.id = r.team_id
        WHERE r.id = ? AND t.owner_id = ? AND t.status = 'active' AND r.status = 'pending'""",
        (request_id, user_id),
    )
    if not request:
        return False, "Pending request not found for a project you own."
    now = datetime.now().isoformat()
    if choice == "accepted":
        if world_members_blocked(user_id, request["requester_id"], "professional"):
            return False, "This request cannot be accepted while either member has blocked the other."
        active_requester = db_fetch_one(
            "SELECT id FROM users WHERE id = ? AND active = 1",
            (request["requester_id"],),
        )
        if not active_requester:
            return False, "This account is no longer active."
        ok = db_execute(
            """INSERT OR IGNORE INTO professional_project_team_members
            (team_id, user_id, member_role, joined_at) VALUES (?, ?, 'contributor', ?)""",
            (request["team_id"], request["requester_id"], now),
        )
        if not ok:
            return False, "Could not add this member."
    ok = db_execute(
        "UPDATE professional_project_join_requests SET status = ?, updated_at = ? WHERE id = ? AND status = 'pending'",
        (choice, now, request_id),
    )
    if ok:
        create_audit_log(user_id, "professional_project_join_request_" + choice)
        return True, "Join request " + choice + "."
    return False, "Could not update the join request."


def cancel_professional_project_invite(invite_id):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    ok = db_execute(
        """UPDATE professional_collaboration_invites
        SET status = 'cancelled', updated_at = ?
        WHERE id = ? AND inviter_id = ? AND status = 'pending'""",
        (datetime.now().isoformat(), invite_id, user_id),
    )
    if ok:
        create_audit_log(user_id, "professional_project_invite_cancelled")
        return True, "Invitation cancelled."
    return False, "Pending invitation not found for this account."


def render_world_profile_directory(world):
    """Show only accounts that explicitly opted into this public directory."""
    if not require_login():
        return

    world_key = str(world or "").strip().lower()
    if world_key not in ("social", "professional"):
        return

    flag_column = "social_discoverable" if world_key == "social" else "professional_discoverable"
    profiles = db_fetch_all(
        f"""
        SELECT u.id, u.display_name, u.role
        FROM users AS u
        INNER JOIN world_preferences AS p ON p.user_id = u.id
        WHERE u.active = 1
          AND u.id != ?
          AND p.profile_visibility = 'Public'
          AND p.{flag_column} = 1
        ORDER BY lower(u.display_name)
        LIMIT 50
        """,
        (st.session_state.user_id,),
    )

    label = "Social" if world_key == "social" else "Professional"
    st.divider()
    st.subheader(f"{label} World — discoverable members")
    st.caption(
        "Only active members who selected Public visibility and enabled "
        "this world's discovery setting appear here. Email addresses and "
        "account identifiers are never displayed."
    )
    if not profiles:
        st.info("No members have opted into this directory yet. You can enable discovery in Settings.")
    else:
        for profile in profiles:
            display_name = str(profile.get("display_name") or "NeuroLens member")
            role = str(profile.get("role") or "user").replace("_", " ").title()
            with st.container(border=True):
                st.markdown(f"**{display_name}**")
                st.caption(f"NeuroLens role: {role}")
                if st.button("Send connection request", key=f"connect_{world_key}_{profile['id']}"):
                    ok, message = send_world_connection_request(profile["id"], world_key)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                if world_key == "professional":
                    with st.expander("Invite to a research project"):
                        invite_title = st.text_input("Project title", key=f"project_invite_title_{profile['id']}", max_chars=120)
                        invite_summary = st.text_area("Short project scope (no confidential details)", key=f"project_invite_summary_{profile['id']}", max_chars=1000)
                        if st.button("Send project invitation", key=f"project_invite_send_{profile['id']}"):
                            ok, message = send_professional_project_invite(profile["id"], invite_title, invite_summary)
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()

    render_world_connection_panels(world_key)
    if world_key == "professional":
        st.subheader("Research project invitations")
        incoming_invites = list_professional_project_invites("incoming", "pending")
        outgoing_invites = list_professional_project_invites("outgoing", "pending")
        with st.expander(f"Incoming project invitations ({len(incoming_invites)})", expanded=True):
            if not incoming_invites:
                st.caption("No pending project invitations.")
            for invite in incoming_invites:
                st.markdown(f"**{invite['project_title']}** · from {invite.get('other_display_name') or 'NeuroLens member'}")
                if invite.get("project_summary"):
                    st.write(invite["project_summary"])
                accept_col, decline_col = st.columns(2)
                if accept_col.button("Accept project invite", key=f"project_invite_accept_{invite['id']}"):
                    ok, message = respond_professional_project_invite(invite["id"], "accepted")
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                if decline_col.button("Decline project invite", key=f"project_invite_decline_{invite['id']}"):
                    ok, message = respond_professional_project_invite(invite["id"], "declined")
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
        with st.expander(f"Outgoing project invitations ({len(outgoing_invites)})"):
            if not outgoing_invites:
                st.caption("No pending outgoing invitations.")
            for invite in outgoing_invites:
                st.write(f"**{invite['project_title']}** · {invite.get('other_display_name') or 'NeuroLens member'}")
                if st.button("Cancel project invitation", key=f"project_invite_cancel_{invite['id']}"):
                    ok, message = cancel_professional_project_invite(invite["id"])
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
        st.divider()
        st.subheader("Your research teams")
        teams = list_my_professional_project_teams()
        if not teams:
            st.caption("Accepted project invitations will create your team workspace here.")
        for team in teams:
            with st.expander(f"{team['title']} · {team['member_count']} member(s)"):
                st.caption(f"Your role: {team['member_role'].title()} · Status: {team['status'].title()}")
                if team.get("summary"):
                    st.write(team["summary"])
                members = list_professional_project_team_members(team["id"])
                for member in members:
                    st.write(f"• {member['display_name']} — {member['member_role'].title()}")
                    if team["member_role"] == "owner" and member["user_id"] != st.session_state.user_id:
                        if st.button("Remove member", key=f"remove_project_member_{team['id']}_{member['user_id']}"):
                            ok, message = remove_professional_project_member(team["id"], member["user_id"])
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()
                if team["member_role"] != "owner" and team["status"] == "active":
                    if st.button("Leave project team", key=f"leave_project_team_{team['id']}"):
                        ok, message = leave_professional_project_team(team["id"])
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
                st.markdown("**Project tasks & milestones**")
                if team["member_role"] in ("owner", "lead") and team["status"] == "active":
                    with st.form(f"new_project_task_{team['id']}"):
                        task_title = st.text_input("Task title", max_chars=160, key=f"task_title_{team['id']}")
                        task_description = st.text_area("Task details", max_chars=1500, key=f"task_desc_{team['id']}")
                        assignee_options = {"Unassigned": None}
                        for member in members:
                            label = f"{member['display_name']} · {member['user_id'][-6:]}"
                            assignee_options[label] = member["user_id"]
                        assignee_label = st.selectbox("Assign to team member", list(assignee_options), key=f"task_assignee_{team['id']}")
                        due_date_text = st.text_input("Target date (YYYY-MM-DD, optional)", key=f"task_due_{team['id']}")
                        task_submit = st.form_submit_button("Create task")
                    if task_submit:
                        ok, message = create_professional_project_task(
                            team["id"], task_title, task_description,
                            assignee_options.get(assignee_label),
                            due_date_text,
                        )
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
                tasks = list_professional_project_tasks(team["id"])
                if not tasks:
                    st.caption("No tasks created yet.")
                for task in tasks:
                    st.write(f"**{task['title']}** · {task.get('assignee_name') or 'Unassigned'} · Due: {task.get('due_date') or 'Not set'}")
                    if task.get("description"):
                        st.caption(task["description"])
                    status_options = ["not_started", "in_progress", "blocked", "completed"]
                    status_labels = {"not_started": "Not started", "in_progress": "In progress", "blocked": "Blocked", "completed": "Completed"}
                    current_status = task["status"] if task["status"] in status_options else "not_started"
                    next_status = st.selectbox(
                        "Task status", status_options,
                        index=status_options.index(current_status),
                        format_func=lambda value: status_labels[value],
                        key=f"task_status_{task['id']}",
                    )
                    if st.button("Save task status", key=f"task_status_save_{task['id']}"):
                        ok, message = update_professional_project_task_status(task["id"], next_status)
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
                progress = get_professional_project_progress(team["id"])
                if progress:
                    st.markdown("**Project progress**")
                    metric_cols = st.columns(4)
                    metric_cols[0].metric("Completed", f"{progress['completed']}/{progress['total']}")
                    metric_cols[1].metric("Progress", f"{progress['percent']}%")
                    metric_cols[2].metric("In progress", progress["in_progress"])
                    metric_cols[3].metric("Blocked", progress["blocked"])
                    st.progress(progress["percent"] / 100 if progress["total"] else 0)
                st.markdown("**Research contribution & activity log**")
                task_choices = {"General project update": None}
                for task in tasks:
                    task_choices[task["title"]] = task["id"]
                with st.form(f"project_update_{team['id']}"):
                    update_type = st.selectbox(
                        "Update type", ["progress", "contribution", "decision", "risk"],
                        format_func=lambda value: value.title(),
                        key=f"project_update_type_{team['id']}",
                    )
                    linked_task = st.selectbox("Related task (optional)", list(task_choices), key=f"project_update_task_{team['id']}")
                    update_body = st.text_area("Describe progress, contribution, decision or risk", max_chars=2000, key=f"project_update_body_{team['id']}")
                    update_submit = st.form_submit_button("Add project update")
                if update_submit:
                    ok, message = add_professional_project_update(
                        team["id"], update_body, update_type, task_choices.get(linked_task)
                    )
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                updates = list_professional_project_updates(team["id"])
                if not updates:
                    st.caption("No project updates recorded yet.")
                for update in updates:
                    st.write(f"**{update['entry_type'].title()}** · {update['display_name']} · {update['created_at']}")
                    if update.get("task_title"):
                        st.caption(f"Related task: {update['task_title']}")
                    st.write(update["body"])
                    st.divider()


def page_social_world():
    render_world_hub("🌍 Social World", "A community pathway for learning, discussion and shared ideas.", [
        ("NeuroSocial", "Create and manage your local community discussion drafts.", "NeuroSocial"),
        ("Behaviour Decoding Forum", "Explore evidence-aware prompts about behaviour and context.", "Behaviour Decoding Forum"),
    ], "access_social_world")
    render_world_profile_directory("social")


def save_professional_partner_profile(organisation_name, country, organisation_type, professional_role, public_listing):
    """Save a self-declared affiliation; this does not verify the institution or person."""
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    organisation_name = str(organisation_name or "").strip()
    country = str(country or "").strip()
    professional_role = str(professional_role or "").strip()
    allowed_types = (
        "University", "Research institute", "Hospital or health service",
        "Non-profit or NGO", "Industry", "Independent researcher", "Other",
    )
    if not (2 <= len(organisation_name) <= 160):
        return False, "Organisation name must be 2–160 characters."
    if not (2 <= len(country) <= 80):
        return False, "Country must be 2–80 characters."
    if organisation_type not in allowed_types:
        return False, "Choose a valid organisation type."
    if not (2 <= len(professional_role) <= 100):
        return False, "Professional role must be 2–100 characters."
    ok = db_execute(
        """INSERT INTO professional_partner_profiles
        (user_id, organisation_name, country, organisation_type, professional_role, public_listing, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
          organisation_name = excluded.organisation_name,
          country = excluded.country,
          organisation_type = excluded.organisation_type,
          professional_role = excluded.professional_role,
          public_listing = excluded.public_listing,
          updated_at = excluded.updated_at""",
        (user_id, organisation_name, country, organisation_type, professional_role,
         int(bool(public_listing)), datetime.now().isoformat()),
    )
    if ok:
        db_execute(
            """UPDATE professional_partner_verification_requests
            SET status = 'not_verified',
                reviewer_note = 'Profile details were updated; submit a new evidence review request.',
                updated_at = ?
            WHERE user_id = ? AND status = 'verified'""",
            (datetime.now().isoformat(), user_id),
        )
        create_audit_log(user_id, "professional_partner_profile_updated")
        return True, "Partnership profile saved. Any previous verification was reset; submit updated evidence for a new review."
    return False, "Could not save the partnership profile."


def get_my_professional_partner_profile():
    if not require_login():
        return None
    return db_fetch_one(
        """SELECT organisation_name, country, organisation_type, professional_role,
                  public_listing, updated_at
        FROM professional_partner_profiles WHERE user_id = ?""",
        (st.session_state.user_id,),
    )


def list_public_professional_partner_profiles(limit=50):
    """Return only opted-in profiles belonging to active accounts; never expose contact details."""
    try:
        limit = max(1, min(int(limit), 100))
    except (TypeError, ValueError):
        limit = 50
    return db_fetch_all(
        """SELECT p.organisation_name, p.country, p.organisation_type,
                  p.professional_role, u.display_name,
                  COALESCE((SELECT v.status FROM professional_partner_verification_requests v
                    WHERE v.user_id = p.user_id ORDER BY v.created_at DESC LIMIT 1), 'unverified') AS verification_status
        FROM professional_partner_profiles AS p
        JOIN users AS u ON u.id = p.user_id
        WHERE p.public_listing = 1 AND u.active = 1
        ORDER BY lower(p.organisation_name), lower(u.display_name)
        LIMIT ?""",
        (limit,),
    )


def create_global_research_opportunity(title, opportunity_type, country, remote_allowed, description, deadline=None):
    if not require_login():
        return False, "Please sign in first."
    title, country, description = str(title or "").strip(), str(country or "").strip(), str(description or "").strip()
    allowed = ("Research collaboration", "Research assistant / volunteer", "Paid research role", "Mentorship", "Funding / grant", "Data or methods support", "Other")
    if not (5 <= len(title) <= 160 and 2 <= len(country) <= 80 and 20 <= len(description) <= 3000):
        return False, "Check title, country and description lengths."
    if opportunity_type not in allowed:
        return False, "Choose a valid opportunity type."
    due = str(deadline or "").strip() or None
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            return False, "Enter a valid deadline (YYYY-MM-DD)."
    user_id, now = st.session_state.user_id, datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO global_research_opportunities
        (id, owner_id, title, opportunity_type, country, remote_allowed, description, deadline, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)""",
        (secrets.token_hex(16), user_id, title, opportunity_type, country, int(bool(remote_allowed)), description, due, now, now),
    )
    if ok:
        create_audit_log(user_id, "global_research_opportunity_created")
        return True, "Opportunity published."
    return False, "Could not publish this opportunity."


def list_global_research_opportunities(limit=50):
    try:
        limit = max(1, min(int(limit), 100))
    except (TypeError, ValueError):
        limit = 50
    return db_fetch_all(
        """SELECT o.id, o.title, o.opportunity_type, o.country, o.remote_allowed,
                  o.description, o.deadline, o.created_at, u.display_name AS owner_name
        FROM global_research_opportunities o JOIN users u ON u.id = o.owner_id
        WHERE o.status = 'open' AND u.active = 1
        ORDER BY o.created_at DESC LIMIT ?""",
        (limit,),
    )


def apply_to_global_research_opportunity(opportunity_id, message):
    if not require_login():
        return False, "Please sign in first."
    user_id, message = st.session_state.user_id, str(message or "").strip()
    if not (10 <= len(message) <= 1500):
        return False, "Application message must be 10–1,500 characters."
    opportunity = db_fetch_one(
        "SELECT id, owner_id FROM global_research_opportunities WHERE id = ? AND status = 'open'",
        (opportunity_id,),
    )
    if not opportunity:
        return False, "This opportunity is no longer open."
    if opportunity["owner_id"] == user_id:
        return False, "You cannot apply to your own opportunity."
    if world_members_blocked(user_id, opportunity["owner_id"], "professional"):
        return False, "This application cannot be sent because a member is blocked."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO global_research_opportunity_applications
        (id, opportunity_id, applicant_id, message, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
        (secrets.token_hex(16), opportunity_id, user_id, message, now, now),
    )
    if ok:
        create_audit_log(user_id, "global_research_opportunity_applied")
        return True, "Application sent to the opportunity owner."
    return False, "You have already applied to this opportunity."


def list_my_global_research_opportunities():
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT o.id, o.title, o.opportunity_type, o.country, o.status, o.created_at,
          (SELECT COUNT(*) FROM global_research_opportunity_applications a WHERE a.opportunity_id = o.id AND a.status = 'pending') AS pending_count
        FROM global_research_opportunities o WHERE o.owner_id = ?
        ORDER BY o.created_at DESC LIMIT 50""",
        (st.session_state.user_id,),
    )


def list_global_opportunity_applications(opportunity_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT a.id, a.message, a.status, a.created_at, u.display_name AS applicant_name
        FROM global_research_opportunity_applications a
        JOIN global_research_opportunities o ON o.id = a.opportunity_id
        JOIN users u ON u.id = a.applicant_id
        WHERE a.opportunity_id = ? AND o.owner_id = ?
        ORDER BY a.created_at DESC LIMIT 100""",
        (opportunity_id, st.session_state.user_id),
    )


def update_global_research_opportunity_application(application_id, decision):
    if not require_login():
        return False, "Please sign in first."
    if decision not in ("accepted", "declined"):
        return False, "Invalid application decision."
    row = db_fetch_one(
        """SELECT a.id, a.applicant_id FROM global_research_opportunity_applications a
        JOIN global_research_opportunities o ON o.id = a.opportunity_id
        WHERE a.id = ? AND o.owner_id = ? AND a.status = 'pending' AND o.status = 'open'""",
        (application_id, st.session_state.user_id),
    )
    if not row:
        return False, "Application not found or no longer pending."
    ok = db_execute(
        "UPDATE global_research_opportunity_applications SET status = ?, updated_at = ? WHERE id = ? AND status = 'pending'",
        (decision, datetime.now().isoformat(), application_id),
    )
    if ok:
        create_audit_log(st.session_state.user_id, "global_research_application_" + decision)
        return True, "Application decision saved."
    return False, "Could not update application."


def set_global_research_opportunity_status(opportunity_id, status):
    if not require_login():
        return False, "Please sign in first."
    if status not in ("open", "closed"):
        return False, "Invalid opportunity status."
    ok = db_execute(
        "UPDATE global_research_opportunities SET status = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
        (status, datetime.now().isoformat(), opportunity_id, st.session_state.user_id),
    )
    if ok:
        create_audit_log(st.session_state.user_id, "global_research_opportunity_" + status)
        return True, "Opportunity status updated."
    return False, "Could not update opportunity."


def save_grant_proposal_draft(title, funder, deadline, currency, proposal_markdown, workpackages, budget, checklist):
    if not require_login():
        return False, "Sign in to save a private grant draft."
    title = str(title or "").strip() or "Untitled grant proposal"
    if len(title) > 160:
        return False, "Draft title must be 160 characters or fewer."
    try:
        date.fromisoformat(str(deadline))
    except ValueError:
        return False, "Invalid proposal deadline."
    try:
        work_json = json.dumps(workpackages, ensure_ascii=False)
        budget_json = json.dumps(budget, ensure_ascii=False)
        checklist_json = json.dumps(checklist, ensure_ascii=False)
    except (TypeError, ValueError):
        return False, "Draft data could not be prepared."
    user_id, now = st.session_state.user_id, datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO grant_proposal_drafts
        (id, user_id, title, funder, deadline, currency, proposal_markdown, workpackages_json, budget_json, checklist_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (secrets.token_hex(16), user_id, title, str(funder or "").strip()[:160],
         str(deadline), str(currency or "").strip()[:12], str(proposal_markdown),
         work_json, budget_json, checklist_json, now, now),
    )
    if ok:
        create_audit_log(user_id, "grant_proposal_draft_saved")
        return True, "Private grant proposal snapshot saved to your account."
    return False, "Could not save the grant proposal draft."


def list_my_grant_proposal_drafts():
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT id, title, funder, deadline, currency, created_at, updated_at
        FROM grant_proposal_drafts WHERE user_id = ?
        ORDER BY updated_at DESC LIMIT 50""",
        (st.session_state.user_id,),
    )


def get_my_grant_proposal_draft(draft_id):
    if not require_login():
        return None
    return db_fetch_one(
        """SELECT id, title, funder, deadline, currency, proposal_markdown,
                  workpackages_json, budget_json, checklist_json, created_at, updated_at
        FROM grant_proposal_drafts WHERE id = ? AND user_id = ?""",
        (draft_id, st.session_state.user_id),
    )


def delete_my_grant_proposal_draft(draft_id):
    if not require_login():
        return False, "Please sign in first."
    ok = db_execute(
        "DELETE FROM grant_proposal_drafts WHERE id = ? AND user_id = ?",
        (draft_id, st.session_state.user_id),
    )
    if ok:
        create_audit_log(st.session_state.user_id, "grant_proposal_draft_deleted")
        return True, "Saved draft deleted from your account."
    return False, "Draft not found or could not be deleted."


def publish_global_funding_call(funder, title, country, award, eligibility, deadline, source_url, description):
    if not require_login():
        return False, "Please sign in first."
    fields = [str(v or "").strip() for v in (funder, title, country, award, eligibility, deadline, source_url, description)]
    funder, title, country, award, eligibility, deadline, source_url, description = fields
    if not (2 <= len(funder) <= 160 and 5 <= len(title) <= 160 and 2 <= len(country) <= 80):
        return False, "Check funder, title and country details."
    if not (2 <= len(award) <= 120 and 10 <= len(eligibility) <= 1500 and 20 <= len(description) <= 3000):
        return False, "Check award, eligibility and description lengths."
    try:
        date.fromisoformat(deadline)
    except ValueError:
        return False, "Enter a valid deadline (YYYY-MM-DD)."
    from urllib.parse import urlparse
    parsed = urlparse(source_url)
    if parsed.scheme != "https" or not parsed.netloc:
        return False, "Add an official HTTPS source URL."
    now, user_id = datetime.now().isoformat(), st.session_state.user_id
    ok = db_execute(
        """INSERT INTO global_funding_calls
        (id, owner_id, funder, title, country, award, eligibility, deadline, source_url, description, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)""",
        (secrets.token_hex(16), user_id, funder, title, country, award, eligibility, deadline, source_url, description, now, now),
    )
    if ok:
        create_audit_log(user_id, "global_funding_call_published")
        return True, "Funding call submitted to the community board. Check the official source before applying."
    return False, "Could not publish the funding call."


def list_global_funding_calls(country_filter="", query=""):
    country_filter, query = str(country_filter or "").strip().lower(), str(query or "").strip().lower()
    rows = db_fetch_all(
        """SELECT f.id, f.funder, f.title, f.country, f.award, f.eligibility, f.deadline,
                  f.source_url, f.description, f.owner_id, u.display_name AS posted_by
        FROM global_funding_calls f JOIN users u ON u.id = f.owner_id
        WHERE f.status = 'open' AND u.active = 1 AND date(f.deadline) >= date('now')
        ORDER BY date(f.deadline) ASC LIMIT 100"""
    )
    return [r for r in rows if (not country_filter or country_filter in str(r["country"]).lower())
            and (not query or query in " ".join(str(r[k] or "") for k in ("funder","title","award","eligibility","description")).lower())]


def save_global_funding_call(call_id):
    if not require_login():
        return False, "Please sign in first."
    call = db_fetch_one("SELECT id FROM global_funding_calls WHERE id = ? AND status = 'open'", (call_id,))
    if not call:
        return False, "Funding call is not open."
    ok = db_execute(
        """INSERT INTO global_funding_bookmarks (user_id, call_id, created_at)
        VALUES (?, ?, ?)""",
        (st.session_state.user_id, call_id, datetime.now().isoformat()),
    )
    if ok:
        create_audit_log(st.session_state.user_id, "global_funding_call_saved")
        return True, "Funding call saved to your shortlist."
    return False, "This call is already in your shortlist."


def list_my_global_funding_bookmarks():
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT f.id, f.funder, f.title, f.country, f.award, f.deadline, f.source_url
        FROM global_funding_bookmarks b JOIN global_funding_calls f ON f.id = b.call_id
        WHERE b.user_id = ? ORDER BY date(f.deadline) ASC LIMIT 100""",
        (st.session_state.user_id,),
    )


def submit_professional_partner_verification(evidence_type, organisation_url, evidence_url, applicant_note=""):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    profile = get_my_professional_partner_profile()
    if not profile:
        return False, "Create your partnership profile before requesting review."
    allowed = ("Official staff directory", "Institutional email domain", "Public institutional profile", "Other public evidence")
    organisation_url, evidence_url = str(organisation_url or "").strip(), str(evidence_url or "").strip()
    applicant_note = str(applicant_note or "").strip()
    if evidence_type not in allowed:
        return False, "Choose an evidence type."
    if not (organisation_url.startswith("https://") and len(organisation_url) <= 500):
        return False, "Enter the organisation's official HTTPS website URL."
    if not (evidence_url.startswith("https://") and len(evidence_url) <= 500):
        return False, "Enter a public HTTPS evidence URL."
    if len(applicant_note) > 1500:
        return False, "The note must be at most 1,500 characters."
    pending = db_fetch_one(
        "SELECT id FROM professional_partner_verification_requests WHERE user_id = ? AND status IN ('pending', 'needs_info')",
        (user_id,),
    )
    if pending:
        return False, "You already have a request awaiting review or more information."
    request_id, now = secrets.token_hex(16), datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_partner_verification_requests
        (id, user_id, evidence_type, organisation_url, evidence_url, applicant_note, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
        (request_id, user_id, evidence_type, organisation_url, evidence_url, applicant_note, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_partner_verification_submitted")
        return True, "Verification request submitted for manual review. Your profile remains unverified until a decision is made."
    return False, "Could not submit the request."


def get_my_professional_partner_verification():
    if not require_login():
        return None
    return db_fetch_one(
        """SELECT evidence_type, organisation_url, evidence_url, applicant_note,
                  status, reviewer_note, created_at, updated_at
        FROM professional_partner_verification_requests
        WHERE user_id = ? ORDER BY created_at DESC LIMIT 1""",
        (st.session_state.user_id,),
    )


def owner_list_partner_verification_requests(limit=100):
    if not has_neurolens_permission("manage_platform"):
        return []
    try:
        limit = max(1, min(int(limit), 200))
    except (TypeError, ValueError):
        limit = 100
    return db_fetch_all(
        """SELECT v.id, v.user_id, v.evidence_type, v.organisation_url,
                  v.evidence_url, v.applicant_note, v.status, v.reviewer_note,
                  v.created_at, u.display_name, p.organisation_name, p.country,
                  p.professional_role
        FROM professional_partner_verification_requests v
        JOIN users u ON u.id = v.user_id
        JOIN professional_partner_profiles p ON p.user_id = v.user_id
        WHERE v.status IN ('pending', 'needs_info')
        ORDER BY v.created_at ASC LIMIT ?""",
        (limit,),
    )


def owner_review_partner_verification(request_id, decision, reviewer_note=""):
    if not require_neurolens_permission("manage_platform"):
        return False, "Owner permission required."
    decision = str(decision or "").lower()
    reviewer_note = str(reviewer_note or "").strip()
    if decision not in ("needs_info", "verified", "not_verified") or len(reviewer_note) > 1500:
        return False, "Invalid review decision or note."
    request = db_fetch_one(
        "SELECT id, user_id FROM professional_partner_verification_requests WHERE id = ? AND status IN ('pending', 'needs_info')",
        (request_id,),
    )
    if not request:
        return False, "This request is no longer awaiting review."
    ok = db_execute(
        """UPDATE professional_partner_verification_requests
        SET status = ?, reviewer_note = ?, reviewed_by = ?, updated_at = ?
        WHERE id = ? AND status IN ('pending', 'needs_info')""",
        (decision, reviewer_note, st.session_state.user_id, datetime.now().isoformat(), request_id),
    )
    if ok:
        create_audit_log(st.session_state.user_id, "partner_verification_" + decision)
        return True, "Review decision saved."
    return False, "Could not save the review decision."


def create_professional_team_agreement(team_id, title, scope, responsibilities, deliverables="", funding_terms="", authorship_terms="", target_date=None):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    title, scope = str(title or "").strip(), str(scope or "").strip()
    responsibilities = str(responsibilities or "").strip()
    deliverables, funding_terms, authorship_terms = map(
        lambda value: str(value or "").strip(),
        (deliverables, funding_terms, authorship_terms),
    )
    if not (3 <= len(title) <= 140 and 10 <= len(scope) <= 3000 and 10 <= len(responsibilities) <= 3000):
        return False, "Add a valid title, scope (10–3,000 chars) and responsibilities (10–3,000 chars)."
    if len(deliverables) > 3000 or len(funding_terms) > 2000 or len(authorship_terms) > 2000:
        return False, "One of the optional terms exceeds its character limit."
    membership = db_fetch_one(
        """SELECT t.id FROM professional_project_teams t
        JOIN professional_project_team_members m ON m.team_id = t.id
        WHERE t.id = ? AND t.owner_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id, user_id),
    )
    if not membership:
        return False, "Only the active project owner can create an agreement draft."
    due = str(target_date or "").strip() or None
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            return False, "Enter a valid target date."
    now = datetime.now().isoformat()
    agreement_id = secrets.token_hex(16)
    ok = db_execute(
        """INSERT INTO professional_team_agreements
        (id, team_id, created_by, title, scope, responsibilities, deliverables,
         funding_terms, authorship_terms, target_date, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?)""",
        (agreement_id, team_id, user_id, title, scope, responsibilities,
         deliverables, funding_terms, authorship_terms, due, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_agreement_drafted")
        return True, "Agreement draft created. It has no effect until shared and individually accepted."
    return False, "Could not create the agreement draft."


def publish_professional_team_agreement(agreement_id):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    agreement = db_fetch_one(
        """SELECT a.id FROM professional_team_agreements a
        JOIN professional_project_teams t ON t.id = a.team_id
        WHERE a.id = ? AND t.owner_id = ? AND t.status = 'active' AND a.status = 'draft'""",
        (agreement_id, user_id),
    )
    if not agreement:
        return False, "Only the project owner can publish an active draft."
    ok = db_execute(
        "UPDATE professional_team_agreements SET status = 'open', updated_at = ? WHERE id = ? AND status = 'draft'",
        (datetime.now().isoformat(), agreement_id),
    )
    if ok:
        db_execute(
            """INSERT INTO professional_team_agreement_consents
            (agreement_id, user_id, decision, note, decided_at)
            VALUES (?, ?, 'accepted', 'Project owner / agreement author', ?)
            ON CONFLICT(agreement_id, user_id) DO UPDATE SET
              decision = 'accepted', note = excluded.note, decided_at = excluded.decided_at""",
            (agreement_id, user_id, datetime.now().isoformat()),
        )
        db_execute(
            """INSERT INTO professional_team_agreement_version_consents
            (agreement_id, version_number, user_id, decision, note, decided_at)
            VALUES (?, 1, ?, 'accepted', 'Project owner / agreement author', ?)""",
            (agreement_id, user_id, datetime.now().isoformat()),
        )
        create_audit_log(user_id, "professional_team_agreement_opened")
        return True, "Agreement shared with current team members for individual review."
    return False, "Could not share this agreement."


def update_professional_team_agreement_lifecycle(agreement_id, review_date=None, renewal_date=None, lifecycle_status="active"):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    status = str(lifecycle_status or "").strip()
    if status not in ("active", "under_review", "renewal_due", "closed"):
        return False, "Choose a valid lifecycle status."
    dates = []
    for raw in (review_date, renewal_date):
        value = str(raw or "").strip() or None
        if value:
            try:
                date.fromisoformat(value)
            except ValueError:
                return False, "Use YYYY-MM-DD for review and renewal dates."
        dates.append(value)
    agreement = db_fetch_one(
        """SELECT a.id FROM professional_team_agreements a
        JOIN professional_project_teams t ON t.id = a.team_id
        JOIN professional_project_team_members m ON m.team_id = t.id
        WHERE a.id = ? AND t.owner_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (agreement_id, user_id, user_id),
    )
    if not agreement:
        return False, "Only the active project owner can update agreement lifecycle dates."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_agreement_lifecycle
        (agreement_id, review_date, renewal_date, lifecycle_status, updated_by, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(agreement_id) DO UPDATE SET
          review_date = excluded.review_date, renewal_date = excluded.renewal_date,
          lifecycle_status = excluded.lifecycle_status,
          updated_by = excluded.updated_by, updated_at = excluded.updated_at""",
        (agreement_id, dates[0], dates[1], status, user_id, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_agreement_lifecycle_updated")
        return True, "Agreement review and renewal schedule saved."
    return False, "Could not save agreement lifecycle schedule."


def list_professional_team_agreement_amendments(agreement_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT v.version_number, v.change_summary, v.created_at, u.display_name AS author_name,
          v.title AS archived_title, v.scope AS archived_scope,
          v.responsibilities AS archived_responsibilities,
          v.deliverables AS archived_deliverables,
          v.funding_terms AS archived_funding_terms,
          v.authorship_terms AS archived_authorship_terms,
          v.target_date AS archived_target_date
        FROM professional_team_agreement_amendments v
        JOIN professional_team_agreements a ON a.id = v.agreement_id
        JOIN professional_project_team_members m ON m.team_id = a.team_id AND m.user_id = ?
        JOIN users u ON u.id = v.created_by
        WHERE v.agreement_id = ? ORDER BY v.version_number DESC""",
        (st.session_state.user_id, agreement_id),
    )


def amend_professional_team_agreement(agreement_id, title, scope, responsibilities,
                                      deliverables="", funding_terms="", authorship_terms="",
                                      target_date=None, change_summary=""):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    values = [str(v or "").strip() for v in
              (title, scope, responsibilities, deliverables, funding_terms, authorship_terms, change_summary)]
    title, scope, responsibilities, deliverables, funding_terms, authorship_terms, summary = values
    if not (3 <= len(title) <= 140 and 10 <= len(scope) <= 3000 and 10 <= len(responsibilities) <= 3000):
        return False, "Check title, scope and responsibilities character limits."
    if len(deliverables) > 3000 or len(funding_terms) > 2000 or len(authorship_terms) > 2000 or not (5 <= len(summary) <= 1000):
        return False, "Check optional term limits and provide a 5–1,000 character change summary."
    due = str(target_date or "").strip() or None
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            return False, "Use a valid target date in YYYY-MM-DD format."
    agreement = db_fetch_one(
        """SELECT a.* FROM professional_team_agreements a
        JOIN professional_project_teams t ON t.id = a.team_id
        WHERE a.id = ? AND t.owner_id = ? AND t.status = 'active' AND a.status = 'open'""",
        (agreement_id, user_id),
    )
    if not agreement:
        return False, "Only the active project owner can amend a shared agreement."
    latest = db_fetch_one(
        "SELECT MAX(version_number) AS latest_version FROM professional_team_agreement_amendments WHERE agreement_id = ?",
        (agreement_id,),
    )
    version = int((latest or {}).get("latest_version") or 1) + 1
    now = datetime.now().isoformat()
    saved = db_execute(
        """INSERT INTO professional_team_agreement_amendments
        (id, agreement_id, version_number, change_summary, title, scope, responsibilities,
         deliverables, funding_terms, authorship_terms, target_date, created_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (secrets.token_hex(16), agreement_id, version, summary,
         agreement["title"], agreement["scope"], agreement["responsibilities"],
         agreement["deliverables"], agreement["funding_terms"], agreement["authorship_terms"],
         agreement["target_date"], user_id, now),
    )
    if not saved:
        return False, "Could not preserve the previous agreement version; no amendment was applied."
    updated = db_execute(
        """UPDATE professional_team_agreements SET title = ?, scope = ?, responsibilities = ?,
        deliverables = ?, funding_terms = ?, authorship_terms = ?, target_date = ?, updated_at = ?
        WHERE id = ? AND status = 'open'""",
        (title, scope, responsibilities, deliverables, funding_terms, authorship_terms, due, now, agreement_id),
    )
    if not updated:
        return False, "Previous version was preserved, but the amendment could not be applied. Please ask the project owner to review."
    db_execute(
        """DELETE FROM professional_team_agreement_consents
        WHERE agreement_id = ? AND user_id != ?""",
        (agreement_id, user_id),
    )
    db_execute(
        """INSERT INTO professional_team_agreement_consents
        (agreement_id, user_id, decision, note, decided_at)
        VALUES (?, ?, 'accepted', 'Project owner / amendment author', ?)
        ON CONFLICT(agreement_id, user_id) DO UPDATE SET
        decision = 'accepted', note = excluded.note, decided_at = excluded.decided_at""",
        (agreement_id, user_id, now),
    )
    db_execute(
        """INSERT INTO professional_team_agreement_version_consents
        (agreement_id, version_number, user_id, decision, note, decided_at)
        VALUES (?, ?, ?, 'accepted', 'Project owner / amendment author', ?)
        ON CONFLICT(agreement_id, version_number, user_id) DO UPDATE SET
          decision = 'accepted', note = excluded.note, decided_at = excluded.decided_at""",
        (agreement_id, version, user_id, now),
    )
    create_audit_log(user_id, "professional_team_agreement_amended")
    return True, "Amendment saved as version " + str(version) + ". Other team members must review the updated terms again."


def list_my_professional_team_agreements(team_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT a.*, u.display_name AS creator_name,
          (SELECT COUNT(*) FROM professional_team_agreement_consents c
           WHERE c.agreement_id = a.id AND c.decision = 'accepted') AS accepted_count,
          (SELECT COUNT(*) FROM professional_team_agreement_consents c
           WHERE c.agreement_id = a.id AND c.decision = 'declined') AS declined_count,
          (SELECT COUNT(*) FROM professional_project_team_members m
           WHERE m.team_id = a.team_id) AS member_count,
          (SELECT COUNT(*) FROM professional_project_team_members m
           WHERE m.team_id = a.team_id) -
          (SELECT COUNT(*) FROM professional_team_agreement_consents c
           WHERE c.agreement_id = a.id) AS pending_count
        FROM professional_team_agreements a
        JOIN professional_project_team_members mine
          ON mine.team_id = a.team_id AND mine.user_id = ?
        JOIN users u ON u.id = a.created_by
        WHERE a.team_id = ? ORDER BY a.created_at DESC""",
        (st.session_state.user_id, team_id),
    )


def respond_professional_team_agreement(agreement_id, decision, note=""):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    decision, note = str(decision or "").lower(), str(note or "").strip()
    if decision not in ("accepted", "declined") or len(note) > 1000:
        return False, "Choose accept or decline and keep the note under 1,000 characters."
    agreement = db_fetch_one(
        """SELECT a.id, a.team_id, a.status FROM professional_team_agreements a
        JOIN professional_project_team_members m ON m.team_id = a.team_id
        WHERE a.id = ? AND m.user_id = ? AND EXISTS (
          SELECT 1 FROM professional_project_teams t WHERE t.id = a.team_id AND t.status = 'active'
        )""",
        (agreement_id, user_id),
    )
    if not agreement or agreement["status"] != "open":
        return False, "This agreement is not open to your account."
    version_row = db_fetch_one(
        """SELECT COALESCE(MAX(version_number), 1) AS current_version
        FROM professional_team_agreement_amendments WHERE agreement_id = ?""",
        (agreement_id,),
    )
    current_version = int((version_row or {}).get("current_version") or 1)
    decided_at = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_agreement_consents
        (agreement_id, user_id, decision, note, decided_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(agreement_id, user_id) DO UPDATE SET
          decision = excluded.decision, note = excluded.note, decided_at = excluded.decided_at""",
        (agreement_id, user_id, decision, note, decided_at),
    )
    if ok:
        ok = db_execute(
            """INSERT INTO professional_team_agreement_version_consents
            (agreement_id, version_number, user_id, decision, note, decided_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(agreement_id, version_number, user_id) DO UPDATE SET
              decision = excluded.decision, note = excluded.note, decided_at = excluded.decided_at""",
            (agreement_id, current_version, user_id, decision, note, decided_at),
        )
    if ok:
        create_audit_log(user_id, "professional_team_agreement_response_" + decision)
        return True, "Your response has been recorded. This is an internal project record, not a legally binding e-signature."
    return False, "Could not record your response."


def get_professional_team_agreement_consents(agreement_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT c.user_id, u.display_name, c.decision, c.note, c.decided_at
        FROM professional_team_agreement_consents c
        JOIN users u ON u.id = c.user_id
        JOIN professional_team_agreements a ON a.id = c.agreement_id
        JOIN professional_project_team_members m
          ON m.team_id = a.team_id AND m.user_id = ?
        WHERE c.agreement_id = ? ORDER BY c.decided_at""",
        (st.session_state.user_id, agreement_id),
    )



def get_professional_team_agreement_version_consent_summary(agreement_id):
    """Show version-specific acknowledgement counts only to current team members."""
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT v.version_number,
          SUM(CASE WHEN v.decision = 'accepted' THEN 1 ELSE 0 END) AS accepted_count,
          SUM(CASE WHEN v.decision = 'declined' THEN 1 ELSE 0 END) AS declined_count,
          MAX(v.decided_at) AS latest_response
        FROM professional_team_agreement_version_consents v
        JOIN professional_team_agreements a ON a.id = v.agreement_id
        JOIN professional_project_team_members m
          ON m.team_id = a.team_id AND m.user_id = ?
        WHERE v.agreement_id = ?
        GROUP BY v.version_number ORDER BY v.version_number DESC""",
        (st.session_state.user_id, agreement_id),
    )


def get_professional_team_agreement_version_responses(agreement_id, version_number):
    """Return named acknowledgement states for one version to current team members only."""
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT m.user_id, u.display_name, m.role AS member_role,
          COALESCE(c.decision, 'pending') AS decision,
          COALESCE(c.note, '') AS note, c.decided_at
        FROM professional_team_agreements a
        JOIN professional_project_team_members viewer
          ON viewer.team_id = a.team_id AND viewer.user_id = ?
        JOIN professional_project_team_members m
          ON m.team_id = a.team_id
        JOIN users u ON u.id = m.user_id
        LEFT JOIN professional_team_agreement_version_consents c
          ON c.agreement_id = a.id AND c.version_number = ? AND c.user_id = m.user_id
        WHERE a.id = ? AND EXISTS (
          SELECT 1 FROM professional_project_teams t
          WHERE t.id = a.team_id AND t.status = 'active'
        )
        ORDER BY CASE COALESCE(c.decision, 'pending')
          WHEN 'declined' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END,
          u.display_name COLLATE NOCASE""",
        (st.session_state.user_id, int(version_number), agreement_id),
    )


def create_professional_team_risk_item(team_id, item_type, title, description,
                                         severity="medium", mitigation_plan="",
                                         linked_deliverable_id=None,
                                         responsible_member_id=None, due_date=None):
    if not require_login():
        return False, "Please sign in first."
    user_id = st.session_state.user_id
    item_type = str(item_type or "").strip().lower()
    title, description = str(title or "").strip(), str(description or "").strip()
    severity = str(severity or "").strip().lower()
    mitigation_plan = str(mitigation_plan or "").strip()
    if item_type not in ("risk", "dependency"):
        return False, "Choose risk or dependency."
    if not (3 <= len(title) <= 160 and 5 <= len(description) <= 1800):
        return False, "Title must be 3–160 characters and description 5–1,800."
    if severity not in ("low", "medium", "high", "critical") or len(mitigation_plan) > 1800:
        return False, "Choose a valid severity and keep mitigation under 1,800 characters."
    member = db_fetch_one(
        """SELECT m.member_role FROM professional_project_team_members m
        JOIN professional_project_teams t ON t.id = m.team_id
        WHERE m.team_id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, user_id),
    )
    if not member or member.get("member_role") not in ("owner", "lead"):
        return False, "Only the project owner or lead can create risk and dependency records."
    if linked_deliverable_id:
        deliverable = db_fetch_one(
            "SELECT id FROM professional_team_deliverables WHERE id = ? AND team_id = ?",
            (linked_deliverable_id, team_id),
        )
        if not deliverable:
            return False, "Linked deliverable must belong to this project."
    if responsible_member_id:
        assignee = db_fetch_one(
            "SELECT user_id FROM professional_project_team_members WHERE team_id = ? AND user_id = ?",
            (team_id, responsible_member_id),
        )
        if not assignee:
            return False, "Responsible person must be a current project member."
    due = str(due_date or "").strip() or None
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            return False, "Use YYYY-MM-DD for the due date."
    now = datetime.now().isoformat()
    ok = db_execute(
        """INSERT INTO professional_team_risk_register
        (id, team_id, item_type, title, description, severity, mitigation_plan,
         linked_deliverable_id, responsible_member_id, due_date, status, created_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?)""",
        (secrets.token_hex(16), team_id, item_type, title, description, severity,
         mitigation_plan, linked_deliverable_id, responsible_member_id, due,
         user_id, now, now),
    )
    if ok:
        create_audit_log(user_id, "professional_team_" + item_type + "_created")
        return True, item_type.title() + " record created."
    return False, "Could not save the risk / dependency record."


def list_professional_team_risk_items(team_id):
    if not require_login():
        return []
    return db_fetch_all(
        """SELECT r.id, r.item_type, r.title, r.description, r.severity,
          r.mitigation_plan, r.due_date, r.status, r.responsible_member_id,
          u.display_name AS responsible_name,
          d.title AS deliverable_title
        FROM professional_team_risk_register r
        JOIN professional_project_team_members viewer
          ON viewer.team_id = r.team_id AND viewer.user_id = ?
        LEFT JOIN users u ON u.id = r.responsible_member_id
        LEFT JOIN professional_team_deliverables d ON d.id = r.linked_deliverable_id
        JOIN professional_project_teams t ON t.id = r.team_id
        WHERE r.team_id = ? AND t.status = 'active'
        ORDER BY CASE r.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1
          WHEN 'medium' THEN 2 ELSE 3 END,
          CASE r.status WHEN 'open' THEN 0 WHEN 'monitoring' THEN 1
          WHEN 'mitigated' THEN 2 ELSE 3 END, r.due_date""",
        (st.session_state.user_id, team_id),
    )


def update_professional_team_risk_item(item_id, status, mitigation_plan=None):
    if not require_login():
        return False, "Please sign in first."
    status = str(status or "").strip().lower()
    if status not in ("open", "monitoring", "mitigated", "resolved"):
        return False, "Choose a valid risk status."
    user_id = st.session_state.user_id
    item = db_fetch_one(
        """SELECT r.team_id, r.responsible_member_id, m.member_role
        FROM professional_team_risk_register r
        JOIN professional_project_team_members m
          ON m.team_id = r.team_id AND m.user_id = ?
        JOIN professional_project_teams t ON t.id = r.team_id
        WHERE r.id = ? AND t.status = 'active'""",
        (user_id, item_id),
    )
    if not item:
        return False, "Record not found in an active project you belong to."
    if item.get("member_role") not in ("owner", "lead") and item.get("responsible_member_id") != user_id:
        return False, "Only the responsible member, project owner or lead can update this record."
    fields, params = ["status = ?", "updated_at = ?"], [status, datetime.now().isoformat()]
    if mitigation_plan is not None:
        mitigation_plan = str(mitigation_plan or "").strip()
        if len(mitigation_plan) > 1800:
            return False, "Mitigation plan must be 1,800 characters or fewer."
        fields.append("mitigation_plan = ?")
        params.append(mitigation_plan)
    params.append(item_id)
    ok = db_execute(
        "UPDATE professional_team_risk_register SET " + ", ".join(fields) + " WHERE id = ?",
        tuple(params),
    )
    if ok:
        create_audit_log(user_id, "professional_team_risk_item_updated")
        return True, "Risk / dependency record updated."
    return False, "Could not update the record."


def get_professional_team_agreement_lifecycle_summary(team_id):
    """Return account-scoped lifecycle reminders for agreements in a team."""
    if not require_login():
        return {"total": 0, "overdue": 0, "due_soon": 0, "rows": []}
    membership = db_fetch_one(
        """SELECT t.id FROM professional_project_teams t
        JOIN professional_project_team_members m ON m.team_id = t.id
        WHERE t.id = ? AND m.user_id = ? AND t.status = 'active'""",
        (team_id, st.session_state.user_id),
    )
    if not membership:
        return {"total": 0, "overdue": 0, "due_soon": 0, "rows": []}
    rows = db_fetch_all(
        """SELECT a.id, a.title, a.status AS agreement_status,
          l.review_date, l.renewal_date, l.lifecycle_status
        FROM professional_team_agreements a
        LEFT JOIN professional_team_agreement_lifecycle l ON l.agreement_id = a.id
        WHERE a.team_id = ? AND a.status = 'open'
        ORDER BY a.updated_at DESC""",
        (team_id,),
    )
    today = date.today()
    overdue, due_soon = 0, 0
    for row in rows:
        row["reminders"] = []
        for field, label in (("review_date", "Review"), ("renewal_date", "Renewal")):
            raw = str(row.get(field) or "").strip()
            if not raw:
                continue
            try:
                due = date.fromisoformat(raw)
            except ValueError:
                continue
            days = (due - today).days
            if days < 0:
                overdue += 1
                row["reminders"].append(label + " overdue by " + str(abs(days)) + " day(s)")
            elif days <= 30:
                due_soon += 1
                row["reminders"].append(label + " due in " + str(days) + " day(s)")
    return {"total": len(rows), "overdue": overdue, "due_soon": due_soon, "rows": rows}

def page_professional_world():
    render_world_hub("🚀 Professional World", "Build research skills, collaborations and professional outputs.", [
        ("Research Collaboration", "Define roles, deliverables, scope and written collaboration terms.", "Research Collaboration & Team Workspace"),
        ("Manuscript Builder", "Organize a research manuscript and its sections.", "Research Publication & Manuscript Builder"),
        ("Grant & Funding Planner", "Prepare a structured research funding proposal.", "Research Grant & Funding Proposal Builder"),
        ("Ayna AI", "Get help understanding neuroscience and research concepts.", "Ayna AI"),
    ], "access_professional_world")
    render_world_profile_directory("professional")
    st.divider()
    st.subheader("🌐 Global Research Project Network")
    st.caption("Owners can opt in to list an active project. Other members may request to join; the owner must approve. Only the project title, short scope, owner display name and member count are shown.")
    discoverable = list_discoverable_professional_projects()
    if not discoverable:
        st.info("No public research projects are listed yet.")
    for project in discoverable:
        with st.container(border=True):
            st.markdown(f"**{project['title']}**")
            st.caption(f"Project owner: {project['owner_name']} · Members: {project['member_count']}")
            if project.get("summary"):
                st.write(project["summary"])
            with st.form(f"join_public_project_{project['id']}"):
                join_note = st.text_area("Message to project owner (optional)", max_chars=1000, key=f"join_note_{project['id']}")
                join_submit = st.form_submit_button("Request to join")
            if join_submit:
                ok, message = request_professional_project_join(project["id"], join_note)
                (st.success if ok else st.error)(message)
    st.markdown("**Your project join requests**")
    my_requests = list_my_professional_project_join_requests("all")
    if not my_requests:
        st.caption("You have not sent any project join requests.")
    for my_request in my_requests:
        with st.container(border=True):
            st.write(f"**{my_request['project_title']}** · Owner: {my_request['owner_name']}")
            st.caption(f"Status: {my_request['status'].title()} · Sent: {my_request['created_at']}")
            if my_request.get("message"):
                st.write(my_request["message"])
            if my_request["status"] == "pending":
                if st.button("Cancel request", key=f"cancel_project_join_{my_request['id']}"):
                    ok, message = cancel_professional_project_join_request(my_request["id"])
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
    st.markdown("**Manage your project's public listing and join requests**")
    for own_team in list_my_professional_project_teams():
        if own_team["member_role"] != "owner":
            continue
        setting = db_fetch_one(
            "SELECT enabled FROM professional_project_discovery WHERE team_id = ?",
            (own_team["id"],),
        )
        current_enabled = bool(setting and setting.get("enabled"))
        with st.expander(own_team["title"]):
            new_enabled = st.checkbox(
                "List this project in Global Research Project Network",
                value=current_enabled, key=f"public_project_{own_team['id']}",
            )
            if st.button("Save listing preference", key=f"save_public_project_{own_team['id']}"):
                ok, message = set_professional_project_discoverable(own_team["id"], new_enabled)
                (st.success if ok else st.error)(message)
                if ok:
                    st.rerun()
            if own_team["status"] == "active":
                if st.button("Archive project", key=f"archive_public_project_{own_team['id']}"):
                    ok, message = archive_professional_project(own_team["id"])
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
            else:
                st.caption("This project is archived and is not open to new members.")
            requests = list_professional_project_join_requests(own_team["id"])
            if not requests:
                st.caption("No pending join requests.")
            for request in requests:
                st.write(f"**{request['display_name']}** · {request['created_at']}")
                if request.get("message"):
                    st.caption(request["message"])
                req_cols = st.columns(2)
                if req_cols[0].button("Accept", key=f"accept_project_join_{request['id']}"):
                    ok, message = respond_professional_project_join_request(request["id"], "accepted")
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                if req_cols[1].button("Decline", key=f"decline_project_join_{request['id']}"):
                    ok, message = respond_professional_project_join_request(request["id"], "declined")
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()


    st.divider()
    st.subheader("🤝 International Research Partnerships")
    st.caption("Create an optional, self-declared organisation profile to help research partners discover potential collaborators across countries.")
    st.warning("Institutional affiliation and role details are self-declared, not verified by NeuroLens. Public listing is optional. Do not enter confidential project or participant information.")
    own_profile = get_my_professional_partner_profile() or {}
    with st.expander("Create or update my partnership profile", expanded=not bool(own_profile)):
        with st.form("professional_partner_profile_form"):
            org_name = st.text_input("Institution / organisation name", value=own_profile.get("organisation_name", ""), max_chars=160)
            country = st.text_input("Country", value=own_profile.get("country", ""), max_chars=80)
            type_options = ["University", "Research institute", "Hospital or health service", "Non-profit or NGO", "Industry", "Independent researcher", "Other"]
            old_type = own_profile.get("organisation_type", "Independent researcher")
            org_type = st.selectbox("Organisation type", type_options, index=type_options.index(old_type) if old_type in type_options else 0)
            role = st.text_input("Your professional / research role", value=own_profile.get("professional_role", ""), max_chars=100)
            public = st.checkbox("Opt in to the public partnership directory", value=bool(own_profile.get("public_listing", 0)))
            save_profile = st.form_submit_button("Save partnership profile")
        if save_profile:
            ok, message = save_professional_partner_profile(org_name, country, org_type, role, public)
            (st.success if ok else st.error)(message)
            if ok:
                st.rerun()

    st.divider()
    st.subheader("💰 International Funding & Grant Discovery")
    st.caption("Community-submitted funding leads only — not an independently verified or live external funding feed. Always confirm eligibility, deadline and terms on the funder's official website.")
    funding_query = st.text_input("Search funder, topic or eligibility", key="funding_search_query")
    funding_country = st.text_input("Filter by country / region", key="funding_country_filter")
    funding_calls = list_global_funding_calls(funding_country, funding_query)
    if not funding_calls:
        st.info("No matching open funding calls have been submitted yet.")
    for funding in funding_calls:
        with st.container(border=True):
            st.markdown(f"**{funding['title']}**")
            st.caption(f"{funding['funder']} · {funding['country']} · Deadline: {funding['deadline']}")
            st.write("**Award:** " + funding["award"])
            st.write("**Eligibility:** " + funding["eligibility"])
            st.write(funding["description"])
            st.markdown(f"[Open official funding source]({funding['source_url']})")
            st.caption("Submitted by " + funding["posted_by"] + " · Verify independently before sharing personal information or applying.")
            if st.button("Save to my funding shortlist", key="save_funding_" + funding["id"]):
                ok, message = save_global_funding_call(funding["id"])
                (st.success if ok else st.info)(message)
    with st.expander("Submit a funding / grant lead"):
        with st.form("submit_global_funding_call"):
            funding_funder = st.text_input("Funder / organisation", max_chars=160)
            funding_title = st.text_input("Call title", max_chars=160)
            funding_country_input = st.text_input("Eligible country / region", max_chars=80)
            funding_award = st.text_input("Award amount / support", max_chars=120)
            funding_eligibility = st.text_area("Eligibility criteria", max_chars=1500)
            funding_deadline = st.text_input("Deadline (YYYY-MM-DD)", max_chars=10)
            funding_source = st.text_input("Official HTTPS source URL")
            funding_description = st.text_area("Scope and application notes", max_chars=3000)
            funding_submit = st.form_submit_button("Submit funding lead")
        if funding_submit:
            ok, message = publish_global_funding_call(funding_funder, funding_title, funding_country_input, funding_award, funding_eligibility, funding_deadline, funding_source, funding_description)
            (st.success if ok else st.error)(message)
            if ok:
                st.rerun()
    st.markdown("**My saved funding shortlist**")
    my_funding = list_my_global_funding_bookmarks()
    if not my_funding:
        st.caption("You have not saved any funding calls yet.")
    for saved_funding in my_funding:
        st.write(f"**{saved_funding['title']}** · {saved_funding['funder']} · Deadline: {saved_funding['deadline']}")
        st.caption(f"{saved_funding['country']} · {saved_funding['award']}")
        st.markdown(f"[Revisit official source]({saved_funding['source_url']})")

    st.divider()
    st.subheader("🌍 Global Research Opportunities")
    st.caption("A member-led board for research collaboration, paid roles, mentorship and funding leads. Applicants and opportunity owners must independently verify terms, identity and legitimacy.")
    with st.expander("Publish a research opportunity"):
        with st.form("global_research_opportunity_form"):
            opportunity_title = st.text_input("Opportunity title", max_chars=160)
            opportunity_types = ["Research collaboration", "Research assistant / volunteer", "Paid research role", "Mentorship", "Funding / grant", "Data or methods support", "Other"]
            opportunity_type = st.selectbox("Opportunity type", opportunity_types)
            opportunity_country = st.text_input("Country / region", max_chars=80)
            opportunity_remote = st.checkbox("Remote applications welcome", value=True)
            opportunity_description = st.text_area("Scope, requirements, compensation / funding details and expected contribution", max_chars=3000)
            opportunity_deadline = st.text_input("Application deadline (optional, YYYY-MM-DD)", max_chars=10)
            publish_opportunity = st.form_submit_button("Publish opportunity")
        if publish_opportunity:
            ok, message = create_global_research_opportunity(opportunity_title, opportunity_type, opportunity_country, opportunity_remote, opportunity_description, opportunity_deadline)
            (st.success if ok else st.error)(message)
            if ok:
                st.rerun()

    public_opportunities = list_global_research_opportunities()
    if not public_opportunities:
        st.info("No open opportunities are listed yet.")
    for opportunity in public_opportunities:
        with st.container(border=True):
            st.markdown(f"**{opportunity['title']}**")
            st.caption(f"{opportunity['opportunity_type']} · {opportunity['country']} · {'Remote welcome' if opportunity['remote_allowed'] else 'Location-based'} · Posted by {opportunity['owner_name']}")
            if opportunity.get("deadline"):
                st.caption("Deadline: " + opportunity["deadline"])
            st.write(opportunity["description"])
            with st.form("apply_global_opportunity_" + opportunity["id"]):
                application_message = st.text_area("Your application / expression of interest", max_chars=1500, key="global_opportunity_message_" + opportunity["id"])
                apply_now = st.form_submit_button("Apply / express interest")
            if apply_now:
                ok, message = apply_to_global_research_opportunity(opportunity["id"], application_message)
                (st.success if ok else st.error)(message)
                if ok:
                    st.rerun()

    st.markdown("**Manage your posted opportunities and applications**")
    for own_opportunity in list_my_global_research_opportunities():
        with st.expander(own_opportunity["title"] + " · " + own_opportunity["status"].title()):
            st.caption(f"Pending applications: {own_opportunity['pending_count']}")
            desired_status = "closed" if own_opportunity["status"] == "open" else "open"
            if st.button("Close opportunity" if desired_status == "closed" else "Reopen opportunity", key="toggle_global_opportunity_" + own_opportunity["id"]):
                ok, message = set_global_research_opportunity_status(own_opportunity["id"], desired_status)
                (st.success if ok else st.error)(message)
                if ok:
                    st.rerun()
            for application in list_global_opportunity_applications(own_opportunity["id"]):
                st.markdown(f"**{application['applicant_name']}** · {application['status'].title()} · {application['created_at']}")
                st.write(application["message"])
                if application["status"] == "pending" and own_opportunity["status"] == "open":
                    app_cols = st.columns(2)
                    if app_cols[0].button("Accept", key="accept_global_application_" + application["id"]):
                        ok, message = update_global_research_opportunity_application(application["id"], "accepted")
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
                    if app_cols[1].button("Decline", key="decline_global_application_" + application["id"]):
                        ok, message = update_global_research_opportunity_application(application["id"], "declined")
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()

    st.divider()
    st.subheader("🔎 Institutional Affiliation Review")
    st.caption("Submit links to public evidence for a manual review. Do not upload identity documents, private emails, certificates containing sensitive data or confidential records.")
    latest_verification = get_my_professional_partner_verification()
    if latest_verification:
        st.write("**Latest review status:** " + latest_verification["status"].replace("_", " ").title())
        if latest_verification.get("reviewer_note"):
            st.caption("Reviewer note: " + latest_verification["reviewer_note"])
    with st.expander("Request institutional affiliation review"):
        with st.form("partner_verification_request_form"):
            evidence_options = ["Official staff directory", "Institutional email domain", "Public institutional profile", "Other public evidence"]
            evidence_kind = st.selectbox("Evidence type", evidence_options)
            organisation_url = st.text_input("Official organisation website (HTTPS)", max_chars=500)
            evidence_url = st.text_input("Public page supporting your affiliation (HTTPS)", max_chars=500)
            evidence_note = st.text_area("Context for reviewer (do not include sensitive information)", max_chars=1500)
            submit_verification = st.form_submit_button("Submit for manual review")
        if submit_verification:
            ok, message = submit_professional_partner_verification(evidence_kind, organisation_url, evidence_url, evidence_note)
            (st.success if ok else st.error)(message)
            if ok:
                st.rerun()

    st.divider()
    st.subheader("📄 Cross-border Project Agreement Workspace")
    st.caption("Review and renewal dates are project reminders only; they do not automatically renew, terminate or legally validate an agreement.")
    for lifecycle_team in list_my_professional_project_teams():
        if lifecycle_team["status"] != "active":
            continue
        lifecycle_summary = get_professional_team_agreement_lifecycle_summary(lifecycle_team["id"])
        if lifecycle_summary["total"]:
            with st.expander("Agreement lifecycle overview · " + lifecycle_team["title"], expanded=bool(lifecycle_summary["overdue"] or lifecycle_summary["due_soon"])):
                lc1, lc2, lc3 = st.columns(3)
                lc1.metric("Open agreements", lifecycle_summary["total"])
                lc2.metric("Overdue dates", lifecycle_summary["overdue"])
                lc3.metric("Due within 30 days", lifecycle_summary["due_soon"])
                for lifecycle_row in lifecycle_summary["rows"]:
                    if lifecycle_row["reminders"]:
                        st.write("**" + lifecycle_row["title"] + "** · " + " | ".join(lifecycle_row["reminders"]))
                    elif lifecycle_row.get("review_date") or lifecycle_row.get("renewal_date"):
                        st.caption(lifecycle_row["title"] + " · No date due within 30 days.")

    st.caption("Project owners can prepare a written collaboration record. Current team members review and record their own decision.")
    st.warning("This is a project coordination record, not legal advice, a contract template, a verified e-signature or institutional approval. Obtain appropriate institutional/legal review before relying on any agreement.")
    for agreement_team in list_my_professional_project_teams():
        if agreement_team["status"] != "active":
            continue
        with st.expander("Agreement workspace · " + agreement_team["title"]):
            if agreement_team["member_role"] == "owner":
                with st.form("agreement_draft_form_" + agreement_team["id"]):
                    agreement_title = st.text_input("Agreement title", max_chars=140, key="agreement_title_" + agreement_team["id"])
                    agreement_scope = st.text_area("Research scope and objectives", max_chars=3000, key="agreement_scope_" + agreement_team["id"])
                    agreement_roles = st.text_area("Responsibilities and decision-making", max_chars=3000, key="agreement_roles_" + agreement_team["id"])
                    agreement_outputs = st.text_area("Deliverables and milestones", max_chars=3000, key="agreement_outputs_" + agreement_team["id"])
                    agreement_funding = st.text_area("Funding, expenses and resource terms (if applicable)", max_chars=2000, key="agreement_funding_" + agreement_team["id"])
                    agreement_authorship = st.text_area("Authorship, acknowledgement and intellectual contribution principles", max_chars=2000, key="agreement_authorship_" + agreement_team["id"])
                    agreement_date = st.text_input("Target completion date (YYYY-MM-DD, optional)", max_chars=10, key="agreement_date_" + agreement_team["id"])
                    draft_agreement = st.form_submit_button("Create agreement draft")
                if draft_agreement:
                    ok, message = create_professional_team_agreement(agreement_team["id"], agreement_title, agreement_scope, agreement_roles, agreement_outputs, agreement_funding, agreement_authorship, agreement_date)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
            for agreement in list_my_professional_team_agreements(agreement_team["id"]):
                st.markdown("**" + agreement["title"] + "**")
                latest_version_row = db_fetch_one(
                    "SELECT MAX(version_number) AS latest_version FROM professional_team_agreement_amendments WHERE agreement_id = ?",
                    (agreement["id"],),
                )
                current_version = int((latest_version_row or {}).get("latest_version") or 1)
                st.caption("Version " + str(current_version) + " · Status: " + agreement["status"].title() + " · Created by " + agreement["creator_name"])
                st.write("**Scope:**", agreement["scope"])
                st.write("**Responsibilities:**", agreement["responsibilities"])
                if agreement.get("deliverables"):
                    st.write("**Deliverables:**", agreement["deliverables"])
                if agreement.get("funding_terms"):
                    st.write("**Funding / resources:**", agreement["funding_terms"])
                if agreement.get("authorship_terms"):
                    st.write("**Authorship principles:**", agreement["authorship_terms"])
                if agreement.get("target_date"):
                    st.write("**Target date:**", agreement["target_date"])
                lifecycle = db_fetch_one(
                    "SELECT review_date, renewal_date, lifecycle_status FROM professional_team_agreement_lifecycle WHERE agreement_id = ?",
                    (agreement["id"],),
                )
                if lifecycle:
                    st.caption("Lifecycle: " + lifecycle["lifecycle_status"].replace("_", " ").title() +
                               " · Review: " + str(lifecycle.get("review_date") or "Not set") +
                               " · Renewal: " + str(lifecycle.get("renewal_date") or "Not set"))
                version_responses = get_professional_team_agreement_version_consent_summary(agreement["id"])
                if version_responses:
                    with st.expander("Version-by-version partner acknowledgements"):
                        for response_version in version_responses:
                            st.write(
                                "Version " + str(response_version["version_number"]) +
                                " · " + str(response_version["accepted_count"] or 0) + " accepted" +
                                " · " + str(response_version["declined_count"] or 0) + " declined"
                            )
                            st.caption("Latest response: " + str(response_version.get("latest_response") or "Not available"))
                            version_members = get_professional_team_agreement_version_responses(
                                agreement["id"], response_version["version_number"]
                            )
                            for version_member in version_members:
                                status_label = str(version_member["decision"]).title()
                                st.write(
                                    version_member["display_name"] + " · " +
                                    str(version_member["member_role"]).title() + " · " + status_label
                                )
                                if version_member.get("note"):
                                    st.caption(version_member["note"])
                amendment_history = list_professional_team_agreement_amendments(agreement["id"])
                if amendment_history:
                    with st.expander("Amendment history"):
                        for version_row in amendment_history:
                            st.write("Archived terms before version " + str(version_row["version_number"]) + " (previous version " + str(int(version_row["version_number"]) - 1) + ") · " + version_row["author_name"] + " · " + version_row["created_at"])
                            st.caption(version_row["change_summary"])
                            with st.expander("View archived version " + str(int(version_row["version_number"]) - 1) + " terms"):
                                st.write("**Title:**", version_row["archived_title"])
                                st.write("**Scope:**", version_row["archived_scope"])
                                st.write("**Responsibilities:**", version_row["archived_responsibilities"])
                                if version_row.get("archived_deliverables"):
                                    st.write("**Deliverables:**", version_row["archived_deliverables"])
                                if version_row.get("archived_funding_terms"):
                                    st.write("**Funding / resources:**", version_row["archived_funding_terms"])
                                if version_row.get("archived_authorship_terms"):
                                    st.write("**Authorship principles:**", version_row["archived_authorship_terms"])
                                if version_row.get("archived_target_date"):
                                    st.write("**Target date:**", version_row["archived_target_date"])
                if agreement_team["member_role"] == "owner":
                    with st.expander("Agreement lifecycle schedule"):
                        with st.form("agreement_lifecycle_" + agreement["id"]):
                            review_value = st.text_input("Next review date (YYYY-MM-DD)", value=(lifecycle.get("review_date") or "") if lifecycle else "", key="agreement_review_" + agreement["id"])
                            renewal_value = st.text_input("Renewal date (YYYY-MM-DD)", value=(lifecycle.get("renewal_date") or "") if lifecycle else "", key="agreement_renewal_" + agreement["id"])
                            lifecycle_value = st.selectbox("Lifecycle status", ["active", "under_review", "renewal_due", "closed"], index=(["active", "under_review", "renewal_due", "closed"].index(lifecycle["lifecycle_status"]) if lifecycle else 0), key="agreement_lifecycle_status_" + agreement["id"])
                            save_lifecycle = st.form_submit_button("Save review / renewal schedule")
                        if save_lifecycle:
                            ok, message = update_professional_team_agreement_lifecycle(agreement["id"], review_value, renewal_value, lifecycle_value)
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()
                    if agreement["status"] == "open":
                        with st.expander("Propose agreement amendment"):
                            with st.form("agreement_amendment_" + agreement["id"]):
                                amendment_title = st.text_input("Updated agreement title", value=agreement["title"], max_chars=140, key="amend_title_" + agreement["id"])
                                amendment_scope = st.text_area("Updated scope", value=agreement["scope"], max_chars=3000, key="amend_scope_" + agreement["id"])
                                amendment_roles = st.text_area("Updated responsibilities", value=agreement["responsibilities"], max_chars=3000, key="amend_roles_" + agreement["id"])
                                amendment_outputs = st.text_area("Updated deliverables", value=agreement.get("deliverables") or "", max_chars=3000, key="amend_outputs_" + agreement["id"])
                                amendment_funding = st.text_area("Updated funding terms", value=agreement.get("funding_terms") or "", max_chars=2000, key="amend_funding_" + agreement["id"])
                                amendment_authorship = st.text_area("Updated authorship principles", value=agreement.get("authorship_terms") or "", max_chars=2000, key="amend_authorship_" + agreement["id"])
                                amendment_date = st.text_input("Updated target date (YYYY-MM-DD)", value=agreement.get("target_date") or "", max_chars=10, key="amend_date_" + agreement["id"])
                                amendment_summary = st.text_area("What changed and why?", max_chars=1000, key="amend_summary_" + agreement["id"])
                                submit_amendment = st.form_submit_button("Save amendment and request renewed team review")
                            if submit_amendment:
                                ok, message = amend_professional_team_agreement(
                                    agreement["id"], amendment_title, amendment_scope, amendment_roles,
                                    amendment_outputs, amendment_funding, amendment_authorship,
                                    amendment_date, amendment_summary,
                                )
                                (st.success if ok else st.error)(message)
                                if ok:
                                    st.rerun()
                if agreement["status"] == "draft" and agreement_team["member_role"] == "owner":
                    if st.button("Share draft with team", key="publish_agreement_" + agreement["id"]):
                        ok, message = publish_professional_team_agreement(agreement["id"])
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
                elif agreement["status"] == "open":
                    existing = db_fetch_one(
                        "SELECT decision, note FROM professional_team_agreement_consents WHERE agreement_id = ? AND user_id = ?",
                        (agreement["id"], st.session_state.user_id),
                    )
                    st.caption("Team acknowledgement: " + str(agreement["accepted_count"]) + " accepted · " + str(agreement.get("declined_count", 0)) + " declined · " + str(max(0, agreement.get("pending_count", 0))) + " pending / " + str(agreement["member_count"]) + " team members")
                    if not existing or agreement_team["member_role"] != "owner":
                        response_note = st.text_input("Optional response note", max_chars=1000, key="agreement_note_" + agreement["id"])
                        response_choice = st.radio("Your decision", ["accepted", "declined"], horizontal=True, key="agreement_decision_" + agreement["id"])
                        if st.button("Record my decision", key="agreement_respond_" + agreement["id"]):
                            ok, message = respond_professional_team_agreement(agreement["id"], response_choice, response_note)
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()
                    else:
                        st.caption("Your current response: " + existing["decision"].title())
                    with st.expander("Team responses"):
                        for consent in get_professional_team_agreement_consents(agreement["id"]):
                            st.write(consent["display_name"] + " — " + consent["decision"].title())
                            if consent.get("note"):
                                st.caption(consent["note"])

    st.divider()
    st.subheader("🌍 Cross-border Partnership Management")
    st.caption("Record partner organisations and shared milestones inside each private project team. Records are visible only to current team members; adding an organisation does not verify its affiliation or create an institutional agreement.")
    for partnership_team in list_my_professional_project_teams():
        with st.expander("Partnership tracking · " + partnership_team["title"]):
            if partnership_team["status"] == "active" and partnership_team["member_role"] in ("owner", "lead"):
                with st.form("team_partner_org_form_" + partnership_team["id"]):
                    partner_org_name = st.text_input("Partner organisation", max_chars=160, key="partner_org_name_" + partnership_team["id"])
                    partner_org_country = st.text_input("Country / region", max_chars=80, key="partner_org_country_" + partnership_team["id"])
                    partner_org_type = st.text_input("Organisation type", max_chars=80, key="partner_org_type_" + partnership_team["id"], placeholder="University, NGO, research institute…")
                    partner_org_role = st.text_input("Coordinator role (optional; no personal contact details)", max_chars=100, key="partner_org_role_" + partnership_team["id"])
                    partner_org_scope = st.text_area("Proposed collaboration scope", max_chars=1500, key="partner_org_scope_" + partnership_team["id"])
                    add_partner_org = st.form_submit_button("Add partner organisation")
                if add_partner_org:
                    ok, message = add_professional_team_partner_organisation(partnership_team["id"], partner_org_name, partner_org_country, partner_org_type, partner_org_scope, partner_org_role)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
                with st.form("team_milestone_form_" + partnership_team["id"]):
                    milestone_title = st.text_input("Shared milestone", max_chars=160, key="milestone_title_" + partnership_team["id"])
                    milestone_description = st.text_area("Milestone description", max_chars=1500, key="milestone_desc_" + partnership_team["id"])
                    milestone_due = st.text_input("Target date (YYYY-MM-DD, optional)", max_chars=10, key="milestone_due_" + partnership_team["id"])
                    add_milestone = st.form_submit_button("Add milestone")
                if add_milestone:
                    ok, message = add_professional_team_milestone(partnership_team["id"], milestone_title, milestone_description, milestone_due)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
            st.markdown("**Partner organisations recorded for this team**")
            recorded_partners = list_professional_team_partner_organisations(partnership_team["id"])
            if not recorded_partners:
                st.caption("No partner organisations recorded.")
            for recorded_partner in recorded_partners:
                st.markdown("**" + recorded_partner["organisation_name"] + "** · " + recorded_partner["country"])
                st.caption(recorded_partner["organisation_type"] + (" · " + recorded_partner["coordinator_role"] if recorded_partner.get("coordinator_role") else ""))
                st.write(recorded_partner["collaboration_scope"])
            st.markdown("**Shared milestones**")
            team_milestones = list_professional_team_milestones(partnership_team["id"])
            if not team_milestones:
                st.caption("No milestones have been added.")
            for milestone in team_milestones:
                st.markdown("**" + milestone["title"] + "** · " + milestone["status"].replace("_", " ").title())
                if milestone.get("due_date"):
                    st.caption("Target: " + milestone["due_date"])
                if milestone.get("description"):
                    st.write(milestone["description"])
                if partnership_team["status"] == "active" and partnership_team["member_role"] in ("owner", "lead"):
                    status_options = ["planned", "in_progress", "at_risk", "completed"]
                    current_status = milestone["status"]
                    new_status = st.selectbox("Milestone status", status_options, index=status_options.index(current_status), key="milestone_status_" + milestone["id"])
                    if st.button("Update milestone", key="update_milestone_" + milestone["id"]):
                        ok, message = update_professional_team_milestone(milestone["id"], new_status)
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()

    st.divider()
    st.subheader("🛡️ Research Governance & Compliance Tracker")
    st.caption("A team checklist for tracking governance responsibilities across borders. It does not grant ethics approval, verify institutional permissions or replace local laws, IRB/REC review, data-protection review or legal advice.")
    st.warning("Do not enter participant names, contact details, health records, consent forms, identifiable datasets, passwords or confidential evidence. Store only non-sensitive progress notes and references to approved institutional systems.")
    governance_categories = [
        "Ethics review", "Protocol and preregistration", "Participant information and consent",
        "Data protection and access", "Data sharing and transfer", "Safety monitoring",
        "Institutional permissions", "Dissemination and authorship",
    ]
    for governance_team in list_my_professional_project_teams():
        with st.expander("Governance checklist · " + governance_team["title"]):
            if governance_team["status"] == "active" and governance_team["member_role"] in ("owner", "lead"):
                with st.form("governance_item_form_" + governance_team["id"]):
                    governance_category = st.selectbox("Governance area", governance_categories, key="gov_category_" + governance_team["id"])
                    governance_title = st.text_input("Checklist requirement", max_chars=160, key="gov_title_" + governance_team["id"], placeholder="e.g. Confirm ethics committee review pathway")
                    governance_members = list_professional_project_team_members(governance_team["id"])
                    governance_member_options = {"Unassigned": ""}
                    governance_member_options.update({m["display_name"]: m["user_id"] for m in governance_members})
                    governance_assignee_name = st.selectbox("Responsible team member", list(governance_member_options), key="gov_assignee_" + governance_team["id"])
                    governance_due = st.text_input("Target date (YYYY-MM-DD, optional)", max_chars=10, key="gov_due_" + governance_team["id"])
                    governance_note = st.text_area("Non-sensitive progress note only", max_chars=1000, key="gov_note_" + governance_team["id"])
                    add_governance_item = st.form_submit_button("Add governance checklist item")
                if add_governance_item:
                    ok, message = create_professional_team_governance_item(
                        governance_team["id"], governance_category, governance_title,
                        governance_member_options[governance_assignee_name], governance_due, governance_note,
                    )
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
            governance_items = list_professional_team_governance_items(governance_team["id"])
            if not governance_items:
                st.caption("No governance checklist items have been added.")
            for governance_item in governance_items:
                st.markdown("**" + governance_item["title"] + "**")
                st.caption(governance_item["category"] + " · Responsible: " + governance_item["responsible_name"])
                if governance_item.get("due_date"):
                    st.caption("Target date: " + governance_item["due_date"])
                if governance_item.get("non_sensitive_note"):
                    st.write(governance_item["non_sensitive_note"])
                status_values = ["not_started", "in_progress", "awaiting_review", "complete", "not_applicable"]
                current_governance_status = governance_item["status"]
                next_governance_status = st.selectbox(
                    "Checklist status", status_values,
                    index=status_values.index(current_governance_status),
                    key="gov_status_" + governance_item["id"],
                )
                if st.button("Save governance status", key="save_gov_status_" + governance_item["id"]):
                    ok, message = update_professional_team_governance_item(governance_item["id"], next_governance_status)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()

    st.divider()
    st.subheader("🔐 Project Data Access & Sharing Approval Register")
    st.caption("Record team decisions about proposed access to named project resources. This register does not connect to storage, grant file permissions, transfer datasets or enforce technical access controls.")
    st.warning("Use generic resource labels only. Never upload or paste participant-level data, personal information, health records, credentials, identifiable datasets or confidential documents here. Actual data access must be configured separately in an approved secure system.")
    for access_team in list_my_professional_project_teams():
        with st.expander("Data access register · " + access_team["title"]):
            if access_team["status"] == "active":
                with st.form("data_access_request_form_" + access_team["id"]):
                    access_resource = st.text_input("Generic resource label", max_chars=160, key="data_resource_" + access_team["id"], placeholder="e.g. De-identified survey dataset — workspace reference")
                    access_purpose = st.text_area("Purpose and justification", max_chars=1200, key="data_purpose_" + access_team["id"])
                    access_scope = st.selectbox("Requested scope", ["View metadata only", "View de-identified data", "Edit project documentation", "Other limited access"], key="data_scope_" + access_team["id"])
                    submit_access_request = st.form_submit_button("Submit access request")
                if submit_access_request:
                    ok, message = create_professional_team_data_access_request(access_team["id"], access_resource, access_purpose, access_scope)
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
            access_requests = list_professional_team_data_access_requests(access_team["id"])
            if not access_requests:
                st.caption("No access requests recorded.")
            for access_request in access_requests:
                st.markdown("**" + access_request["resource_label"] + "** · " + access_request["status"].title())
                st.caption(access_request["requester_name"] + " · " + access_request["access_scope"] + " · " + access_request["created_at"])
                st.write(access_request["purpose"])
                if access_request.get("reviewer_note"):
                    st.caption("Review note: " + access_request["reviewer_note"])
                if access_team["status"] == "active" and access_team["member_role"] in ("owner", "lead"):
                    if access_request["status"] == "pending":
                        review_note = st.text_input("Reviewer note (optional)", max_chars=1000, key="data_review_note_" + access_request["id"])
                        decision_cols = st.columns(2)
                        if decision_cols[0].button("Approve request record", key="approve_data_request_" + access_request["id"]):
                            ok, message = review_professional_team_data_access_request(access_request["id"], "approved", review_note)
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()
                        if decision_cols[1].button("Decline request", key="decline_data_request_" + access_request["id"]):
                            ok, message = review_professional_team_data_access_request(access_request["id"], "declined", review_note)
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()
                    elif access_request["status"] == "approved":
                        if st.button("Revoke approval record", key="revoke_data_request_" + access_request["id"]):
                            ok, message = review_professional_team_data_access_request(access_request["id"], "revoked", "Approval record revoked by project lead.")
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()

    st.divider()
    st.subheader("🌐 International Data Sharing & Transfer Register")
    st.caption("Record proposed cross-border data-sharing activities, partner context, purpose, countries and review status. This is an administrative register only; it does not transmit data or establish legal permission to transfer it.")
    st.warning("Do not enter personal data, participant details, health information, identifiable datasets, credentials or confidential evidence. Before any real transfer, obtain required ethics, institutional, contractual and data-protection approvals and use an approved secure transfer channel.")
    for transfer_team in list_my_professional_project_teams():
        with st.expander("Data sharing and transfer · " + transfer_team["title"]):
            if transfer_team["status"] == "active":
                transfer_partner_rows = db_fetch_all(
                    "SELECT id, organisation_name FROM professional_team_partner_organisations WHERE team_id = ? ORDER BY organisation_name",
                    (transfer_team["id"],),
                )
                transfer_partner_labels = {"No partner linked": None}
                for partner in transfer_partner_rows:
                    transfer_partner_labels[partner["organisation_name"]] = partner["id"]
                with st.form("data_transfer_form_" + transfer_team["id"]):
                    transfer_resource = st.text_input("Generic resource label", max_chars=160, key="transfer_resource_" + transfer_team["id"])
                    transfer_purpose = st.text_area("Purpose of sharing/transfer", max_chars=1200, key="transfer_purpose_" + transfer_team["id"])
                    transfer_partner_label = st.selectbox("Partner organisation", list(transfer_partner_labels), key="transfer_partner_" + transfer_team["id"])
                    transfer_source = st.text_input("Source country", max_chars=80, key="transfer_source_" + transfer_team["id"])
                    transfer_destination = st.text_input("Destination country", max_chars=80, key="transfer_destination_" + transfer_team["id"])
                    transfer_agreement = st.text_input("Agreement / approval reference (non-sensitive)", max_chars=160, key="transfer_agreement_" + transfer_team["id"])
                    transfer_date = st.text_input("Planned transfer date (YYYY-MM-DD, optional)", max_chars=10, key="transfer_date_" + transfer_team["id"])
                    submit_transfer = st.form_submit_button("Submit transfer for review")
                if submit_transfer:
                    ok, message = create_professional_team_data_transfer(
                        transfer_team["id"], transfer_resource, transfer_purpose,
                        transfer_source, transfer_destination,
                        transfer_partner_labels[transfer_partner_label], transfer_agreement, transfer_date,
                    )
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
            transfer_rows = list_professional_team_data_transfers(transfer_team["id"])
            if not transfer_rows:
                st.caption("No transfer records submitted.")
            for transfer_row in transfer_rows:
                st.markdown("**" + transfer_row["resource_label"] + "** · " + transfer_row["status"].replace("_", " ").title())
                st.caption(
                    transfer_row["requester_name"] + " · " + transfer_row["source_country"] +
                    " → " + transfer_row["destination_country"] +
                    (" · Partner: " + transfer_row["partner_name"] if transfer_row.get("partner_name") else "")
                )
                st.write(transfer_row["transfer_purpose"])
                if transfer_row.get("agreement_reference"):
                    st.caption("Reference: " + transfer_row["agreement_reference"])
                if transfer_row.get("planned_date"):
                    st.caption("Planned date: " + transfer_row["planned_date"])
                if transfer_row.get("review_note"):
                    st.caption("Review note: " + transfer_row["review_note"])
                if transfer_team["status"] == "active" and transfer_team["member_role"] in ("owner", "lead") and transfer_row["status"] == "pending_review":
                    transfer_note = st.text_input("Review note (optional)", max_chars=1000, key="transfer_note_" + transfer_row["id"])
                    transfer_cols = st.columns(2)
                    if transfer_cols[0].button("Approve transfer record", key="approve_transfer_" + transfer_row["id"]):
                        ok, message = review_professional_team_data_transfer(transfer_row["id"], "approved", transfer_note)
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
                    if transfer_cols[1].button("Decline transfer", key="decline_transfer_" + transfer_row["id"]):
                        ok, message = review_professional_team_data_transfer(transfer_row["id"], "declined", transfer_note)
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
                if transfer_team["status"] == "active" and transfer_team["member_role"] in ("owner", "lead") and transfer_row["status"] == "approved":
                    if st.button("Mark transfer completed", key="complete_transfer_" + transfer_row["id"]):
                        ok, message = review_professional_team_data_transfer(transfer_row["id"], "completed", "Marked completed by project lead.")
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
                if transfer_team["status"] == "active" and transfer_row["requester_id"] == st.session_state.user_id and transfer_row["status"] == "pending_review":
                    if st.button("Cancel my pending transfer", key="cancel_transfer_" + transfer_row["id"]):
                        ok, message = review_professional_team_data_transfer(transfer_row["id"], "cancelled", "Cancelled by requester.")
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()

    st.divider()
    st.divider()
    st.subheader("📊 Global Project Reporting Dashboard")
    st.caption("A consolidated, account-scoped view of project tasks, shared deliverables, partner organisations and milestones. Overdue means a recorded due date is earlier than today and the item is not completed.")
    reporting_rows = get_my_global_project_reporting()
    if not reporting_rows:
        st.info("Your project reporting summary will appear here when you join a project team.")
    else:
        total_projects = len(reporting_rows)
        total_partners = sum(item["partners_total"] for item in reporting_rows)
        total_deliverables = sum(item["deliverables_total"] for item in reporting_rows)
        completed_deliverables = sum(item["deliverables_completed"] for item in reporting_rows)
        overdue_items = sum(item["deliverables_overdue"] + item["milestones_overdue"] for item in reporting_rows)
        dashboard_cols = st.columns(4)
        dashboard_cols[0].metric("Project teams", total_projects)
        dashboard_cols[1].metric("Partner organisations", total_partners)
        dashboard_cols[2].metric("Deliverables completed", f"{completed_deliverables}/{total_deliverables}")
        dashboard_cols[3].metric("Overdue outputs / milestones", overdue_items)
        for report in reporting_rows:
            with st.container(border=True):
                st.markdown("**" + report["title"] + "**")
                st.caption("Team status: " + report["team_status"].title() + " · Your role: " + report["role"].title())
                st.markdown('**Team contribution & participation overview**')
                contribution_rows = get_professional_team_contribution_intelligence(report['team_id'])
                if contribution_rows:
                    for contribution in contribution_rows:
                        with st.container(border=True):
                            st.write('**' + contribution['display_name'] + '** · ' + contribution['role'].title())
                            cc1, cc2, cc3, cc4 = st.columns(4)
                            cc1.metric('Project updates', contribution['updates_total'])
                            cc2.metric('Contribution notes', contribution['contribution_entries'])
                            cc3.metric('Tasks completed', str(contribution['tasks_completed']) + '/' + str(contribution['tasks_assigned']))
                            cc4.metric('Deliverables completed', str(contribution['deliverables_completed']) + '/' + str(contribution['deliverables_assigned']))
                            st.caption('Last recorded update: ' + str(contribution['last_update'] or 'No updates recorded'))
                else:
                    st.caption('Participation details will appear as team members record updates and assigned work.')
                st.markdown('**Research Impact & Knowledge Outputs**')
                st.caption('Team-submitted records for manuscripts, publications, datasets and other outputs. Status and links are not independently verified by NeuroLens.')
                with st.expander('＋ Add a research output', expanded=False):
                    with st.form('knowledge_output_form_' + report['team_id']):
                        ko_type = st.selectbox('Output type', ['manuscript','publication','preprint','dataset','protocol','poster','software','report','other'], key='ko_type_' + report['team_id'])
                        ko_title = st.text_input('Title', max_chars=200, key='ko_title_' + report['team_id'])
                        ko_description = st.text_area('Description / contribution note', max_chars=2000, key='ko_desc_' + report['team_id'])
                        ko_status = st.selectbox('Current status', ['planned','in_progress','submitted','accepted','published','archived'], key='ko_status_' + report['team_id'])
                        ko_url = st.text_input('Public HTTPS link (optional)', key='ko_url_' + report['team_id'])
                        ko_doi = st.text_input('DOI (optional)', max_chars=150, key='ko_doi_' + report['team_id'])
                        ko_submit = st.form_submit_button('Save research output')
                    if ko_submit:
                        ok, message = add_professional_team_knowledge_output(report['team_id'], ko_type, ko_title, ko_description, ko_status, ko_url, ko_doi)
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()
                knowledge_outputs = list_professional_team_knowledge_outputs(report['team_id'])
                if knowledge_outputs:
                    output_totals = {}
                    for output in knowledge_outputs:
                        output_totals[output['status']] = output_totals.get(output['status'], 0) + 1
                    ko_cols = st.columns(4)
                    ko_cols[0].metric('Recorded outputs', len(knowledge_outputs))
                    ko_cols[1].metric('Published', output_totals.get('published', 0))
                    ko_cols[2].metric('Submitted', output_totals.get('submitted', 0))
                    ko_cols[3].metric('In progress', output_totals.get('in_progress', 0))
                    for output in knowledge_outputs:
                        with st.container(border=True):
                            st.write('**' + output['title'] + '** · ' + output['output_type'].replace('_',' ').title())
                            st.caption('Status: ' + output['status'].replace('_',' ').title() + ' · Added by ' + output['submitted_by'])
                            if output.get('description'):
                                st.write(output['description'])
                            if output.get('doi'):
                                st.caption('DOI: ' + output['doi'])
                            if output.get('external_url'):
                                st.markdown('[Open public output](' + output['external_url'] + ')')
                            review_status = output.get('review_status') or 'not_requested'
                            st.caption('Owner review: ' + review_status.replace('_',' ').title())
                            if review_status in ('not_requested', 'not_verified'):
                                if st.button('Request owner review', key='request_output_review_' + output['id']):
                                    ok, message = request_professional_team_output_review(output['id'])
                                    (st.success if ok else st.error)(message)
                                    if ok:
                                        st.rerun()
                            if output.get('review_note'):
                                st.caption('Reviewer note: ' + output['review_note'])
                else:
                    st.caption('No research outputs have been recorded for this project yet.')
                partner_performance = get_professional_team_partner_performance(report['team_id'])
                if partner_performance:
                    st.markdown('**Partner-linked deliverable performance**')
                    for partner_metric in partner_performance:
                        with st.container(border=True):
                            st.write('**' + partner_metric['organisation_name'] + '** · ' + partner_metric['country'])
                            pc1, pc2, pc3, pc4 = st.columns(4)
                            pc1.metric('Completed', str(partner_metric['completed']) + '/' + str(partner_metric['deliverables_total']))
                            pc2.metric('Completion', str(partner_metric['completion_percent']) + '%')
                            pc3.metric('Blocked', partner_metric['blocked'])
                            pc4.metric('Overdue', partner_metric['overdue'])
                            if partner_metric['in_progress']:
                                st.caption(str(partner_metric['in_progress']) + ' deliverable(s) in progress.')
                else:
                    st.caption('Partner-level performance will appear when deliverables are linked to recorded partner organisations.')
                report_cols = st.columns(3)
                report_cols[0].metric("Tasks", f'{report["tasks_completed"]}/{report["tasks_total"]}', delta=f'{report["tasks_blocked"]} blocked' if report["tasks_blocked"] else None)
                report_cols[1].metric("Deliverables", f'{report["deliverables_completed"]}/{report["deliverables_total"]}', delta=f'{report["deliverables_overdue"]} overdue' if report["deliverables_overdue"] else None)
                report_cols[2].metric("Milestones", f'{report["milestones_completed"]}/{report["milestones_total"]}', delta=f'{report["milestones_at_risk"]} at risk' if report["milestones_at_risk"] else None)
                if report["deliverables_total"]:
                    st.progress(report["deliverables_completed"] / report["deliverables_total"], text="Shared deliverables completion")
                if report["milestones_total"]:
                    st.progress(report["milestones_completed"] / report["milestones_total"], text="Milestone completion")
                st.caption(
                    f'In progress: {report["deliverables_in_progress"]} deliverables · '
                    f'{report["milestones_in_progress"]} milestones · '
                    f'Overdue milestones: {report["milestones_overdue"]} · '
                    f'Partner organisations: {report["partners_total"]}'
                )
        st.download_button(
            "Download project reporting CSV",
            data="Project,Team status,Your role,Partners,Tasks total,Tasks completed,Tasks blocked,Deliverables total,Deliverables completed,Deliverables blocked,Deliverables overdue,Milestones total,Milestones completed,Milestones at risk,Milestones overdue\n" + "\n".join(
                ",".join('"' + str(value).replace('"', '""') + '"' for value in [
                    item["title"], item["team_status"], item["role"], item["partners_total"],
                    item["tasks_total"], item["tasks_completed"], item["tasks_blocked"],
                    item["deliverables_total"], item["deliverables_completed"], item["deliverables_blocked"],
                    item["deliverables_overdue"], item["milestones_total"], item["milestones_completed"],
                    item["milestones_at_risk"], item["milestones_overdue"]
                ]) for item in reporting_rows
            ),
            file_name="neurolens_project_reporting.csv",
            mime="text/csv",
            key="download_global_project_reporting_csv",
        )

    st.subheader("📦 Shared Deliverables & Partner Reporting")
    st.caption("Track outputs agreed by the team, optionally link each item to a partner organisation, and assign it to a team member. Status updates are visible to project members.")
    for deliverable_team in list_my_professional_project_teams():
        with st.expander("Deliverables · " + deliverable_team["title"]):
            if deliverable_team["status"] == "active" and deliverable_team["member_role"] in ("owner", "lead"):
                partner_choices = list_professional_team_partner_organisations(deliverable_team["id"])
                partner_rows = db_fetch_all(
                    """SELECT id, organisation_name FROM professional_team_partner_organisations
                    WHERE team_id = ? ORDER BY organisation_name""",
                    (deliverable_team["id"],),
                )
                team_people = list_professional_project_team_members(deliverable_team["id"])
                assignee_labels = {"Unassigned": None}
                for person in team_people:
                    assignee_labels[person["display_name"] + " · " + person["user_id"][-6:]] = person["user_id"]
                partner_labels = {"No partner linked": None}
                for partner_row in partner_rows:
                    partner_labels[partner_row["organisation_name"]] = partner_row["id"]
                with st.form("team_deliverable_form_" + deliverable_team["id"]):
                    deliverable_title = st.text_input("Deliverable / output", max_chars=160, key="deliverable_title_" + deliverable_team["id"])
                    deliverable_desc = st.text_area("Acceptance criteria / details", max_chars=1500, key="deliverable_desc_" + deliverable_team["id"])
                    chosen_partner = st.selectbox("Partner organisation", list(partner_labels.keys()), key="deliverable_partner_" + deliverable_team["id"])
                    chosen_assignee = st.selectbox("Responsible team member", list(assignee_labels.keys()), key="deliverable_assignee_" + deliverable_team["id"])
                    deliverable_due = st.text_input("Due date (YYYY-MM-DD, optional)", max_chars=10, key="deliverable_due_" + deliverable_team["id"])
                    save_deliverable = st.form_submit_button("Create shared deliverable")
                if save_deliverable:
                    ok, message = create_professional_team_deliverable(
                        deliverable_team["id"], deliverable_title, deliverable_desc,
                        partner_labels[chosen_partner], assignee_labels[chosen_assignee], deliverable_due
                    )
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
            deliverables = list_professional_team_deliverables(deliverable_team["id"])
            if not deliverables:
                st.caption("No shared deliverables have been recorded.")
            for deliverable in deliverables:
                st.markdown("**" + deliverable["title"] + "** · " + deliverable["status"].replace("_", " ").title())
                detail_parts = []
                if deliverable.get("partner_name"):
                    detail_parts.append("Partner: " + deliverable["partner_name"])
                if deliverable.get("assignee_name"):
                    detail_parts.append("Responsible: " + deliverable["assignee_name"])
                else:
                    detail_parts.append("Responsible: Unassigned")
                if deliverable.get("due_date"):
                    detail_parts.append("Due: " + deliverable["due_date"])
                st.caption(" · ".join(detail_parts))
                if deliverable.get("description"):
                    st.write(deliverable["description"])
                if deliverable_team["status"] == "active" and (
                    deliverable.get("assigned_to") == st.session_state.user_id
                    or deliverable_team["member_role"] in ("owner", "lead")
                ):
                    deliverable_statuses = ["not_started", "in_progress", "blocked", "completed"]
                    current_deliverable_status = deliverable["status"]
                    desired_deliverable_status = st.selectbox(
                        "Output status", deliverable_statuses,
                        index=deliverable_statuses.index(current_deliverable_status),
                        key="deliverable_status_" + deliverable["id"]
                    )
                    if st.button("Update output status", key="save_deliverable_status_" + deliverable["id"]):
                        ok, message = update_professional_team_deliverable(deliverable["id"], desired_deliverable_status)
                        (st.success if ok else st.error)(message)
                        if ok:
                            st.rerun()

    st.divider()
    st.subheader("⚠️ Partnership Risk & Dependency Register")
    st.caption("Record project-level risks and dependencies, assign a responsible team member, link a deliverable, and track mitigation. Use non-sensitive project information only.")
    for risk_team in list_my_professional_project_teams():
        if risk_team["status"] != "active":
            continue
        with st.expander("Risks & dependencies · " + risk_team["title"]):
            if risk_team["member_role"] in ("owner", "lead"):
                risk_people = list_professional_project_team_members(risk_team["id"])
                risk_assignees = {"Unassigned": None}
                for risk_person in risk_people:
                    risk_assignees[risk_person["display_name"] + " · " + risk_person["user_id"][-6:]] = risk_person["user_id"]
                risk_deliverables = list_professional_team_deliverables(risk_team["id"])
                risk_deliverable_options = {"No linked deliverable": None}
                for risk_deliverable in risk_deliverables:
                    risk_deliverable_options[risk_deliverable["title"]] = risk_deliverable["id"]
                with st.form("team_risk_item_form_" + risk_team["id"]):
                    risk_kind = st.selectbox("Record type", ["risk", "dependency"], key="risk_kind_" + risk_team["id"])
                    risk_title = st.text_input("Title", max_chars=160, key="risk_title_" + risk_team["id"])
                    risk_description = st.text_area("Description / dependency needed", max_chars=1800, key="risk_description_" + risk_team["id"])
                    risk_severity = st.selectbox("Severity / impact", ["low", "medium", "high", "critical"], index=1, key="risk_severity_" + risk_team["id"])
                    risk_mitigation = st.text_area("Mitigation / contingency plan", max_chars=1800, key="risk_mitigation_" + risk_team["id"])
                    risk_assignee_label = st.selectbox("Responsible member", list(risk_assignees), key="risk_assignee_" + risk_team["id"])
                    risk_deliverable_label = st.selectbox("Related deliverable", list(risk_deliverable_options), key="risk_deliverable_" + risk_team["id"])
                    risk_due = st.text_input("Target date (YYYY-MM-DD, optional)", max_chars=10, key="risk_due_" + risk_team["id"])
                    save_risk_item = st.form_submit_button("Add risk / dependency")
                if save_risk_item:
                    ok, message = create_professional_team_risk_item(
                        risk_team["id"], risk_kind, risk_title, risk_description, risk_severity,
                        risk_mitigation, risk_deliverable_options[risk_deliverable_label],
                        risk_assignees[risk_assignee_label], risk_due,
                    )
                    (st.success if ok else st.error)(message)
                    if ok:
                        st.rerun()
            risk_rows = list_professional_team_risk_items(risk_team["id"])
            if not risk_rows:
                st.info("No risk or dependency records have been added.")
            for risk_row in risk_rows:
                with st.container(border=True):
                    st.markdown("**" + risk_row["item_type"].title() + ": " + risk_row["title"] + "**")
                    st.caption(
                        "Severity: " + risk_row["severity"].title() +
                        " · Status: " + risk_row["status"].replace("_", " ").title() +
                        " · Responsible: " + str(risk_row.get("responsible_name") or "Unassigned") +
                        " · Due: " + str(risk_row.get("due_date") or "Not set")
                    )
                    st.write(risk_row["description"])
                    if risk_row.get("deliverable_title"):
                        st.caption("Linked deliverable: " + risk_row["deliverable_title"])
                    if risk_row.get("mitigation_plan"):
                        st.write("**Mitigation / contingency:** " + risk_row["mitigation_plan"])
                    if risk_team["member_role"] in ("owner", "lead") or risk_row.get("responsible_member_id") == st.session_state.user_id:
                        with st.form("risk_update_" + risk_row["id"]):
                            risk_statuses = ["open", "monitoring", "mitigated", "resolved"]
                            risk_new_status = st.selectbox("Update status", risk_statuses, index=risk_statuses.index(risk_row["status"]), key="risk_status_" + risk_row["id"])
                            risk_new_mitigation = st.text_area("Update mitigation plan", value=risk_row.get("mitigation_plan") or "", max_chars=1800, key="risk_plan_" + risk_row["id"])
                            update_risk = st.form_submit_button("Save risk update")
                        if update_risk:
                            ok, message = update_professional_team_risk_item(risk_row["id"], risk_new_status, risk_new_mitigation)
                            (st.success if ok else st.error)(message)
                            if ok:
                                st.rerun()

    st.markdown("**Discover opted-in research partners**")
    partner_profiles = list_public_professional_partner_profiles()
    if not partner_profiles:
        st.info("No public partnership profiles are listed yet. Members must opt in before appearing here.")
    for partner in partner_profiles:
        with st.container(border=True):
            st.markdown(f"**{partner['organisation_name']}** · {partner['country']}")
            st.caption(f"{partner['organisation_type']} · {partner['professional_role']} · {partner['display_name']}")
            if partner.get("verification_status") == "verified":
                st.success("Affiliation evidence reviewed by NeuroLens")
            else:
                st.caption("Affiliation: self-declared / not verified")


def page_healing_world():
    render_world_hub("🌱 Healing World", "A private, supportive pathway for reflection and self-care.", [
        ("Personal Healing", "Use guided reflection and wellbeing check-ins.", "Personal Healing"),
        ("Private Journal", "Open your personal encrypted journal workspace.", "Private Journal"),
        ("Private Ask Ayna", "Explore the private assistant pathway.", "Private Ask Ayna"),
    ], "access_healing_world")
    st.info("NeuroLens is not emergency care or a replacement for qualified mental-health support.")


def page_research_world():
    render_world_hub("🔬 Research World", "A structured environment for research planning and knowledge development.", [
        ("Research Planning", "Develop a topic, gap, question and study plan.", "Research Planning Workspace"),
        ("Literature Review", "Organize evidence in a literature review matrix.", "Literature Review Matrix"),
        ("Research Ethics", "Prepare an ethics and governance planning record.", "Research Ethics & Study Governance Center"),
        ("Research Collaboration", "Plan team roles, deliverables and milestones.", "Research Collaboration & Team Workspace"),
        ("Data Analysis", "Work with analysis and results planning tools.", "Data Analysis & Results Workspace"),
        ("Research Library", "Explore and bookmark research resources.", "Research Library"),
    ], "access_research_world")


def page_brain_world():
    render_world_hub("🧠 Brain World", "Explore brain systems through interactive educational experiences.", [
        ("Brain Journey", "Take a guided tour of major cognitive systems.", "Brain Journey"),
        ("Explore Brain", "Explore brain regions and their functions.", "Explore Brain"),
        ("Neuroscience Lab", "Open cognitive experiments and learning activities.", "Lab"),
        ("Cognitive Challenges", "Try structured attention, memory and reasoning activities.", "Cognitive Challenges"),
        ("Brain Puzzle", "Practice with interactive brain puzzles.", "Brain Puzzle"),
        ("CSTC Circuit Learning", "Explore cortico-striato-thalamo-cortical circuitry.", "CSTC Circuit Learning"),
    ], "access_brain_world")


def page_neuroworld():
    """Immersive entry point linking the existing NeuroLens experience areas."""
    st.title("🌐 NeuroWorld")
    st.caption("One connected world. Five pathways to explore cognition, people, growth and research.")

    st.markdown(
        """
        <div class="neuro-hero">
            <h2>Welcome to your NeuroWorld</h2>
            <p>Choose a world to enter. Each pathway opens an existing NeuroLens
            workspace. This portal does not create clinical diagnoses or claim
            that experimental features are validated.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    portals = [
        ("Social World", "🌍", "Connect with the NeuroLens community, explore discussions and share ideas.", "Social World"),
        ("Professional World", "🚀", "Organize collaborations, define research roles and plan professional projects.", "Professional World"),
        ("Healing World", "🌱", "Explore guided reflection and personal wellbeing resources. This is not emergency or clinical care.", "Healing World"),
        ("Research World", "🔬", "Move from research questions and literature reviews to methods, data and publication planning.", "Research World"),
        ("Brain World", "🧠", "Explore brain systems, cognitive experiments, puzzles and guided Brain Journey learning.", "Brain World"),
    ]

    for start in range(0, len(portals), 2):
        columns = st.columns(2)
        for column, portal in zip(columns, portals[start:start + 2]):
            title, icon, description, destination = portal
            with column:
                st.markdown(
                    f'<div class="neuro-card" style="min-height:180px;">'
                    f'<div style="font-size:30px;">{icon}</div>'
                    f'<h3>{title}</h3><p>{description}</p></div>',
                    unsafe_allow_html=True,
                )
                if st.button(
                    f"Enter {title}",
                    key=f"neuroworld_{destination}",
                    use_container_width=True,
                ):
                    st.session_state.page = destination
                    st.rerun()

    st.divider()
    st.subheader("Your guide")
    st.markdown(
        "**Ayna AI** is the NeuroLens learning assistant. "
        "Open it whenever you want help exploring cognition, behavior and neuroscience."
    )
    if st.button("Talk to Ayna AI", key="neuroworld_open_ayna"):
        st.session_state.page = "Ayna AI"
        st.rerun()


NEUROLENS_NAVIGATION = [
    "Welcome",
    "Account",
    "Lab",
    "Cognitive Challenges",
    "CSTC Circuit Learning",
    "Explore Brain",
    "Brain Journey",
    "Brain Puzzle",
    "Personal Healing",
    "Private Journal",
    "Research Library",
    "Research Planning Workspace",
    "Literature Review Matrix",
    "Research Gap Analyzer",
    "Research Methodology Builder",
    "Data Analysis & Results Workspace",
    "Results Interpretation & Report Generator",
    "Research Publication & Manuscript Builder",
    "Research Ethics & Study Governance Center",
    "Research Collaboration & Team Workspace",
    "Research Data Visualization Studio",
    "Research Data Quality & Validation Center",
    "Research Statistics & Hypothesis Testing Workspace",
    "Research Evidence Synthesis & Systematic Review Workspace",
    "Research Reference & Citation Manager",
    "Research Knowledge Graph & Concept Mapping",
    "Research Protocol & Preregistration Builder",
    "Research Quality Appraisal & Risk of Bias Center",
    "Research Data Dictionary & Variable Codebook Builder",
    "Research Survey & Questionnaire Designer",
    "Research Instrument Scoring & Scale Documentation",
    "Research Data Management & Sharing Plan",
    "Research Participant Recruitment & Eligibility Workspace",
    "Research Participant Information & Consent Builder",
    "Research Participant Follow-up & Retention Planner",
    "Research Adverse Events & Safety Monitoring Workspace",
    "Research Monitoring, Evaluation & Study Progress Dashboard",
    "Research Dissemination & Knowledge Translation Planner",
    "Research Grant & Funding Proposal Builder",
    "Research Book",
    "Personal eBook",
    "Photo Studio",
    "Progress Dashboard",
    "My Progress",
    "Ayna AI",
    "Ask Ayna",
    "Private Ask Ayna",
    "AI Mood & Behaviour",
    "NeuroSocial",
    "Behaviour Decoding Forum",
    "Eye Tracking",
    "EEG / Biosignal Lab",
    "Brain Exercises",
    "Appointments",
    "Payment Demo",
    "Owner Control Center",
    "Staff Workspace",
    "Advanced Stage",
    "System Health",
    "Settings",
]


NEUROLENS_PAGE_FUNCTIONS = {
    "Welcome": ("page_welcome",),
    "NeuroWorld": ("page_neuroworld",),
    "Social World": ("page_social_world",),
    "Professional World": ("page_professional_world",),
    "Healing World": ("page_healing_world",),
    "Research World": ("page_research_world",),
    "Brain World": ("page_brain_world",),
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
    "Research Planning Workspace": ("page_research_planning_workspace",),
    "Literature Review Matrix": ("page_literature_review_matrix",),
    "Research Gap Analyzer": ("page_research_gap_analyzer",),
    "Research Methodology Builder": ("page_research_methodology_builder",),
    "Data Analysis & Results Workspace": ("page_data_analysis_workspace",),
    "Results Interpretation & Report Generator": ("page_results_report_generator",),
    "Research Publication & Manuscript Builder": ("page_manuscript_builder",),
    "Research Ethics & Study Governance Center": ("page_research_ethics_governance",),
    "Research Collaboration & Team Workspace": ("page_research_collaboration_workspace",),
    "Research Data Visualization Studio": ("page_research_data_visualization_studio",),
    "Research Data Quality & Validation Center": ("page_research_data_quality_validation_center",),
    "Research Statistics & Hypothesis Testing Workspace": ("page_research_statistics_hypothesis_workspace",),
    "Research Evidence Synthesis & Systematic Review Workspace": ("page_research_evidence_synthesis_workspace",),
    "Research Reference & Citation Manager": ("page_research_reference_citation_manager",),
    "Research Knowledge Graph & Concept Mapping": ("page_research_knowledge_graph",),
    "Research Protocol & Preregistration Builder": ("page_research_protocol_preregistration_builder",),
    "Research Quality Appraisal & Risk of Bias Center": ("page_research_quality_appraisal_center",),
    "Research Data Dictionary & Variable Codebook Builder": ("page_research_data_dictionary_builder",),
    "Research Survey & Questionnaire Designer": ("page_research_survey_questionnaire_designer",),
    "Research Instrument Scoring & Scale Documentation": ("page_research_instrument_scoring_documentation",),
    "Research Data Management & Sharing Plan": ("page_research_data_management_sharing_plan",),
    "Research Participant Recruitment & Eligibility Workspace": ("page_research_participant_recruitment_workspace",),
    "Research Participant Information & Consent Builder": ("page_research_participant_information_consent_builder",),
    "Research Participant Follow-up & Retention Planner": ("page_research_participant_followup_retention_planner",),
    "Research Adverse Events & Safety Monitoring Workspace": ("page_research_adverse_event_safety_monitoring",),
    "Research Monitoring, Evaluation & Study Progress Dashboard": ("page_research_monitoring_evaluation_dashboard",),
    "Research Dissemination & Knowledge Translation Planner": ("page_research_dissemination_knowledge_translation_planner",),
    "Research Grant & Funding Proposal Builder": ("page_research_grant_funding_proposal_builder",),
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
            except Exception as error:
                print(
                    f"NeuroLens initialization warning "
                    f"({initializer_name}): {error}"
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
                <h2>{app_name}</h2>
                <div>{creator}</div>
                <small>Explore cognition, behavior & the brain</small>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.divider()

        current_page = st.session_state.get("page", "Welcome")

        if current_page not in NEUROLENS_NAVIGATION:
            current_page = "Welcome"
            st.session_state.page = current_page

        selected_page = st.radio(
            "Navigate NeuroLens",
            NEUROLENS_NAVIGATION,
            index=NEUROLENS_NAVIGATION.index(current_page),
            key="neurolens_main_navigation",
        )

        if selected_page != current_page:
            st.session_state.page = selected_page
            st.rerun()

        st.divider()

        st.caption(
            "Initial Stage and Advanced Stage are kept as separate "
            "feature areas."
        )


def neurolens_render_current_page():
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

    except Exception as error:
        st.error(
            f"The '{page_name}' page encountered an error."
        )

        st.caption(
            "The error has been isolated to this page. "
            "Other pages may still be available."
        )

        st.session_state["last_error"] = str(error)[:1000]

        try:
            if "health_log" in st.session_state:
                st.session_state.health_log.append({
                    "time": datetime.now().strftime("%H:%M:%S"),
                    "kind": "ERROR",
                    "feature": page_name,
                    "message": str(error)[:500],
                })
        except Exception:
            pass

        with st.expander("Technical error details"):
            st.code(str(error))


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
            {app_name} · Explore cognition, behavior & the brain
            <br>
            Created by {creator}
        </div>
        """,
        unsafe_allow_html=True,
    )




# ============================================================
# PART 16 — CONNECTED CORE PAGES (AUDIT FOLLOW-UP)
# ============================================================

def page_explore_brain():
    """Compatibility route for the existing Brain Explorer."""
    page_brain_explorer()


def page_brain_journey():
    st.title("🧠 Brain Journey")
    st.caption("A guided educational tour through major cognitive systems.")
    regions = list(BRAIN_REGIONS.keys())
    if not regions:
        st.info("Brain Explorer content is not available yet.")
        return
    selected = st.selectbox("Choose a stop on your brain journey", regions,
                            key="brain_journey_region")
    data = BRAIN_REGIONS[selected]
    st.progress((regions.index(selected) + 1) / len(regions))
    st.subheader(selected)
    st.write("**Location:**", data.get("location", "See Brain Explorer"))
    st.write("**Why it matters:**", data.get("explanation", ""))
    st.write("**Network connections:**", data.get("connection", ""))
    st.markdown("**Associated processes**")
    for item in data.get("functions", []):
        st.markdown(f"- {item}")
    st.info("Brain functions emerge from interacting networks; this tour is educational, not a diagnostic assessment.")
    if st.button("Open full Brain Explorer", key="journey_open_explorer"):
        st.session_state.page = "Explore Brain"
        st.rerun()


def page_brain_puzzle():
    st.title("🧩 Brain Puzzle")
    st.caption("Short reasoning and working-memory challenges.")
    st.info("These activities are for learning and entertainment. Scores do not measure intelligence or diagnose a condition.")
    mode = st.radio("Choose a challenge", ["Number sequence", "Working memory", "Logic"], horizontal=True)
    if mode == "Number sequence":
        st.write("**Complete the sequence:** 3, 6, 12, 24, __")
        answer = st.radio("Choose your answer", ["30", "36", "48", "54"], key="puzzle_sequence_answer")
        if st.button("Check sequence", key="puzzle_sequence_check"):
            if answer == "48":
                st.success("Correct! Each number is multiplied by 2.")
            else:
                st.warning("Not quite. Look for the relationship between consecutive numbers.")
    elif mode == "Working memory":
        st.write("Memorize this sequence, then enter it in reverse order.")
        sequence = "4 – 1 – 8 – 3"
        st.code(sequence)
        answer = st.text_input("Reverse sequence (digits only)", max_chars=4, key="puzzle_memory_answer")
        if st.button("Check memory answer", key="puzzle_memory_check"):
            if answer.replace(" ", "") == "3814":
                st.success("Correct reverse order.")
            else:
                st.warning("Try reversing the order: start with the last digit.")
    else:
        st.write("A library has 12 books. All but 5 are borrowed. How many remain?")
        answer = st.radio("Choose your answer", ["5", "7", "12"], key="puzzle_logic_answer")
        if st.button("Check logic answer", key="puzzle_logic_check"):
            if answer == "5":
                st.success("Correct — 'all but 5' means 5 remain.")
            else:
                st.warning("Read the wording carefully: all but 5 are borrowed.")


def page_research_book():
    """Keep Research Book connected to the existing personal eBook workspace."""
    st.title("📚 Research Book")
    st.caption("Your research writing workspace.")
    st.write("Use the Personal eBook workspace to create, organize and export your research chapters.")
    page_personal_ebook()


def page_settings():
    st.title("⚙️ Settings")
    st.caption("Language, account and NeuroWorld privacy preferences.")

    current = st.session_state.get("language", "English")
    options = ["English", "Urdu", "Roman Urdu"]
    selected = st.selectbox(
        "Interface language preference",
        options,
        index=options.index(current) if current in options else 0,
        key="neurolens_language_setting",
    )
    st.session_state.language = selected
    st.caption(
        "Some module content may remain in English. This setting does not "
        "change account credentials or stored research data."
    )

    st.divider()
    st.subheader("Account")
    user = st.session_state.get("user")
    if user and require_login():
        st.write(
            "Signed in as:",
            user.get("display_name") or user.get("username") or "User",
        )
        if st.button("Open Account page", key="settings_account"):
            st.session_state.page = "Account"
            st.rerun()

        st.divider()
        st.subheader("NeuroWorld privacy preferences")
        st.info(
            "These preferences are saved to your account for future directory "
            "features. Social and professional discovery directories are not "
            "currently live, so these choices do not publish or hide a profile "
            "from other users yet. Healing data remains private and is never "
            "included in discovery preferences."
        )

        user_id = st.session_state.user_id
        saved = db_fetch_one(
            "SELECT profile_visibility, social_discoverable, "
            "professional_discoverable, healing_private "
            "FROM world_preferences WHERE user_id = ?",
            (user_id,),
        )

        defaults = {
            "profile_visibility": (saved or {}).get("profile_visibility", "Private"),
            "social_discoverable": bool((saved or {}).get("social_discoverable", 0)),
            "professional_discoverable": bool((saved or {}).get("professional_discoverable", 0)),
        }
        for key, value in defaults.items():
            st.session_state.setdefault(f"world_pref_{key}", value)

        with st.form("neurolens_world_privacy_form"):
            visibility = st.selectbox(
                "Default profile visibility",
                ["Private", "Public"],
                key="world_pref_profile_visibility",
            )
            social = st.checkbox(
                "Allow my profile to be discoverable in Social World (future feature)",
                key="world_pref_social_discoverable",
            )
            professional = st.checkbox(
                "Allow my profile to be discoverable in Professional World (future feature)",
                key="world_pref_professional_discoverable",
            )
            st.text_input(
                "Healing World privacy",
                value="Always private",
                disabled=True,
                key="world_pref_healing_private_display",
            )
            save = st.form_submit_button("Save NeuroWorld privacy preferences")

        if save:
            success = db_execute(
                """
                INSERT INTO world_preferences
                (user_id, profile_visibility, social_discoverable,
                 professional_discoverable, healing_private, updated_at)
                VALUES (?, ?, ?, ?, 1, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    profile_visibility = excluded.profile_visibility,
                    social_discoverable = excluded.social_discoverable,
                    professional_discoverable = excluded.professional_discoverable,
                    healing_private = 1,
                    updated_at = excluded.updated_at
                """,
                (
                    user_id,
                    visibility,
                    int(social),
                    int(professional),
                    datetime.now().isoformat(),
                ),
            )
            if success:
                create_audit_log(user_id, "world_privacy_preferences_updated")
                st.success("Your NeuroWorld preferences have been saved.")
                st.rerun()
    else:
        st.info("You are not currently signed in.")
        if st.button("Go to Account", key="settings_login"):
            st.session_state.page = "Account"
            st.rerun()


def page_system_health():
    st.title("🩺 System Health")
    st.caption("Basic application diagnostics — no secrets are displayed.")
    checks = [
        ("Streamlit runtime", True, "Application code is running."),
        ("Local database", callable(globals().get("get_local_db")), "Database helper is defined."),
        ("Brain Explorer", callable(globals().get("page_brain_explorer")), "Brain Explorer function is available."),
        ("CSTC Learning", callable(globals().get("page_cstc_learning")), "CSTC page function is available."),
        ("Ayna AI", callable(globals().get("page_ayna_ai")), "Ayna AI page function is available."),
        ("Research Library", callable(globals().get("page_research_library")), "Research Library function is available."),
    ]
    for label, ok, detail in checks:
        if ok:
            st.success(f"{label}: available — {detail}")
        else:
            st.warning(f"{label}: needs attention — {detail}")
    st.caption("These checks verify code availability only. They do not prove database connectivity, API validity, security, or successful production deployment.")





# ============================================================
# PART 17 — PERSONAL AI & COGNITIVE PRACTICE MODULES
# ============================================================

def page_private_ask_ayna():
    st.title("🔒 Private Ask Ayna")
    st.caption("A session-only AI conversation that is not saved to the chat database.")
    if not require_login():
        st.warning("Please log in to use this private workspace.")
        return
    st.info("Messages remain in this browser session only. They may be cleared when the session ends. Avoid sharing passwords, financial details, or highly sensitive personal information.")
    st.session_state.setdefault("private_ayna_messages", [])
    if st.button("Clear private conversation", key="private_ayna_clear"):
        st.session_state.private_ayna_messages = []
        st.rerun()
    for item in st.session_state.private_ayna_messages:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])
    question = st.chat_input("Ask Ayna privately about cognition, learning or research...", key="private_ayna_input")
    if question:
        history = st.session_state.private_ayna_messages[-8:]
        st.session_state.private_ayna_messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Ayna is preparing a response..."):
                answer = ayna_generate_response(
                    question,
                    history
                )
            st.markdown(answer)
        st.session_state.private_ayna_messages.append({"role": "assistant", "content": answer})
        st.rerun()


def page_mood_behaviour():
    st.title("🌤️ AI Mood & Behaviour")
    st.caption("Reflect on your current state and explore possible everyday influences.")
    st.info("This is a self-reflection tool, not an AI diagnosis or validated psychological assessment. Your selections are not objective measurements of brain activity.")
    mood = st.select_slider("Current mood", options=["Very low", "Low", "Neutral", "Good", "Very good"], value="Neutral", key="mood_behaviour_mood")
    energy = st.select_slider("Energy level", options=["Very low", "Low", "Moderate", "High", "Very high"], value="Moderate", key="mood_behaviour_energy")
    stress = st.select_slider("Perceived stress", options=["Very low", "Low", "Moderate", "High", "Very high"], value="Moderate", key="mood_behaviour_stress")
    sleep = st.select_slider("How restorative was your recent sleep?", options=["Not restorative", "A little", "Moderately", "Mostly", "Very restorative"], value="Moderately", key="mood_behaviour_sleep")
    context = st.text_area("Optional context (avoid identifying or sensitive details)", max_chars=800, key="mood_behaviour_context")
    if st.button("Create reflection summary", key="mood_behaviour_summary"):
        st.session_state.mood_behaviour_summary = {
            "mood": mood, "energy": energy, "stress": stress,
            "sleep": sleep, "context": context.strip()
        }
    result = st.session_state.get("mood_behaviour_summary")
    if result:
        st.subheader("Your reflection snapshot")
        st.write(f"- Mood: **{result['mood']}**")
        st.write(f"- Energy: **{result['energy']}**")
        st.write(f"- Perceived stress: **{result['stress']}**")
        st.write(f"- Sleep quality: **{result['sleep']}**")
        if result["context"]:
            st.write("Your note:", result["context"])
        st.markdown("**Reflection:** Consider whether sleep, workload, social context, or recent events may be influencing how you feel. These are possibilities to explore, not conclusions about your behaviour.")
        st.caption("Snapshot is stored in session state only and is not a clinical record.")


def page_brain_exercises():
    st.title("🧠 Brain Exercises")
    st.caption("Short practice activities for attention, memory and reasoning.")
    st.info("Practice activities only. Results are affected by familiarity, fatigue and context; they do not diagnose conditions or measure intelligence.")
    activity = st.selectbox("Choose an activity", ["Working memory", "Selective attention", "Pattern reasoning", "Cognitive flexibility"], key="brain_exercise_type")
    if activity == "Working memory":
        st.write("Study this sequence, then enter it in reverse order.")
        st.code("7 2 9 4 1")
        answer = st.text_input("Enter the reversed digits", max_chars=5, key="brain_ex_reverse")
        if st.button("Check working memory practice", key="brain_ex_reverse_check"):
            if "".join(answer.split()) == "14927":
                st.success("Correct — you reversed the sequence.")
            else:
                st.warning("Not quite. The reverse sequence is 1 4 9 2 7.")
    elif activity == "Selective attention":
        st.write("Find the letter **X** in this row:")
        st.code("O  Q  O  D  O  Q  X  O  D  Q  O")
        choice = st.radio("Which position contains X?", ["4th", "6th", "7th", "9th"], key="brain_ex_attention")
        if st.button("Check attention practice", key="brain_ex_attention_check"):
            st.success("Correct." if choice == "7th" else "Look carefully: X is in position 7.")
    elif activity == "Pattern reasoning":
        st.write("Complete the pattern: **2, 4, 8, 16, __**")
        choice = st.radio("Choose the next number", ["18", "24", "32", "64"], key="brain_ex_pattern")
        if st.button("Check pattern practice", key="brain_ex_pattern_check"):
            st.success("Correct — each term doubles." if choice == "32" else "The pattern doubles each time; try again.")
    else:
        st.write("Name the colour of the ink, not the word. The word is shown in plain text to avoid colour-display differences.")
        st.markdown("### BLUE")
        choice = st.radio("Imagine the word is printed in red ink. What should you report?", ["The word: BLUE", "The ink: RED"], key="brain_ex_flex")
        if st.button("Check flexibility practice", key="brain_ex_flex_check"):
            st.success("Correct — the task asks for ink colour, not word meaning." if choice == "The ink: RED" else "Focus on the ink colour described in the instruction.")
    st.divider()
    st.caption("For a more reliable learning experience, practise when rested and compare your own experience across sessions rather than comparing scores with others.")





# ============================================================
# PART 18 — COMMUNITY & NEUROTECH EDUCATIONAL PREVIEWS
# ============================================================

def page_neurosocial():
    st.title("🌐 NeuroSocial")
    st.caption("A learning-community concept for neuroscience discussions.")
    if not require_login():
        st.warning("Please log in to open NeuroSocial.")
        return
    st.warning("Preview mode: posts are stored only in this browser session. They are not published to other users and no private messaging is available yet.")
    st.session_state.setdefault("neurosocial_drafts", [])
    with st.form("neurosocial_post_form"):
        topic = st.selectbox("Discussion category", ["Cognitive neuroscience", "Brain & behaviour", "Research methods", "AI and neuroscience", "Learning resources"])
        post = st.text_area("Write a discussion post", max_chars=1200, placeholder="Share a question, idea or learning resource. Do not include personal or confidential information.")
        submitted = st.form_submit_button("Save local post")
    if submitted:
        if not post.strip():
            st.error("Please write something before saving.")
        else:
            st.session_state.neurosocial_drafts.append({"topic": topic, "post": post.strip(), "created": datetime.now().strftime("%Y-%m-%d %H:%M")})
            st.success("Saved locally in this session.")
    st.subheader("Your local discussion drafts")
    if not st.session_state.neurosocial_drafts:
        st.info("No drafts yet.")
    for index, item in enumerate(reversed(st.session_state.neurosocial_drafts)):
        with st.expander(f"{item['topic']} — {item['created']}"):
            st.write(item["post"])
            if st.button("Delete draft", key=f"neurosocial_delete_{index}"):
                actual_index = len(st.session_state.neurosocial_drafts) - 1 - index
                st.session_state.neurosocial_drafts.pop(actual_index)
                st.rerun()


def page_forum():
    st.title("💬 Behaviour Decoding Forum")
    st.caption("Structured discussion prompts for evidence-aware behaviour science.")
    st.info("This is a personal learning workspace, not a public forum. Avoid diagnosing people or inferring criminality, intent, personality or mental illness from appearance, voice or isolated behaviour.")
    prompt = st.selectbox("Choose a discussion prompt", [
        "How does context influence decision-making?",
        "What are the limits of interpreting facial expressions?",
        "How can stress affect attention and working memory?",
        "What makes a behavioural research claim scientifically testable?",
        "How should researchers communicate uncertainty?"
    ], key="forum_prompt")
    st.markdown("**Discussion question**")
    st.write(prompt)
    response = st.text_area("Your evidence-based notes", max_chars=1800, key="forum_response")
    source = st.text_input("Optional source / DOI / URL", key="forum_source")
    if st.button("Save discussion notes", key="forum_save"):
        if not response.strip():
            st.error("Add your notes first.")
        else:
            st.session_state.setdefault("forum_notes", [])
            st.session_state.forum_notes.append({"prompt": prompt, "response": response.strip(), "source": source.strip(), "created": datetime.now().strftime("%Y-%m-%d %H:%M")})
            st.success("Notes saved in this session.")
    for i, item in enumerate(st.session_state.get("forum_notes", [])):
        with st.expander(f"Saved note {i + 1}: {item['prompt']}"):
            st.write(item["response"])
            if item["source"]:
                st.write("Source:", item["source"])


def page_eye_tracking():
    st.title("👁️ Eye Tracking Lab")
    st.caption("Learn how gaze research is designed — without recording your eyes.")
    st.info("Educational simulation only. This page does not access your camera, track gaze, measure attention or collect biometric data.")
    st.subheader("Example gaze sequence")
    st.write("A researcher may define areas of interest (AOIs), such as a face, object or text region, then analyse fixation and transition patterns.")
    st.code("Fixation A → Fixation B → Fixation A → Fixation C")
    st.subheader("Explore a simulated trial")
    target = st.selectbox("Select a fictional area of interest", ["A — central image", "B — left text", "C — right object"])
    duration = st.slider("Example fixation duration (milliseconds)", 100, 1200, 450, 50)
    st.metric("Selected AOI", target)
    st.metric("Example duration", f"{duration} ms")
    st.caption("Values are illustrative inputs, not measurements from your eyes.")
    st.markdown("**Research concepts:** fixation duration, saccades, dwell time, areas of interest, calibration error, sampling rate and informed consent.")


def page_eeg_lab():
    st.title("〰️ EEG / Biosignal Lab")
    st.caption("Explore signal concepts with generated teaching data.")
    st.info("No EEG, ECG or other biosignal is being recorded. The waveform below is synthetic and must not be interpreted as a person's brain or health data.")
    import math
    import pandas as pd
    frequency = st.slider("Synthetic wave frequency (Hz)", 1, 30, 10, key="eeg_demo_frequency")
    noise = st.slider("Synthetic noise level", 0.0, 1.0, 0.15, 0.05, key="eeg_demo_noise")
    samples = 300
    times = [i / 100 for i in range(samples)]
    values = [math.sin(2 * math.pi * frequency * t) + noise * math.sin(2 * math.pi * 37 * t) for t in times]
    frame = pd.DataFrame({"Time (s)": times, "Synthetic amplitude (a.u.)": values})
    st.line_chart(frame, x="Time (s)", y="Synthetic amplitude (a.u.)")
    st.markdown("**Concepts to learn:** sampling rate, amplitude, frequency, filtering, artefacts, electrode placement and signal-to-noise ratio.")
    st.caption("A real biosignal integration would require compatible hardware, consent, validated acquisition software and careful signal-quality checks.")





# ============================================================
# PART 19 — PAYMENT CONFIGURATION & SAFETY PREVIEW
# ============================================================

def page_payment_demo():
    st.title("💳 Payment Setup & Demo")
    st.caption("Review payment configuration before enabling real transactions.")
    if not st.session_state.get("user"):
        st.warning("Please log in to view payment setup information.")
        return

    fee = str(globals().get("CONSULTATION_FEE", "") or "").strip()
    easypaisa_name = str(globals().get("EASYPAISA_NAME", "") or "").strip()
    easypaisa_number = str(globals().get("EASYPAISA_NUMBER", "") or "").strip()
    international_url = str(globals().get("INTERNATIONAL_PAYMENT_URL", "") or "").strip()

    st.warning("Demo and configuration status only. NeuroLens does not collect payments or verify transactions from this page.")
    st.subheader("Configuration status")
    st.write("Consultation fee:", fee if fee else "Not configured")
    st.write("Local payment method:", "Configured" if easypaisa_number else "Not configured")
    st.write("International payment link:", "Configured" if international_url else "Not configured")

    if easypaisa_number:
        st.markdown("### Local payment details")
        st.write("Account name:", easypaisa_name or "Not configured")
        st.write("Payment number:", easypaisa_number)
        st.caption("Always confirm the amount and recipient before making a transfer.")
    if international_url:
        st.markdown("### International payment")
        st.link_button("Open configured payment provider", international_url)

    st.divider()
    st.subheader("Before enabling real payments")
    checks = [
        "A legitimate payment provider account is created and verified.",
        "Payment credentials are stored only in Streamlit Secrets.",
        "A server-side payment verification or webhook is implemented.",
        "Appointment IDs and payment references are securely matched.",
        "Duplicate callbacks and replay attempts are handled safely.",
        "Refund, cancellation and privacy terms are published.",
        "Test-mode transactions pass before production activation."
    ]
    for item in checks:
        st.markdown("- [ ] " + item)
    st.info("A configured phone number or URL alone does not prove that a payment has been received. Do not send money based only on a screenshot or an unverified user claim.")





# ============================================================
# Ayna AI — atomic account-scoped daily usage reservations
# ============================================================

def ayna_reserve_daily_request(user_id, daily_limit):
    """Atomically reserve one request for a valid account and day."""
    if not isinstance(user_id, str) or not user_id.strip():
        return None
    if isinstance(daily_limit, bool) or not isinstance(daily_limit, int) or daily_limit <= 0:
        return None
    reservation_id = secrets.token_urlsafe(24)
    usage_date = date.today().isoformat()
    connection = None
    try:
        connection = get_local_db()
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS ai_usage_daily (
                user_id TEXT NOT NULL,
                usage_date TEXT NOT NULL,
                request_count INTEGER NOT NULL DEFAULT 0 CHECK(request_count >= 0),
                PRIMARY KEY (user_id, usage_date),
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS ai_usage_reservations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                usage_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('active', 'released', 'consumed')),
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)
        row = connection.execute(
            "SELECT request_count FROM ai_usage_daily WHERE user_id = ? AND usage_date = ?",
            (user_id.strip(), usage_date)
        ).fetchone()
        count = int(row["request_count"]) if row else 0
        if count >= daily_limit:
            connection.rollback()
            return None
        connection.execute("""
            INSERT INTO ai_usage_daily (user_id, usage_date, request_count)
            VALUES (?, ?, 1)
            ON CONFLICT(user_id, usage_date)
            DO UPDATE SET request_count = request_count + 1
        """, (user_id.strip(), usage_date))
        connection.execute("""
            INSERT INTO ai_usage_reservations (id, user_id, usage_date, status, created_at)
            VALUES (?, ?, ?, 'active', ?)
        """, (reservation_id, user_id.strip(), usage_date, datetime.now().isoformat()))
        connection.commit()
        return reservation_id
    except Exception:
        if connection is not None:
            connection.rollback()
        return None
    finally:
        if connection is not None:
            connection.close()


def ayna_release_daily_request(reservation_id):
    """Release only an active reservation, using its original date."""
    if not isinstance(reservation_id, str) or not reservation_id.strip():
        return False
    connection = None
    try:
        connection = get_local_db()
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT user_id, usage_date, status FROM ai_usage_reservations WHERE id = ?",
            (reservation_id,)
        ).fetchone()
        if row is None or row["status"] != "active":
            connection.rollback()
            return False
        connection.execute(
            "UPDATE ai_usage_reservations SET status = 'released' WHERE id = ? AND status = 'active'",
            (reservation_id,)
        )
        connection.execute("""
            UPDATE ai_usage_daily SET request_count = CASE
                WHEN request_count > 0 THEN request_count - 1 ELSE 0 END
            WHERE user_id = ? AND usage_date = ?
        """, (row["user_id"], row["usage_date"]))
        connection.commit()
        return True
    except Exception:
        if connection is not None:
            connection.rollback()
        return False
    finally:
        if connection is not None:
            connection.close()


def ayna_finalize_daily_request(reservation_id):
    """Mark an active reservation consumed; it cannot be released later."""
    if not isinstance(reservation_id, str) or not reservation_id.strip():
        return False
    connection = None
    try:
        connection = get_local_db()
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.execute(
            "UPDATE ai_usage_reservations SET status = 'consumed' WHERE id = ? AND status = 'active'",
            (reservation_id,)
        )
        connection.commit()
        return cursor.rowcount == 1
    except Exception:
        if connection is not None:
            connection.rollback()
        return False
    finally:
        if connection is not None:
            connection.close()


def ayna_daily_request_count(user_id):
    """Return today's account usage, or None when unavailable."""
    if not isinstance(user_id, str) or not user_id.strip():
        return None
    try:
        row = db_fetch_one(
            "SELECT request_count FROM ai_usage_daily WHERE user_id = ? AND usage_date = ?",
            (user_id.strip(), date.today().isoformat())
        )
        return int(row["request_count"]) if row else 0
    except Exception:
        return None


# This must be the ONLY final app startup block.
if __name__ == "__main__":
    run_neurolens()

