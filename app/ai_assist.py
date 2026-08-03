"""
AI assist layer for the account workspace.

Every function here follows the same pattern: pull the account's own rows
from the database, hand them to the model as the *only* source of truth,
and instruct it not to use outside knowledge. Nothing here calls the open
internet or invents figures — if the data isn't in the account, the model
is told to say so rather than guess.

Requires ANTHROPIC_API_KEY set either as a local environment variable
(via .env) or, when deployed on Streamlit Community Cloud, as a Secret
in the app dashboard (Settings -> Secrets), since .env files don't exist
on the deployed server.
"""

import os, json
import pandas as pd
from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv()  # loads ANTHROPIC_API_KEY from .env when running locally —
                # must happen here since Streamlit runs each page in
                # app/pages/ as its own script, so loading .env only in
                # streamlit_app.py won't reach this file


def _get_api_key():
    """
    Checks the local environment first (populated by load_dotenv() above
    when running locally), then falls back to Streamlit's secrets store
    (populated on Streamlit Community Cloud via Settings -> Secrets,
    since .env files aren't part of the deployed app).
    """
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        return key
    try:
        import streamlit as st
        return st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        return None


client = Anthropic(api_key=_get_api_key())
MODEL = "claude-sonnet-4-6"


def _df_to_text(df: pd.DataFrame, empty_msg: str) -> str:
    if df.empty:
        return empty_msg
    return df.to_csv(index=False)


def _account_context(account: dict, locations: pd.DataFrame,
                      losses: pd.DataFrame, notes: pd.DataFrame) -> str:
    return f"""
ACCOUNT
{json.dumps(account, default=str, indent=2)}

LOCATIONS
{_df_to_text(locations, "No locations on file.")}

LOSS HISTORY
{_df_to_text(losses, "No losses on file.")}

NOTES (most recent first)
{_df_to_text(notes, "No notes on file.")}
""".strip()


def summarize_account(account: dict, locations: pd.DataFrame,
                       losses: pd.DataFrame, notes: pd.DataFrame) -> str:
    """Short paragraph summarizing the account as it stands right now."""
    context = _account_context(account, locations, losses, notes)
    prompt = f"""You are summarizing an insurance account for an underwriter who is
about to start working it. Use ONLY the data below — do not use outside
knowledge about the company. Write 3-4 sentences covering: location footprint,
loss trend (frequency and severity direction if losses exist), and anything
notable in the most recent notes. If a section has no data, say so briefly
rather than skipping it silently. Plain prose, no headers, no bullet points.

{context}"""
    resp = client.messages.create(
        model=MODEL, max_tokens=400,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text


def recommend_next_steps(account: dict, locations: pd.DataFrame,
                          losses: pd.DataFrame, notes: pd.DataFrame,
                          checklist: pd.DataFrame) -> dict:
    """
    Returns a dict with three lists: broker_asks, risk_considerations,
    check_ins. Grounded in the account's own data plus the coverage line's
    checklist. Phrased as things to consider, never as a decision.
    """
    context = _account_context(account, locations, losses, notes)
    checklist_text = _df_to_text(checklist, "No checklist defined for this coverage line yet.")

    prompt = f"""You are assisting an underwriter working this account. Using ONLY
the account data and the reference checklist below, produce three short lists.
Never issue a verdict (no "decline", no "this account is risky") — phrase
everything as something worth asking about or considering. If the account
data already satisfies a checklist item, do not list it as missing.

Return strict JSON only. Do not wrap it in markdown code fences (no ```), do not add any sentence before or after it, output the JSON object and nothing else, in this shape:
{{
  "broker_asks": ["specific missing item, tied to what's actually absent"],
  "risk_considerations": ["short risk note grounded in the actual data or county context"],
  "check_ins": ["workflow reminder, e.g. stale notes, incomplete location data"]
}}
Keep each list to at most 4 items. If nothing applies to a list, return an empty list.

REFERENCE CHECKLIST FOR THIS COVERAGE LINE
{checklist_text}

{context}"""
    resp = client.messages.create(
        model=MODEL, max_tokens=600,
        messages=[{"role": "user", "content": prompt}],
    )
    text = resp.content[0].text.strip()

    # Strip markdown code fences if the model wrapped the JSON in them
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()

    # If there's stray text before/after, pull out just the {...} block
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1:
        text = text[start:end + 1]

    try:
        result = json.loads(text)
        # make sure all three expected keys exist even if the model omitted one
        for key in ("broker_asks", "risk_considerations", "check_ins"):
            result.setdefault(key, [])
        return result
    except json.JSONDecodeError:
        return {"broker_asks": [], "risk_considerations": [], "check_ins": [
            f"Recommendation engine returned an unexpected format — try again. (raw: {text[:120]}...)"
        ]}