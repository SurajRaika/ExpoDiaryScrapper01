import os
import sqlite3
import pytest
from database.database import create_tables, insert_event, get_events, connect

@pytest.fixture(autouse=True)
def setup_sqlite_test_db(monkeypatch):
    # Force use of a temporary SQLite database for testing, so we don't mess up any other file
    test_db = "test_events.db"

    # Mock database.connect to always return connection to test_events.db
    def mock_connect():
        return sqlite3.connect(test_db)

    monkeypatch.setattr("database.database.connect", mock_connect)

    # Clean up before and after test
    if os.path.exists(test_db):
        os.remove(test_db)

    yield

    if os.path.exists(test_db):
        os.remove(test_db)

def test_database_operations():
    # 1. Create tables
    create_tables()

    # 2. Verify events is empty
    events = get_events()
    assert len(events) == 0

    # 3. Insert an event
    test_event = {
        "event_name": "Test Expo 2026",
        "website": "https://testexpo.com",
        "city": "London",
        "country": "UK",
        "date": "December 2026"
    }
    insert_event(test_event)

    # 4. Verify insertion
    events = get_events()
    assert len(events) == 1
    # Check fields (id, name, website, city, country, date)
    assert events[0][1] == "Test Expo 2026"
    assert events[0][2] == "https://testexpo.com"
    assert events[0][3] == "London"
    assert events[0][4] == "UK"
    assert events[0][5] == "December 2026"
