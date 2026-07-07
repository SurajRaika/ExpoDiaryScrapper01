from database.database import *

from scrapers.tentimes import scrape

from detector.hash_detector import generate_hash

print("Starting Project")

create_tables()

event = scrape()

insert_event(event)

events = get_events()

print()

print(events)

hash_value = generate_hash(event["event_name"])

print()

print("Hash :",hash_value)

print()

print("Finished")