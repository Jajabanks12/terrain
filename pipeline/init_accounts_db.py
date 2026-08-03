"""
Creates the account workspace tables in db/terrain.db.

These tables are separate from the counties/legislation pipeline in
build_db.py, which rebuilds those two tables from CSVs with
if_exists="replace" every run. Account data is entered live through the
app, so it must never be wiped by a data refresh — this script only
creates tables if they don't already exist, and is safe to re-run.

Run once to set up: python pipeline/init_accounts_db.py
"""

import pathlib, sqlite3

ROOT = pathlib.Path(__file__).parent.parent
DB = ROOT / "db" / "terrain.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name    TEXT NOT NULL,
    website_url     TEXT,
    naics_code      TEXT,
    coverage_line   TEXT,
    broker_name     TEXT,
    broker_email    TEXT,
    status          TEXT DEFAULT 'Quoting',
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS account_locations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id      INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    address         TEXT,
    city            TEXT,
    state_abbr      TEXT,
    fips            TEXT,
    location_notes  TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS account_losses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id      INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    location_id     INTEGER REFERENCES account_locations(id) ON DELETE SET NULL,
    loss_year       INTEGER,
    claim_type      TEXT,
    amount          REAL,
    status          TEXT,
    cause           TEXT,
    notes           TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS account_notes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id      INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    note_text       TEXT NOT NULL,
    created_at      TEXT DEFAULT (datetime('now'))
);

-- Raw files for an account: ACORDs, broker emails saved as PDF/eml, loss
-- run spreadsheets, whatever. Stored on disk under data/account_files/,
-- this table just holds the pointer and metadata. No parsing, no AI
-- involvement — purely a clean filing cabinet per account.
CREATE TABLE IF NOT EXISTS account_files (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id      INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    filename        TEXT NOT NULL,
    stored_path     TEXT NOT NULL,
    file_type       TEXT,
    size_bytes      INTEGER,
    description     TEXT,
    uploaded_at     TEXT DEFAULT (datetime('now'))
);

-- Reference checklist of what a complete submission should include,
-- per coverage line. You maintain this yourself, edit freely as your
-- own standards evolve. The recommendation engine checks account
-- completeness against these rows.
CREATE TABLE IF NOT EXISTS checklists (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    coverage_line   TEXT NOT NULL,
    item            TEXT NOT NULL,
    why_it_matters  TEXT
);

CREATE INDEX IF NOT EXISTS idx_locations_account  ON account_locations(account_id);
CREATE INDEX IF NOT EXISTS idx_losses_account      ON account_losses(account_id);
CREATE INDEX IF NOT EXISTS idx_notes_account       ON account_notes(account_id);
CREATE INDEX IF NOT EXISTS idx_files_account        ON account_files(account_id);
CREATE INDEX IF NOT EXISTS idx_checklists_coverage ON checklists(coverage_line);
"""

SEED_CHECKLIST = [
    ("Liquor Liability", "5 years of loss runs per location", "Dram shop exposure compounds over time — partial history hides frequency trends."),
    ("Liquor Liability", "Security staffing at each location", "Bears directly on assault and overserving claims."),
    ("Liquor Liability", "Prior carrier and reason for non-renewal", "Non-renewal for loss history is a different risk than non-renewal for price."),
    ("Liquor Liability", "Occupancy limits per location", "Overcrowding is a common contributing factor in premises claims."),
    ("Commercial Auto", "MVR history for all drivers", "Frequency and severity both correlate strongly with driver record."),
    ("Commercial Auto", "Fleet size and vehicle types", "Determines exposure basis and appropriate rating class."),
    ("General Liability", "Full 5-year loss run, not summary", "Summaries can mask frequency clusters within the period."),
    ("General Liability", "Subcontractor use and COI requirements", "Uninsured subs are a common source of uncovered claims."),
]


def main() -> None:
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)

    existing = con.execute("SELECT COUNT(*) FROM checklists").fetchone()[0]
    if existing == 0:
        con.executemany(
            "INSERT INTO checklists (coverage_line, item, why_it_matters) VALUES (?, ?, ?)",
            SEED_CHECKLIST,
        )
        print(f"  Seeded {len(SEED_CHECKLIST)} starter checklist items across "
              f"{len({c for c, *_ in SEED_CHECKLIST})} coverage lines.")

    con.commit()
    con.close()
    print(f"Account workspace tables ready in {DB}")


if __name__ == "__main__":
    main()
