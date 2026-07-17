from crawler.crawler import open_page

def test_open_page_invalid(monkeypatch):
    # Mock requests.get to raise an exception
    def mock_get(url, headers=None, timeout=None):
        raise Exception("Connection failed")

    monkeypatch.setattr("requests.get", mock_get)

    html = open_page("https://invalid-domain.org")
    assert html == ""

def test_open_page_valid(monkeypatch):
    class MockResponse:
        def __init__(self):
            self.text = "<html><body>Test Page Content</body></html>"
            self.status_code = 200

    # Mock requests.get to return a valid page
    def mock_get(url, headers=None, timeout=None):
        return MockResponse()

    monkeypatch.setattr("requests.get", mock_get)

    html = open_page("https://example.com")
    assert "test page content" in html.lower()
