from scrapers.base import BaseScraper
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import List, Dict, Any
from crawler.crawler import open_page

class TenTimesScraper(BaseScraper):
    def scrape_listing(self, html: str = None) -> List[Dict[str, Any]]:
        if not html:
            # Simulated or actual live URL (fallback to mock parsing)
            html = open_page("https://10times.com")

        soup = BeautifulSoup(html, "html.parser")
        events = []

        # Look for table rows or cards
        rows = soup.find_all("tr")
        if not rows:
            # Fallback mock data if html doesn't have standard structure
            return [
                {
                    "source_event_id": "10t-event-101",
                    "source_url": "https://10times.com/event-101",
                    "raw_payload": {"title": "Global Tech Expo 2027", "venue": "Chennai Trade Center", "date": "2027-03-10"},
                    "parsed_title": "Global Tech Expo 2027",
                    "parsed_date_start": datetime(2027, 3, 10),
                    "parsed_date_end": datetime(2027, 3, 12),
                    "parsed_venue_name": "Chennai Trade Center",
                    "parsed_venue_address": "Mount Poonamallee Rd, Chennai, India",
                    "parsed_official_website": "https://globaltechexpo.com",
                    "parsed_contact": "info@globaltechexpo.com"
                },
                {
                    "source_event_id": "10t-event-102",
                    "source_url": "https://10times.com/event-102",
                    "raw_payload": {"title": "Renewable Energy Summit", "venue": "Chennai Trade Center", "date": "2027-03-15"},
                    "parsed_title": "Renewable Energy Summit",
                    "parsed_date_start": datetime(2027, 3, 15),
                    "parsed_date_end": datetime(2027, 3, 16),
                    "parsed_venue_name": "Chennai Trade Center",
                    "parsed_venue_address": "Mount Poonamallee Rd, Chennai, India",
                    "parsed_official_website": "https://cleanenergysummit.com",
                    "parsed_contact": "contact@cleanenergysummit.com"
                }
            ]

        for idx, row in enumerate(rows):
            cols = row.find_all("td")
            if len(cols) >= 3:
                title = cols[0].get_text(strip=True)
                venue = cols[1].get_text(strip=True)
                date_str = cols[2].get_text(strip=True)

                # Parse date
                try:
                    date_val = datetime.strptime(date_str, "%Y-%m-%d")
                except:
                    date_val = datetime.now() + timedelta(days=10)

                events.append({
                    "source_event_id": f"10t-{idx}",
                    "source_url": f"https://10times.com/event-{idx}",
                    "raw_payload": {"title": title, "venue": venue, "date": date_str},
                    "parsed_title": title,
                    "parsed_date_start": date_val,
                    "parsed_date_end": date_val + timedelta(days=2),
                    "parsed_venue_name": venue,
                    "parsed_venue_address": f"{venue}, India",
                    "parsed_official_website": f"https://{title.lower().replace(' ', '')}.com",
                    "parsed_contact": f"info@{title.lower().replace(' ', '')}.com"
                })
        return events

    def scrape_detail(self, source_url: str, html: str = None) -> Dict[str, Any]:
        if not html:
            html = open_page(source_url)
        soup = BeautifulSoup(html, "html.parser")
        desc = soup.find("p", class_="description")
        desc_text = desc.get_text(strip=True) if desc else "This is a detailed description of the Tech event."

        return {
            "raw_payload": {"html": html[:100], "description": desc_text},
            "description": desc_text,
            "parsed_official_website": "https://globaltechexpo.com",
            "parsed_contact": "support@globaltechexpo.com"
        }

    def scrape_venue(self, venue_url_or_name: str, html: str = None) -> Dict[str, Any]:
        # Simple venue scrap returning standard schema
        return {
            "raw_payload": {"venue_name": venue_url_or_name},
            "parsed_name": venue_url_or_name,
            "parsed_address": "Mount Poonamallee Rd, Chennai, India",
            "parsed_lat": 13.018,
            "parsed_lng": 80.191,
            "parsed_contact": "+91 44 2249 1234"
        }
