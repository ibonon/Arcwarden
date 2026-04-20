-- ArcWarden v3.0 — SQLite Schema
-- MemoClaw Memory Layer

-- Profil et réputation de chaque agent client
CREATE TABLE IF NOT EXISTS agents (
    agent_id        TEXT PRIMARY KEY,
    wallet_address  TEXT NOT NULL,
    trust_score     REAL DEFAULT 0.5,
    tx_count        INTEGER DEFAULT 0,
    avg_amount_usdc REAL DEFAULT 0.0,
    total_blocked   INTEGER DEFAULT 0,
    last_seen       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Patterns d'attaque reconnus par ArcWarden
CREATE TABLE IF NOT EXISTS patterns (
    pattern_id  TEXT PRIMARY KEY,
    signature   TEXT NOT NULL,
    risk_weight REAL DEFAULT 0.30,
    occurrences INTEGER DEFAULT 1,
    first_seen  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Historique complet de toutes les décisions
CREATE TABLE IF NOT EXISTS decisions (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id           TEXT NOT NULL,
    action_type        TEXT NOT NULL,
    amount_usdc        REAL DEFAULT 0.0,
    destination        TEXT DEFAULT '',
    action_hash        TEXT NOT NULL,
    decision           TEXT NOT NULL,
    risk_score         REAL NOT NULL,
    confidence         REAL DEFAULT 0.0,
    rules_triggered    TEXT DEFAULT '[]',
    arc_tx_hash        TEXT DEFAULT '',
    arcwarden_mode     TEXT DEFAULT 'NORMAL',
    processing_time_ms INTEGER DEFAULT 0,
    timestamp          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Registre des attaques bloquées et USDC protégés
CREATE TABLE IF NOT EXISTS attacks (
    attack_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    pattern_id             TEXT NOT NULL,
    agent_id               TEXT NOT NULL,
    blocked_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    amount_attempted_usdc  REAL NOT NULL,
    amount_saved_usdc      REAL NOT NULL
);

-- Journal de trésorerie ArcWarden
CREATE TABLE IF NOT EXISTS treasury_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    type        TEXT NOT NULL,
    amount_usdc REAL NOT NULL,
    description TEXT DEFAULT '',
    timestamp   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Mémoire épisodique des décisions et outcomes observés
CREATE TABLE IF NOT EXISTS episodic_memory (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id        TEXT NOT NULL,
    action_type     TEXT NOT NULL,
    decision        TEXT NOT NULL,
    risk_score      REAL NOT NULL,
    policy_source   TEXT DEFAULT 'rules',
    outcome_label   TEXT DEFAULT 'unknown',
    notes           TEXT DEFAULT '',
    timestamp       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Historique des ajustements de policy autonomes
CREATE TABLE IF NOT EXISTS policy_updates (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    allow_threshold         REAL NOT NULL,
    block_threshold         REAL NOT NULL,
    rationale               TEXT DEFAULT '',
    source                  TEXT DEFAULT 'self_critique',
    created_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index pour performance
CREATE INDEX IF NOT EXISTS idx_decisions_agent    ON decisions(agent_id);
CREATE INDEX IF NOT EXISTS idx_decisions_ts       ON decisions(timestamp);
CREATE INDEX IF NOT EXISTS idx_patterns_weight    ON patterns(risk_weight DESC);
CREATE INDEX IF NOT EXISTS idx_treasury_type      ON treasury_log(type);
CREATE INDEX IF NOT EXISTS idx_episodic_ts        ON episodic_memory(timestamp);
CREATE INDEX IF NOT EXISTS idx_policy_updates_ts  ON policy_updates(created_at);
