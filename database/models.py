from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, ForeignKey, Float, JSON, Date, Table
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
import os

# Base classes for both Working and Registry DBs
WorkingBase = declarative_base()
RegistryBase = declarative_base()

class Source(WorkingBase):
    __tablename__ = 'sources'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    base_url = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    notes = Column(String, nullable=True)
    consecutive_seen_threshold = Column(Integer, default=8)
    last_run_at = Column(DateTime, nullable=True)
    last_new_event_found_at = Column(DateTime, nullable=True)

class RawEvent(WorkingBase):
    __tablename__ = 'raw_events'

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_id = Column(Integer, ForeignKey('sources.id'), nullable=False)
    source_event_id = Column(String, nullable=True)
    source_url = Column(String, nullable=False)
    phase = Column(String, nullable=False) # 'listing', 'detail', 'venue_page'
    raw_payload = Column(JSON, nullable=False)

    # Normalized fields for matching
    parsed_title = Column(String, nullable=True)
    parsed_date_start = Column(DateTime, nullable=True)
    parsed_date_end = Column(DateTime, nullable=True)
    parsed_venue_name = Column(String, nullable=True)
    parsed_venue_address = Column(String, nullable=True)
    parsed_official_website = Column(String, nullable=True)
    parsed_contact = Column(String, nullable=True)
    parsed_audience = Column(String, nullable=True)
    parsed_cycle = Column(String, nullable=True)
    parsed_related_industries = Column(String, nullable=True)
    parsed_organizers = Column(String, nullable=True)
    parsed_logo_url = Column(String, nullable=True)

    first_seen_at = Column(DateTime, default=datetime.utcnow)
    last_seen_at = Column(DateTime, default=datetime.utcnow)
    scrape_run_id = Column(Integer, ForeignKey('scrape_runs.id'), nullable=True)
    matched_event_id = Column(Integer, ForeignKey('events.id'), nullable=True)
    match_status = Column(String, default='pending') # 'pending', 'auto_merged', 'needs_review', 'manually_merged', 'manually_rejected'

class RawVenue(WorkingBase):
    __tablename__ = 'raw_venues'

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_id = Column(Integer, ForeignKey('sources.id'), nullable=False)
    source_url = Column(String, nullable=False)
    raw_payload = Column(JSON, nullable=False)

    # Normalized fields
    parsed_name = Column(String, nullable=True)
    parsed_address = Column(String, nullable=True)
    parsed_lat = Column(Float, nullable=True)
    parsed_lng = Column(Float, nullable=True)
    parsed_contact = Column(String, nullable=True)

    matched_venue_id = Column(Integer, ForeignKey('venues.id'), nullable=True)
    match_status = Column(String, default='pending') # 'pending', 'auto_merged', 'needs_review', 'manually_merged', 'manually_rejected'

class Event(WorkingBase):
    __tablename__ = 'events'

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    date_start = Column(DateTime, nullable=False)
    date_end = Column(DateTime, nullable=False)
    official_website = Column(String, nullable=True)
    canonical_venue_id = Column(Integer, ForeignKey('venues.id'), nullable=True)
    audience = Column(String, nullable=True)
    cycle = Column(String, nullable=True)
    related_industries = Column(String, nullable=True)
    organizers = Column(String, nullable=True)
    logo_url = Column(String, nullable=True)

    is_deleted = Column(Boolean, default=False) # Soft-delete support
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    exported_to_registry_at = Column(DateTime, nullable=True)

class Venue(WorkingBase):
    __tablename__ = 'venues'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    address = Column(String, nullable=True)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    contact_info = Column(String, nullable=True)

    is_deleted = Column(Boolean, default=False) # Soft-delete support
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    exported_to_registry_at = Column(DateTime, nullable=True)

class EventSource(WorkingBase):
    __tablename__ = 'event_sources'

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(Integer, ForeignKey('events.id'), nullable=False)
    raw_event_id = Column(Integer, ForeignKey('raw_events.id'), nullable=False)
    role = Column(String, default='supporting') # 'primary', 'supporting'

class VenueAlias(WorkingBase):
    __tablename__ = 'venue_aliases'

    id = Column(Integer, primary_key=True, autoincrement=True)
    raw_text = Column(String, nullable=False)
    venue_id = Column(Integer, ForeignKey('venues.id'), nullable=False)
    source_id = Column(Integer, ForeignKey('sources.id'), nullable=False)

class MatchCandidate(WorkingBase):
    __tablename__ = 'match_candidates'

    id = Column(Integer, primary_key=True, autoincrement=True)
    raw_event_id = Column(Integer, ForeignKey('raw_events.id'), nullable=False)
    candidate_event_id = Column(Integer, ForeignKey('events.id'), nullable=False)
    total_score = Column(Float, nullable=False)
    score_breakdown = Column(JSON, nullable=False)
    decision = Column(String, default='pending_review') # 'auto_merged', 'pending_review', 'rejected', 'approved_by_human'
    reviewed_by = Column(String, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

class ScrapeRun(WorkingBase):
    __tablename__ = 'scrape_runs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_id = Column(Integer, ForeignKey('sources.id'), nullable=False)
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String, default='running') # 'running', 'completed', 'failed'
    events_found = Column(Integer, default=0)
    events_new = Column(Integer, default=0)
    events_already_known = Column(Integer, default=0)
    stopped_early = Column(Boolean, default=False)
    error_log = Column(String, nullable=True)


# ------------------ REGISTRY DB MODELS ------------------

class RegistryEvent(RegistryBase):
    __tablename__ = 'events'

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    date_start = Column(DateTime, nullable=False)
    date_end = Column(DateTime, nullable=False)
    official_website = Column(String, nullable=True)
    venue_id = Column(Integer, nullable=True) # refers to registry venue id
    source_system_event_id = Column(Integer, nullable=False, unique=True)
    audience = Column(String, nullable=True)
    cycle = Column(String, nullable=True)
    related_industries = Column(String, nullable=True)
    organizers = Column(String, nullable=True)
    logo_url = Column(String, nullable=True)

class RegistryVenue(RegistryBase):
    __tablename__ = 'venues'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    address = Column(String, nullable=True)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    contact_info = Column(String, nullable=True)
    source_system_venue_id = Column(Integer, nullable=False, unique=True)
