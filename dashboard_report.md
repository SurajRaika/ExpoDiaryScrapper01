# 📊 SaaS Product Analysis & Dashboard Recommendation Report

## 1. Executive Summary
This report analyzes our Event Scraper and Deduplication Control Room SaaS product. The platform acts as a staging database (`working.db`) that ingests messy raw scraping data from multiple external sources (10times, EventsEye, TradeIndia), deduplicates it using an advanced multi-signal matching engine, and exports the verified, high-quality records to a write-only canonical public database (`registry.db`).

For a user interacting with this platform **every single day**, the dashboard is the primary mission-control room. It must combine **operational visibility (scrapers health)**, **data curation tasks (review queues)**, and **database hygiene metrics (data quality & completeness)** in a highly interactive, lightning-fast, and responsive interface designed for both desktop monitors and mobile devices.

---

## 2. Platform Value Proposition & User Persona
Our platform serves three primary user personas:
1. **Data Curators / Stewards**: Who spend hours resolving matching conflicts, editing metadata, and ensuring data accuracy before publishing.
2. **DevOps / Scraping Administrators**: Who monitor crawler health, scrape runs, database growth, and early-stop logic execution.
3. **Downstream API Consumers / PMs**: Who need to ensure the public registry is populated with high-coverage, complete, and rich event data.

---

## 3. Recommended Key Performance Indicators (KPIs) & Dashboard Elements

To deliver a world-class SaaS experience, the dashboard page should be organized into four cohesive sections:

### A. Operational Health & Alert Banners
- **Matches Review Alert**: If there are pending match candidates in the queue, a prominent, colorful banner should prompt the user to take action, linking directly to the "Matches to Review" tab.
- **Scraper Status / Alert Panel**: Displays if any of the recent scrape runs failed, ensuring immediate corrective actions.

### B. High-Level Metrics (The "At-a-Glance" Row)
These cards must fit seamlessly on any screen size:
1. **Raw Ingested Records**: Total raw event scrapes.
2. **Clean Staging Events**: Distinct deduplicated events currently in the staging DB.
3. **Pending Reviews**: Outstanding match candidates.
4. **Registry DB Coverage**: Number of canonical events published and accessible to end-users.

### C. Data Ingestion & Quality Funnel
A visual breakdown showing how raw scraped events are filtered and verified:
- **Total Ingested** ➡️ **Auto-Merged** (lowering human workload) ➡️ **Sent to Review Queue** ➡️ **Promoted/Cleaned**.
- We can display this as a beautifully styled multi-column layout with visual progress bars or stats cards to illustrate data flow efficiency.

### D. Data Completeness & Hygiene Indices (The "Quality Index")
Instead of just counting rows, the system should show the actual *quality* of the canonical data:
- **Missing Website Domain %**: Critical signal for event matching and Phase 2 deep-scraping.
- **Missing Description %**: Events that lack descriptions and require manual enrichment or review.
- **Missing Venue %**: Events without linked physical locations.
- **Auto-Merge Efficiency Rate**: Percentage of raw events automatically resolved by the Matching Engine.

### E. Scraper Control Center
An administrative grid displaying each scraping source with:
- Active state indicator.
- Core stats: last run time, consecutive seen threshold, last new event found date.
- Quick action buttons to trigger scrapers individually or in bulk.

### F. Execution Log & Monitoring
A tabular history of recent scraper runs displaying:
- Time, source, duration, new vs. duplicate events found, early-stop triggers, and error messages.

---

## 4. Responsive Design & User Experience (UX) Strategy

To ensure a seamless experience on both **Desktop** and **Mobile** devices, the Streamlit layout must implement the following design principles:

| Screen Feature | Desktop Layout | Mobile Layout (Simulated via Flow) |
|---|---|---|
| **Sidebar Navigation** | Always visible, clear icons. | Collapse-on-demand, vertical stack. |
| **KPI Metrics** | 4-column horizontal card grid. | Multi-row vertical card stack (fluid columns). |
| **Scraper Actions** | Horizontal grid of source info blocks. | Vertically stacked full-width blocks with large tap targets. |
| **Run Logs** | Expansive full-width interactive table. | Scrollable, paginated or collapsible log entries. |
| **Funnels & Hygiene** | Side-by-side comparative progress indicators. | Vertical stack of progress bars with clean spacing. |

### Visual Styling Best Practices:
- **Color Coding**: Success green for completed runs/auto-merges, warning amber for pending reviews, error red for failed runs.
- **Card Styling**: Rounded containers, emojis as indicators, bold highlights, and helpful tooltips/expander documentation.
- **Action Triggers**: Immediate button feedbacks and spinner overlays during execution.

---

## 5. Summary of Implementation Plan
1. **Query Database**: Compute missing description/website/venue percentages from `events` and `venues` tables.
2. **Build Metrics Cards**: Use `st.columns()` dynamically so they wrap and align nicely.
3. **Visual Funnel**: Implement progress indicators using custom markdown/CSS or standard `st.progress` to represent data hygiene.
4. **Scraper Control Grid**: Revamp the scraper run buttons to be inside compact cards with clean layout, handling state and reloading nicely.
5. **Execution History Log**: Provide a clean table of logs with a filter toggle (e.g. show only errors vs. show all).
