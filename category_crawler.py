from bs4 import BeautifulSoup
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import json
from multiprocessing import Pool, Queue, Process, Value
import argparse
import os
import shutil
import sys
from rich.progress import Progress, BarColumn, TextColumn
from fake_useragent import UserAgent

from helper import Category, request_image, Product

from rich.layout import Layout
from rich.panel import Panel
from rich.console import Console, Group
from rich.live import Live

from dataclasses import dataclass
from enum import Enum
from typing import Any

from helper import selenium_request

import re

pid = None

@dataclass
class Message():
    class Type(Enum):
        END = 0
        ERROR = 1
        INFO = 2
        MAKE_PROGRESS_BARS = 3
        ADVANCE = 4

    type: Type = None
    contents: Any = None
    
#=======================================================================================

def request_page(url: str, *, caching: bool = True) -> BeautifulSoup:

    if caching:
        if not os.path.isdir("page_cache"):
            os.makedirs("page_cache")

        filename = re.match("^.*/([\w\-]+\.html)", url).group(1)
    
    if not caching or not os.path.isfile(os.path.join("page_cache", filename)):

        print("* User, I remember nothing! Welcome to your first playthrough!")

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

        try:
            req = Request(url, headers=headers)
            response = urlopen(req)
            page = response.read()
        except HTTPError as e:
            print(f"HTTP error occurred for page: {e.code}")
        except URLError as e:
            print(f"URL error occurred for page: {e.reason}")

        #Cache the page
        if caching:
            with open(os.path.join("page_cache", filename), "w") as f:
                f.write(page.decode(response.headers.get_content_charset()))
    else:
        Console().print(f"* User, I remember you're, [red]{filename.upper()}S[/red]!")

        with open(os.path.join("page_cache", filename), "r") as f:
            page = f.read()

    
    return BeautifulSoup(page, 'html.parser')

#=========================================================================================

# The image download stages are separate functions
# because we need to be able to run them individually if they failed

def get_product_thumbnail(thumbnail_url: str, product_sku: str, img_folder_path: str):
    try:
        yield Message(Message.Type.INFO, "Requesting thumbnail...")
        request_image(thumbnail_url).save(os.path.join(img_folder_path, f"{product_sku}_thumbnail.jpg"), "JPEG")
    except KeyboardInterrupt:
        #The keyboard interrupt is something that can happen anywhere
        #It needs to be controller by outer code
        raise KeyboardInterrupt(Message(Message.Type.ERROR, "Failed to get thumbnail"))
    except:
        yield Message(Message.Type.ERROR, "Failed to get thumbnail")
        #Here you should return the product JSON, as it has already been created

#=========================================================================================

def get_product_slides(slide_urls: list[str], product_sku: str, img_folder_path: str, start: int = 0):
    try:
        for j, slide in list(enumerate(slide_urls))[start:]:
            request_image(slide).save(os.path.join(img_folder_path, f"{product_sku}_slide_{j:02}.jpg"), "JPEG")
            yield Message(Message.Type.ADVANCE, {'cur': j, 'max': len(slide_urls)})
    except KeyboardInterrupt:
        #The keyboard interrupt is something that can happen anywhere
        #It needs to be controller by outer code
        raise KeyboardInterrupt(Message(Message.Type.ERROR, f"Failed at slide stage"))
    except:
        yield Message(Message.Type.ERROR, f"Failed at slide stage")

#=========================================================================================

def request_product(product_index: int, work, full_path, message_queue: Queue):

    # This is not a separate function, like the images,
    # because if we failed at this stage, we might as well run the entire request_product
    try:
        prod = Product()

        #Extract name, price, thumbnail, URL from the initial page with all the products
        #---------------------------------------------------------------------------

        list_item = BeautifulSoup(work, "html.parser")

        item = list_item.find("a", class_="js-sku-link pic")
        card = list_item.find("div", class_="card-content")
        img_elem = item.find("img")

        prod.name = card.select_one("h2 > a").text.strip()
        prod.price = card.select_one("div[data-testid='normal-price-container'] > a").text.strip()

        prod.url = "https://skroutz.gr" + item["href"]

        if not img_elem.attrs.get("loading", None) == "lazy":
            prod.img_url = img_elem["src"]
            prod.img = request_image(prod.img_url)

            if prod.img:
                prod.img.save(f"image.jpg", "jpeg")
        else:
            prod.img_url = None

        #Click the URL to get more information about the product
        #---------------------------------------------------------------------------
        while True:
            try:
                soup = selenium_request(prod.url)

                #Product unique identifier
                prod.sku = soup.select_one("meta[itemprop='sku']")['content']

                #Get URLs for the product's slides
                slides = soup.select("div[class='slide']") # This ensures that we only select the non-customer slides
                prod.slide_urls = ["https:" + slide.img['src'] for slide in slides]

                #Product attributes
                prod.attrs = {}
                for pair in soup.select("dl"):
                    prod.attrs[pair.dt.text] = pair.dd.text

                #Get the description
                #There are many cases we need to consider
                #-------------------------------------------------------------------
                descr = soup.select_one("div.summary > div.description")

                #If this description is short, try to find the long one instead
                if "short" in descr['class']:
                    descr = soup.select_one("div.summary > div.description.long")

                #After we find the description div, we need to extract all text from p, as well as bullet points
                #...and concatenate it
                descr = descr.select("p, li")

                prod.description = ""

                for elem in descr:
                    if elem.name == "p":
                        prod.description += elem.text + "\n"
                    elif elem.name == "li":
                        prod.description += "- " + elem.text + "\n"

                prod.description = prod.description.strip()

                #Manufacturer
                prod.manuf = soup.select_one("div.manufacturer meta")['content']

                #See if product has variations
                prod.has_variations = soup.select_one("div.variations") is not None

                message_queue.put_nowait(Message(Message.Type.INFO, f"Created product with SKU {prod.sku}"))
                break
            except KeyboardInterrupt:
                raise KeyboardInterrupt
            except:
                message_queue.put_nowait(Message(Message.Type.INFO, "Retrying..."))
    except: #Accepts keyboard interrupt, or other exceptions
        message_queue.put(Message(Message.Type.ERROR, "Failed at product creation stage"))
        sys.exit()

    #Downloading images
    #--------------------------------------------------------------------------------------------
    try:
        img_path = os.path.join(full_path, f"{product_index:02}_{prod.sku}")
        os.makedirs(img_path)

        product_json = prod.to_json()

        #Thumbnail
        for msg in get_product_thumbnail(product_json['img_url'], prod.sku, img_path):
            message_queue.put_nowait(msg)
            if msg.type == Message.Type.ERROR:
                sys.exit()

        #Slides
        for msg in get_product_slides(product_json['slide_urls'], prod.sku, img_path):
            message_queue.put_nowait(msg)
            if msg.type == Message.Type.ERROR:
                sys.exit()

        #Remove links from JSON and add to list
        del product_json['img_url']
        del product_json['slide_urls']

        message_queue.put_nowait(Message(Message.Type.END, f"Done {product_index:02}"))

        return prod
    except KeyboardInterrupt as e:
        if e.args:
            message_queue.put_nowait(e.args[0])
        else:
            message_queue.put_nowait(Message(Message.Type.ERROR, f"Unknown failure"))

        sys.exit()

#=============================================================================================================

success = [False]*5

def on_success(result):
    success[result[0]] = True

def request_category(category: Category):

    #global success
    #success = fail_mask

    #Creating directories
    #--------------------------------------------------------------------------

    full_path = os.path.join("result", category.path)
    os.makedirs(full_path, exist_ok=True)

    print(f"Created directory {full_path}...")

    #Requesting page
    #--------------------------------------------------------------------------
    print(f"Requesting page {category.url}...")
    soup = request_page(category.url)
    print("Page retrieved successfully")

    #Create workers
    #--------------------------------------------------------------------------
    processes: list[Process] = []
    queues = [Queue() for _ in range(5)]
    finished = [False]*5

    workload = soup.select("ol#sku-list > li")[:5]

    for i, w in enumerate(workload):
        p = Process(target=request_product, args=(i, w.prettify(), full_path, queues[i]))
        p.start()
        processes.append(p)

    print("Created workers")

    #Create layout
    #--------------------------------------------------------------------------
    panel_size = 8

    layout = Layout()
    console = Console()

    layout.split_column(
        Layout(name="0", size=panel_size),
        Layout(name="1", size=panel_size),
        Layout(name="2", size=panel_size),
        Layout(name="3", size=panel_size),
        Layout(name="4", size=panel_size)
    )

    layout_lines = [[] for _ in range(5)]

    def update_layout(i: int):
        layout[str(i)].update(Panel("\n".join(layout_lines[i]), title=f"{i:02}"))

    for i in range(5):
        update_layout(i)

    #Listen for messages from the workers
    #--------------------------------------------------------------------------
    with Live(layout, console=console, refresh_per_second=10) as live:
        while not all(finished):
            try:
                for i in range(5):
                    if not queues[i].empty():

                        #Get message from the queue
                        msg: Message = queues[i].get()

                        #Adds another line of text to the worker's allocated area in the terminal
                        #---------------------------------------------------------
                        def append_line(lines: str):

                            for line in lines.split("\n"):
                                if len(layout_lines[i]) == panel_size - 2:
                                    layout_lines[i] = layout_lines[i][1:] + [line]
                                else:
                                    layout_lines[i].append(line)
                        #---------------------------------------------------------
                        
                        #Downloading images
                        if msg.type == Message.Type.ADVANCE:
                            if msg.contents['cur'] == 0:
                                append_line(f"Downloaded image {msg.contents['cur']+1}/{msg.contents['max']}")
                            else:
                                layout_lines[i] = layout_lines[i][:-1]
                                append_line(f"Downloaded image {msg.contents['cur']+1}/{msg.contents['max']}")
                        else:
                            append_line(msg.contents)

                        #Worker finished
                        if msg.type == Message.Type.END:
                            processes[i].join()
                            finished[i] = True

                        update_layout(i)
                
            except KeyboardInterrupt:
                for i in range(5):
                    if not finished[i]:
                        msg: Message = queues[i].get()
                        layout_lines[i].append(msg.contents)
                        update_layout(i)
                break
#==================================================================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser("Skroutz scraper")
    parser.add_argument("url", action="store", type=str, help="The URL to scrape")
    parser.add_argument("-path", action="store", type=str, required=True, help="Full category path e.g. football/balls. Maps directly to the filesystem, creating any folders if needed")
    args = parser.parse_args()

    if os.path.exists("result"):
        shutil.rmtree("result")

    request_category(Category(args.url, args.path))