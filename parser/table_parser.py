from bs4 import BeautifulSoup

def parse_table(html):

    soup = BeautifulSoup(html,"html.parser")

    tables = soup.find_all("table")

    print()

    print("Tables Found :",len(tables))

    return tables