from abc import ABC, abstractmethod
from typing import List, Dict, Any

class BaseScraper(ABC):
    @abstractmethod
    def scrape_listing(self) -> List[Dict[str, Any]]:
        """
        Scrapes the main listing page of the source.
        Returns a list of dictionaries representing the scraped event listings.
        Each dictionary should contain:
            - source_event_id (str, optional)
            - source_url (str)
            - raw_payload (dict)
            - parsed_title (str)
            - parsed_date_start (datetime, optional)
            - parsed_date_end (datetime, optional)
            - parsed_venue_name (str, optional)
            - parsed_venue_address (str, optional)
            - parsed_official_website (str, optional)
            - parsed_contact (str, optional)
        """
        pass

    @abstractmethod
    def scrape_detail(self, source_url: str) -> Dict[str, Any]:
        """
        Scrapes the detail page for a single event.
        Returns a dictionary containing:
            - raw_payload (dict)
            - description (str, optional)
            - parsed_official_website (str, optional)
            - parsed_contact (str, optional)
        """
        pass

    @abstractmethod
    def scrape_venue(self, venue_url_or_name: str) -> Dict[str, Any]:
        """
        Scrapes the venue details.
        Returns a dictionary containing:
            - raw_payload (dict)
            - parsed_name (str)
            - parsed_address (str, optional)
            - parsed_lat (float, optional)
            - parsed_lng (float, optional)
            - parsed_contact (str, optional)
        """
        pass
