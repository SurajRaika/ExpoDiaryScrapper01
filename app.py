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

st.set_page_config(page_title="Event Scraper System Control Room", layout="wide")
st.title("🛡️ Event Scraper System — Control Room")

# Initialize database tables
create_tables()

# Sidebar Navigation
st.sidebar.header("Navigation")
page = st.sidebar.radio("Go to:", ["Dashboard", "Review Queue", "Events Browser", "Venues Browser", "Export Status"])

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
    col1.metric("Total Raw Scrapes", total_raw)
    col2.metric("Canonical Events", total_clean)
    col3.metric("Canonical Venues", total_venues)
    col4.metric("Pending Match Reviews", pending_reviews, delta_color="inverse")

    st.write("---")

    # Run Scrapers Section
    st.subheader("🚀 Scraper Orchestration")
    st.write("Manually trigger a run for any of the registered web sources:")

    sources = session.query(Source).all()
    source_cols = st.columns(len(sources) or 1)
    for idx, src in enumerate(sources):
        with source_cols[idx]:
            st.info(f"**{src.name}**\n\nBase URL: {src.base_url}")
            if st.button(f"Run {src.name} Scraper", key=f"run_src_{src.id}"):
                with st.spinner(f"Running scraper for {src.name}..."):
                    run_id = run_scraper_for_source(src.id)
                    st.success(f"Scraper Run {run_id} finished!")
                    st.rerun()

    # Trigger all
    if st.button("Run All Scrapers", use_container_width=True):
        with st.spinner("Scraping all sources..."):
            for src in sources:
                run_scraper_for_source(src.id)
            st.success("All scrapers finished!")
            st.rerun()

    st.write("---")

    # Scrape Run History
    st.subheader("🕒 Scrape Run History")
    runs = session.query(ScrapeRun, Source.name).join(Source, ScrapeRun.source_id == Source.id).order_by(ScrapeRun.id.desc()).limit(10).all()
    if runs:
        history_data = []
        for run, src_name in runs:
            history_data.append({
                "Run ID": run.id,
                "Source": src_name,
                "Started At": run.started_at.strftime("%Y-%m-%d %H:%M:%S") if run.started_at else "",
                "Finished At": run.finished_at.strftime("%Y-%m-%d %H:%M:%S") if run.finished_at else "",
                "Status": run.status,
                "Found": run.events_found,
                "New": run.events_new,
                "Already Known": run.events_already_known,
                "Stopped Early": "Yes" if run.stopped_early else "No",
                "Error Log": run.error_log or "None"
            })
        st.table(history_data)
    else:
        st.write("No run history available.")

    session.close()

# Page 2: Review Queue
elif page == "Review Queue":
    st.header("🔍 Match Review Queue")
    session = get_working_session()

    candidates = session.query(MatchCandidate).filter_by(decision="pending_review").order_by(MatchCandidate.total_score.desc()).all()

    if not candidates:
        st.success("🎉 Excellent! The match review queue is completely empty.")
        st.balloons()
    else:
        st.warning(f"There are {len(candidates)} candidates waiting for your review. Higher scores indicate stronger similarity.")

        # Select candidate
        cand_options = {f"Candidate #{c.id} (Score: {c.total_score:.2f}%)": c.id for c in candidates}
        selected_cand_label = st.selectbox("Select match candidate to review:", list(cand_options.keys()))
        selected_id = cand_options[selected_cand_label]

        cand = session.query(MatchCandidate).filter_by(id=selected_id).first()
        raw_event = session.query(RawEvent).filter_by(id=cand.raw_event_id).first()
        canonical_event = session.query(Event).filter_by(id=cand.candidate_event_id).first()

        # Score breakdown
        st.subheader("📊 Match Score Breakdown")
        breakdown_cols = st.columns(len(cand.score_breakdown))
        for idx, (signal, score) in enumerate(cand.score_breakdown.items()):
            breakdown_cols[idx].metric(signal.replace("_", " ").title(), f"{score:.1f} pts")

        st.write("---")

        # Side-by-side comparison
        col_raw, col_canonical = st.columns(2)

        with col_raw:
            st.markdown("### 📥 Scraped (Raw) Event")
            st.write(f"**Title:** {raw_event.parsed_title}")
            st.write(f"**Date:** {raw_event.parsed_date_start.strftime('%Y-%m-%d') if raw_event.parsed_date_start else 'N/A'}")
            st.write(f"**Venue:** {raw_event.parsed_venue_name}")
            st.write(f"**Official Website:** {raw_event.parsed_official_website}")
            st.write(f"**Source URL:** [Link]({raw_event.source_url})")
            with st.expander("Show Raw Payload JSON"):
                st.json(raw_event.raw_payload)

        with col_canonical:
            st.markdown("### 🏆 Clean (Canonical) Event")
            st.write(f"**Title:** {canonical_event.title}")
            st.write(f"**Date:** {canonical_event.date_start.strftime('%Y-%m-%d') if canonical_event.date_start else 'N/A'}")

            # Resolve venue name
            v_name = "Unknown Venue"
            if canonical_event.canonical_venue_id:
                v_obj = session.query(Venue).filter_by(id=canonical_event.canonical_venue_id).first()
                if v_obj:
                    v_name = v_obj.name
            st.write(f"**Venue:** {v_name}")
            st.write(f"**Official Website:** {canonical_event.official_website}")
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
            with st.popover("📝 Edit Winner Fields before Merge", use_container_width=True):
                st.markdown("### Select which value to keep for each field:")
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

# Page 3: Events Browser
elif page == "Events Browser":
    st.header("📅 Canonical Events Browser")
    session = get_working_session()

    search_q = st.text_input("🔍 Search canonical events by title:")
    query = session.query(Event).filter(Event.is_deleted == False)
    if search_q:
        query = query.filter(Event.title.ilike(f"%{search_q}%"))

    events = query.all()

    if not events:
        st.write("No canonical events found.")
    else:
        # Create option dict
        event_options = {f"{e.title} ({e.date_start.strftime('%Y-%m-%d')})": e.id for e in events}
        selected_event_label = st.selectbox("Select clean event to inspect or manage:", list(event_options.keys()))
        selected_event_id = event_options[selected_event_label]

        evt = session.query(Event).filter_by(id=selected_event_id).first()

        col_details, col_actions = st.columns([2, 1])

        with col_details:
            st.subheader("📋 Event Details")
            st.write(f"**Canonical ID:** {evt.id}")
            st.write(f"**Title:** {evt.title}")
            st.write(f"**Date Start:** {evt.date_start.strftime('%Y-%m-%d')}")
            st.write(f"**Date End:** {evt.date_end.strftime('%Y-%m-%d')}")
            st.write(f"**Official Website:** {evt.official_website}")
            st.write(f"**Description:** {evt.description}")

            # Resolve venue
            v_name = "None"
            if evt.canonical_venue_id:
                v_obj = session.query(Venue).filter_by(id=evt.canonical_venue_id).first()
                if v_obj:
                    v_name = v_obj.name
            st.write(f"**Canonical Venue:** {v_name}")

            st.write("---")

            # Provenance
            st.markdown("#### 🔗 Scraped Source Provenance")
            sources_fed = session.query(RawEvent).join(EventSource, RawEvent.id == EventSource.raw_event_id).filter(EventSource.event_id == evt.id).all()
            for r in sources_fed:
                st.write(f"- `{r.match_status}`: [{r.parsed_title}]({r.source_url}) first seen on {r.first_seen_at.strftime('%Y-%m-%d')}")

        with col_actions:
            st.subheader("🛠️ Manage Canonical Event")

            # Direct edit
            with st.popover("✏️ Edit Fields Directly", use_container_width=True):
                new_title = st.text_input("Title:", evt.title)
                new_desc = st.text_area("Description:", evt.description)
                new_website = st.text_input("Official Website:", evt.official_website or "")

                if st.button("Save Direct Edits"):
                    evt.title = new_title
                    evt.description = new_desc
                    evt.official_website = new_website if new_website else None
                    evt.updated_at = datetime.utcnow()
                    session.commit()
                    st.success("Saved direct edits!")
                    st.rerun()

            # Soft Delete
            if st.button("🗑️ Soft Delete Event", use_container_width=True, type="primary"):
                evt.is_deleted = True
                evt.updated_at = datetime.utcnow()
                session.commit()
                st.success("Soft deleted the canonical event successfully.")
                st.rerun()

            # Manual Merge
            other_events = session.query(Event).filter(Event.id != evt.id, Event.is_deleted == False).all()
            if other_events:
                with st.popover("🤝 Merge Manually with another Event", use_container_width=True):
                    other_options = {f"{e.title} (ID: {e.id})": e.id for e in other_events}
                    target_id = st.selectbox("Select event to merge INTO this one:", list(other_options.keys()))
                    target_evt_id = other_options[target_id]

                    if st.button("Confirm Manual Merge"):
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
                        st.success("Successfully completed manual merge!")
                        st.rerun()

            # Split primary/secondary
            sources_to_split = session.query(EventSource).filter_by(event_id=evt.id).all()
            if len(sources_to_split) > 1:
                with st.popover("💔 Split (Undo Auto-Merge)", use_container_width=True):
                    st.write("Select a raw source to split off into its own distinct event:")
                    split_options = {}
                    for s in sources_to_split:
                        r_evt = session.query(RawEvent).filter_by(id=s.raw_event_id).first()
                        if r_evt:
                            split_options[f"{r_evt.parsed_title} ({r_evt.source_url})"] = s.id

                    selected_split_s_id = st.selectbox("Raw source to split off:", list(split_options.keys()))
                    split_event_source_id = split_options[selected_split_s_id]

                    if st.button("Execute Split"):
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

# Page 4: Venues Browser
elif page == "Venues Browser":
    st.header("📍 Canonical Venues Browser")
    session = get_working_session()

    search_q = st.text_input("🔍 Search canonical venues:")
    query = session.query(Venue).filter(Venue.is_deleted == False)
    if search_q:
        query = query.filter(Venue.name.ilike(f"%{search_q}%"))

    venues = query.all()

    if not venues:
        st.write("No canonical venues found.")
    else:
        venue_options = {f"{v.name} ({v.address or 'No Address'})": v.id for v in venues}
        selected_venue_label = st.selectbox("Select canonical venue to manage:", list(venue_options.keys()))
        selected_venue_id = venue_options[selected_venue_label]

        v = session.query(Venue).filter_by(id=selected_venue_id).first()

        col_v_details, col_v_actions = st.columns([2, 1])

        with col_v_details:
            st.subheader("📋 Venue Details")
            st.write(f"**Canonical Venue ID:** {v.id}")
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
            st.subheader("🛠️ Manage Canonical Venue")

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
                    st.success("Successfully updated venue!")
                    st.rerun()

            # Add Alias
            with st.popover("🏷️ Add Manual Alias", use_container_width=True):
                alias_text = st.text_input("Alias String (e.g. 'Trade Center Chennai'):")
                if st.button("Create Alias"):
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
                with st.popover("🤝 Merge Venues", use_container_width=True):
                    ov_options = {f"{ov.name} (ID: {ov.id})": ov.id for ov in other_venues}
                    ov_selected_id = st.selectbox("Select venue to merge INTO this one:", list(ov_options.keys()))
                    ov_id = ov_options[ov_selected_id]

                    if st.button("Execute Venue Merge"):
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
                        st.success("Venues merged successfully!")
                        st.rerun()

    session.close()

# Page 5: Export Status
elif page == "Export Status":
    st.header("📤 One-Way Registry Export Job")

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
    if st.button("🚀 Trigger One-Way Export Job to Registry DB", use_container_width=True):
        with st.spinner("Executing export job..."):
            v_cnt, e_cnt = run_export_job()
            st.success(f"Successfully exported {v_cnt} venues and {e_cnt} events to the Registry DB!")
            st.rerun()

    # View Registry DB logs
    st.write("---")
    st.subheader("📚 Registry DB Public Store Status")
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
