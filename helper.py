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

import os
from multiprocessing import Process, Queue

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable

import traceback

from rich.layout import Layout
from rich.panel import Panel
from rich.console import Console, Group

def selenium_request(url: str, browser: str = 'Chrome', *, headless: bool = True):

    #Removes sponsored part
    url = urlunparse(urlparse(url)._replace(query=''))

    if browser == 'Firefox':
        options = selenium.webdriver.firefox.options.Options()
        if headless:
            options.add_argument('--headless')
        options.set_preference("general.useragent.override", UserAgent().random)
        driver = webdriver.Firefox(options=options)
        driver.set_window_size(1, 1)

    elif browser == 'Chrome':
        options = selenium.webdriver.chrome.options.Options()
        if headless:
            options.add_argument('--headless')
        options.add_argument(f"window-size=1,1")
        options.add_argument(f"user-agent={UserAgent().random}")
        driver = webdriver.Chrome(options=options)
    
    driver.get(url)
    html = driver.page_source
    driver.close()
    
    return html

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

    @property
    def full_path(self) -> str:
        return os.path.join("result", self.path)

#=======================================================================================

@dataclass
class Message():
    class Type(Enum):
        END = 0
        ERROR = 1
        INFO = 2
        MAKE_PROGRESS_BARS = 3
        ADVANCE = 4
        PRODUCT = 5

    type: Type = None
    contents: Any = None

    @staticmethod
    def info(contents=None):
        return Message(Message.Type.INFO, str(contents))

    @staticmethod
    def end(contents=None):
        return Message(Message.Type.END, contents)

    @staticmethod
    def error(contents=None):
        return Message(Message.Type.ERROR, contents)

    @staticmethod
    def make_progress_bars(contents=None):
        return Message(Message.Type.MAKE_PROGRESS_BARS, contents)

    @staticmethod
    def advance(contents=None):
        return Message(Message.Type.ADVANCE, contents)

    @staticmethod
    def product(contents=None):
        return Message(Message.Type.PRODUCT, contents)

#=======================================================================================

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

class Frontend():

    def __init__(self, size: int):
        self.panel_size = 8
        self.size = size
        self.layout = Layout()
        self.console = Console()
        self.layout_lines = [[] for _ in range(size)]

        self.layout.split_column(*[Layout(name=str(i), size=self.panel_size) for i in range(self.size)])

    def update_layout(self, title: str, i: int):
        self.layout[str(i)].update(Panel("\n".join(self.layout_lines[i]),
            title=title,
            title_align="left"
        ))

    def append_line(self, lines: str, i: int):
        for line in lines.split("\n"):
            if len(self.layout_lines[i]) == self.panel_size - 3:
                self.layout_lines[i] = self.layout_lines[i][1:] + [line]
            else:
                self.layout_lines[i].append(line)

#=======================================================================================

class WorkerGroup():
    def __init__(self, *, category: Category, processes: list[Process], products: list, product_index_mapping: list[int], queues: list[Queue]):
        self.category = category
        self.processes = processes
        self.products = products
        self.product_index_mapping = product_index_mapping
        self.queues = queues

        self.finished = [False]*len(processes)
        self.errors = []

    def __len__(self) -> int:
        return len(self.processes)

    def recv(self, i: int) -> Message:
        if not self.queues[i].empty():
            msg =  self.queues[i].get()
            #assert(isinstance(msg, Message))
            return msg
    #----------------------------------------------------------------

    def dump_errors(self, error):
        #Remove the handled error from the error file
        if error is not None:
            with open(os.path.join(self.category.full_path, "errors.json"), "r") as f:
                error_file = json.load(f)
            
            self.errors = error_file[1:] + self.errors
    
            if len(self.errors) == 0:
                os.remove(os.path.join(self.category.full_path, "errors.json"))
    
        if len(self.errors) > 0:
            with open(os.path.join(self.category.full_path, "errors.json"), "w") as f:
                json.dump(self.errors, f, indent="\t", ensure_ascii=False)

    #----------------------------------------------------------------

    def store_products(self):
        with open(os.path.join(self.category.full_path, "products.json"), "w") as f:
            json.dump(self.products, f, indent="\t", ensure_ascii=False)

    #----------------------------------------------------------------

    def message_handler(self, msg: Message, i: int, frontend: Frontend = None):
        assert isinstance(msg, Message), f"Expected Message, got {type(msg)}: {msg!r}"
        #print(msg)
        try:
            match msg.type:
                case Message.Type.ERROR:
                    if frontend: frontend.append_line(msg.contents['msg'], i)

                    error_state = {}
                    error_state['product_index'] = self.product_index_mapping[i]
                    error_state['message'] = msg.contents['msg']

                    

                    match msg.contents['type']:
                        case 'product':
                            error_state['error_type'] = 'product'
                        case 'thumbnail':
                            error_state['error_type'] = 'thumbnail' 
                            error_state['img_url'] = msg.contents['data']['img_url']
                            error_state['start'] = 0
                            error_state['slide_urls'] = msg.contents['data']['slide_urls']
                            self.products[self.product_index_mapping[i]] = msg.contents['data']['product']
                        case 'slide':
                            try:
                                error_state['error_type'] = 'slide'
                                error_state['start'] = msg.contents['data']['start']
                                error_state['slide_urls'] = msg.contents['data']['slide_urls']
                                self.products[self.product_index_mapping[i]] = msg.contents['data']['product']
                            except:
                                print(msg.contents)
                        case 'unknown':
                            error_state['error_type'] = 'product'

                    self.errors.append(error_state)
                    self.finished[i] = True

                case Message.Type.ADVANCE:
                    if msg.contents['first']:
                        if frontend: frontend.append_line(f"Downloaded image {msg.contents['cur']+1}/{msg.contents['max']}", i)
                    elif frontend:
                        frontend.layout_lines[i] = frontend.layout_lines[i][:-1]
                        frontend.append_line(f"Downloaded image {msg.contents['cur']+1}/{msg.contents['max']}", i)

                case Message.Type.END:
                    if frontend: frontend.append_line("Done", i)
                    self.processes[i].join()
                    self.finished[i] = True
                    self.products[self.product_index_mapping[i]] = msg.contents

                case Message.Type.PRODUCT:
                    if frontend:
                        frontend.append_line(msg.contents['msg'], i)

                case _:
                    if frontend:
                        frontend.append_line(msg.contents, i)

        except BaseException as e:
            traceback.print_exc()