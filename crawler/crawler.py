import requests

def open_page(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }
    try:
        page = requests.get(url, headers=headers, timeout=10)
        print(f"Website Opened: {url} (Status: {page.status_code})")
        return page.text
    except Exception as e:
        print(f"Website Failed: {url} ({e})")
        return ""
