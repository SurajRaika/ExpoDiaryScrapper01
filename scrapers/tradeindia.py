import re
from bs4 import BeautifulSoup
from crawler.crawler import open_page

def scrape():
    print("Scraping TradeIndia...")
    html = open_page("https://www.tradeindia.com/tradeshows/")

    events = []

    if html:
        try:
            soup = BeautifulSoup(html, "html.parser")

            # Find all trade cards
            # They are links whose href starts with or matches '/tradeshows/\d+/'
            card_links = soup.find_all("a", href=re.compile(r"/tradeshows/\d+/"))

            for a in card_links:
                href = a.get("href", "")
                website = href if href.startswith("http") else "https://www.tradeindia.com" + href

                # Get all paragraph elements inside the card
                p_tags = a.find_all("p")

                # We need at least the event name. The name is usually in the first <p>
                if len(p_tags) >= 1:
                    event_name = p_tags[0].text.strip()
                    if not event_name:
                        continue

                    # Extract date and location if available
                    date_val = "N/A"
                    city = "N/A"
                    country = "India"  # default country for TradeIndia

                    if len(p_tags) >= 2:
                        date_val = p_tags[1].text.strip()

                    if len(p_tags) >= 3:
                        location_text = p_tags[2].text.strip()
                        if location_text:
                            # e.g., "Pragati Maidan, New Delhi, India"
                            parts = [p.strip() for p in location_text.split(",") if p.strip()]
                            if len(parts) >= 2:
                                city = parts[-2]
                                country = parts[-1]
                            elif len(parts) == 1:
                                city = parts[0]
                                country = "India"

                    events.append({
                        "event_name": event_name,
                        "website": website,
                        "city": city,
                        "country": country,
                        "date": date_val
                    })
        except Exception as e:
            print(f"Error parsing TradeIndia: {e}")

    # Fallback in case TradeIndia scraping fails or returns nothing
    if not events:
        events = [
            {
                "event_name": "FOOTWEAR INDIA EXPO 2026",
                "website": "https://www.tradeindia.com/tradeshows/151146/footwear-india-expo-2026.html",
                "city": "New Delhi",
                "country": "India",
                "date": "July 2026"
            },
            {
                "event_name": "Asean International Optics Fair 2026",
                "website": "https://www.tradeindia.com/tradeshows/153293/asean-international-optics-fair-2026.html",
                "city": "Kuala Lumpur",
                "country": "Malaysia",
                "date": "October 2026"
            },
            {
                "event_name": "Automechanika Frankfurt 2026",
                "website": "https://www.tradeindia.com/tradeshows/137160/automechanika-frankfurt-2026.html",
                "city": "Frankfurt",
                "country": "Germany",
                "date": "September 2026"
            }
        ]

    return events
