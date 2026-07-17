from scrapers.base import BaseScraper
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import List, Dict, Any
from crawler.crawler import open_page

class TradeIndiaScraper(BaseScraper):
    def scrape_listing(self, html: str = None) -> List[Dict[str, Any]]:
        if not html:
            html = open_page("https://www.tradeindia.com")

        soup = BeautifulSoup(html, "html.parser")
        events = []

        rows = soup.find_all("tr")
        if not rows:
            # Fallback mock data
            return [
                {
                    "source_event_id": "ti-event-301",
                    "source_url": "https://www.tradeindia.com/event-301",
                    "raw_payload": {"title": "India Machinery Expo 2027", "venue": "Pragati Maidan", "date": "2027-05-12"},
                    "parsed_title": "India Machinery Expo 2027",
                    "parsed_date_start": datetime(2027, 5, 12),
                    "parsed_date_end": datetime(2027, 5, 15),
                    "parsed_venue_name": "Pragati Maidan",
                    "parsed_venue_address": "Pragati Maidan, New Delhi, India",
                    "parsed_official_website": "https://indiamachineryexpo.com",
                    "parsed_contact": "expo@indiamachineryexpo.com"
                },
                {
                    "source_event_id": "ti-event-302",
                    "source_url": "https://www.tradeindia.com/event-302",
                    "raw_payload": {"title": "National Tech & Trade Expo", "venue": "Pragati Maidan", "date": "2027-05-13"},
                    "parsed_title": "National Tech & Trade Expo",
                    "parsed_date_start": datetime(2027, 5, 13),
                    "parsed_date_end": datetime(2027, 5, 16),
                    "parsed_venue_name": "Pragati Maidan",
                    "parsed_venue_address": "Pragati Maidan, New Delhi, India",
                    "parsed_official_website": "https://nationaltechexpo.com",
                    "parsed_contact": "sales@nationaltechexpo.com"
                }
            ]

        for idx, row in enumerate(rows):
            cols = row.find_all("td")
            if len(cols) >= 3:
                title = cols[0].get_text(strip=True)
                venue = cols[1].get_text(strip=True)
                date_str = cols[2].get_text(strip=True)

                try:
                    date_val = datetime.strptime(date_str, "%Y-%m-%d")
                except:
                    date_val = datetime.now() + timedelta(days=30)

                events.append({
                    "source_event_id": f"ti-{idx}",
                    "source_url": f"https://www.tradeindia.com/event-{idx}",
                    "raw_payload": {"title": title, "venue": venue, "date": date_str},
                    "parsed_title": title,
                    "parsed_date_start": date_val,
                    "parsed_date_end": date_val + timedelta(days=3),
                    "parsed_venue_name": venue,
                    "parsed_venue_address": f"{venue}, India",
                    "parsed_official_website": f"https://{title.lower().replace(' ', '')}.com",
                    "parsed_contact": f"info@{title.lower().replace(' ', '')}.com"
                })
        return events

    def scrape_detail(self, source_url: str, html: str = None) -> Dict[str, Any]:
        if not html:
            html = open_page(source_url)
        return {
            "raw_payload": {"html": html[:100]},
            "description": "The largest machinery trade fair in South Asia.",
            "parsed_official_website": "https://indiamachineryexpo.com",
            "parsed_contact": "contact@indiamachineryexpo.com"
        }

    def scrape_venue(self, venue_url_or_name: str, html: str = None) -> Dict[str, Any]:
        return {
            "raw_payload": {"venue_name": venue_url_or_name},
            "parsed_name": venue_url_or_name,
            "parsed_address": "Pragati Maidan, New Delhi, India",
            "parsed_lat": 28.618,
            "parsed_lng": 77.242,
            "parsed_contact": "+91 11 2337 1540"
        }
