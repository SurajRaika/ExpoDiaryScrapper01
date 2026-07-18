import pytest
from datetime import datetime
from scrapers.eventseye import EventsEyeScraper

def test_parse_date_str():
    scraper = EventsEyeScraper()

    # 1. MM/DD/YYYY[N days]
    s, e = scraper.parse_date_str("04/01/20263 days")
    assert s == datetime(2026, 4, 1)
    assert e == datetime(2026, 4, 3)

    # 2. MM/DD/YYYY
    s, e = scraper.parse_date_str("04/01/2026")
    assert s == datetime(2026, 4, 1)
    assert e == datetime(2026, 4, 1)

    # 3. Range pattern: Month DD - DD, YYYY
    s, e = scraper.parse_date_str("April 21 - 23, 2027")
    assert s == datetime(2027, 4, 21)
    assert e == datetime(2027, 4, 23)

    s, e = scraper.parse_date_str("Oct. 21 - 23, 2027")
    assert s == datetime(2027, 10, 21)
    assert e == datetime(2027, 10, 23)

    # 4. Multi-month range
    s, e = scraper.parse_date_str("Oct. 31 - Nov. 2, 2027")
    assert s == datetime(2027, 10, 31)
    assert e == datetime(2027, 11, 2)

    # 5. Month YYYY
    s, e = scraper.parse_date_str("April 2026")
    assert s == datetime(2026, 4, 1)
    assert e == datetime(2026, 4, 1)

def test_scrape_listing_mock():
    scraper = EventsEyeScraper()

    mock_listing_html = """
    <html>
        <body>
            <a href="d1_trade-shows_may_0.html">May 2026</a>
            <table class="tradeshows">
                <tr><th>Exhibition</th><th>Cycle</th><th>Venue</th><th>Date</th></tr>
                <tr>
                    <td>
                        <a href="f-some-event-12345-1.html"><b>SOME TECH EVENT</b><i>Awesome Description</i></a>
                    </td>
                    <td>once a year</td>
                    <td>
                        <a href="cy1_trade-shows-barcelona.html">Barcelona (Spain)</a>
                        <a href="pl1_trade-shows_barcelona_10.html">Fira de Barcelona</a>
                    </td>
                    <td>April 21 - 23, 2027</td>
                </tr>
            </table>
            <a href="d1_trade-shows_april_0_1.html">Next</a>
        </body>
    </html>
    """

    # We mock open_page to return a simple HTML structure if listing month or pagination URLs are hit
    import scrapers.eventseye as ee
    original_open_page = ee.open_page

    # Simple mocking behavior with header row in page 2
    def mock_open_page(url):
        if "d1_trade-shows_april_0_1.html" in url:
            return """
            <html><body><table class="tradeshows">
            <tr><th>Header</th><th>Header</th><th>Header</th><th>Header</th></tr>
            <tr><td>
            <a href="f-second-event-67890-1.html"><b>SECOND EVENT</b></a>
            </td><td>once a year</td><td>Paris</td><td>April 2026</td></tr></table></body></html>
            """
        return mock_listing_html

    ee.open_page = mock_open_page

    try:
        events = scraper.scrape_listing(html=mock_listing_html)
        assert len(events) >= 2
        # Verify first event
        assert events[0]["parsed_title"] == "SOME TECH EVENT"
        assert events[0]["source_event_id"] == "ee-12345"
        assert events[0]["parsed_venue_name"] == "Fira de Barcelona"
        assert events[0]["parsed_date_start"] == datetime(2027, 4, 21)
        assert events[0]["parsed_date_end"] == datetime(2027, 4, 23)

        # Verify second event from Next page
        assert events[1]["parsed_title"] == "SECOND EVENT"
        assert events[1]["source_event_id"] == "ee-67890"
    finally:
        ee.open_page = original_open_page

def test_scrape_detail_mock():
    scraper = EventsEyeScraper()

    mock_detail_html = """
    <html>
        <body>
            <div class="title-line">
                <img src="/s/astana-power-expo-20887-1.gif" alt="logo" />
                <h1>ASTANA POWER EXPO 2028</h1>
            </div>
            <div class="drac-group">
                <div class="description">
                    <h2>Description</h2>This is an amazing tech show in Astana showing advanced tech.
                </div>
                <div class="industries">
                    <h2>Related industries</h2>
                    <a href="energy.html">Energy Production & Transportation</a>
                    <a href="electrical.html">Electrical & Electro technical Engineering</a>
                </div>
                <div class="audience">
                    <h2>Audience</h2>
                    Trade Public
                </div>
                <div class="cycle">
                    <h2>Cycle</h2>
                    every 2 years
                </div>
            </div>
            <table class="dates">
                <tbody>
                    <tr>
                        <td>on April 2026</td>
                        <td>Astana (Kazakhstan)</td>
                        <td>Korme World Trade Center Astana</td>
                    </tr>
                </tbody>
            </table>
            <div class="orgs">
                <div class="org">
                    <div class="text">
                        <a class="orglink" href="org1.html">Iteca</a><br>
                        Almaty, Kazakhstan<br>
                        <div class="ev-phone" title="Phone">+7 3272 583434</div>
                        <div class="ev-fax">+7 3272 583444</div>
                        <a class="ev-web" href="http://iteca.kz">Web Site</a>
                        <a class="ev-mail" href="mailto:astana@iteca.kz">E-mail</a>
                    </div>
                </div>
            </div>
            <div class="more-info">
                <a class="ev-web" href="http://mytechshow.com">Official Web Site</a>
                <a class="ev-mail" href="mailto:info@mytechshow.com">Event's E-mail</a>
            </div>
        </body>
    </html>
    """

    detail = scraper.scrape_detail("https://www.eventseye.com/fairs/f-some-event-12345-1.html", html=mock_detail_html)
    assert detail["description"] == "This is an amazing tech show in Astana showing advanced tech."
    assert detail["parsed_official_website"] == "http://mytechshow.com"
    assert detail["parsed_contact"] == "info@mytechshow.com"
    assert detail["parsed_audience"] == "Trade Public"
    assert detail["parsed_cycle"] == "every 2 years"
    assert detail["parsed_related_industries"] == "Energy Production & Transportation, Electrical & Electro technical Engineering"
    assert detail["parsed_logo_url"] == "https://www.eventseye.com/s/astana-power-expo-20887-1.gif"

    import json
    orgs = json.loads(detail["parsed_organizers"])
    assert len(orgs) == 1
    assert orgs[0]["name"] == "Iteca"
    assert orgs[0]["phone"] == "+7 3272 583434"
    assert orgs[0]["fax"] == "+7 3272 583444"
    assert orgs[0]["website"] == "http://iteca.kz"
    assert orgs[0]["email"] == "astana@iteca.kz"

    schedules = json.loads(detail["parsed_schedules"])
    assert len(schedules) == 1
    assert schedules[0]["date"] == "April 2026"
    assert schedules[0]["city"] == "Astana (Kazakhstan)"
    assert schedules[0]["venue"] == "Korme World Trade Center Astana"

def test_scrape_venue_mock():
    scraper = EventsEyeScraper()

    mock_venue_html = """
    <html>
        <body>
            <h2>Venue</h2>
            <div>
                IEC Expo Astana<br/>
                Nur-Sultan 020000<br/>
                Kazakhstan<br/>
                +7 7172 91 70 18<br/>
                <a href="http://expo2017astana.com">Web Site</a>
                <a href="mailto:info@expo.com">E-mail</a>
                <a href="/maps/map-cmexpo-construction-expo-astana-33240-10276-1.html">Google maps</a>
            </div>
        </body>
    </html>
    """

    mock_map_html = """
    <html>
        <body>
            <script>
                var B46mPntY = new Array('766172206d61','704f7074696f','6e73203d207b','2063656e7465','723a206e6577','20676f6f676c','652e6d617073','2e4c61744c6e','672835312e30','383933323133','323037363035','30342c203731','2e3431353937','363530343934','383235292c20','7a6f6f6d3a31','352c206d6170','547970654964','3a20676f6f','676c652e6d61','70732e4d6170','547970654964','2e524f41444d','41507d3b');
            </script>
        </body>
    </html>
    """
    # Note: '766172206d61...' hex decodes to:
    # "var mapOptions = { center: new google.maps.LatLng(51.089321320760504, 71.41597650494825), zoom:15, mapTypeId:"

    import scrapers.eventseye as ee
    original_open_page = ee.open_page

    def mock_open_page(url):
        if "map" in url:
            return mock_map_html
        return mock_venue_html

    ee.open_page = mock_open_page

    try:
        venue = scraper.scrape_venue("pl1_trade-shows_astana_10276.html")
        assert venue["parsed_address"] == "IEC Expo Astana, Nur-Sultan 020000, Kazakhstan"
        assert venue["parsed_contact"] == "+7 7172 91 70 18"
        assert venue["parsed_lat"] == 51.089321320760504
        assert venue["parsed_lng"] == 71.41597650494825
    finally:
        ee.open_page = original_open_page
