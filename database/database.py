from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from database.models import WorkingBase, RegistryBase, Event, Venue, Source
import app_config

# Create engines
working_engine = create_engine(app_config.WORKING_DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in app_config.WORKING_DATABASE_URL else {})
registry_engine = create_engine(app_config.REGISTRY_DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in app_config.REGISTRY_DATABASE_URL else {})

# Create sessionmakers
WorkingSession = sessionmaker(bind=working_engine)
RegistrySession = sessionmaker(bind=registry_engine)

def get_working_session():
    """Returns a new session context for the Working DB."""
    return WorkingSession()

def get_registry_session():
    """Returns a new session context for the Registry DB."""
    return RegistrySession()

def init_registry_db():
    """Initializes the Registry DB tables."""
    RegistryBase.metadata.create_all(registry_engine)

def create_tables():
    """Legacy helper or initialization wrapper."""
    # Ensure working DB tables are created (though we also use alembic migrations)
    WorkingBase.metadata.create_all(working_engine)
    init_registry_db()

    # Run auto-migrations for new columns
    from sqlalchemy import inspect, text

    raw_events_cols = {
        "parsed_audience": "VARCHAR",
        "parsed_cycle": "VARCHAR",
        "parsed_related_industries": "VARCHAR",
        "parsed_organizers": "VARCHAR",
        "parsed_logo_url": "VARCHAR"
    }

    events_cols = {
        "audience": "VARCHAR",
        "cycle": "VARCHAR",
        "related_industries": "VARCHAR",
        "organizers": "VARCHAR",
        "logo_url": "VARCHAR"
    }

    def add_columns_if_missing(engine, table_name, columns_to_add):
        inspector = inspect(engine)
        # Check if table exists first
        if table_name not in inspector.get_table_names():
            return
        existing_cols = [c['name'] for c in inspector.get_columns(table_name)]
        with engine.begin() as conn:
            for col, col_type in columns_to_add.items():
                if col not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col} {col_type}"))
                    print(f"Added column {col} to {table_name}")

    add_columns_if_missing(working_engine, "raw_events", raw_events_cols)
    add_columns_if_missing(working_engine, "events", events_cols)
    add_columns_if_missing(registry_engine, "events", events_cols)

# Legacy functions updated to use SQLAlchemy
def insert_event(event_dict):
    """Inserts an event into the working DB using the updated SQLAlchemy session."""
    from datetime import datetime
    session = get_working_session()
    try:
        # Create or find source
        source_name = event_dict.get("website", "Unknown Source")
        source = session.query(Source).filter_by(name=source_name).first()
        if not source:
            source = Source(name=source_name, base_url=event_dict.get("website", "http://example.com"))
            session.add(source)
            session.commit()
            session.refresh(source)

        # Try converting date
        try:
            date_val = datetime.strptime(str(event_dict.get("date", "2027")), "%Y")
        except ValueError:
            date_val = datetime.utcnow()

        evt = Event(
            title=event_dict["event_name"],
            description=event_dict.get("description"),
            date_start=date_val,
            date_end=date_val,
            official_website=event_dict.get("website")
        )
        session.add(evt)
        session.commit()
        print("Event Saved via SQLAlchemy")
    except Exception as e:
        session.rollback()
        print(f"Error saving event: {e}")
    finally:
        session.close()

def get_events():
    """Retrieves all events from the working DB."""
    session = get_working_session()
    try:
        events = session.query(Event).all()
        # Return tuple format matching old database.py rows for legacy main.py support if needed
        return [(e.id, e.title, e.official_website, e.date_start.year) for e in events]
    finally:
        session.close()
