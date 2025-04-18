from bs4 import BeautifulSoup
import requests
from selenium import webdriver
from fake_useragent import UserAgent
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import mimetypes
from PIL import Image
from io import BytesIO
import json
import time
from multiprocessing import Pool
import argparse

from operator import methodcaller

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains

#=======================================================================================

def request_image(url: str):
    resp = requests.get(url)
    img = None

    if resp.ok:
        img = Image.open(BytesIO(resp.content))

    return img

#=======================================================================================

def selenium_request(url: str):        
    options = Options()
    #options.add_argument('--headless')
    options.add_argument(f"user-agent={UserAgent().random}")
    driver = webdriver.Chrome(options=options)
    driver.get(url)
    html = driver.page_source
    driver.close()
    
    return BeautifulSoup(html, "html.parser")
    
#=======================================================================================

def request_page(url: str, referer: str = None) -> BeautifulSoup:
    headers = {
        "User-Agent": UserAgent().random,
        'Accept': 'text/html; charset=utf-8',
        'Sec-Ch-Ua': 'Brave";v="135", "Not-A.Brand";v="8", "Chromium";v="135',
        'Sec-Ch-Ua-Phone': '?0',
        'Sec-Ch-Ua-Platform': 'Windows',
        'Sec-Fetch-Dest': 'document',
        'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': 'none',
        'Sec-Fetch-User': '?1',
        'Sec-Gpc': '1',
        'Upgrade-Insecure-Requests': '1'
    }

    if referer:
        headers['Referer'] = referer

    try:
        req = Request(link, headers=headers)
        response = urlopen(req)
        page = response.read()
    except HTTPError as e:
        print(f"HTTP error occurred for page: {e.code}")
    except URLError as e:
        print(f"URL error occurred for page: {e.reason}")
    
    return BeautifulSoup(page, 'html.parser')

#=======================================================================================

class Product():
    def __init__(self, list_item):
        list_item = BeautifulSoup(list_item, "html.parser")

        item = list_item.find("a", class_="js-sku-link pic")
        card = list_item.find("div", class_="card-content")
        img_elem = item.find("img")

        self.name = card.select_one("h2 > a").text.strip()
        self.price = card.select_one("div[data-testid='normal-price-container'] > a").text.strip()

        self.url_ = item["href"]

        if not img_elem.attrs.get("loading", None) == "lazy":
            self.img_url = img_elem["src"]
            self.img = request_image(self.img_url)

            if self.img:
                self.img.save(f"image.jpg", "jpeg")
        else:
            self.img_url = None

        #Click the URL to get more information about the product
        #---------------------------------------------------------------------------
        while True:
            try:
                soup = selenium_request(self.url)

                slides = soup.select("div[class='slide']") # This ensures that we only select the non-customer slides

                self.slide_urls = ["https:" + slide.img['src'] for slide in slides]

                self.attrs = {}
                for pair in soup.select("dl"):
                    self.attrs[pair.dt.text] = pair.dd.text

                #Get the description
                #There are many cases we need to consider
                #-------------------------------------------------------------------
                descr = soup.select_one("div.summary > div.description")

                #If this description is short, try to find the long one instead
                if "short" in descr['class']:
                    descr = soup.select_one("div.summary > div.description.long")

                #After we find the description div, we need to extract all text from p, as well as bullet points
                descr = descr.select("p, li")

                self.description = ""

                for elem in descr:
                    if elem.name == "p":
                        self.description += elem.text + "\n"
                    elif elem.name == "li":
                        self.description += "- " + elem.text + "\n"

                self.description = self.description.strip()

                self.manuf = soup.select_one("div.manufacturer meta")['content']
                self.has_variations = soup.select_one("div.variations") is not None

                break
            except:
                print("Retrying...")
                pass

        print(self)

    def to_json(self):
        return {
            'name': self.name,
            'manufacturer': self.manuf,
            'price': self.price,
            'description': self.description,
            'url': self.url,
            'img_url': self.img_url,
            'slide_urls': self.slide_urls,
            'variations': self.has_variations
        }

    def __str__(self):
        return json.dumps(self.to_json(), indent="\t", ensure_ascii=False)
    
    @property
    def url(self):
        return "https://skroutz.gr" + self.url_
    
#==================================================================================================


if __name__ == "__main__":
    #link = input("Give input link: ")
    link = "https://www.skroutz.gr/c/2770/mpales-mpasket.html"

    soup = request_page(link)

    def create_product(p):
        return Product(p)
    
    work = soup.select("ol#sku-list > li")
    
    #result = [create_product(p) for p in map(methodcaller("prettify"), work[:2])]

    with Pool(processes = 5) as pool:
        result = pool.map(create_product, map(methodcaller("prettify"), work[:5]))

    for res in result:
        #print(res)
        print()