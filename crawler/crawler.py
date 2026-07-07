import requests

def open_page(url):

    try:

        page = requests.get(url,timeout=10)

        print("Website Opened")

        return page.text

    except:

        print("Website Failed")

        return ""