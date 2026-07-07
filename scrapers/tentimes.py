from crawler.crawler import open_page

from bs4 import BeautifulSoup

def scrape():

    html = open_page("https://10times.com")

    soup = BeautifulSoup(html,"html.parser")

    print(soup.title.text)

    event = {

        "event_name":"Demo Event",

        "website":"https://10times.com",

        "city":"Chennai",

        "country":"India",

        "date":"2027"

    }

    return event