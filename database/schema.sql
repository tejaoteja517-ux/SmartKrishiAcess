PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS districts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_en TEXT NOT NULL UNIQUE,
    name_kn TEXT NOT NULL UNIQUE,
    code TEXT NOT NULL UNIQUE,
    region TEXT NOT NULL DEFAULT 'Karnataka',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS apmc_markets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    district_id INTEGER NOT NULL,
    name_en TEXT NOT NULL,
    name_kn TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    address_kn TEXT NOT NULL DEFAULT '',
    contact_phone TEXT NOT NULL DEFAULT '',
    market_hours TEXT NOT NULL DEFAULT '06:00 AM - 02:00 PM',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (district_id) REFERENCES districts(id) ON DELETE RESTRICT,
    UNIQUE (district_id, name_en)
);

CREATE TABLE IF NOT EXISTS crops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_en TEXT NOT NULL UNIQUE,
    name_kn TEXT NOT NULL UNIQUE,
    category_en TEXT NOT NULL,
    category_kn TEXT NOT NULL,
    default_unit TEXT NOT NULL DEFAULT 'Quintal',
    image_path TEXT NOT NULL DEFAULT '/static/images/crops/default_crop.svg',
    description_kn TEXT NOT NULL DEFAULT '',
    description_en TEXT NOT NULL DEFAULT '',
    is_popular INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS crop_aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crop_id INTEGER NOT NULL,
    alias TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'kn',
    alias_type TEXT NOT NULL DEFAULT 'synonym',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE CASCADE,
    UNIQUE (crop_id, alias)
);

CREATE TABLE IF NOT EXISTS farmers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    mobile TEXT NOT NULL UNIQUE,
    district_id INTEGER NOT NULL,
    accessibility_mode INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    last_login_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (district_id) REFERENCES districts(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS admin_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    mobile TEXT NOT NULL DEFAULT '',
    district_id INTEGER,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    last_login_at TEXT,
    FOREIGN KEY (district_id) REFERENCES districts(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS data_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL DEFAULT 'sample',
    url TEXT NOT NULL DEFAULT '',
    description_kn TEXT NOT NULL DEFAULT '',
    is_sample INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS daily_crop_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crop_id INTEGER NOT NULL,
    district_id INTEGER NOT NULL,
    apmc_id INTEGER NOT NULL,
    min_price REAL NOT NULL CHECK (min_price >= 0),
    max_price REAL NOT NULL CHECK (max_price >= min_price),
    modal_price REAL NOT NULL CHECK (modal_price >= min_price AND modal_price <= max_price),
    unit TEXT NOT NULL DEFAULT 'Quintal',
    price_date TEXT NOT NULL,
    source_id INTEGER,
    source_label TEXT NOT NULL DEFAULT 'Demo Sample Dataset',
    is_sample_data INTEGER NOT NULL DEFAULT 1,
    updated_by_admin_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE CASCADE,
    FOREIGN KEY (district_id) REFERENCES districts(id) ON DELETE RESTRICT,
    FOREIGN KEY (apmc_id) REFERENCES apmc_markets(id) ON DELETE RESTRICT,
    FOREIGN KEY (source_id) REFERENCES data_sources(id) ON DELETE SET NULL,
    FOREIGN KEY (updated_by_admin_id) REFERENCES admin_users(id) ON DELETE SET NULL,
    UNIQUE (crop_id, apmc_id, price_date, unit)
);

CREATE TABLE IF NOT EXISTS price_update_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    price_id INTEGER,
    crop_id INTEGER NOT NULL,
    district_id INTEGER NOT NULL,
    apmc_id INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    old_min_price REAL,
    old_max_price REAL,
    old_modal_price REAL,
    new_min_price REAL,
    new_max_price REAL,
    new_modal_price REAL,
    unit TEXT NOT NULL DEFAULT 'Quintal',
    price_date TEXT NOT NULL,
    changed_by_admin_id INTEGER,
    note TEXT NOT NULL DEFAULT '',
    changed_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE CASCADE,
    FOREIGN KEY (district_id) REFERENCES districts(id) ON DELETE RESTRICT,
    FOREIGN KEY (apmc_id) REFERENCES apmc_markets(id) ON DELETE RESTRICT,
    FOREIGN KEY (changed_by_admin_id) REFERENCES admin_users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS agricultural_info (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crop_id INTEGER,
    category TEXT NOT NULL,
    category_kn TEXT NOT NULL,
    title_kn TEXT NOT NULL,
    title_en TEXT NOT NULL,
    summary_kn TEXT NOT NULL,
    content_kn TEXT NOT NULL,
    keywords TEXT NOT NULL DEFAULT '',
    season_kn TEXT NOT NULL DEFAULT '',
    last_verified_date TEXT NOT NULL,
    source_name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS agricultural_faqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crop_id INTEGER,
    category TEXT NOT NULL,
    question_kn TEXT NOT NULL,
    question_en TEXT NOT NULL DEFAULT '',
    answer_kn TEXT NOT NULL,
    keywords TEXT NOT NULL DEFAULT '',
    last_verified_date TEXT NOT NULL,
    source_name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS government_schemes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_kn TEXT NOT NULL,
    name_en TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT 'subsidy',
    description_kn TEXT NOT NULL,
    eligibility_kn TEXT NOT NULL,
    benefits_kn TEXT NOT NULL,
    required_documents_kn TEXT NOT NULL,
    application_procedure_kn TEXT NOT NULL,
    official_source_url TEXT NOT NULL,
    last_verified_date TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS government_policies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title_kn TEXT NOT NULL,
    title_en TEXT NOT NULL UNIQUE,
    department_kn TEXT NOT NULL,
    summary_kn TEXT NOT NULL,
    key_points_kn TEXT NOT NULL,
    official_source_url TEXT NOT NULL,
    last_verified_date TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS assistant_conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farmer_id INTEGER,
    session_key TEXT NOT NULL,
    user_query_raw TEXT NOT NULL,
    user_query_normalized TEXT NOT NULL,
    detected_intent TEXT NOT NULL,
    confidence_score REAL NOT NULL DEFAULT 0.0,
    extracted_entities_json TEXT NOT NULL DEFAULT '{}',
    response_text_kn TEXT NOT NULL,
    response_type TEXT NOT NULL DEFAULT 'answer',
    latency_ms REAL NOT NULL DEFAULT 0.0,
    was_voice INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (farmer_id) REFERENCES farmers(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS assistant_context (
    session_key TEXT PRIMARY KEY,
    farmer_id INTEGER,
    last_crop_id INTEGER,
    last_district_id INTEGER,
    last_apmc_id INTEGER,
    last_date TEXT,
    last_intent TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (farmer_id) REFERENCES farmers(id) ON DELETE CASCADE,
    FOREIGN KEY (last_crop_id) REFERENCES crops(id) ON DELETE SET NULL,
    FOREIGN KEY (last_district_id) REFERENCES districts(id) ON DELETE SET NULL,
    FOREIGN KEY (last_apmc_id) REFERENCES apmc_markets(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS price_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farmer_id INTEGER NOT NULL,
    crop_id INTEGER NOT NULL,
    apmc_id INTEGER,
    district_id INTEGER,
    target_modal_price REAL NOT NULL CHECK (target_modal_price > 0),
    is_active INTEGER NOT NULL DEFAULT 1,
    triggered_count INTEGER NOT NULL DEFAULT 0,
    last_triggered_at TEXT,
    last_triggered_price REAL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (farmer_id) REFERENCES farmers(id) ON DELETE CASCADE,
    FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE CASCADE,
    FOREIGN KEY (apmc_id) REFERENCES apmc_markets(id) ON DELETE CASCADE,
    FOREIGN KEY (district_id) REFERENCES districts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS alert_notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER NOT NULL,
    farmer_id INTEGER NOT NULL,
    message_kn TEXT NOT NULL,
    actual_price REAL NOT NULL,
    target_price REAL NOT NULL,
    price_date TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (alert_id) REFERENCES price_alerts(id) ON DELETE CASCADE,
    FOREIGN KEY (farmer_id) REFERENCES farmers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS farmer_activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farmer_id INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    entity_type TEXT NOT NULL DEFAULT '',
    entity_id INTEGER,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (farmer_id) REFERENCES farmers(id) ON DELETE CASCADE
);

-- Indexes for fast parameterized queries without full-table scans
CREATE INDEX IF NOT EXISTS idx_apmc_district ON apmc_markets(district_id);
CREATE INDEX IF NOT EXISTS idx_crop_aliases_alias ON crop_aliases(alias);
CREATE INDEX IF NOT EXISTS idx_crop_aliases_crop ON crop_aliases(crop_id);
CREATE INDEX IF NOT EXISTS idx_prices_crop_district_date ON daily_crop_prices(crop_id, district_id, price_date DESC);
CREATE INDEX IF NOT EXISTS idx_prices_apmc_date ON daily_crop_prices(apmc_id, price_date DESC);
CREATE INDEX IF NOT EXISTS idx_prices_date_crop ON daily_crop_prices(price_date DESC, crop_id);
CREATE INDEX IF NOT EXISTS idx_prices_district_date ON daily_crop_prices(district_id, price_date DESC);
CREATE INDEX IF NOT EXISTS idx_price_history_changed ON price_update_history(changed_at DESC);
CREATE INDEX IF NOT EXISTS idx_agri_info_crop_cat ON agricultural_info(crop_id, category);
CREATE INDEX IF NOT EXISTS idx_agri_faq_cat ON agricultural_faqs(category);
CREATE INDEX IF NOT EXISTS idx_conversations_farmer_time ON assistant_conversations(farmer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_conversations_session_time ON assistant_conversations(session_key, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_crop_active ON price_alerts(crop_id, is_active);
CREATE INDEX IF NOT EXISTS idx_notifications_farmer_unread ON alert_notifications(farmer_id, is_read, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_activity_farmer_time ON farmer_activity_logs(farmer_id, created_at DESC);
