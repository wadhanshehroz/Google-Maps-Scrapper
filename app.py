"""
app.py — Streamlit GUI for the Google Maps scraper.

Run locally:
    streamlit run app.py

Deploy: see README.md (Docker or Streamlit Community Cloud instructions).
"""

import subprocess
import sys

import pandas as pd
import streamlit as st

from core import scrape_google_maps, records_to_dataframe, records_to_excel_bytes


# ---------------------------------------------------------------------------
# One-time setup: make sure the Playwright browser binary is installed.
# Cached so it only runs once per deployment, not on every page load.
# ---------------------------------------------------------------------------
@st.cache_resource
def ensure_browser_installed():
    try:
        subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            check=True, capture_output=True, text=True,
        )
        return True
    except Exception as e:
        return str(e)


st.set_page_config(page_title="Google Maps Scraper", page_icon="📍", layout="wide")

install_result = ensure_browser_installed()
if install_result is not True:
    st.error(
        "Couldn't auto-install the Chromium browser needed for scraping. "
        "If you're self-hosting, run `playwright install --with-deps chromium` "
        f"in your environment.\n\nDetails: {install_result}"
    )

st.title("📍 Google Maps Scraper")
st.caption("Search Google Maps and export business listings straight to Excel.")

# ---------------------------------------------------------------------------
# Session state setup
# ---------------------------------------------------------------------------
if "records" not in st.session_state:
    st.session_state.records = []
if "running" not in st.session_state:
    st.session_state.running = False
if "stop_requested" not in st.session_state:
    st.session_state.stop_requested = False

# ---------------------------------------------------------------------------
# Input form
# ---------------------------------------------------------------------------
with st.form("scrape_form"):
    col1, col2 = st.columns([3, 1])
    with col1:
        query = st.text_input("Search query", placeholder='e.g. "coffee shops in Lahore"')
    with col2:
        max_results = st.number_input("Max results", min_value=1, max_value=200, value=30)

    with st.expander("Advanced options"):
        headless = st.checkbox(
            "Run headless (uncheck only when running locally, not on a server)",
            value=True,
        )
        st.caption(
            "⚠️ On a deployed server there is no display, so headless must stay "
            "checked there. Only uncheck this if you're running the app on your "
            "own machine and want to watch the browser work."
        )

    submitted = st.form_submit_button("🔍 Start Scraping", disabled=st.session_state.running)

# ---------------------------------------------------------------------------
# Run the scrape
# ---------------------------------------------------------------------------
if submitted:
    if not query.strip():
        st.warning("Please enter a search query.")
    else:
        st.session_state.records = []
        st.session_state.running = True
        st.session_state.stop_requested = False

        status_placeholder = st.empty()
        progress_bar = st.progress(0)
        table_placeholder = st.empty()
        stop_col = st.columns([1, 5])[0]

        def on_event(event, data):
            if event == "status":
                status_placeholder.info(data)
            elif event == "progress":
                progress_bar.progress(data["current"] / max(data["total"], 1))
                status_placeholder.info(f"Scraping listing {data['current']} of {data['total']}...")
            elif event == "record":
                st.session_state.records.append(data)
                df_live = records_to_dataframe(st.session_state.records)
                table_placeholder.dataframe(df_live, use_container_width=True)

        try:
            scrape_google_maps(
                query=query,
                max_results=int(max_results),
                headless=headless,
                on_event=on_event,
                should_stop=lambda: st.session_state.stop_requested,
            )
            status_placeholder.success(
                f"Done! Scraped {len(st.session_state.records)} listing(s)."
            )
        except Exception as e:
            status_placeholder.error(f"Scraping failed: {e}")
        finally:
            st.session_state.running = False

# ---------------------------------------------------------------------------
# Results + download
# ---------------------------------------------------------------------------
if st.session_state.records:
    st.subheader("Results")
    df = records_to_dataframe(st.session_state.records)
    st.dataframe(df, use_container_width=True)

    excel_bytes = records_to_excel_bytes(st.session_state.records)
    safe_name = "".join(c if c.isalnum() else "_" for c in (query or "results")).strip("_")
    st.download_button(
        label="⬇️ Download Excel file",
        data=excel_bytes,
        file_name=f"{safe_name or 'results'}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
elif not submitted:
    st.info("Enter a search query above and click **Start Scraping** to begin.")
