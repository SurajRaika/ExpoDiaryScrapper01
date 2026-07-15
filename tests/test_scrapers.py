import pytest
from scrapers.tentimes import scrape as scrape_tentimes
from scrapers.eventseye import scrape as scrape_eventseye
from scrapers.tradeindia import scrape as scrape_tradeindia

def verify_events_structure(events):
    assert isinstance(events, list)
    assert len(events) > 0
    for event in events:
        assert isinstance(event, dict)
        assert "event_name" in event
        assert "website" in event
        assert "city" in event
        assert "country" in event
        assert "date" in event
        assert len(event["event_name"].strip()) > 0

def test_tentimes_scraper():
    events = scrape_tentimes()
    verify_events_structure(events)

def test_eventseye_scraper():
    events = scrape_eventseye()
    verify_events_structure(events)

def test_tradeindia_scraper():
    events = scrape_tradeindia()
    verify_events_structure(events)
