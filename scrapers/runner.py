from datetime import datetime
from database.database import get_working_session
from database.models import Source, RawEvent, RawVenue, ScrapeRun, Event, Venue
from scrapers.registry import get_scraper_class
import app_config

def seed_sources_if_empty(session):
    """
    Seeds the sources table with default sources if empty.
    """
    if session.query(Source).count() == 0:
        sources = [
            Source(id=1, name="10times", base_url="https://10times.com", consecutive_seen_threshold=app_config.DEFAULT_CONSECUTIVE_SEEN_THRESHOLD),
            Source(id=2, name="EventsEye", base_url="https://www.eventseye.com", consecutive_seen_threshold=app_config.DEFAULT_CONSECUTIVE_SEEN_THRESHOLD),
            Source(id=3, name="TradeIndia", base_url="https://www.tradeindia.com", consecutive_seen_threshold=app_config.DEFAULT_CONSECUTIVE_SEEN_THRESHOLD)
        ]
        session.add_all(sources)
        session.commit()
        print("Seeded 3 default sources.")

def run_scraper_for_source(source_id: int, custom_html: str = None) -> int:
    """
    Executes scraping for the specified source_id.
    Includes the early-stop logic and logs the execution in scrape_runs.
    """
    session = get_working_session()
    seed_sources_if_empty(session)

    source = session.query(Source).filter_by(id=source_id).first()
    if not source:
        session.close()
        raise ValueError(f"Source with id {source_id} not found.")

    # Start a scrape run
    run = ScrapeRun(
        source_id=source.id,
        started_at=datetime.utcnow(),
        status="running"
    )
    session.add(run)
    session.commit()
    session.refresh(run)

    events_found = 0
    events_new = 0
    events_already_known = 0
    stopped_early = False

    try:
        # Instantiate scraper
        scraper_cls = get_scraper_class(source_id)
        scraper = scraper_cls()

        # Scrape listing
        print(f"Running scraper {scraper_cls.__name__} for source {source.name}...")
        listings = scraper.scrape_listing(html=custom_html)

        rolling_known_counter = 0
        threshold = source.consecutive_seen_threshold or app_config.DEFAULT_CONSECUTIVE_SEEN_THRESHOLD

        for idx, item in enumerate(listings):
            events_found += 1

            source_event_id = item.get("source_event_id")
            source_url = item.get("source_url")

            # Check if already exists in raw_events
            existing_raw = None
            if source_event_id:
                existing_raw = session.query(RawEvent).filter_by(
                    source_id=source.id,
                    source_event_id=source_event_id
                ).first()
            else:
                existing_raw = session.query(RawEvent).filter_by(
                    source_id=source.id,
                    source_url=source_url
                ).first()

            is_new = existing_raw is None

            if not is_new:
                # Increment rolling counter
                rolling_known_counter += 1
                events_already_known += 1
                print(f"Rolling known counter incremented: {rolling_known_counter}/{threshold} for {source_url}")
            else:
                # Reset rolling counter for a genuinely new event
                rolling_known_counter = 0
                events_new += 1
                print(f"Genuinely new event found! Counter reset to 0: {source_url}")

            # If rolling counter reaches threshold, we stop paginating/iterating
            if rolling_known_counter >= threshold:
                stopped_early = True
                print(f"Early stop triggered! {rolling_known_counter} consecutive already-known events seen.")
                break

            # Determine if we should perform detail and venue scraping
            # (Always do it if new, or if existing raw details look incomplete/stale)
            needs_enrichment = is_new or (existing_raw and (not existing_raw.parsed_official_website or not existing_raw.parsed_contact))

            detail_payload = {}
            venue_payload = {}
            detail_data = {}

            if needs_enrichment:
                try:
                    print(f"Enriching event: {source_url}")
                    detail_data = scraper.scrape_detail(source_url)
                    detail_payload = detail_data.get("raw_payload", {})

                    venue_name = item.get("parsed_venue_name")
                    if venue_name:
                        print(f"Scraping venue details for: {venue_name}")
                        venue_data = scraper.scrape_venue(venue_name)
                        venue_payload = venue_data.get("raw_payload", {})

                        # Store in raw_venues if not already there
                        raw_venue = session.query(RawVenue).filter_by(
                            source_id=source.id,
                            source_url=source_url # Map venue to the source url/event
                        ).first()

                        if not raw_venue:
                            raw_venue = RawVenue(
                                source_id=source.id,
                                source_url=source_url,
                                raw_payload=venue_payload,
                                parsed_name=venue_data.get("parsed_name", venue_name),
                                parsed_address=venue_data.get("parsed_address"),
                                parsed_lat=venue_data.get("parsed_lat"),
                                parsed_lng=venue_data.get("parsed_lng"),
                                parsed_contact=venue_data.get("parsed_contact"),
                                match_status="pending"
                            )
                            session.add(raw_venue)
                            session.commit()
                except Exception as enrich_err:
                    print(f"Error enriching item: {enrich_err}")

            # Upsert RawEvent
            merged_raw_payload = {**item.get("raw_payload", {}), **detail_payload, **venue_payload}

            if not is_new:
                existing_raw.last_seen_at = datetime.utcnow()
                existing_raw.raw_payload = merged_raw_payload
                existing_raw.scrape_run_id = run.id
                # Only update normalized fields if they were missing and we actually enriched
                if detail_data:
                    if not existing_raw.parsed_official_website:
                        existing_raw.parsed_official_website = item.get("parsed_official_website") or detail_data.get("parsed_official_website")
                    if not existing_raw.parsed_contact:
                        existing_raw.parsed_contact = item.get("parsed_contact") or detail_data.get("parsed_contact")
                    if not existing_raw.parsed_audience:
                        existing_raw.parsed_audience = detail_data.get("parsed_audience")
                    if not existing_raw.parsed_cycle:
                        existing_raw.parsed_cycle = detail_data.get("parsed_cycle")
                    if not existing_raw.parsed_related_industries:
                        existing_raw.parsed_related_industries = detail_data.get("parsed_related_industries")
                    if not existing_raw.parsed_organizers:
                        existing_raw.parsed_organizers = detail_data.get("parsed_organizers")
                    if not existing_raw.parsed_logo_url:
                        existing_raw.parsed_logo_url = detail_data.get("parsed_logo_url")
            else:
                raw_evt = RawEvent(
                    source_id=source.id,
                    source_event_id=source_event_id,
                    source_url=source_url,
                    phase="listing" if not detail_payload else "detail",
                    raw_payload=merged_raw_payload,
                    parsed_title=item.get("parsed_title"),
                    parsed_date_start=item.get("parsed_date_start"),
                    parsed_date_end=item.get("parsed_date_end"),
                    parsed_venue_name=item.get("parsed_venue_name"),
                    parsed_venue_address=item.get("parsed_venue_address"),
                    parsed_official_website=item.get("parsed_official_website") or detail_data.get("parsed_official_website"),
                    parsed_contact=item.get("parsed_contact") or detail_data.get("parsed_contact"),
                    parsed_audience=detail_data.get("parsed_audience"),
                    parsed_cycle=detail_data.get("parsed_cycle"),
                    parsed_related_industries=detail_data.get("parsed_related_industries"),
                    parsed_organizers=detail_data.get("parsed_organizers"),
                    parsed_logo_url=detail_data.get("parsed_logo_url"),
                    first_seen_at=datetime.utcnow(),
                    last_seen_at=datetime.utcnow(),
                    scrape_run_id=run.id,
                    match_status="pending"
                )
                session.add(raw_evt)

            session.commit()

        # Update run stats
        run.status = "completed"
        run.finished_at = datetime.utcnow()
        run.events_found = events_found
        run.events_new = events_new
        run.events_already_known = events_already_known
        run.stopped_early = stopped_early

        # Update source last run fields
        source.last_run_at = datetime.utcnow()
        if events_new > 0:
            source.last_new_event_found_at = datetime.utcnow()

        session.commit()
        print(f"ScrapeRun {run.id} completed successfully. Found: {events_found}, New: {events_new}, Known: {events_already_known}, Stopped early: {stopped_early}")

    except Exception as run_err:
        session.rollback()
        run.status = "failed"
        run.finished_at = datetime.utcnow()
        run.error_log = str(run_err)
        session.commit()
        print(f"ScrapeRun {run.id} failed: {run_err}")
    finally:
        session.close()

    return run.id
