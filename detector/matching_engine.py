import re
from datetime import datetime, timedelta
from urllib.parse import urlparse
from rapidfuzz import fuzz
from sqlalchemy import or_
from database.database import get_working_session
from database.models import RawEvent, RawVenue, Event, Venue, VenueAlias, EventSource, MatchCandidate
import app_config

def extract_domain(url: str) -> str:
    """
    Extracts the registered domain name from a URL (e.g. https://globaltechexpo.com/abc -> globaltechexpo.com).
    """
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        netloc = parsed.netloc or parsed.path
        # Remove port if present
        domain = netloc.split(':')[0]
        # Remove www.
        if domain.startswith("www."):
            domain = domain[4:]
        return domain.lower()
    except Exception:
        return ""

def normalize_text(text: str) -> str:
    """
    Normalizes text for fuzzy matching:
    lowercase, strip punctuation, collapse whitespace, remove noise words.
    """
    if not text:
        return ""
    text = text.lower()
    # Strip punctuation
    text = re.sub(r'[^\w\s]', '', text)
    # Collapse whitespace
    text = re.sub(r'\s+', ' ', text).strip()

    # Remove noise words
    noise_words = {"official", "presents", "conference", "summit", "expo", "exhibition", "forum", "show"}
    words = [w for w in text.split() if w not in noise_words]
    return " ".join(words)

def compute_contact_overlap(payload1: dict, payload2: dict) -> bool:
    """
    Detects if there is any overlap in email or phone numbers between two raw payloads.
    """
    def extract_contacts(payload):
        contacts = set()
        if not payload:
            return contacts
        # Helper to recursively extract strings that look like email/phone
        def recurse(val):
            if isinstance(val, str):
                # Simple email match
                emails = re.findall(r'[\w\.-]+@[\w\.-]+\.\w+', val)
                for email in emails:
                    contacts.add(email.lower())
                # Simple phone match (digits and special chars)
                phones = re.findall(r'\+?\d[\d\s-]{7,14}\d', val)
                for phone in phones:
                    cleaned_phone = re.sub(r'[\s-]', '', phone)
                    if len(cleaned_phone) >= 8:
                        contacts.add(cleaned_phone)
            elif isinstance(val, dict):
                for k, v in val.items():
                    recurse(v)
            elif isinstance(val, list):
                for item in val:
                    recurse(item)
        recurse(payload)
        return contacts

    c1 = extract_contacts(payload1)
    c2 = extract_contacts(payload2)
    return len(c1.intersection(c2)) > 0

def find_or_create_canonical_venue(session, parsed_venue_name: str, parsed_venue_address: str = None, source_id: int = 1) -> int:
    """
    Resolves the canonical venue ID for a raw venue name.
    1. Looks up VenueAlias
    2. Looks up exact name match
    3. Looks up fuzzy name match (>=80)
    4. Creates new Venue & VenueAlias if not found
    """
    if not parsed_venue_name:
        return None

    norm_name = normalize_text(parsed_venue_name)
    if not norm_name:
        return None

    # 1. Look up VenueAlias
    alias = session.query(VenueAlias).filter_by(raw_text=norm_name).first()
    if alias:
        return alias.venue_id

    # 2. Look up exact name match in canonical Venue
    venues = session.query(Venue).all()
    for v in venues:
        if normalize_text(v.name) == norm_name:
            # Create VenueAlias for future fast lookup
            new_alias = VenueAlias(raw_text=norm_name, venue_id=v.id, source_id=source_id)
            session.add(new_alias)
            session.commit()
            return v.id

    # 3. Look up fuzzy name match (>=80)
    for v in venues:
        score = fuzz.token_set_ratio(normalize_text(v.name), norm_name)
        if score >= 80:
            # Match! Create alias
            new_alias = VenueAlias(raw_text=norm_name, venue_id=v.id, source_id=source_id)
            session.add(new_alias)
            session.commit()
            return v.id

    # 4. Create new canonical Venue and link alias
    new_venue = Venue(
        name=parsed_venue_name,
        address=parsed_venue_address,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    session.add(new_venue)
    session.commit()
    session.refresh(new_venue)

    new_alias = VenueAlias(raw_text=norm_name, venue_id=new_venue.id, source_id=source_id)
    session.add(new_alias)
    session.commit()

    return new_venue.id

def match_and_resolve_raw_event(raw_event_id: int):
    """
    Runs the multi-signal matching engine on a single RawEvent.
    Resolves to an auto-merge (existing event), review queue (match candidates),
    or creates a new distinct Event.
    """
    session = get_working_session()
    raw_event = session.query(RawEvent).filter_by(id=raw_event_id).first()
    if not raw_event:
        session.close()
        return

    # If already merged, skip
    if raw_event.match_status in ("auto_merged", "manually_merged"):
        session.close()
        return

    # 1. CANDIDATE GENERATION
    # Candidate window: date_start +/- 1 day
    date_start = raw_event.parsed_date_start
    if not date_start:
        # If no start date, we cannot confidently match, treat as new
        promote_to_new_canonical_event(session, raw_event)
        session.close()
        return

    start_window = date_start - timedelta(days=1)
    end_window = date_start + timedelta(days=1)

    potential_events = session.query(Event).filter(
        Event.date_start >= start_window,
        Event.date_start <= end_window
    ).all()

    candidates = []

    # Filter candidates based on domain or venue
    raw_domain = extract_domain(raw_event.parsed_official_website)

    # Resolve the raw event's venue id if possible (for exact venue match comparison)
    raw_venue_id = None
    if raw_event.parsed_venue_name:
        # Search aliases or venues
        norm_venue_name = normalize_text(raw_event.parsed_venue_name)
        alias = session.query(VenueAlias).filter_by(raw_text=norm_venue_name).first()
        if alias:
            raw_venue_id = alias.venue_id

    for cand in potential_events:
        # Check domain match (strong signal)
        cand_domain = extract_domain(cand.official_website)
        domain_match = (raw_domain and cand_domain and raw_domain == cand_domain)

        # Check venue match
        venue_match = False
        if raw_venue_id and cand.canonical_venue_id and raw_venue_id == cand.canonical_venue_id:
            venue_match = True
        elif raw_event.parsed_venue_name:
            # Fuzzy venue name match with canonical venue name
            cand_venue = session.query(Venue).filter_by(id=cand.canonical_venue_id).first() if cand.canonical_venue_id else None
            if cand_venue:
                fuzzy_venue_score = fuzz.token_set_ratio(normalize_text(raw_event.parsed_venue_name), normalize_text(cand_venue.name))
                if fuzzy_venue_score >= 50:
                    venue_match = True

        if domain_match or venue_match:
            candidates.append((cand, domain_match, venue_match))

    # 2. SCORING CANDIDATES
    scored_candidates = []
    for cand, domain_match, venue_match in candidates:
        score_breakdown = {}
        total_score = 0.0

        # Signal 1: Official website domain match (weight 35)
        if domain_match:
            score_breakdown["official_website"] = app_config.WEIGHT_OFFICIAL_WEBSITE
        else:
            score_breakdown["official_website"] = 0.0

        # Signal 2: Title similarity (weight 30)
        title_fuzzy = fuzz.token_set_ratio(normalize_text(raw_event.parsed_title), normalize_text(cand.title))
        score_breakdown["title_similarity"] = (title_fuzzy / 100.0) * app_config.WEIGHT_TITLE_SIMILARITY

        # Signal 3: Venue match (weight 20)
        if venue_match:
            # If exact canonical venue ID match, full points
            if raw_venue_id and cand.canonical_venue_id and raw_venue_id == cand.canonical_venue_id:
                score_breakdown["venue_match"] = app_config.WEIGHT_VENUE_MATCH
            else:
                # Fuzzy venue name similarity
                cand_venue = session.query(Venue).filter_by(id=cand.canonical_venue_id).first() if cand.canonical_venue_id else None
                if cand_venue:
                    fuzzy_venue_score = fuzz.token_set_ratio(normalize_text(raw_event.parsed_venue_name), normalize_text(cand_venue.name))
                    score_breakdown["venue_match"] = (fuzzy_venue_score / 100.0) * app_config.WEIGHT_VENUE_MATCH
                else:
                    score_breakdown["venue_match"] = 0.0
        else:
            score_breakdown["venue_match"] = 0.0

        # Signal 4: Date exact match (weight 10)
        # Same date = 10; within 1 day = 5
        date_diff = abs((raw_event.parsed_date_start - cand.date_start).days)
        if date_diff == 0:
            score_breakdown["date_match"] = app_config.WEIGHT_DATE_EXACT
        elif date_diff <= 1:
            score_breakdown["date_match"] = app_config.WEIGHT_DATE_EXACT * 0.5
        else:
            score_breakdown["date_match"] = 0.0

        # Signal 5: Contact info overlap (weight 5)
        # Scan raw payload JSONs for any shared phone/email
        overlap = compute_contact_overlap(raw_event.raw_payload, {"desc": cand.description, "website": cand.official_website})
        if overlap:
            score_breakdown["contact_overlap"] = app_config.WEIGHT_CONTACT_OVERLAP
        else:
            score_breakdown["contact_overlap"] = 0.0

        total_score = sum(score_breakdown.values())
        scored_candidates.append((cand, total_score, score_breakdown))

    # Sort candidates by score descending
    scored_candidates.sort(key=lambda x: x[1], reverse=True)

    if scored_candidates:
        highest_cand, highest_score, breakdown = scored_candidates[0]
        print(f"Matching RawEvent {raw_event.id} ({raw_event.parsed_title}) against candidates... Highest score: {highest_score}")

        if highest_score >= app_config.AUTO_MERGE_THRESHOLD:
            # A. AUTO-MERGE path
            print(f"Auto-merging RawEvent {raw_event.id} with canonical Event {highest_cand.id}")
            raw_event.match_status = "auto_merged"
            raw_event.matched_event_id = highest_cand.id

            # Create provenance link
            provenance = EventSource(
                event_id=highest_cand.id,
                raw_event_id=raw_event.id,
                role="supporting"
            )
            session.add(provenance)

            # Enrich canonical event fields if blank
            if not highest_cand.description and raw_event.raw_payload.get("description"):
                highest_cand.description = raw_event.raw_payload.get("description")
            if not highest_cand.official_website and raw_event.parsed_official_website:
                highest_cand.official_website = raw_event.parsed_official_website
            if not highest_cand.audience and raw_event.parsed_audience:
                highest_cand.audience = raw_event.parsed_audience
            if not highest_cand.cycle and raw_event.parsed_cycle:
                highest_cand.cycle = raw_event.parsed_cycle
            if not highest_cand.related_industries and raw_event.parsed_related_industries:
                highest_cand.related_industries = raw_event.parsed_related_industries
            if not highest_cand.organizers and raw_event.parsed_organizers:
                highest_cand.organizers = raw_event.parsed_organizers
            if not highest_cand.logo_url and raw_event.parsed_logo_url:
                highest_cand.logo_url = raw_event.parsed_logo_url
            highest_cand.updated_at = datetime.utcnow()
            session.commit()

        elif highest_score >= app_config.REVIEW_THRESHOLD:
            # B. PENDING REVIEW queue path
            print(f"Score {highest_score} falls in review range [{app_config.REVIEW_THRESHOLD}, {app_config.AUTO_MERGE_THRESHOLD}]. Sending to review queue.")
            raw_event.match_status = "needs_review"

            # Create a MatchCandidate
            candidate = MatchCandidate(
                raw_event_id=raw_event.id,
                candidate_event_id=highest_cand.id,
                total_score=highest_score,
                score_breakdown=breakdown,
                decision="pending_review"
            )
            session.add(candidate)
            session.commit()
        else:
            # C. Below review threshold -> promote as brand new distinct Event
            print(f"Highest score {highest_score} is below review floor {app_config.REVIEW_THRESHOLD}. Promoting as a new distinct event.")
            promote_to_new_canonical_event(session, raw_event)
    else:
        # No candidates -> promote as brand new distinct Event
        print(f"No candidates found for RawEvent {raw_event.id} ({raw_event.parsed_title}). Promoting as a new distinct event.")
        promote_to_new_canonical_event(session, raw_event)

    session.close()

def promote_to_new_canonical_event(session, raw_event: RawEvent):
    """
    Creates a new canonical Event (and Venue) from a RawEvent.
    """
    # 1. Resolve or create canonical venue
    venue_id = find_or_create_canonical_venue(
        session,
        parsed_venue_name=raw_event.parsed_venue_name,
        parsed_venue_address=raw_event.parsed_venue_address,
        source_id=raw_event.source_id
    )

    # 2. Create canonical event
    new_event = Event(
        title=raw_event.parsed_title,
        description=raw_event.raw_payload.get("description") or f"Scraped from {raw_event.source_url}",
        date_start=raw_event.parsed_date_start,
        date_end=raw_event.parsed_date_end or raw_event.parsed_date_start,
        official_website=raw_event.parsed_official_website,
        canonical_venue_id=venue_id,
        audience=raw_event.parsed_audience,
        cycle=raw_event.parsed_cycle,
        related_industries=raw_event.parsed_related_industries,
        organizers=raw_event.parsed_organizers,
        logo_url=raw_event.parsed_logo_url,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    session.add(new_event)
    session.commit()
    session.refresh(new_event)

    # 3. Update raw event status
    raw_event.match_status = "auto_merged" # Brand new event is merged/promoted cleanly
    raw_event.matched_event_id = new_event.id

    # 4. Link provenance
    provenance = EventSource(
        event_id=new_event.id,
        raw_event_id=raw_event.id,
        role="primary"
    )
    session.add(provenance)
    session.commit()
    print(f"Promoted RawEvent {raw_event.id} to new canonical Event {new_event.id} with Venue {venue_id}.")

def resolve_all_pending_raw_events():
    """
    Finds all raw events with status 'pending' and processes them through the matching engine.
    """
    session = get_working_session()
    pending = session.query(RawEvent).filter_by(match_status="pending").all()
    pending_ids = [r.id for r in pending]
    session.close()

    print(f"Found {len(pending_ids)} pending RawEvents to match and resolve.")
    for re_id in pending_ids:
        match_and_resolve_raw_event(re_id)
