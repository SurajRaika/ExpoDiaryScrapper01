import streamlit as st
import os
import sys
from datetime import datetime
from sqlalchemy import or_

# Add repository root to system path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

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
    "Raw Scraped Events Browser",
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

    # Statistics cards
    total_raw = session.query(RawEvent).count()
    total_clean = session.query(Event).filter_by(is_deleted=False).count()
    total_venues = session.query(Venue).filter_by(is_deleted=False).count()
    pending_reviews = session.query(MatchCandidate).filter_by(decision="pending_review").count()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Raw Scraped Records", total_raw)
    col2.metric("Clean Events", total_clean)
    col3.metric("Clean Venues", total_venues)
    col4.metric("Matches to Review", pending_reviews, delta_color="inverse")

    st.write("---")

    # Run Scrapers Section
    st.subheader("🚀 Data Fetching (Scrapers)")
    st.write("Manually start fetching new events from source websites:")

    sources = session.query(Source).all()
    source_cols = st.columns(len(sources) or 1)
    for idx, src in enumerate(sources):
        with source_cols[idx]:
            st.info(f"**{src.name}**\n\nURL: {src.base_url}")
            if st.button(f"Fetch from {src.name}", key=f"run_src_{src.id}"):
                with st.spinner(f"Fetching from {src.name}..."):
                    run_id = run_scraper_for_source(src.id)
                    st.success(f"Successfully fetched! Run ID: {run_id}")
                    st.rerun()

    # Trigger all
    if st.button("Fetch from All Sources Now", use_container_width=True):
        with st.spinner("Scraping all sources..."):
            for src in sources:
                run_scraper_for_source(src.id)
            st.success("Finished fetching from all sources!")
            st.rerun()

    st.write("---")

    # Scrape Run History
    st.subheader("🕒 Execution History Log")
    runs = session.query(ScrapeRun, Source.name).join(Source, ScrapeRun.source_id == Source.id).order_by(ScrapeRun.id.desc()).limit(10).all()
    if runs:
        history_data = []
        for run, src_name in runs:
            history_data.append({
                "Run ID": run.id,
                "Source Website": src_name,
                "Started At": run.started_at.strftime("%Y-%m-%d %H:%M:%S") if run.started_at else "",
                "Finished At": run.finished_at.strftime("%Y-%m-%d %H:%M:%S") if run.finished_at else "",
                "Status": run.status,
                "Events Found": run.events_found,
                "New Events": run.events_new,
                "Already Known": run.events_already_known,
                "Stopped Early": "Yes" if run.stopped_early else "No",
                "Errors": run.error_log or "None"
            })
        st.table(history_data)
    else:
        st.write("No run history available.")

    session.close()

# Page 2: Raw Scraped Events Browser
elif page == "Raw Scraped Events Browser":
    st.header("📥 Raw Scraped Events Browser")
    session = get_working_session()

    # Retrieve lists for filtering
    sources = session.query(Source).all()
    source_map = {src.id: src.name for src in sources}
    source_options = ["All Sources"] + [src.name for src in sources]

    status_options = ["All Statuses", "pending", "auto_merged", "needs_review", "manually_merged", "manually_rejected"]

    scrape_runs = session.query(ScrapeRun).order_by(ScrapeRun.id.desc()).all()
    run_options = ["All Runs"] + [
        f"Run #{r.id} - {source_map.get(r.source_id, f'Source ID {r.source_id}')} ({r.started_at.strftime('%Y-%m-%d %H:%M:%S') if r.started_at else 'N/A'})"
        for r in scrape_runs
    ]
    run_id_map = {}
    for r in scrape_runs:
        label = f"Run #{r.id} - {source_map.get(r.source_id, f'Source ID {r.source_id}')} ({r.started_at.strftime('%Y-%m-%d %H:%M:%S') if r.started_at else 'N/A'})"
        run_id_map[label] = r.id

    # Sidebar / Top level filters
    with st.expander("🔍 Filter Raw Events", expanded=True):
        col1, col2, col3 = st.columns(3)
        with col1:
            selected_source_name = st.selectbox("Source Website:", source_options)
            selected_status = st.selectbox("Match Status:", status_options)
        with col2:
            selected_run_label = st.selectbox("Scrape Run:", run_options)
            search_q = st.text_input("Search in Parsed Title:")
        with col3:
            date_range = st.date_input("Scrape Date Range (First Seen):", value=())

    # Build the query
    query = session.query(RawEvent)

    # Apply Source filter
    if selected_source_name != "All Sources":
        src_id = next((s.id for s in sources if s.name == selected_source_name), None)
        if src_id is not None:
            query = query.filter(RawEvent.source_id == src_id)

    # Apply Status filter
    if selected_status != "All Statuses":
        query = query.filter(RawEvent.match_status == selected_status)

    # Apply Run filter
    if selected_run_label != "All Runs":
        run_id = run_id_map.get(selected_run_label)
        if run_id is not None:
            query = query.filter(RawEvent.scrape_run_id == run_id)

    # Apply Title Search filter
    if search_q:
        query = query.filter(RawEvent.parsed_title.ilike(f"%{search_q}%"))

    # Apply Date range filter
    if len(date_range) == 2:
        import datetime as dt
        start_dt = dt.datetime.combine(date_range[0], dt.time.min)
        end_dt = dt.datetime.combine(date_range[1], dt.time.max)
        query = query.filter(RawEvent.first_seen_at >= start_dt, RawEvent.first_seen_at <= end_dt)
    elif len(date_range) == 1:
        import datetime as dt
        start_dt = dt.datetime.combine(date_range[0], dt.time.min)
        end_dt = dt.datetime.combine(date_range[0], dt.time.max)
        query = query.filter(RawEvent.first_seen_at >= start_dt, RawEvent.first_seen_at <= end_dt)

    # Execute query
    raw_events = query.order_by(RawEvent.id.desc()).all()

    st.subheader(f"📊 Events List ({len(raw_events)} results)")

    if not raw_events:
        st.info("No raw events found matching the active filters.")
    else:
        # Table view
        table_data = []
        for re in raw_events:
            table_data.append({
                "ID": re.id,
                "Source": source_map.get(re.source_id, f"ID {re.source_id}"),
                "Parsed Title": re.parsed_title or "N/A",
                "Start Date": re.parsed_date_start.strftime("%Y-%m-%d") if re.parsed_date_start else "N/A",
                "End Date": re.parsed_date_end.strftime("%Y-%m-%d") if re.parsed_date_end else "N/A",
                "Parsed Venue": re.parsed_venue_name or "N/A",
                "Match Status": re.match_status,
                "Matched Event ID": str(re.matched_event_id) if re.matched_event_id else "N/A",
                "First Seen": re.first_seen_at.strftime("%Y-%m-%d %H:%M:%S") if re.first_seen_at else "N/A"
            })
        st.dataframe(table_data, use_container_width=True)

        st.write("---")

        # Individual view
        st.subheader("🔍 Individual Raw Event Detail View")
        selected_re_id = st.selectbox(
            "Select a Raw Event to inspect in detail:",
            options=[re.id for re in raw_events],
            format_func=lambda rid: f"ID {rid} | {next((e.parsed_title for e in raw_events if e.id == rid), '')[:80]}"
        )

        re_obj = session.query(RawEvent).filter_by(id=selected_re_id).first()
        if re_obj:
            col_det1, col_det2 = st.columns(2)
            with col_det1:
                st.markdown("#### 📋 Parsed Field Information")
                st.write(f"**Parsed Title:** {re_obj.parsed_title or 'N/A'}")
                st.write(f"**Date Start:** {re_obj.parsed_date_start.strftime('%Y-%m-%d') if re_obj.parsed_date_start else 'N/A'}")
                st.write(f"**Date End:** {re_obj.parsed_date_end.strftime('%Y-%m-%d') if re_obj.parsed_date_end else 'N/A'}")
                st.write(f"**Parsed Venue Name:** {re_obj.parsed_venue_name or 'N/A'}")
                st.write(f"**Parsed Venue Address:** {re_obj.parsed_venue_address or 'N/A'}")
                st.write(f"**Parsed Official Website:** {re_obj.parsed_official_website or 'N/A'}")
                st.write(f"**Parsed Contact:** {re_obj.parsed_contact or 'N/A'}")
                st.write(f"**Source URL:** [Link]({re_obj.source_url})")

            with col_det2:
                st.markdown("#### ⚙️ Matching & Scraping Metadata")
                st.write(f"**Raw Event ID:** {re_obj.id}")
                st.write(f"**Source Website ID:** {re_obj.source_id} ({source_map.get(re_obj.source_id, 'N/A')})")
                st.write(f"**Source Event ID:** {re_obj.source_event_id or 'N/A'}")
                st.write(f"**Scraper Phase:** {re_obj.phase}")
                st.write(f"**Scrape Run ID:** {re_obj.scrape_run_id or 'N/A'}")
                st.write(f"**Match Status:** `{re_obj.match_status}`")
                st.write(f"**Matched Event ID:** {re_obj.matched_event_id or 'N/A'}")
                st.write(f"**First Seen At:** {re_obj.first_seen_at.strftime('%Y-%m-%d %H:%M:%S') if re_obj.first_seen_at else 'N/A'}")
                st.write(f"**Last Seen At:** {re_obj.last_seen_at.strftime('%Y-%m-%d %H:%M:%S') if re_obj.last_seen_at else 'N/A'}")

            st.write("---")
            st.markdown("#### 📦 Raw Payload JSON")
            st.json(re_obj.raw_payload)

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
