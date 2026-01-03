"""
Database schema definitions for the voice calling agent.
"""

import sqlite3


# SQL Schema
SCHEMA = """
-- Contacts table
CREATE TABLE IF NOT EXISTS contacts (
    id TEXT PRIMARY KEY,
    phone_number TEXT UNIQUE NOT NULL,
    name TEXT,
    email TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT,
    metadata_json TEXT,
    do_not_call INTEGER DEFAULT 0,
    
    -- Indexes
    UNIQUE(phone_number)
);

CREATE INDEX IF NOT EXISTS idx_contacts_phone ON contacts(phone_number);
CREATE INDEX IF NOT EXISTS idx_contacts_dnc ON contacts(do_not_call);

-- Calls table
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id TEXT NOT NULL,
    call_sid TEXT UNIQUE,
    direction TEXT CHECK(direction IN ('inbound', 'outbound')),
    started_at TEXT NOT NULL,
    ended_at TEXT,
    duration INTEGER,
    outcome TEXT,
    summary_json TEXT,
    campaign_id TEXT,
    
    FOREIGN KEY (contact_id) REFERENCES contacts(id),
    FOREIGN KEY (campaign_id) REFERENCES campaigns(id)
);

CREATE INDEX IF NOT EXISTS idx_calls_contact ON calls(contact_id);
CREATE INDEX IF NOT EXISTS idx_calls_sid ON calls(call_sid);
CREATE INDEX IF NOT EXISTS idx_calls_campaign ON calls(campaign_id);
CREATE INDEX IF NOT EXISTS idx_calls_started ON calls(started_at);

-- Messages table (conversation history)
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id INTEGER NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    timestamp TEXT,
    
    FOREIGN KEY (call_id) REFERENCES calls(id)
);

CREATE INDEX IF NOT EXISTS idx_messages_call ON messages(call_id);

-- Campaigns table
CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT DEFAULT 'draft' CHECK(status IN ('draft', 'scheduled', 'running', 'paused', 'completed', 'cancelled')),
    script_type TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    schedule_json TEXT,
    metadata_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_campaigns_status ON campaigns(status);

-- Campaign contacts junction table
CREATE TABLE IF NOT EXISTS campaign_contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT NOT NULL,
    contact_id TEXT NOT NULL,
    status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'in_progress', 'completed', 'no_answer', 'busy', 'failed', 'voicemail', 'callback', 'dnc')),
    called_at TEXT,
    call_sid TEXT,
    metadata_json TEXT,
    
    FOREIGN KEY (campaign_id) REFERENCES campaigns(id),
    FOREIGN KEY (contact_id) REFERENCES contacts(id),
    UNIQUE(campaign_id, contact_id)
);

CREATE INDEX IF NOT EXISTS idx_cc_campaign ON campaign_contacts(campaign_id);
CREATE INDEX IF NOT EXISTS idx_cc_contact ON campaign_contacts(contact_id);
CREATE INDEX IF NOT EXISTS idx_cc_status ON campaign_contacts(status);

-- Call analytics table (optional, for reporting)
CREATE TABLE IF NOT EXISTS call_analytics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id INTEGER NOT NULL,
    latency_first_response_ms INTEGER,
    total_user_messages INTEGER,
    total_agent_messages INTEGER,
    sentiment_score REAL,
    topics_json TEXT,
    
    FOREIGN KEY (call_id) REFERENCES calls(id)
);

CREATE INDEX IF NOT EXISTS idx_analytics_call ON call_analytics(call_id);
"""


def create_tables(conn: sqlite3.Connection):
    """
    Creates all database tables.
    
    Parameters:
        conn: SQLite connection
    """
    conn.executescript(SCHEMA)


def drop_tables(conn: sqlite3.Connection):
    """
    Drops all tables (use with caution).
    
    Parameters:
        conn: SQLite connection
    """
    tables = [
        "call_analytics",
        "campaign_contacts", 
        "messages",
        "calls",
        "campaigns",
        "contacts"
    ]
    
    for table in tables:
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.commit()


# Valid values for various fields
VALID_OUTCOMES = [
    "completed",
    "interested",
    "not_interested", 
    "callback_requested",
    "demo_scheduled",
    "needs_info",
    "voicemail",
    "no_answer",
    "busy",
    "failed",
    "dnc_requested"
]

VALID_DIRECTIONS = ["inbound", "outbound"]

VALID_CAMPAIGN_STATUSES = [
    "draft",
    "scheduled",
    "running",
    "paused",
    "completed",
    "cancelled"
]

VALID_CONTACT_STATUSES = [
    "pending",
    "in_progress",
    "completed",
    "no_answer",
    "busy",
    "failed",
    "voicemail",
    "callback",
    "dnc"
]
