"""
core.py — Google Maps scraping engine.

This module contains ONLY the scraping logic (no CLI, no GUI code) so it can
be imported by both cli.py (terminal use) and app.py (Streamlit GUI / web
deployment).

Progress reporting:
    Every long-running function accepts an optional `on_event(event, data)`
    callback. If provided, it's called with events like:
        on_event("status", "Loading listings...")
        on_event("progress", {"current": 3, "total": 40})
        on_event("record", {...scraped listing dict...})
    The GUI uses this to update the page live; the CLI uses it to print
    progress lines. If you don't pass a callback, scraping still works
    silently.
"""

import asyncio
import platform
import queue
import random
import re
import threading
import time
from io import BytesIO

import pandas as pd
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

COLUMNS = [
    "name", "category", "rating", "review_count",
    "address", "phone", "website", "google_maps_url",
]


def _noop(event, data=None):
    pass


def human_pause(a=0.6, b=1.6):
    time.sleep(random.uniform(a, b))


def accept_cookies_if_present(page):
    for text in ["Accept all", "I agree", "Accept"]:
        try:
            btn = page.get_by_role("button", name=text, exact=False)
            if btn.count() > 0:
                btn.first.click(timeout=3000)
                human_pause()
                return
        except Exception:
            continue


def scroll_results_panel(page, target_count, max_scrolls=40, on_event=_noop):
    feed_selector = 'div[role="feed"]'
    try:
        page.wait_for_selector(feed_selector, timeout=15000)
    except PWTimeout:
        raise RuntimeError(
            "Could not find the results feed. Google Maps layout may have "
            "changed, or the search returned no results."
        )

    last_count = 0
    stagnant_rounds = 0

    for _ in range(max_scrolls):
        cards = page.query_selector_all(f'{feed_selector} a[href*="/maps/place/"]')
        current_count = len(cards)
        on_event("status", f"Loaded {current_count} listing(s) so far...")

        if current_count >= target_count:
            break
        if current_count == last_count:
            stagnant_rounds += 1
        else:
            stagnant_rounds = 0
        last_count = current_count

        if stagnant_rounds >= 3:
            break

        page.eval_on_selector(feed_selector, "el => el.scrollBy(0, el.scrollHeight)")
        human_pause(0.8, 1.4)

    return page.query_selector_all(f'{feed_selector} a[href*="/maps/place/"]')


def extract_text(page, selector):
    try:
        el = page.query_selector(selector)
        return el.inner_text().strip() if el else None
    except Exception:
        return None


def extract_listing_details(page):
    data = {}
    data["name"] = extract_text(page, "h1")

    rating_text = None
    rating_el = page.query_selector('div[role="img"][aria-label*="star"]')
    if rating_el:
        rating_text = rating_el.get_attribute("aria-label")

    rating, reviews = None, None
    if rating_text:
        m = re.search(r"([\d.]+)\s+star", rating_text)
        if m:
            rating = m.group(1)
        m2 = re.search(r"([\d,]+)\s+[Rr]eview", rating_text)
        if m2:
            reviews = m2.group(1).replace(",", "")
    data["rating"] = rating
    data["review_count"] = reviews

    category = None
    cat_el = page.query_selector('button[jsaction*="category"]')
    if cat_el:
        category = cat_el.inner_text().strip()
    data["category"] = category

    addr_el = page.query_selector('button[data-item-id="address"]')
    data["address"] = addr_el.inner_text().strip() if addr_el else None

    phone_el = page.query_selector('button[data-item-id^="phone:tel:"]')
    data["phone"] = phone_el.inner_text().strip() if phone_el else None

    site_el = page.query_selector('a[data-item-id="authority"]')
    data["website"] = site_el.get_attribute("href") if site_el else None

    data["google_maps_url"] = page.url
    return data


def _scrape_google_maps_blocking(query: str, max_results: int = 30, headless: bool = True,
                                  on_event=_noop, should_stop=None):
    """
    The actual Playwright scraping logic. Blocking / synchronous.

    Don't call this directly from a GUI thread on Windows — use the public
    `scrape_google_maps()` wrapper below instead, which runs this safely in
    its own thread with the correct asyncio event loop policy.

    `should_stop`: optional zero-arg callable returning True if scraping
    should stop early (used by the GUI's "Stop" button).
    """
    results = []
    search_url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(locale="en-US", viewport={"width": 1366, "height": 900})
        page = context.new_page()

        on_event("status", f"Opening Google Maps for: {query}")
        page.goto(search_url, timeout=60000)
        human_pause(1.5, 2.5)
        accept_cookies_if_present(page)

        on_event("status", "Scrolling to load listings...")
        cards = scroll_results_panel(page, target_count=max_results, on_event=on_event)
        cards = cards[:max_results]

        hrefs = []
        for c in cards:
            href = c.get_attribute("href")
            if href and href not in hrefs:
                hrefs.append(href)

        total = len(hrefs)
        on_event("status", f"Found {total} listings. Scraping details...")

        for i, href in enumerate(hrefs, start=1):
            if should_stop and should_stop():
                on_event("status", "Stopped by user.")
                break
            try:
                on_event("progress", {"current": i, "total": total})
                page.goto(href, timeout=30000)
                page.wait_for_selector("h1", timeout=15000)
                human_pause()
                details = extract_listing_details(page)
                results.append(details)
                on_event("record", details)
            except PWTimeout:
                on_event("status", f"[{i}/{total}] Timed out, skipping.")
            except Exception as e:
                on_event("status", f"[{i}/{total}] Error: {e}, skipping.")
            human_pause(0.5, 1.2)

        browser.close()

    on_event("status", f"Done. Scraped {len(results)} record(s).")
    return results


def _scrape_worker(query, max_results, headless, event_queue, stop_event):
    """Runs in a dedicated background thread. See scrape_google_maps() below."""
    # On Windows, launching a browser subprocess requires the Proactor event
    # loop. GUI frameworks like Streamlit run app code in a worker thread
    # that doesn't have one set up, which makes Playwright raise
    # NotImplementedError when it tries to spawn Chromium. Setting the
    # policy here, in a thread we control, fixes that reliably.
    if platform.system() == "Windows":
        try:
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        except Exception:
            pass

    def on_event(event, data=None):
        event_queue.put((event, data))

    try:
        records = _scrape_google_maps_blocking(
            query=query,
            max_results=max_results,
            headless=headless,
            on_event=on_event,
            should_stop=stop_event.is_set,
        )
        event_queue.put(("done", records))
    except Exception as e:
        event_queue.put(("error", e))


def scrape_google_maps(query: str, max_results: int = 30, headless: bool = True,
                        on_event=_noop, should_stop=None):
    """
    Public entry point — use this one (not `_scrape_google_maps_blocking`
    directly) from both the CLI and the GUI.

    Runs the actual scraping in a dedicated background thread so it works
    reliably on Windows inside GUI frameworks (see `_scrape_worker` above),
    and streams progress back through a queue so `on_event` always runs on
    the calling thread — important for Streamlit, which isn't safe to
    update from a background thread directly.

    `should_stop`: optional zero-arg callable, checked periodically, that
    should return True to request an early stop (used by a GUI "Stop"
    button).
    """
    event_queue: "queue.Queue" = queue.Queue()
    stop_event = threading.Event()

    thread = threading.Thread(
        target=_scrape_worker,
        args=(query, max_results, headless, event_queue, stop_event),
        daemon=True,
    )
    thread.start()

    records = []
    while True:
        if should_stop and should_stop():
            stop_event.set()

        try:
            event, data = event_queue.get(timeout=0.2)
        except queue.Empty:
            continue

        if event == "done":
            records = data
            break
        elif event == "error":
            thread.join()
            raise data
        else:
            on_event(event, data)

    thread.join()
    return records


# ---------------------------------------------------------------------------
# Excel export helpers
# ---------------------------------------------------------------------------

def records_to_dataframe(records):
    df = pd.DataFrame(records)
    return df.reindex(columns=[c for c in COLUMNS if c in df.columns] or COLUMNS)


def _style_worksheet(ws):
    for col_cells in ws.columns:
        max_len = max((len(str(c.value)) if c.value else 0) for c in col_cells)
        col_letter = col_cells[0].column_letter
        ws.column_dimensions[col_letter].width = min(max_len + 2, 50)
    for cell in ws[1]:
        cell.font = cell.font.copy(bold=True)


def save_to_excel(records, output_path: str):
    """Writes records to a .xlsx file on disk. Used by the CLI."""
    df = records_to_dataframe(records)
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Results")
        _style_worksheet(writer.sheets["Results"])
    return output_path


def records_to_excel_bytes(records) -> bytes:
    """Writes records to an in-memory .xlsx and returns raw bytes.
    Used by the GUI's download button (no temp file needed)."""
    df = records_to_dataframe(records)
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Results")
        _style_worksheet(writer.sheets["Results"])
    buffer.seek(0)
    return buffer.getvalue()
