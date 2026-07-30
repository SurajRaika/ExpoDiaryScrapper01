import streamlit as st
import os
import sys
from datetime import datetime
from sqlalchemy import or_

# Add repository root to system path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

import app_config
from database.database import get_working_session, get_registry_session, create_tables
from database.models import Source, RawEvent, RawVenue, Event, Venue, VenueAlias, EventSource, MatchCandidate, ScrapeRun, RegistryEvent, RegistryVenue
from database.export import run_export_job
from scrapers.runner import run_scraper_for_source, seed_sources_if_empty
from detector.matching_engine import promote_to_new_canonical_event, find_or_create_canonical_venue, normalize_text

st.set_page_config(page_title="Event Control Room", layout="wide")
st.title("🛡️ Event Scraper — Control Room")

# Initialize database tables
create_tables()

# Sidebar Navigation with simplified user-friendly names
st.sidebar.header("Navigation")
page = st.sidebar.radio("Go to:", [
    "Dashboard",
    "Matches to Review",
    "Clean Events Browser",
    "Clean Venues Browser",
    "Publish to Registry DB"
])

# Page 1: Dashboard
if page == "Dashboard":
    st.header("📈 System Dashboard")

    session = get_working_session()
    seed_sources_if_empty(session)

    # Core high-level counts
    total_raw = session.query(RawEvent).count()
    total_clean = session.query(Event).filter_by(is_deleted=False).count()
    total_venues = session.query(Venue).filter_by(is_deleted=False).count()
    pending_reviews = session.query(MatchCandidate).filter_by(decision="pending_review").count()

    # Raw status distribution
    raw_pending = session.query(RawEvent).filter_by(match_status='pending').count()
    raw_auto_merged = session.query(RawEvent).filter_by(match_status='auto_merged').count()
    raw_needs_review = session.query(RawEvent).filter_by(match_status='needs_review').count()
    raw_manually_merged = session.query(RawEvent).filter_by(match_status='manually_merged').count()
    raw_manually_rejected = session.query(RawEvent).filter_by(match_status='manually_rejected').count()

    # Data hygiene / Quality Metrics
    missing_desc = session.query(Event).filter_by(is_deleted=False).filter(or_(Event.description == None, Event.description == "")).count()
    missing_website = session.query(Event).filter_by(is_deleted=False).filter(or_(Event.official_website == None, Event.official_website == "")).count()
    missing_venue = session.query(Event).filter_by(is_deleted=False).filter(Event.canonical_venue_id == None).count()

    # Scrape run analytics
    total_runs = session.query(ScrapeRun).count()
    completed_runs = session.query(ScrapeRun).filter_by(status='completed').count()
    failed_runs = session.query(ScrapeRun).filter_by(status='failed').count()
    running_runs = session.query(ScrapeRun).filter_by(status='running').count()
    runs_stopped_early = session.query(ScrapeRun).filter_by(stopped_early=True).count()

    # Calculate completeness percentages
    desc_pct = int(((total_clean - missing_desc) / total_clean * 100)) if total_clean > 0 else 100
    web_pct = int(((total_clean - missing_website) / total_clean * 100)) if total_clean > 0 else 100
    venue_pct = int(((total_clean - missing_venue) / total_clean * 100)) if total_clean > 0 else 100
    quality_score = int((desc_pct + web_pct + venue_pct) / 3)

    # Registry DB stats
    reg_events_count = 0
    reg_venues_count = 0
    try:
        reg_session = get_registry_session()
        reg_events_count = reg_session.query(RegistryEvent).count()
        reg_venues_count = reg_session.query(RegistryVenue).count()
        reg_session.close()
    except Exception:
        pass

    # 1. Matches Review Alert Banner (Action-oriented UI)
    if pending_reviews > 0:
        st.warning(
            f"⚠️ **Action Required**: There are **{pending_reviews} matches** waiting in your Review Queue. "
            "Resolving these merges ensures high data hygiene for published canonical feeds. "
            "Please navigate to the **Matches to Review** tab to resolve them."
        )
    else:
        st.success("🎉 **Outstanding Data Quality!** All incoming scraped events have been cleanly merged and resolved.")

    # 2. SaaS KPI Metrics Grid (Highly Responsive 4-Column Layout)
    m_col1, m_col2, m_col3, m_col4 = st.columns(4)
    with m_col1:
        st.metric(
            label="Staging DB Events",
            value=total_clean,
            help="Total distinct clean/canonical events currently in staging ground database."
        )
    with m_col2:
        st.metric(
            label="Pending Review Matches",
            value=pending_reviews,
            delta="- Active" if pending_reviews > 0 else "0",
            delta_color="inverse" if pending_reviews > 0 else "normal",
            help="Unresolved scraped event matches that require manual human validation."
        )
    with m_col3:
        st.metric(
            label="Raw Scraped Ingests",
            value=total_raw,
            help="Total cumulative raw records scraped from all external listing sites."
        )
    with m_col4:
        st.metric(
            label="Published Registry DB",
            value=reg_events_count,
            help="Total active canonical events published in the write-only Registry Database."
        )

    st.write("---")

    # 3. Quality Index & Ingestion Funnel Comparative Layout (Desktop and Mobile Optimized Grid)
    f_col1, f_col2 = st.columns(2)

    with f_col1:
        st.subheader("🎯 Metadata Completeness Index")
        st.write("This index measures the rich-metadata coverage of staging events before export.")

        # Display average score
        st.progress(quality_score / 100.0)
        st.write(f"**Overall Platform Quality Score:** `{quality_score}%`")

        # Breakdown of field completeness
        st.write(f"🔗 **Website Domain Coverage:** {web_pct}%")
        st.progress(web_pct / 100.0)

        st.write(f"📝 **Event Description Coverage:** {desc_pct}%")
        st.progress(desc_pct / 100.0)

        st.write(f"📍 **Canonical Venue Linkage:** {venue_pct}%")
        st.progress(venue_pct / 100.0)

    with f_col2:
        st.subheader("⚡ Ingestion Deduplication Funnel")
        st.write("Visual breakdown of how raw scaped event data flows through the Matching Engine.")

        if total_raw > 0:
            auto_merge_rate = int(raw_auto_merged / total_raw * 100)
            review_rate = int(raw_needs_review / total_raw * 100)
            pending_rate = int(raw_pending / total_raw * 100)
            man_merge_rate = int((raw_manually_merged + raw_manually_rejected) / total_raw * 100)
        else:
            auto_merge_rate = 0
            review_rate = 0
            pending_rate = 0
            man_merge_rate = 0

        st.write(f"🤖 **Automated Merge Rate:** {auto_merge_rate}% (Engine resolved)")
        st.progress(auto_merge_rate / 100.0)

        st.write(f"🔍 **Manual Review Escalation:** {review_rate}% (Moderate similarity)")
        st.progress(review_rate / 100.0)

        st.write(f"🧑‍💻 **Manually Curated / Rejected:** {man_merge_rate}% (Human processed)")
        st.progress(man_merge_rate / 100.0)

        st.write(f"⏳ **Pending initial resolution:** {pending_rate}% (Newly scraped)")
        st.progress(pending_rate / 100.0)

    st.write("---")

    # 4. Scraper Control Center Grid (Modernized Action Center)
    st.subheader("🚀 Scraper Operations Panel")
    st.write("Monitor crawler status and manually trigger listing ingestion runs:")

    sources = session.query(Source).all()
    source_cols = st.columns(len(sources) or 1)
    for idx, src in enumerate(sources):
        with source_cols[idx]:
            # Construct a beautiful administrative card
            status_indicator = "🟢 Active" if src.is_active else "🔴 Paused"
            last_run_str = src.last_run_at.strftime("%Y-%m-%d %H:%M:%S") if src.last_run_at else "Never"

            st.info(
                f"### {src.name}\n"
                f"**Status:** {status_indicator}\n\n"
                f"**Base URL:** [Link]({src.base_url})\n\n"
                f"**Last Scraped:** `{last_run_str}`\n\n"
                f"**Seen Threshold:** `{src.consecutive_seen_threshold} hits`"
            )

            if st.button(f"Scan {src.name}", key=f"run_src_{src.id}", use_container_width=True):
                with st.spinner(f"Crawling {src.name} list pages..."):
                    run_id = run_scraper_for_source(src.id)
                    st.success(f"Crawled successfully! Run ID: #{run_id}")
                    st.rerun()

    # Trigger all
    if st.button("🚀 Trigger Full Ingest (Scan All Sources)", use_container_width=True):
        with st.spinner("Scraping all active ingestion sources..."):
            for src in sources:
                if src.is_active:
                    run_scraper_for_source(src.id)
            st.success("Finished full crawler scans on all active sources!")
            st.rerun()

    st.write("---")

    # 5. Interactive Execution Logs Tabbed View
    st.subheader("🕒 Execution History & Health Monitor")

    log_tabs = st.tabs(["All Scrape Runs", "Scraper Bottlenecks / Errors", "Operational Config"])

    with log_tabs[0]:
        runs = session.query(ScrapeRun, Source.name).join(Source, ScrapeRun.source_id == Source.id).order_by(ScrapeRun.id.desc()).limit(20).all()
        if runs:
            history_data = []
            for run, src_name in runs:
                history_data.append({
                    "Run ID": run.id,
                    "Source Platform": src_name,
                    "Started At": run.started_at.strftime("%Y-%m-%d %H:%M:%S") if run.started_at else "",
                    "Finished At": run.finished_at.strftime("%Y-%m-%d %H:%M:%S") if run.finished_at else "",
                    "Status": run.status.upper(),
                    "Events Scraped": run.events_found,
                    "New Additions": run.events_new,
                    "Duplicates / Known": run.events_already_known,
                    "Early Stopped": "Yes" if run.stopped_early else "No",
                })
            st.dataframe(history_data, use_container_width=True)
        else:
            st.info("No scrape execution runs recorded in system logs.")

    with log_tabs[1]:
        error_runs = session.query(ScrapeRun, Source.name).join(Source, ScrapeRun.source_id == Source.id).filter(
            or_(ScrapeRun.status == 'failed', ScrapeRun.error_log != None)
        ).order_by(ScrapeRun.id.desc()).all()

        if error_runs:
            for r, s_name in error_runs:
                with st.expander(f"❌ Run #{r.id} - {s_name} | {r.started_at.strftime('%Y-%m-%d %H:%M:%S') if r.started_at else 'N/A'}"):
                    st.error(f"**Error Log Detail:**\n\n{r.error_log or 'No error message specified but run marked as failed.'}")
        else:
            st.success("✅ Zero pipeline errors or scraping bottleneck exceptions registered.")

    with log_tabs[2]:
        st.markdown("#### System Configuration Overview")
        st.write(f"- **Working DB Location:** `{app_config.WORKING_DATABASE_URL}`")
        st.write(f"- **Registry DB Location:** `{app_config.REGISTRY_DATABASE_URL}`")
        st.write(f"- **Automated Merge Confidence Threshold:** `{app_config.AUTO_MERGE_THRESHOLD}%`")
        st.write(f"- **Human Curation Queue Floor:** `{app_config.REVIEW_THRESHOLD}%`")
        st.write(f"- **Deduplication Weights:**")
        st.write(f"  - Website Domain Match: `{app_config.WEIGHT_OFFICIAL_WEBSITE}`")
        st.write(f"  - Title Similarity Match: `{app_config.WEIGHT_TITLE_SIMILARITY}`")
        st.write(f"  - Venue Exact Match: `{app_config.WEIGHT_VENUE_MATCH}`")
        st.write(f"  - Date Match: `{app_config.WEIGHT_DATE_EXACT}`")
        st.write(f"  - Contact Overlap Match: `{app_config.WEIGHT_CONTACT_OVERLAP}`")

    session.close()

# Page 2: Matches to Review
elif page == "Matches to Review":
    st.header("🔍 Unresolved Matches Queue")
    session = get_working_session()

    candidates = session.query(MatchCandidate).filter_by(decision="pending_review").order_by(MatchCandidate.total_score.desc()).all()

    if not candidates:
        st.success("🎉 Excellent! All scraped events are clean and resolved.")
        st.balloons()
    else:
        st.warning(f"There are {len(candidates)} matches waiting for your verification.")

        # Select candidate
        cand_options = {f"Review Group #{c.id} (Match Confidence: {c.total_score:.2f}%)": c.id for c in candidates}
        selected_cand_label = st.selectbox("Select candidate pair to review:", list(cand_options.keys()))
        selected_id = cand_options[selected_cand_label]

        cand = session.query(MatchCandidate).filter_by(id=selected_id).first()
        raw_event = session.query(RawEvent).filter_by(id=cand.raw_event_id).first()
        canonical_event = session.query(Event).filter_by(id=cand.candidate_event_id).first()

        # Score breakdown
        st.subheader("📊 Match Similarity Breakdown")
        breakdown_cols = st.columns(len(cand.score_breakdown))
        for idx, (signal, score) in enumerate(cand.score_breakdown.items()):
            breakdown_cols[idx].metric(signal.replace("_", " ").title(), f"{score:.1f} pts")

        st.write("---")

        # Side-by-side comparison
        col_raw, col_canonical = st.columns(2)

        with col_raw:
            st.markdown("### 📥 Incoming Scraped Event")
            st.write(f"**Title:** {raw_event.parsed_title}")
            st.write(f"**Date:** {raw_event.parsed_date_start.strftime('%Y-%m-%d') if raw_event.parsed_date_start else 'N/A'}")
            st.write(f"**Venue:** {raw_event.parsed_venue_name}")
            st.write(f"**Website:** {raw_event.parsed_official_website}")
            st.write(f"**Source Link:** [Link]({raw_event.source_url})")
            with st.expander("Show Scraped Raw Details"):
                st.json(raw_event.raw_payload)

        with col_canonical:
            st.markdown("### 🏆 Existing Clean Event")
            st.write(f"**Title:** {canonical_event.title}")
            st.write(f"**Date:** {canonical_event.date_start.strftime('%Y-%m-%d') if canonical_event.date_start else 'N/A'}")

            # Resolve venue name
            v_name = "Unknown Venue"
            if canonical_event.canonical_venue_id:
                v_obj = session.query(Venue).filter_by(id=canonical_event.canonical_venue_id).first()
                if v_obj:
                    v_name = v_obj.name
            st.write(f"**Venue:** {v_name}")
            st.write(f"**Website:** {canonical_event.official_website}")
            st.write(f"**Description:** {canonical_event.description}")

        st.write("---")

        # Actions
        st.subheader("🛠️ Choose Resolution Action")
        act_col1, act_col2, act_col3 = st.columns(3)

        with act_col1:
            if st.button("✅ Merge (They are the same)", use_container_width=True):
                # Approve candidate
                cand.decision = "approved_by_human"
                raw_event.match_status = "manually_merged"
                raw_event.matched_event_id = canonical_event.id

                # Add provenance link
                prov = EventSource(event_id=canonical_event.id, raw_event_id=raw_event.id, role="supporting")
                session.add(prov)

                # Update clean event timestamp
                canonical_event.updated_at = datetime.utcnow()
                session.commit()
                st.success("Successfully merged events!")
                st.rerun()

        with act_col2:
            if st.button("❌ Reject (They are different)", use_container_width=True):
                # Reject candidate
                cand.decision = "rejected"

                # Promote raw event to its own canonical event
                promote_to_new_canonical_event(session, raw_event)
                session.commit()
                st.success("Rejected match! Raw event promoted as a new distinct event.")
                st.rerun()

        with act_col3:
            with st.popover("📝 Choose Custom Fields to Keep", use_container_width=True):
                st.markdown("### Choose values to keep for each field:")
                winner_title = st.radio("Winner Title:", [canonical_event.title, raw_event.parsed_title])
                winner_website = st.radio("Winner Website:", [canonical_event.official_website, raw_event.parsed_official_website])
                winner_desc = st.text_area("Winner Description:", canonical_event.description or raw_event.raw_payload.get("description", ""))

                if st.button("Confirm Customized Merge"):
                    # Apply winners
                    canonical_event.title = winner_title
                    canonical_event.official_website = winner_website
                    canonical_event.description = winner_desc
                    canonical_event.updated_at = datetime.utcnow()

                    # Approve candidate
                    cand.decision = "approved_by_human"
                    raw_event.match_status = "manually_merged"
                    raw_event.matched_event_id = canonical_event.id

                    # Add provenance
                    prov = EventSource(event_id=canonical_event.id, raw_event_id=raw_event.id, role="supporting")
                    session.add(prov)

                    session.commit()
                    st.success("Successfully completed customized merge!")
                    st.rerun()

    session.close()

# Page 3: Clean Events Browser
elif page == "Clean Events Browser":
    st.header("📅 Clean Events Browser")
    session = get_working_session()

    search_q = st.text_input("🔍 Search events by title:")
    query = session.query(Event).filter(Event.is_deleted == False)
    if search_q:
        query = query.filter(Event.title.ilike(f"%{search_q}%"))

    events = query.all()

    if not events:
        st.write("No clean events found.")
    else:
        # Create option dict
        event_options = {f"{e.title} ({e.date_start.strftime('%Y-%m-%d')})": e.id for e in events}
        selected_event_label = st.selectbox("Select event to manage:", list(event_options.keys()))
        selected_event_id = event_options[selected_event_label]

        evt = session.query(Event).filter_by(id=selected_event_id).first()

        col_details, col_actions = st.columns([2, 1])

        with col_details:
            st.subheader("📋 Event Details")
            st.write(f"**ID:** {evt.id}")
            st.write(f"**Title:** {evt.title}")
            st.write(f"**Date Start:** {evt.date_start.strftime('%Y-%m-%d')}")
            st.write(f"**Date End:** {evt.date_end.strftime('%Y-%m-%d')}")
            st.write(f"**Website:** {evt.official_website}")
            st.write(f"**Description:** {evt.description}")

            # Resolve venue
            v_name = "None"
            if evt.canonical_venue_id:
                v_obj = session.query(Venue).filter_by(id=evt.canonical_venue_id).first()
                if v_obj:
                    v_name = v_obj.name
            st.write(f"**Venue:** {v_name}")

            st.write("---")

            # Provenance
            st.markdown("#### 🔗 Scraped Sources (History)")
            sources_fed = session.query(RawEvent).join(EventSource, RawEvent.id == EventSource.raw_event_id).filter(EventSource.event_id == evt.id).all()
            for r in sources_fed:
                st.write(f"- `{r.match_status}`: [{r.parsed_title}]({r.source_url}) first seen on {r.first_seen_at.strftime('%Y-%m-%d')}")

        with col_actions:
            st.subheader("🛠️ Event Controls")

            # Direct edit
            with st.popover("✏[] Directly Edit Fields", use_container_width=True):
                new_title = st.text_input("Title:", evt.title)
                new_desc = st.text_area("Description:", evt.description)
                new_website = st.text_input("Website:", evt.official_website or "")

                if st.button("Save Direct Edits"):
                    evt.title = new_title
                    evt.description = new_desc
                    evt.official_website = new_website if new_website else None
                    evt.updated_at = datetime.utcnow()
                    session.commit()
                    st.success("Direct edits saved successfully!")
                    st.rerun()

            # Soft Delete
            if st.button("🗑️ Delete Event", use_container_width=True, type="primary"):
                evt.is_deleted = True
                evt.updated_at = datetime.utcnow()
                session.commit()
                st.success("Event soft-deleted successfully.")
                st.rerun()

            # Manual Merge
            other_events = session.query(Event).filter(Event.id != evt.id, Event.is_deleted == False).all()
            if other_events:
                with st.popover("🤝 Combine with Another Event", use_container_width=True):
                    other_options = {f"{e.title} (ID: {e.id})": e.id for e in other_events}
                    target_id = st.selectbox("Select event to merge into this one:", list(other_options.keys()))
                    target_evt_id = other_options[target_id]

                    if st.button("Execute Merge"):
                        target_evt = session.query(Event).filter_by(id=target_evt_id).first()

                        # Point all raw events pointing to target to this event instead
                        sources_to_move = session.query(EventSource).filter_by(event_id=target_evt_id).all()
                        for s in sources_to_move:
                            s.event_id = evt.id

                        # Point match candidates too
                        candidates_to_move = session.query(MatchCandidate).filter_by(candidate_event_id=target_evt_id).all()
                        for c in candidates_to_move:
                            c.candidate_event_id = evt.id

                        # Mark target event as deleted (merged away)
                        target_evt.is_deleted = True
                        evt.updated_at = datetime.utcnow()
                        session.commit()
                        st.success("Manual merge successful!")
                        st.rerun()

            # Split primary/secondary
            sources_to_split = session.query(EventSource).filter_by(event_id=evt.id).all()
            if len(sources_to_split) > 1:
                with st.popover("💔 Split (Undo Incorrect Merge)", use_container_width=True):
                    st.write("Select a raw source to split off into its own event:")
                    split_options = {}
                    for s in sources_to_split:
                        r_evt = session.query(RawEvent).filter_by(id=s.raw_event_id).first()
                        if r_evt:
                            split_options[f"{r_evt.parsed_title} ({r_evt.source_url})"] = s.id

                    selected_split_s_id = st.selectbox("Select source to split off:", list(split_options.keys()))
                    split_event_source_id = split_options[selected_split_s_id]

                    if st.button("Execute Split Now"):
                        # Remove the EventSource link
                        es_to_remove = session.query(EventSource).filter_by(id=split_event_source_id).first()
                        raw_evt_id_to_promote = es_to_remove.raw_event_id
                        session.delete(es_to_remove)
                        session.commit()

                        # Promote the split raw event to a new clean event
                        raw_evt_to_promote = session.query(RawEvent).filter_by(id=raw_evt_id_to_promote).first()
                        raw_evt_to_promote.match_status = "pending" # Reset status so it creates clean event
                        promote_to_new_canonical_event(session, raw_evt_to_promote)

                        session.commit()
                        st.success("Successfully split the events!")
                        st.rerun()

    session.close()

# Page 4: Clean Venues Browser
elif page == "Clean Venues Browser":
    st.header("📍 Clean Venues Browser")
    session = get_working_session()

    search_q = st.text_input("🔍 Search venues by name:")
    query = session.query(Venue).filter(Venue.is_deleted == False)
    if search_q:
        query = query.filter(Venue.name.ilike(f"%{search_q}%"))

    venues = query.all()

    if not venues:
        st.write("No clean venues found.")
    else:
        venue_options = {f"{v.name} ({v.address or 'No Address'})": v.id for v in venues}
        selected_venue_label = st.selectbox("Select venue to manage:", list(venue_options.keys()))
        selected_venue_id = venue_options[selected_venue_label]

        v = session.query(Venue).filter_by(id=selected_venue_id).first()

        col_v_details, col_v_actions = st.columns([2, 1])

        with col_v_details:
            st.subheader("📋 Venue Details")
            st.write(f"**Venue ID:** {v.id}")
            st.write(f"**Name:** {v.name}")
            st.write(f"**Address:** {v.address}")
            st.write(f"**Coordinates:** Latitude {v.lat}, Longitude {v.lng}")
            st.write(f"**Contact Info:** {v.contact_info}")

            st.write("---")

            # Linked Events
            st.markdown("#### 📅 Events Hosted here")
            hosted_events = session.query(Event).filter_by(canonical_venue_id=v.id, is_deleted=False).all()
            if hosted_events:
                for h in hosted_events:
                    st.write(f"- ID {h.id}: {h.title} ({h.date_start.strftime('%Y-%m-%d')})")
            else:
                st.write("No active events currently hosted at this venue.")

            st.write("---")

            # Aliases
            st.markdown("#### 🏷️ Venue Aliases")
            aliases = session.query(VenueAlias).filter_by(venue_id=v.id).all()
            if aliases:
                for a in aliases:
                    st.write(f"- Alias ID {a.id}: `{a.raw_text}`")
            else:
                st.write("No aliases mapped to this venue.")

        with col_v_actions:
            st.subheader("🛠️ Venue Controls")

            # Edit Venue Info
            with st.popover("✏️ Edit Venue Info", use_container_width=True):
                new_v_name = st.text_input("Name:", v.name)
                new_v_addr = st.text_input("Address:", v.address or "")
                new_v_lat = st.number_input("Latitude:", value=v.lat or 0.0)
                new_v_lng = st.number_input("Longitude:", value=v.lng or 0.0)
                new_v_contact = st.text_input("Contact Info:", v.contact_info or "")

                if st.button("Save Venue Edits"):
                    v.name = new_v_name
                    v.address = new_v_addr if new_v_addr else None
                    v.lat = new_v_lat if new_v_lat != 0.0 else None
                    v.lng = new_v_lng if new_v_lng != 0.0 else None
                    v.contact_info = new_v_contact if new_v_contact else None
                    v.updated_at = datetime.utcnow()
                    session.commit()
                    st.success("Venue info updated successfully!")
                    st.rerun()

            # Add Alias
            with st.popover("🏷️ Add Manual Alias String", use_container_width=True):
                alias_text = st.text_input("Alias String (e.g. 'Trade Center Chennai'):")
                if st.button("Create Alias String"):
                    if alias_text:
                        norm_alias = normalize_text(alias_text)
                        # Check duplication
                        dup = session.query(VenueAlias).filter_by(raw_text=norm_alias).first()
                        if dup:
                            st.error(f"Alias '{norm_alias}' already points to venue ID {dup.venue_id}!")
                        else:
                            new_a = VenueAlias(raw_text=norm_alias, venue_id=v.id, source_id=1)
                            session.add(new_a)
                            session.commit()
                            st.success(f"Added alias '{norm_alias}'!")
                            st.rerun()

            # Merge venues
            other_venues = session.query(Venue).filter(Venue.id != v.id, Venue.is_deleted == False).all()
            if other_venues:
                with st.popover("🤝 Combine Venues", use_container_width=True):
                    ov_options = {f"{ov.name} (ID: {ov.id})": ov.id for ov in other_venues}
                    ov_selected_id = st.selectbox("Select venue to merge into this one:", list(ov_options.keys()))
                    ov_id = ov_options[ov_selected_id]

                    if st.button("Execute Venue Combine"):
                        target_v = session.query(Venue).filter_by(id=ov_id).first()

                        # Point events hosted at target to this venue
                        events_to_move = session.query(Event).filter_by(canonical_venue_id=ov_id).all()
                        for ev in events_to_move:
                            ev.canonical_venue_id = v.id

                        # Move aliases
                        aliases_to_move = session.query(VenueAlias).filter_by(venue_id=ov_id).all()
                        for al in aliases_to_move:
                            al.venue_id = v.id

                        # Mark target as deleted
                        target_v.is_deleted = True
                        v.updated_at = datetime.utcnow()
                        session.commit()
                        st.success("Venues combined successfully!")
                        st.rerun()

    session.close()

# Page 5: Publish to Registry DB
elif page == "Publish to Registry DB":
    st.header("📤 Publish to Registry DB")

    session = get_working_session()

    # Check pending vs clean
    total_venues = session.query(Venue).count()
    total_events = session.query(Event).count()

    unexported_venues = session.query(Venue).filter(
        or_(
            Venue.exported_to_registry_at == None,
            Venue.updated_at > Venue.exported_to_registry_at
        )
    ).count()

    unexported_events = session.query(Event).filter(
        or_(
            Event.exported_to_registry_at == None,
            Event.updated_at > Event.exported_to_registry_at
        )
    ).count()

    col_v, col_e = st.columns(2)
    with col_v:
        st.metric("Total Clean Venues", total_venues)
        st.metric("Pending Venue Exports", unexported_venues)

    with col_e:
        st.metric("Total Clean Events", total_events)
        st.metric("Pending Event Exports", unexported_events)

    st.write("---")

    # Trigger export
    if st.button("🚀 Publish Clean Records Now", use_container_width=True):
        with st.spinner("Publishing clean records..."):
            v_cnt, e_cnt = run_export_job()
            st.success(f"Successfully published {v_cnt} venues and {e_cnt} events to the Registry DB!")
            st.rerun()

    # View Registry DB logs
    st.write("---")
    st.subheader("📚 View Public Registry Status")
    try:
        reg_session = get_registry_session()
        reg_events = reg_session.query(RegistryEvent).all()
        reg_venues = reg_session.query(RegistryVenue).all()

        st.write(f"- **Registry Venues Count:** {len(reg_venues)}")
        st.write(f"- **Registry Events Count:** {len(reg_events)}")

        if reg_events:
            with st.expander("Show Registry Events"):
                reg_data = []
                for re in reg_events:
                    reg_data.append({
                        "ID": re.id,
                        "Title": re.title,
                        "Date Start": re.date_start.strftime("%Y-%m-%d"),
                        "Official Website": re.official_website,
                        "Working DB Event ID": re.source_system_event_id
                    })
                st.table(reg_data)
        reg_session.close()
    except Exception as reg_err:
        st.error(f"Could not load registry records: {reg_err}")

    session.close()
