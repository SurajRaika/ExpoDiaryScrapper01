import sys
from database.database import create_tables, insert_event, get_events
from scrapers.tentimes import scrape as scrape_tentimes
from scrapers.eventseye import scrape as scrape_eventseye
from scrapers.tradeindia import scrape as scrape_tradeindia
from detector.hash_detector import generate_hash

def main():
    print("================================================")
    print("Starting Global Expo Event Scraper Project - V1.0")
    print("================================================")

    # Initialize DB schema
    create_tables()

    # Define scrapers to run
    scrapers = {
        "10Times": scrape_tentimes,
        "EventsEye": scrape_eventseye,
        "TradeIndia": scrape_tradeindia
    }

    all_scraped_events = []

    # Execute all scrapers
    for name, scrape_func in scrapers.items():
        print(f"\n--- Running Scraper: {name} ---")
        try:
            events = scrape_func()
            if isinstance(events, dict):
                events = [events]
            elif not isinstance(events, list):
                events = []

            print(f"-> Scraped {len(events)} events from {name}")
            all_scraped_events.extend(events)
        except Exception as e:
            print(f"Error executing scraper {name}: {e}")

    print(f"\nTotal scraped events across all sources: {len(all_scraped_events)}")

    # Retrieve existing event names to avoid duplicate insertions
    print("\n--- Saving Events to Database (with Duplicate Prevention) ---")
    try:
        existing_events = get_events()
    except Exception as e:
        print(f"Error fetching existing events: {e}")
        existing_events = []

    # Map existing events to hashes of their lowercase event names
    existing_hashes = set()
    for row in existing_events:
        if len(row) > 1 and row[1]:
            name_hash = generate_hash(row[1].strip().lower())
            existing_hashes.add(name_hash)

    inserted_count = 0
    skipped_count = 0

    for event in all_scraped_events:
        event_name = event.get("event_name", "Unknown Event").strip()
        event_hash = generate_hash(event_name.lower())

        if event_hash in existing_hashes:
            skipped_count += 1
            continue

        # Clean event dictionary
        event_data = {
            "event_name": event_name,
            "website": event.get("website", ""),
            "city": event.get("city", "N/A"),
            "country": event.get("country", "N/A"),
            "date": event.get("date", "N/A")
        }

        try:
            insert_event(event_data)
            existing_hashes.add(event_hash)
            inserted_count += 1
        except Exception as e:
            print(f"Error inserting event '{event_name}': {e}")

    print(f"-> Inserted {inserted_count} new events.")
    print(f"-> Skipped {skipped_count} duplicate events.")

    # Fetch and list final state of database
    print("\n--- All Events Current In Database ---")
    try:
        final_events = get_events()
        print(f"Total events in database: {len(final_events)}")
        for idx, row in enumerate(final_events, 1):
            # Row elements: id, event_name, website, city, country, event_date
            print(f"{idx}. {row[1]} | {row[3]}, {row[4]} | {row[5]} | {row[2]}")
    except Exception as e:
        print(f"Error listing final database content: {e}")

    print("\n================================================")
    print("Project Version 1.0 Run Finished Successfully!")
    print("================================================")

if __name__ == "__main__":
    main()
