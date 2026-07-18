from scrapers.base import BaseScraper
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import dateutil.parser
import re
from typing import List, Dict, Any
from crawler.crawler import open_page

class EventsEyeScraper(BaseScraper):
    def parse_date_str(self, date_str: str) -> tuple:
        if not date_str:
            return None, None
        date_str = date_str.strip()
        date_str = re.sub(r'postponed.*', '', date_str, flags=re.I).strip()
        date_str = re.sub(r'\s*!\s*$', '', date_str).strip()
        date_str = date_str.replace('\xa0', ' ')

        # 1. MM/DD/YYYY[N days]
        m_days = re.search(r'(\d{2})/(\d{2})/(\d{4})\s*(\d+)\s*days', date_str)
        if m_days:
            m, d, y, days = map(int, m_days.groups())
            dt_start = datetime(y, m, d)
            dt_end = dt_start + timedelta(days=max(0, days - 1))
            return dt_start, dt_end

        # 2. MM/DD/YYYY
        m_slash = re.search(r'(\d{2})/(\d{2})/(\d{4})', date_str)
        if m_slash:
            m, d, y = map(int, m_slash.groups())
            dt = datetime(y, m, d)
            return dt, dt

        # 3. Specific patterns with regex for exact ranges e.g. 'April 21 - 23, 2027' or 'Oct. 21 - 23, 2027'
        m_range = re.search(r'^([A-Za-z.]+)\s+(\d+)\s*-\s*(\d+),\s*(\d{4})$', date_str)
        if m_range:
            mon, d1, d2, y = m_range.groups()
            mon = mon.rstrip('.')
            try:
                dt_start = dateutil.parser.parse(f'{mon} {d1} {y}', default=datetime(int(y), 1, 1))
                dt_end = dateutil.parser.parse(f'{mon} {d2} {y}', default=datetime(int(y), 1, 1))
                return dt_start, dt_end
            except Exception:
                pass

        # 4. Multi-month range e.g. 'Oct. 31 - Nov. 2, 2027'
        if '-' in date_str:
            parts = date_str.split('-')
            p1 = parts[0].strip()
            p2 = parts[1].strip()
            try:
                dt2 = dateutil.parser.parse(p2, default=datetime(datetime.now().year, 1, 1))
                dt1 = dateutil.parser.parse(p1, default=datetime(dt2.year, dt2.month, 1))
                dt1 = dt1.replace(year=dt2.year)
                return dt1, dt2
            except Exception:
                pass

        # 5. Single date or month/year
        try:
            dt = dateutil.parser.parse(date_str, default=datetime(datetime.now().year, 1, 1))
            nums = re.findall(r'\d+', date_str)
            if len(nums) == 1 and len(nums[0]) == 4:
                dt = dt.replace(day=1)
            return dt, dt
        except Exception:
            pass

        return None, None

    def scrape_listing(self, html: str = None) -> List[Dict[str, Any]]:
        # Default start URL
        base_url = "https://www.eventseye.com/fairs/d1_trade-shows_april_0.html"
        if not html:
            html = open_page(base_url)

        soup = BeautifulSoup(html, "html.parser")
        events = []

        # Find month URLs at the top
        # Links matching d1_trade-shows_[month]_0.html
        month_urls = [base_url]
        for a in soup.find_all('a'):
            href = a.get('href', '')
            if re.search(r'^d1_trade-shows_[a-z]+_\d+\.html$', href):
                full_url = 'https://www.eventseye.com/fairs/' + href
                if full_url not in month_urls:
                    month_urls.append(full_url)

        # To keep it extremely robust and avoid infinite loop, we will scrape up to 3 month URLs max.
        # But for each month, we will also followpagination (Next buttons) up to 3 pages per month.
        scraped_pages = set()

        for month_url in month_urls[:3]:
            current_url = month_url
            page_count = 0

            while current_url and current_url not in scraped_pages and page_count < 3:
                scraped_pages.add(current_url)
                page_count += 1

                print(f"Scraping page: {current_url}")
                page_html = open_page(current_url) if current_url != base_url or html is None else html
                if not page_html:
                    break

                page_soup = BeautifulSoup(page_html, "html.parser")
                tbl = page_soup.find("table", class_="tradeshows")
                if not tbl:
                    break

                rows = tbl.find_all("tr")
                for row in rows[1:]:  # skip header row
                    tds = row.find_all("td")
                    if len(tds) >= 4:
                        col1 = tds[0]
                        a_tag = col1.find('a')
                        if not a_tag:
                            continue

                        # Title
                        b_tag = a_tag.find('b')
                        title = b_tag.get_text(strip=True) if b_tag else a_tag.get_text(strip=True)

                        # Detail URL
                        detail_href = a_tag.get('href', '')
                        detail_url = 'https://www.eventseye.com/fairs/' + detail_href if not detail_href.startswith('http') else detail_href

                        # Source Event ID
                        source_event_id = None
                        m = re.search(r'-(\d+)-\d+\.html$', detail_href)
                        if m:
                            source_event_id = f"ee-{m.group(1)}"
                        else:
                            # fallback to hashing detail url or using index
                            source_event_id = f"ee-{hash(detail_url)}"

                        # Venue Name
                        venue_name = ""
                        venue_anchors = tds[2].find_all('a')
                        if len(venue_anchors) >= 2:
                            # Usually the second anchor is the venue name
                            venue_name = venue_anchors[1].get_text(strip=True)
                        elif len(venue_anchors) == 1:
                            venue_name = venue_anchors[0].get_text(strip=True)
                        else:
                            venue_name = tds[2].get_text(strip=True)

                        # City/Location
                        city = ""
                        if len(venue_anchors) >= 1:
                            city = venue_anchors[0].get_text(strip=True)

                        # Date
                        date_str = tds[3].get_text(strip=True)
                        dt_start, dt_end = self.parse_date_str(date_str)

                        events.append({
                            "source_event_id": source_event_id,
                            "source_url": detail_url,
                            "raw_payload": {
                                "title": title,
                                "venue": venue_name,
                                "city": city,
                                "date_raw": date_str
                            },
                            "parsed_title": title,
                            "parsed_date_start": dt_start or (datetime.utcnow() + timedelta(days=30)),
                            "parsed_date_end": dt_end or (datetime.utcnow() + timedelta(days=31)),
                            "parsed_venue_name": venue_name,
                            "parsed_venue_address": f"{venue_name}, {city}" if city else venue_name,
                            "parsed_official_website": None,
                            "parsed_contact": None
                        })

                # Pagination: find Next button
                next_href = None
                for a in page_soup.find_all('a'):
                    if a.get_text(strip=True).lower() == 'next':
                        next_href = a.get('href')
                        break

                if next_href:
                    current_url = 'https://www.eventseye.com/fairs/' + next_href if not next_href.startswith('http') else next_href
                else:
                    current_url = None

        return events

    def scrape_detail(self, source_url: str, html: str = None) -> Dict[str, Any]:
        if not html:
            html = open_page(source_url)
        if not html:
            return {
                "raw_payload": {},
                "description": "",
                "parsed_official_website": None,
                "parsed_contact": None,
                "parsed_audience": None,
                "parsed_cycle": None,
                "parsed_related_industries": None,
                "parsed_organizers": None,
                "parsed_logo_url": None,
                "parsed_schedules": None
            }

        import json
        soup = BeautifulSoup(html, "html.parser")

        # 1. Description
        desc_div = soup.find('div', class_='description')
        desc = ""
        if desc_div:
            h2 = desc_div.find('h2')
            if h2:
                parts = []
                for elem in h2.next_siblings:
                    if hasattr(elem, 'get_text'):
                        parts.append(elem.get_text(strip=True))
                    else:
                        parts.append(str(elem).strip())
                desc = ' '.join([p for p in parts if p]).strip()
            else:
                desc = desc_div.get_text(strip=True)
        if not desc:
            # Fallback to older h2 search
            for h2 in soup.find_all('h2'):
                if 'description' in h2.get_text().lower():
                    parts = []
                    elem = h2.next_sibling
                    while elem and (not hasattr(elem, 'name') or elem.name not in ['h1', 'h2']):
                        if hasattr(elem, 'get_text'):
                            parts.append(elem.get_text(strip=True))
                        else:
                            parts.append(str(elem).strip())
                        elem = elem.next_sibling
                    desc = ' '.join([p for p in parts if p]).strip()
                    break

        # 2. Audience
        audience = None
        audience_div = soup.find('div', class_='audience')
        if audience_div:
            h2 = audience_div.find('h2')
            if h2:
                parts = []
                for elem in h2.next_siblings:
                    if hasattr(elem, 'get_text'):
                        parts.append(elem.get_text(strip=True))
                    else:
                        parts.append(str(elem).strip())
                audience = ' '.join([p for p in parts if p]).strip()
            else:
                audience = audience_div.get_text(strip=True)

        # 3. Cycle/Frequency
        cycle = None
        cycle_div = soup.find('div', class_='cycle')
        if cycle_div:
            h2 = cycle_div.find('h2')
            if h2:
                parts = []
                for elem in h2.next_siblings:
                    if hasattr(elem, 'get_text'):
                        parts.append(elem.get_text(strip=True))
                    else:
                        parts.append(str(elem).strip())
                cycle = ' '.join([p for p in parts if p]).strip()
            else:
                cycle = cycle_div.get_text(strip=True)

        # 4. Related Industries
        industries = []
        industries_div = soup.find('div', class_='industries')
        if industries_div:
            for a in industries_div.find_all('a'):
                industries.append(a.get_text(strip=True))
        related_industries_str = ", ".join(industries) if industries else None

        # 5. Logo URL
        logo_url = None
        logo_div = soup.find('div', class_='title-line')
        if logo_div:
            img = logo_div.find('img')
            if img:
                src = img.get('src', '')
                logo_url = 'https://www.eventseye.com' + src if src.startswith('/') else src

        # 6. Organizers
        organizers = []
        orgs_div = soup.find('div', class_='orgs')
        if orgs_div:
            for org in orgs_div.find_all('div', class_='org'):
                org_link = org.find('a', class_='orglink')
                org_name = org_link.get_text(strip=True) if org_link else ""

                text_div = org.find('div', class_='text')
                org_address = ""
                org_phone = ""
                org_fax = ""
                org_web = ""
                org_email = ""
                if text_div:
                    p_div = text_div.find('div', class_='ev-phone')
                    if p_div:
                        org_phone = p_div.get_text(strip=True).replace("Phone for " + org_name, "").strip()
                        if not org_phone and p_div.get('title'):
                            org_phone = p_div.get('title')
                    f_div = text_div.find('div', class_='ev-fax')
                    if f_div:
                        org_fax = f_div.get_text(strip=True).strip()
                    w_link = text_div.find('a', class_='ev-web')
                    if w_link:
                        org_web = w_link.get('href', '').strip()
                    m_link = text_div.find('a', class_='ev-mail')
                    if m_link:
                        org_email = m_link.get('href', '').replace('mailto:', '').strip()

                    lines = [l.strip() for l in text_div.get_text().split('\n') if l.strip()]
                    addr_lines = []
                    for l in lines:
                        if l in ['Web Site', 'E-mail', 'Google maps', 'Find a hotel']:
                            continue
                        if org_name and org_name in l:
                            continue
                        if org_phone and org_phone in l:
                            continue
                        if org_fax and org_fax in l:
                            continue
                        if org_web and org_web in l:
                            continue
                        if org_email and org_email in l:
                            continue
                        if l.startswith('+') or l.startswith('Phone') or l.startswith('Fax'):
                            continue
                        addr_lines.append(l)
                    org_address = ", ".join(addr_lines)

                organizers.append({
                    "name": org_name,
                    "address": org_address,
                    "phone": org_phone,
                    "fax": org_fax,
                    "website": org_web,
                    "email": org_email
                })

        # 7. Schedules
        schedules = []
        dates_table = soup.find('table', class_='dates')
        if dates_table:
            tbody = dates_table.find('tbody')
            if tbody:
                for row in tbody.find_all('tr'):
                    tds = row.find_all('td')
                    if len(tds) >= 3:
                        date_text = tds[0].get_text(strip=True)
                        if date_text.lower().startswith('on '):
                            date_text = date_text[3:]
                        city_text = tds[1].get_text(strip=True)
                        venue_text = tds[2].get_text(strip=True)
                        schedules.append({
                            "date": date_text,
                            "city": city_text,
                            "venue": venue_text
                        })

        # 8. Event Website & Contact Info
        website = None
        contact_email = None
        event_phone = ""
        event_fax = ""

        more_info_div = soup.find('div', class_='more-info')
        if more_info_div:
            p_div = more_info_div.find('div', class_='ev-phone')
            if p_div:
                event_phone = p_div.get_text(strip=True).strip()
            f_div = more_info_div.find('div', class_='ev-fax')
            if f_div:
                event_fax = f_div.get_text(strip=True).strip()

            web_link = more_info_div.find('a', class_='ev-web')
            if web_link:
                website = web_link.get('href', '').strip()

            mail_links = more_info_div.find_all('a', class_='ev-mail')
            emails = []
            for ml in mail_links:
                href = ml.get('href', '')
                if href.startswith('mailto:'):
                    emails.append(href.replace('mailto:', '').strip())
            contact_email = ", ".join([e for e in emails if e]) if emails else None

        # Fallback website/email parsing if more-info was not parsed or returned empty
        if not website or not contact_email:
            for a in soup.find_all('a'):
                href = a.get('href', '')
                text = a.get_text(strip=True)
                if 'official web site' in text.lower() and not website:
                    website = href
                elif href.startswith('mailto:') and not contact_email:
                    email = href.replace('mailto:', '').strip()
                    if email:
                        contact_email = email

        raw_payload = {
            "description": desc,
            "official_website": website,
            "email": contact_email,
            "audience": audience,
            "cycle": cycle,
            "related_industries": industries,
            "organizers": organizers,
            "schedules": schedules,
            "event_phone": event_phone,
            "event_fax": event_fax,
            "logo_url": logo_url
        }

        return {
            "raw_payload": raw_payload,
            "description": desc,
            "parsed_official_website": website,
            "parsed_contact": contact_email,
            "parsed_audience": audience,
            "parsed_cycle": cycle,
            "parsed_related_industries": related_industries_str,
            "parsed_organizers": json.dumps(organizers) if organizers else None,
            "parsed_logo_url": logo_url,
            "parsed_schedules": json.dumps(schedules) if schedules else None
        }

    def scrape_venue(self, venue_url_or_name: str, html: str = None) -> Dict[str, Any]:
        # EventsEye usually doesn't have a separate venue URL scraper that we need to hit,
        # unless we parse coordinates from the Google maps link.
        # But we can try loading the venue URL if provided, or fallback to returning mock/resolved values.
        address = venue_url_or_name
        lat = None
        lng = None
        phone = None
        map_url = None

        is_url = False
        if venue_url_or_name:
            if (venue_url_or_name.startswith('http') or
                '/' in venue_url_or_name or
                venue_url_or_name.endswith('.html') or
                'pl1_' in venue_url_or_name):
                is_url = True

        if is_url:
            url = 'https://www.eventseye.com/fairs/' + venue_url_or_name if not venue_url_or_name.startswith('http') else venue_url_or_name
            if not html:
                html = open_page(url)

        if html:
            soup = BeautifulSoup(html, "html.parser")
            for h2 in soup.find_all('h2'):
                if 'venue' in h2.get_text().lower():
                    div = h2.find_next_sibling('div')
                    if div:
                        lines = [l.strip() for l in div.get_text().split('\n') if l.strip()]
                        addr_parts = []
                        for l in lines:
                            if l in ['Web Site', 'E-mail', 'Google maps', 'Find a hotel']:
                                continue
                            if re.search(r'\+\d+[\s\d-]+', l):
                                phone = l
                            else:
                                addr_parts.append(l)
                        address = ', '.join(addr_parts)

                        # Map URL
                        for a in div.find_all('a'):
                            href = a.get('href', '')
                            if 'maps/map-' in href or 'map' in href:
                                map_url = 'https://www.eventseye.com' + href if href.startswith('/') else href
                                break
                    break

        if map_url:
            try:
                map_html = open_page(map_url)
                if map_html:
                    map_soup = BeautifulSoup(map_html, "html.parser")
                    for s in map_soup.find_all('script'):
                        text = s.get_text()
                        match = re.search(r"new Array\((.*?)\)", text, re.DOTALL)
                        if match:
                            items = re.findall(r"'([0-9a-fA-F]+)'", match.group(1))
                            hex_str = ''.join(items)
                            decoded = bytes.fromhex(hex_str).decode('utf-8', errors='ignore')
                            latlng_match = re.search(r"LatLng\(([-0-9.]+),\s*([-0-9.]+)\)", decoded)
                            if latlng_match:
                                lat = float(latlng_match.group(1))
                                lng = float(latlng_match.group(2))
                                break
            except Exception:
                pass

        return {
            "raw_payload": {
                "venue_name_or_url": venue_url_or_name,
                "address": address,
                "lat": lat,
                "lng": lng,
                "phone": phone
            },
            "parsed_name": venue_url_or_name.split('/')[-1] if venue_url_or_name and '/' in venue_url_or_name else venue_url_or_name,
            "parsed_address": address,
            "parsed_lat": lat,
            "parsed_lng": lng,
            "parsed_contact": phone
        }
