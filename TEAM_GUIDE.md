# 🛡️ Event Scraper System — Team User Guide

Welcome to the Event Scraper System! This guide is designed to help your team navigate, review, and manage event and venue data through the Streamlit Control Room.

---

## 🏗️ System Overview

The system runs on a **two-database architecture**:
1. **Working DB (`working.db`)**: This is our staging ground. All raw scrapes, match candidates, and unverified reviews live here. It is read-write.
2. **Registry DB (`registry.db`)**: This is the clean, permanent public store. It is **write-only** from this control room. Only curated, verified, and deduplicated records are exported here.

---

## 🖥️ How to Start the Control Room UI

To launch the web interface, run the following command in your terminal:
```bash
python -m streamlit run app.py
```
Then, open the Local URL (usually `http://localhost:8501`) in your web browser.

---

## 🧭 Navigating the Control Room Tabs

### 1. 📈 Dashboard
- **What it shows**: Overall statistics of raw scrapes, clean events, clean venues, and pending reviews. It also lists the history of recent scraper runs.
- **Action**: You can manually trigger scrapers for any of our source platforms (e.g. *10times*, *EventsEye*, *TradeIndia*) by clicking **"Run [Source] Scraper"** or **"Run All Scrapers"**.

### 2. 🔍 Matches to Review (Review Queue)
- **What it is**: When raw event data is scraped, the **Matching Engine** computes similarity scores. If a raw event moderately matches an existing clean event (score between 55% and 85%), it enters this queue for human verification.
- **Action**: Select a candidate to view the side-by-side comparison:
  - **✅ Merge (They are the same)**: Merges the scraped event into the existing clean event.
  - **❌ Reject (They are different)**: Rejects the match and promotes the scraped event as a brand new independent clean event.
  - **📝 Edit Winner Fields**: Choose specifically which title, website, or description to keep before merging.

### 3. 📅 Clean Events Browser
- **What it is**: A search and management portal for all clean events.
- **Action**: Search by title, inspect provenance (which raw sources fed into it), edit fields directly, or soft-delete.
- **Advanced Actions**:
  - **Manual Merge**: Manually merge two distinct events if the automated engine missed them.
  - **Split**: Undo an incorrect merge by splitting a supporting source off into its own event.

### 4. 📍 Clean Venues Browser
- **What it is**: Manage all clean physical locations and standard text aliases.
- **Action**: View hosted events, edit names and coordinates, merge duplicate venues, or add raw text aliases (so that future scrapes with slightly different spelling automatically map to this venue!).

### 5. 📤 Publish to Registry DB
- **What it is**: Your final export gate.
- **Action**: Click **"Publish Clean Records Now"** to idempotently push all new and modified clean events and venues into the public Registry DB.

---

## 🛠️ Making a Pull Request (PR)

When making code changes or updating matching algorithms, follow this workflow:
1. Create a new branch: `git checkout -b feature/your-improvement`
2. Implement your changes or test algorithms.
3. Run the automated test suite to ensure no regressions:
   ```bash
   python -m pytest tests/test_system.py
   ```
4. Commit your changes and push to your branch.
5. Create a Pull Request (PR) on GitHub.
