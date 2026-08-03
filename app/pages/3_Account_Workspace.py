"""
Terrain — Account Workspace
One page per account: locations, loss history, notes, and AI assist
(summary + recommendations) grounded entirely in that account's own data.
"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent.parent))

import streamlit as st
import pandas as pd

from app.db import (
    all_accounts, create_account, account_detail, update_account_status,
    locations_for_account, add_location,
    losses_for_account, add_loss,
    notes_for_account, add_note,
    files_for_account, add_file, delete_file,
    checklist_for_coverage, fips_lookup,
)

FILES_DIR = pathlib.Path(__file__).parent.parent / "data" / "account_files"
FILES_DIR.mkdir(parents=True, exist_ok=True)

st.set_page_config(page_title="Terrain — Account Workspace", page_icon="📁", layout="wide")

MR_BLUE = "#165788"
STATUS_OPTIONS = ["Quoting", "Bound", "Declined", "Renewal Pending", "Non-Renewed"]

st.title("📁 Account Workspace")
st.caption("A single working page per account — locations, losses, notes, and AI assist, all grounded in what's actually on file.")
st.divider()

# ── account picker / creator ────────────────────────────────────────────────
accounts_df = all_accounts()

left, right = st.columns([2, 1])
with left:
    if accounts_df.empty:
        st.info("No accounts yet — create one below to get started.")
        selected_id = None
    else:
        options = {f"{r.company_name}  ·  {r.coverage_line or '—'}  ·  {r.status}": r.id
                   for r in accounts_df.itertuples()}
        picked = st.selectbox("Open an account", list(options.keys()))
        selected_id = options[picked]

with right:
    with st.expander("➕ New account"):
        with st.form("new_account_form", clear_on_submit=True):
            name = st.text_input("Company name")
            website = st.text_input("Website")
            naics = st.text_input("NAICS code")
            coverage = st.text_input("Coverage line (e.g. Liquor Liability)")
            broker = st.text_input("Broker name")
            broker_email = st.text_input("Broker email")
            if st.form_submit_button("Create account") and name:
                new_id = create_account(name, website, naics, coverage, broker, broker_email)
                st.success(f"Created {name}.")
                st.rerun()

if not selected_id:
    st.stop()

st.divider()
account = account_detail(selected_id)
locations = locations_for_account(selected_id)
losses = losses_for_account(selected_id)
notes = notes_for_account(selected_id)

# ── header ───────────────────────────────────────────────────────────────────
h1, h2 = st.columns([3, 1])
with h1:
    st.subheader(account["company_name"])
    meta_bits = [b for b in [account.get("coverage_line"), account.get("naics_code"),
                              account.get("broker_name")] if b]
    st.caption(" · ".join(meta_bits) if meta_bits else "No details on file yet.")
    if account.get("website_url"):
        st.markdown(f"[Visit website ↗]({account['website_url']})")
with h2:
    new_status = st.selectbox("Status", STATUS_OPTIONS,
                               index=STATUS_OPTIONS.index(account["status"])
                               if account["status"] in STATUS_OPTIONS else 0)
    if new_status != account["status"]:
        update_account_status(selected_id, new_status)
        st.rerun()

st.divider()

# ── AI assist ────────────────────────────────────────────────────────────────
st.subheader("🤖 AI assist")
ai_col1, ai_col2 = st.columns(2)

with ai_col1:
    if st.button("Summarize this account", use_container_width=True):
        from app.ai_assist import summarize_account
        with st.spinner("Reading account data…"):
            try:
                summary = summarize_account(account, locations, losses, notes)
                st.session_state["_summary"] = summary
            except Exception as e:
                st.error(f"Couldn't generate summary: {e}")
    if "_summary" in st.session_state:
        st.markdown(
            f"<div style='background:#f8f9fb;border-left:3px solid {MR_BLUE};"
            f"padding:12px 16px;border-radius:4px;'>{st.session_state['_summary']}</div>",
            unsafe_allow_html=True,
        )

with ai_col2:
    if st.button("Get recommendations", use_container_width=True):
        from app.ai_assist import recommend_next_steps
        checklist = checklist_for_coverage(account.get("coverage_line") or "")
        with st.spinner("Checking against checklist and account data…"):
            try:
                recs = recommend_next_steps(account, locations, losses, notes, checklist)
                st.session_state["_recs"] = recs
            except Exception as e:
                st.error(f"Couldn't generate recommendations: {e}")
    if "_recs" in st.session_state:
        recs = st.session_state["_recs"]
        if recs.get("broker_asks"):
            st.markdown("**Ask the broker for:**")
            for item in recs["broker_asks"]:
                st.markdown(f"- {item}")
        if recs.get("risk_considerations"):
            st.markdown("**Risk considerations:**")
            for item in recs["risk_considerations"]:
                st.markdown(f"- {item}")
        if recs.get("check_ins"):
            st.markdown("**Check in on:**")
            for item in recs["check_ins"]:
                st.markdown(f"- {item}")

st.divider()

# ── locations ────────────────────────────────────────────────────────────────
with st.expander(f"📍 Locations ({len(locations)})", expanded=True):
    if not locations.empty:
        show_cols = ["address", "city", "state_abbr", "county_name", "venue_rating",
                     "fatality_rate_per_100k", "binge_drinking_pct"]
        show_cols = [c for c in show_cols if c in locations.columns]
        st.dataframe(locations[show_cols], use_container_width=True, hide_index=True)
    else:
        st.caption("No locations added yet.")

    with st.form("add_location_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        address = c1.text_input("Address")
        city = c2.text_input("City")
        state_abbr = c3.text_input("State (2-letter)", max_chars=2).upper()
        loc_notes = st.text_input("Location notes (optional)")
        if st.form_submit_button("Add location") and city and state_abbr:
            fips = fips_lookup(city, state_abbr)
            add_location(selected_id, address, city, state_abbr, fips, loc_notes)
            if not fips:
                st.warning("Added, but couldn't auto-match a county — risk data won't show for this location yet.")
            st.rerun()

# ── loss history ─────────────────────────────────────────────────────────────
with st.expander(f"💰 Loss History ({len(losses)})", expanded=True):
    if not losses.empty:
        st.dataframe(
            losses[["loss_year", "claim_type", "amount", "status", "cause"]],
            use_container_width=True, hide_index=True,
        )
        total_5yr = losses["amount"].sum()
        st.metric("Total losses on file", f"${total_5yr:,.0f}")
    else:
        st.caption("No losses added yet.")

    with st.form("add_loss_form", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns(4)
        loss_year = c1.number_input("Year", min_value=2000, max_value=2030, value=2025, step=1)
        claim_type = c2.text_input("Claim type")
        amount = c3.number_input("Amount ($)", min_value=0.0, step=1000.0)
        loss_status = c4.selectbox("Status", ["Open", "Closed"])
        cause = st.text_input("Cause (optional)")
        if st.form_submit_button("Add loss") and claim_type:
            add_loss(selected_id, int(loss_year), claim_type, amount, loss_status, cause)
            st.rerun()

# ── files ────────────────────────────────────────────────────────────────────
files_df = files_for_account(selected_id)
with st.expander(f"📎 Files ({len(files_df)})", expanded=True):
    st.caption("ACORDs, broker emails, loss run spreadsheets, anything you want kept with this account. Stored as-is, nothing here gets parsed or read by the AI assist.")

    if not files_df.empty:
        for _, f in files_df.iterrows():
            fc1, fc2, fc3, fc4 = st.columns([3, 1, 2, 1])
            fc1.markdown(f"**{f['filename']}**")
            size_kb = (f["size_bytes"] or 0) / 1024
            fc2.caption(f"{size_kb:,.0f} KB")
            fc3.caption(f['description'] or "—")
            stored_file = pathlib.Path(f["stored_path"])
            if stored_file.exists():
                with open(stored_file, "rb") as fh:
                    fc4.download_button("Download", fh.read(), file_name=f["filename"],
                                         key=f"dl_{f['id']}", use_container_width=True)
            else:
                fc4.caption("missing on disk")
            if st.button("Delete", key=f"del_{f['id']}"):
                stored_path = delete_file(f["id"])
                if stored_path and pathlib.Path(stored_path).exists():
                    pathlib.Path(stored_path).unlink()
                st.rerun()
    else:
        st.caption("No files added yet.")

    uploaded = st.file_uploader("Add a file", key=f"uploader_{selected_id}")
    file_desc = st.text_input("Description (optional)", key=f"desc_{selected_id}",
                                placeholder="e.g. ACORD 125, broker email 7/2026, loss runs")
    if uploaded is not None and st.button("Save file"):
        account_folder = FILES_DIR / str(selected_id)
        account_folder.mkdir(parents=True, exist_ok=True)
        dest = account_folder / uploaded.name
        # avoid overwriting a same-named file
        counter = 1
        while dest.exists():
            dest = account_folder / f"{dest.stem}_{counter}{dest.suffix}"
            counter += 1
        with open(dest, "wb") as out:
            out.write(uploaded.getbuffer())
        add_file(selected_id, uploaded.name, str(dest), uploaded.type, dest.stat().st_size, file_desc)
        st.rerun()

st.divider()

# ── notes ────────────────────────────────────────────────────────────────────
with st.expander(f"📝 Notes ({len(notes)})", expanded=True):
    with st.form("add_note_form", clear_on_submit=True):
        note_text = st.text_area("Add a note")
        if st.form_submit_button("Save note") and note_text:
            add_note(selected_id, note_text)
            st.rerun()

    for _, row in notes.iterrows():
        st.markdown(
            f"<div style='padding:8px 0;border-bottom:1px solid #e8edf2;'>"
            f"<span style='color:#6b7a99;font-size:.78rem'>{row['created_at']}</span><br>"
            f"{row['note_text']}</div>",
            unsafe_allow_html=True,
        )
