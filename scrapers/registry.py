from typing import Dict, Type
from scrapers.base import BaseScraper
from scrapers.tentimes import TenTimesScraper
from scrapers.eventseye import EventsEyeScraper
from scrapers.tradeindia import TradeIndiaScraper

SCRAPER_REGISTRY: Dict[int, Type[BaseScraper]] = {
    1: TenTimesScraper,
    2: EventsEyeScraper,
    3: TradeIndiaScraper
}

def get_scraper_class(source_id: int) -> Type[BaseScraper]:
    """
    Returns the scraper class registered for the given source_id.
    """
    if source_id not in SCRAPER_REGISTRY:
        raise ValueError(f"No scraper registered for source_id: {source_id}")
    return SCRAPER_REGISTRY[source_id]
