# 📍 Google Maps Scraper — GUI Edition

A point-and-click tool to search Google Maps and export business listings
(name, category, rating, reviews, address, phone, website) straight to an
Excel file — no command line required. Built with **Playwright** (browser
automation), **Streamlit** (GUI), and **pandas/openpyxl** (Excel export).

![status](https://img.shields.io/badge/status-working-brightgreen)

---

## What's in this project

```
gmaps_scraper/
├── core.py           # The actual scraping engine (used by both CLI and GUI)
├── cli.py             # Terminal version: python cli.py "query"
├── app.py              # Streamlit GUI: streamlit run app.py
├── requirements.txt    # Python dependencies
├── Dockerfile           # For containerized deployment
├── packages.txt          # System libraries (Streamlit Community Cloud only)
└── README.md              # You are here
```

---

## Option A: Run the GUI locally (fastest way to try it)

**1. Install dependencies:**
```bash
pip install -r requirements.txt
playwright install chromium
```

**2. Launch the app:**
```bash
streamlit run app.py
```

**3. Open your browser** to the URL Streamlit prints (usually
`http://localhost:8501`).

**4. Use it:**
- Type a search query, e.g. `restaurants in Lahore`
- Set "Max results"
- Click **Start Scraping**
- Watch results populate live in a table
- Click **Download Excel file** when done

That's it — no terminal commands needed after step 1–2.

---

## Option B: Run the terminal version instead

If you prefer the command line:
```bash
python cli.py "coffee shops in Lahore" --max-results 40
```
See `cli.py --help` for all flags. Output is saved as an `.xlsx` file
in the current folder.

---

## Deploying the GUI so others can use it

You have two solid options. **Docker is recommended** — it's the most
reliable because it bundles the exact browser binaries Playwright needs.

### Option 1: Docker (recommended, works anywhere)

```bash
docker build -t gmaps-scraper .
docker run -p 8501:8501 gmaps-scraper
```

Open `http://localhost:8501` (or your server's address/port 8501).

This image is based on Microsoft's official Playwright image, which already
has Chromium and all its system dependencies preinstalled — so there's
nothing extra to configure.

**To deploy on a cloud VM** (AWS EC2, DigitalOcean, etc.):
1. Push this project to the server (git clone, scp, whatever you prefer).
2. Run the two Docker commands above.
3. Open the relevant port (8501) in your firewall/security group.
4. Optionally put it behind Nginx + a domain + HTTPS (Caddy is an easy
   one-liner alternative to Nginx for auto-HTTPS).

**To deploy on a container platform** (Render, Railway, Fly.io, AWS ECS,
Google Cloud Run, Azure Container Apps): all of these can build directly
from this `Dockerfile` — just point them at the repo and they'll handle
the rest. Set the exposed port to `8501`.

### Option 2: Streamlit Community Cloud (free, easiest to set up, less reliable)

1. Push this project to a public (or private, with a paid plan) GitHub repo.
2. Go to [share.streamlit.io](https://share.streamlit.io) and connect the repo.
3. Set the main file to `app.py`.
4. The included `packages.txt` installs the system libraries Chromium needs.
   The app itself calls `playwright install chromium` automatically on
   first load (see `ensure_browser_installed()` in `app.py`).

⚠️ Streamlit Community Cloud has tighter resource limits (CPU/RAM/time) than
a real server, and its exact environment can change over time. If scraping
fails there with browser-launch errors, switch to Docker on a VM instead —
it's more predictable.

---

## How the scraper works (short version)

1. Opens `google.com/maps/search/<your query>` in a real Chromium browser
   (via Playwright).
2. Scrolls the results panel until enough listings have loaded.
3. Visits each listing one by one and reads its detail panel for name,
   category, rating, review count, address, phone, and website.
4. Streams results into the GUI table as it goes, and lets you download
   everything as a formatted `.xlsx` when finished.

---

## Configuration notes

- **Headless mode**: Must stay **on** (checked) when running on a server —
  there's no display to show a visible browser window there. Only turn it
  off when running locally on your own machine, e.g. for debugging.
- **Max results**: Keep this reasonable (tens, not thousands) per run.
  Google will start showing CAPTCHAs or temporarily blocking requests if
  you scrape too aggressively.
- **Selectors may break over time**: Google periodically changes its page
  structure. If fields start coming back empty, open `core.py` and update
  the CSS/attribute selectors in `extract_listing_details()` — inspect the
  live page in your browser's DevTools to find the new ones.

---

## Known limitations

| Limitation | Why |
|---|---|
| Occasional blank fields | Some listings don't display all info (e.g. no public phone number) |
| Rate limiting / CAPTCHAs on heavy use | Google actively discourages automated scraping |
| DOM selectors can go stale | Google changes its site layout periodically without notice |
| Not a substitute for the Places API at scale | For production/commercial use, use Google's official [Places API](https://developers.google.com/maps/documentation/places/web-service) — it's stable, rate-limited transparently, and ToS-compliant |

---

## Legal / ethical note

Google Maps' Terms of Service restrict automated data collection. This tool
is intended for personal research, prototyping, and small-batch use. It is
not a sanctioned integration and Google may block or rate-limit the IP
running it. For any commercial or large-scale use case, use the official
Places API instead.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Executable doesn't exist` error | Run `playwright install chromium` |
| App hangs on "Opening Google Maps..." | Check your internet connection / try `headless=False` locally to see what's happening |
| `Could not find the results feed` | Google may have served a CAPTCHA or A/B-tested layout — try again later or check DevTools |
| Works locally but not in Docker | Make sure you're using the provided `Dockerfile` as-is — it's based on Playwright's official image with all system deps pre-installed |
| Works locally but not on Streamlit Cloud | Its sandboxed environment can be inconsistent for full browser automation — switch to Docker on a VM for reliability |
| Windows: `NotImplementedError` from asyncio when scraping starts | Fixed in `core.py` — the scraper runs in a dedicated background thread with the correct event loop policy set. If you're on an older copy of `core.py` without `scrape_google_maps()` wrapping `_scrape_google_maps_blocking()`, update to the latest version. |
