from bs4 import BeautifulSoup
from typing import NamedTuple

from selenium import webdriver
import selenium.webdriver.chrome.options
import selenium.webdriver.firefox.options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains

from fake_useragent import UserAgent

import requests
from PIL import Image
from io import BytesIO

import json

from urllib.parse import urlparse, urlunparse

def selenium_request(url: str, browser: str = 'Chrome'):

    #Removes sponsored part
    url = urlunparse(urlparse(url)._replace(query=''))

    if browser == 'Firefox':
        options = selenium.webdriver.firefox.options.Options()
        #options.add_argument('--headless')
        options.set_preference("general.useragent.override", UserAgent().random)
        driver = webdriver.Firefox(options=options)
        driver.set_window_size(1, 1)
    elif browser == 'Chrome':
        options = selenium.webdriver.chrome.options.Options()
        options.add_argument('--headless')
        options.add_argument(f"window-size=1,1")
        options.add_argument(f"user-agent={UserAgent().random}")
        driver = webdriver.Chrome(options=options)
    
    driver.get(url)
    html = driver.page_source
    driver.close()
    
    return BeautifulSoup(html, "html.parser")

#=======================================================================================

def request_image(url: str) -> Image.Image:
    resp = requests.get(url)
    img = None

    if resp.ok:
        img = Image.open(BytesIO(resp.content))

    return img

#=======================================================================================

class Category(NamedTuple):
    url: str
    path: str

    @classmethod
    def from_json(cls, data):
        return cls(data['url'], data['url'])
    
    def to_json(self, data):
        return {'url': self.url, 'path': self.path}

class Product():
    def __init__(self, *, sku = None, name = None, manuf = None, price = None, description = None, url = None, img_url = None, slide_urls = None, has_variations = None, attrs=None):
        self.sku = sku
        self.name = name
        self.manuf = manuf
        self.price = price
        self.description = description
        self.url = url
        self.img_url = img_url
        self.slide_urls = slide_urls
        self.has_variations = has_variations
        self.attrs = attrs

    def to_json(self):
        return {
            'sku': self.sku,
            'name': self.name,
            'manufacturer': self.manuf,
            'price': self.price,
            'description': self.description,
            'url': self.url,
            'img_url': self.img_url,
            'slide_urls': self.slide_urls,
            'variations': self.has_variations,
            'attributes': self.attrs
        }

    def __str__(self):
        return json.dumps(self.to_json(), indent="\t", ensure_ascii=False)
    
    #=======================================================================================

