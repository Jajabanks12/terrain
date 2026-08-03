"""Database query helpers for the Terrain app."""

import pathlib, sqlite3
import pandas as pd

DB = pathlib.Path(__file__).parent.parent / "db" / "terrain.db"


def _con() -> sqlite3.Connection:
    return sqlite3.connect(DB)


def counties_summary() -> pd.DataFrame:
    """All counties with just the columns needed for the map / dropdowns."""
    return pd.read_sql(
        "SELECT fips, state_abbr, county_name, venue_rating FROM counties ORDER BY state_abbr, county_name",
        _con(),
    )


def states() -> list[str]:
    con = _con()
    rows = con.execute("SELECT DISTINCT state_abbr FROM counties ORDER BY state_abbr").fetchall()
    return [r[0] for r in rows]


def counties_for_state(state: str) -> list[str]:
    con = _con()
    rows = con.execute(
        "SELECT county_name FROM counties WHERE state_abbr = ? ORDER BY county_name",
        (state,),
    ).fetchall()
    return [r[0] for r in rows]


def county_detail(state: str, county: str) -> dict | None:
    con = _con()
    cur = con.execute(
        "SELECT * FROM counties WHERE state_abbr = ? AND county_name = ?",
        (state, county),
    )
    row = cur.fetchone()
    if not row:
        return None
    return dict(zip([d[0] for d in cur.description], row))


def legislation_for_state(state: str) -> pd.DataFrame:
    return pd.read_sql(
        "SELECT bill_number, title, status, last_action_date, last_action, url, matched_term "
        "FROM legislation WHERE state_abbr = ? ORDER BY last_action_date DESC",
        _con(),
        params=(state,),
    )


def all_counties_ratings() -> pd.DataFrame:
    """FIPS + state_abbr + venue_rating for the choropleth and state breakdowns."""
    return pd.read_sql(
        "SELECT fips, state_abbr, venue_rating FROM counties",
        _con(),
    )


# ── account workspace ────────────────────────────────────────────────────────

def all_accounts() -> pd.DataFrame:
    """Every account, for the search/select list on the workspace page."""
    return pd.read_sql(
        "SELECT id, company_name, coverage_line, status, broker_name, updated_at "
        "FROM accounts ORDER BY updated_at DESC",
        _con(),
    )


def create_account(company_name: str, website_url: str = "", naics_code: str = "",
                    coverage_line: str = "", broker_name: str = "",
                    broker_email: str = "") -> int:
    con = _con()
    cur = con.execute(
        "INSERT INTO accounts (company_name, website_url, naics_code, coverage_line, "
        "broker_name, broker_email) VALUES (?, ?, ?, ?, ?, ?)",
        (company_name, website_url, naics_code, coverage_line, broker_name, broker_email),
    )
    con.commit()
    new_id = cur.lastrowid
    con.close()
    return new_id


def account_detail(account_id: int) -> dict | None:
    con = _con()
    cur = con.execute("SELECT * FROM accounts WHERE id = ?", (account_id,))
    row = cur.fetchone()
    if not row:
        return None
    return dict(zip([d[0] for d in cur.description], row))


def update_account_status(account_id: int, status: str) -> None:
    con = _con()
    con.execute(
        "UPDATE accounts SET status = ?, updated_at = datetime('now') WHERE id = ?",
        (status, account_id),
    )
    con.commit()
    con.close()


def locations_for_account(account_id: int) -> pd.DataFrame:
    """Locations joined with county risk data (venue rating, fatality rate, etc.)."""
    return pd.read_sql(
        "SELECT l.*, c.venue_rating, c.county_name, c.fatality_rate_per_100k, "
        "c.binge_drinking_pct, c.drinking_places_estab "
        "FROM account_locations l LEFT JOIN counties c ON l.fips = c.fips "
        "WHERE l.account_id = ? ORDER BY l.created_at",
        _con(), params=(account_id,),
    )


def add_location(account_id: int, address: str, city: str, state_abbr: str,
                  fips: str | None, location_notes: str = "") -> None:
    con = _con()
    con.execute(
        "INSERT INTO account_locations (account_id, address, city, state_abbr, fips, location_notes) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (account_id, address, city, state_abbr, fips, location_notes),
    )
    con.execute("UPDATE accounts SET updated_at = datetime('now') WHERE id = ?", (account_id,))
    con.commit()
    con.close()


def losses_for_account(account_id: int) -> pd.DataFrame:
    return pd.read_sql(
        "SELECT * FROM account_losses WHERE account_id = ? ORDER BY loss_year DESC",
        _con(), params=(account_id,),
    )


def add_loss(account_id: int, loss_year: int, claim_type: str, amount: float,
             status: str, cause: str = "", notes: str = "", location_id: int | None = None) -> None:
    con = _con()
    con.execute(
        "INSERT INTO account_losses (account_id, location_id, loss_year, claim_type, "
        "amount, status, cause, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (account_id, location_id, loss_year, claim_type, amount, status, cause, notes),
    )
    con.execute("UPDATE accounts SET updated_at = datetime('now') WHERE id = ?", (account_id,))
    con.commit()
    con.close()


def notes_for_account(account_id: int) -> pd.DataFrame:
    return pd.read_sql(
        "SELECT * FROM account_notes WHERE account_id = ? ORDER BY created_at DESC",
        _con(), params=(account_id,),
    )


def add_note(account_id: int, note_text: str) -> None:
    con = _con()
    con.execute(
        "INSERT INTO account_notes (account_id, note_text) VALUES (?, ?)",
        (account_id, note_text),
    )
    con.execute("UPDATE accounts SET updated_at = datetime('now') WHERE id = ?", (account_id,))
    con.commit()
    con.close()


def files_for_account(account_id: int) -> pd.DataFrame:
    return pd.read_sql(
        "SELECT * FROM account_files WHERE account_id = ? ORDER BY uploaded_at DESC",
        _con(), params=(account_id,),
    )


def add_file(account_id: int, filename: str, stored_path: str, file_type: str,
             size_bytes: int, description: str = "") -> None:
    con = _con()
    con.execute(
        "INSERT INTO account_files (account_id, filename, stored_path, file_type, "
        "size_bytes, description) VALUES (?, ?, ?, ?, ?, ?)",
        (account_id, filename, stored_path, file_type, size_bytes, description),
    )
    con.execute("UPDATE accounts SET updated_at = datetime('now') WHERE id = ?", (account_id,))
    con.commit()
    con.close()


def delete_file(file_id: int) -> str | None:
    """Deletes the DB record and returns the stored_path so the caller can remove the file on disk."""
    con = _con()
    row = con.execute("SELECT stored_path FROM account_files WHERE id = ?", (file_id,)).fetchone()
    con.execute("DELETE FROM account_files WHERE id = ?", (file_id,))
    con.commit()
    con.close()
    return row[0] if row else None


def checklist_for_coverage(coverage_line: str) -> pd.DataFrame:
    return pd.read_sql(
        "SELECT item, why_it_matters FROM checklists WHERE coverage_line = ?",
        _con(), params=(coverage_line,),
    )


def fips_lookup(city: str, state_abbr: str) -> str | None:
    """Best-effort FIPS match by city name within a state, for the location form."""
    con = _con()
    row = con.execute(
        "SELECT fips FROM counties WHERE state_abbr = ? AND county_name LIKE ? LIMIT 1",
        (state_abbr, f"%{city}%"),
    ).fetchone()
    return row[0] if row else None
