# Set up in-memory databases before importing database modules
import app_config
app_config.WORKING_DATABASE_URL = "sqlite:///:memory:"
app_config.REGISTRY_DATABASE_URL = "sqlite:///:memory:"

import pytest
from datetime import datetime
from database.database import get_working_session, get_registry_session, create_tables
from database.models import Event, Venue, Source, RawEvent, RawVenue, MatchCandidate, EventSource
from database.export import run_export_job
from detector.matching_engine import match_and_resolve_raw_event, normalize_text, extract_domain

@pytest.fixture(autouse=True)
def setup_db():
    # Force creation of fresh tables in-memory for each test
    create_tables()

def test_text_normalization():
    assert normalize_text("Official Global Tech Expo Presents 2027!!!") == "global tech 2027"
    assert normalize_text("") == ""
    assert normalize_text(None) == ""

def test_extract_domain():
    assert extract_domain("https://globaltechexpo.com/abc?q=1") == "globaltechexpo.com"
    assert extract_domain("http://www.cleanenergysummit.com") == "cleanenergysummit.com"
    assert extract_domain("") == ""

def test_database_export_job():
    session = get_working_session()

    # 1. Create a canonical venue and event in working DB
    venue = Venue(name="Pytest Venue", address="456 test st", created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    session.add(venue)
    session.commit()

    event = Event(
        title="Pytest Export Event",
        date_start=datetime.utcnow(),
        date_end=datetime.utcnow(),
        canonical_venue_id=venue.id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    session.add(event)
    session.commit()

    # Run the export job
    v_cnt, e_cnt = run_export_job()
    assert v_cnt > 0
    assert e_cnt > 0

    # Verify exported to registry
    reg_session = get_registry_session()
    from database.models import RegistryEvent, RegistryVenue
    reg_v = reg_session.query(RegistryVenue).filter_by(source_system_venue_id=venue.id).first()
    reg_e = reg_session.query(RegistryEvent).filter_by(source_system_event_id=event.id).first()

    assert reg_v is not None
    assert reg_e is not None
    assert reg_v.name == "Pytest Venue"
    assert reg_e.title == "Pytest Export Event"
    assert reg_e.venue_id == reg_v.id

    session.close()
    reg_session.close()

def test_matching_engine_auto_merge():
    session = get_working_session()

    # Pre-populate a canonical event
    v = Venue(name="Grand Hall", address="Paris", created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    session.add(v)
    session.commit()

    e = Event(
        title="Paris Tech Summit 2027",
        date_start=datetime(2027, 4, 5),
        date_end=datetime(2027, 4, 7),
        canonical_venue_id=v.id,
        official_website="https://paristechsummit.com",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    session.add(e)
    session.commit()
    e_id = e.id
    session.close()

    # Create a matching raw event
    session = get_working_session()
    re = RawEvent(
        source_id=2,
        source_url="https://www.eventseye.com/paris-scraped-url",
        phase="listing",
        raw_payload={"title": "Paris Tech Summit 2027"},
        parsed_title="Paris Tech Summit 2027",
        parsed_date_start=datetime(2027, 4, 5),
        parsed_venue_name="Grand Hall",
        parsed_official_website="https://paristechsummit.com",
        match_status="pending"
    )
    session.add(re)
    session.commit()
    re_id = re.id
    session.close()

    # Run match
    match_and_resolve_raw_event(re_id)

    # Verify auto-merged
    session = get_working_session()
    re_after = session.query(RawEvent).filter_by(id=re_id).first()
    assert re_after.match_status == "auto_merged"
    assert re_after.matched_event_id == e_id
    session.close()

def test_matching_engine_review_queue():
    session = get_working_session()

    # Pre-populate a canonical event
    v = Venue(name="Pragati Maidan", address="New Delhi", created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    session.add(v)
    session.commit()

    e = Event(
        title="National Tech & Trade Expo",
        date_start=datetime(2027, 5, 13),
        date_end=datetime(2027, 5, 16),
        canonical_venue_id=v.id,
        official_website="https://nationaltechexpo.com",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    session.add(e)
    session.commit()
    e_id = e.id
    session.close()

    # Create a raw event with moderate similarity (date and website match, but title is completely different)
    session = get_working_session()
    re = RawEvent(
        source_id=3,
        source_url="https://www.tradeindia.com/another-different-expo",
        phase="listing",
        raw_payload={"title": "Blue Ocean Tech Forum"},
        parsed_title="Blue Ocean Tech Forum",
        parsed_date_start=datetime(2027, 5, 13),
        parsed_venue_name="Pragati Maidan",
        parsed_official_website="https://nationaltechexpo.com",
        match_status="pending"
    )
    session.add(re)
    session.commit()
    re_id = re.id
    session.close()

    # Run match
    match_and_resolve_raw_event(re_id)

    # Verify added to review queue (needs_review)
    session = get_working_session()
    re_after = session.query(RawEvent).filter_by(id=re_id).first()
    assert re_after.match_status == "needs_review"

    # Candidate entry created
    cand = session.query(MatchCandidate).filter_by(raw_event_id=re_id).first()
    assert cand is not None
    assert cand.candidate_event_id == e_id
    assert cand.decision == "pending_review"
    session.close()
