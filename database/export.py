from datetime import datetime
from sqlalchemy import or_
from database.database import get_working_session, get_registry_session
from database.models import Event, Venue, RegistryEvent, RegistryVenue

def run_export_job():
    """
    Executes the one-way export job from working DB to registry DB.
    Idempotently upserts venues first (so event-to-venue associations can be resolved),
    then upserts events.
    On success, stamps exported_to_registry_at with the current UTC timestamp.
    """
    working_session = get_working_session()
    registry_session = get_registry_session()

    venues_exported = 0
    events_exported = 0

    try:
        now = datetime.utcnow()

        # 1. Export venues that are new or updated
        venues_to_export = working_session.query(Venue).filter(
            or_(
                Venue.exported_to_registry_at == None,
                Venue.updated_at > Venue.exported_to_registry_at
            )
        ).all()

        for working_venue in venues_to_export:
            # Check if already exists in registry
            reg_venue = registry_session.query(RegistryVenue).filter_by(
                source_system_venue_id=working_venue.id
            ).first()

            if reg_venue:
                # Update existing
                reg_venue.name = working_venue.name
                reg_venue.address = working_venue.address
                reg_venue.lat = working_venue.lat
                reg_venue.lng = working_venue.lng
                reg_venue.contact_info = working_venue.contact_info
            else:
                # Create new
                reg_venue = RegistryVenue(
                    name=working_venue.name,
                    address=working_venue.address,
                    lat=working_venue.lat,
                    lng=working_venue.lng,
                    contact_info=working_venue.contact_info,
                    source_system_venue_id=working_venue.id
                )
                registry_session.add(reg_venue)

            venues_exported += 1

        # Commit venues so they have IDs we can look up
        registry_session.commit()

        # 2. Export events that are new or updated
        events_to_export = working_session.query(Event).filter(
            or_(
                Event.exported_to_registry_at == None,
                Event.updated_at > Event.exported_to_registry_at
            )
        ).all()

        for working_event in events_to_export:
            # Resolve registry venue ID
            registry_venue_id = None
            if working_event.canonical_venue_id is not None:
                reg_venue = registry_session.query(RegistryVenue).filter_by(
                    source_system_venue_id=working_event.canonical_venue_id
                ).first()
                if reg_venue:
                    registry_venue_id = reg_venue.id

            # Check if already exists in registry
            reg_event = registry_session.query(RegistryEvent).filter_by(
                source_system_event_id=working_event.id
            ).first()

            if reg_event:
                # Update existing
                reg_event.title = working_event.title
                reg_event.description = working_event.description
                reg_event.date_start = working_event.date_start
                reg_event.date_end = working_event.date_end
                reg_event.official_website = working_event.official_website
                reg_event.venue_id = registry_venue_id
                reg_event.audience = working_event.audience
                reg_event.cycle = working_event.cycle
                reg_event.related_industries = working_event.related_industries
                reg_event.organizers = working_event.organizers
                reg_event.logo_url = working_event.logo_url
            else:
                # Create new
                reg_event = RegistryEvent(
                    title=working_event.title,
                    description=working_event.description,
                    date_start=working_event.date_start,
                    date_end=working_event.date_end,
                    official_website=working_event.official_website,
                    venue_id=registry_venue_id,
                    source_system_event_id=working_event.id,
                    audience=working_event.audience,
                    cycle=working_event.cycle,
                    related_industries=working_event.related_industries,
                    organizers=working_event.organizers,
                    logo_url=working_event.logo_url
                )
                registry_session.add(reg_event)

            events_exported += 1

        # Commit events
        registry_session.commit()

        # 3. Upon successful registry commit, stamp working DB records
        for working_venue in venues_to_export:
            working_venue.exported_to_registry_at = now

        for working_event in events_to_export:
            working_event.exported_to_registry_at = now

        working_session.commit()

        print(f"Export job complete: {venues_exported} venues and {events_exported} events exported successfully.")
        return venues_exported, events_exported

    except Exception as e:
        working_session.rollback()
        registry_session.rollback()
        print(f"Export job failed, transactions rolled back. Error: {e}")
        raise e
    finally:
        working_session.close()
        registry_session.close()
