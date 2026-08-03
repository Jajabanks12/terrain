"""
Seeds a fully populated test account into terrain.db so you can click
both AI assist buttons and see real output instead of empty states.

Run from your project root (with venv active):
    python pipeline/seed_test_account.py

Safe to run more than once — it always creates a fresh account named
"Riverside Diner Co. (TEST)" rather than overwriting anything.
"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from app.db import create_account, add_location, add_loss, add_note, fips_lookup

# NOTE on the "city" field below: fips_lookup() matches against your
# counties table's county_name column, not an actual city name (Terrain's
# risk data is county-level). "Fulton" and "Cook" are real county names,
# so this should successfully attach county risk data if your counties
# table is populated for GA and IL. If it doesn't match, the location
# still saves fine, it just won't show venue_rating/risk columns.

def main():
    account_id = create_account(
        company_name="Riverside Diner Co. (TEST)",
        website_url="https://example.com",
        naics_code="722511",
        coverage_line="Liquor Liability",
        broker_name="Marsh McLennan",
        broker_email="broker@example.com",
    )
    print(f"Created test account, id={account_id}")

    locations = [
        ("123 Peachtree St", "Fulton", "GA"),
        ("456 Riverside Dr", "Cook", "IL"),
        ("789 Main St", "Maricopa", "AZ"),
    ]
    for address, city, state in locations:
        fips = fips_lookup(city, state)
        add_location(account_id, address, city, state, fips)
        print(f"  added location: {address}, {city} {state}  (fips: {fips or 'no match'})")

    losses = [
        (2021, "Liquor Liability - Assault", 45000, "Closed", "Overserving incident, location 1"),
        (2022, "Slip and Fall", 12000, "Closed", "Wet floor, no signage"),
        (2023, "Liquor Liability - Assault", 68000, "Closed", "Bar fight, location 2"),
        (2024, "Liquor Liability - Assault", 91000, "Open", "Ongoing litigation, location 1"),
        (2025, "Property Damage", 8000, "Closed", "Kitchen fire, minor"),
    ]
    for year, claim_type, amount, status, cause in losses:
        add_loss(account_id, year, claim_type, amount, status, cause)
        print(f"  added loss: {year} {claim_type} (${amount:,.0f}, {status})")

    notes = [
        "Broker submitted renewal request, awaiting updated loss runs for location 2.",
        "Called insured to confirm security staffing at location 1 after 10pm — not yet documented.",
        "Flagged frequency increase in liquor liability claims over last 3 years, discuss at next review.",
    ]
    for note in notes:
        add_note(account_id, note)
        print(f"  added note: {note[:50]}...")

    print(f"\nDone. Open 'Riverside Diner Co. (TEST)' in the Account Workspace page.")


if __name__ == "__main__":
    main()
