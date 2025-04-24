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
    
#==================================================================================================

def get_category_images(prod_list, full_path):
    json_list = []

    with Progress(
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.completed}/{task.total}"),
    ) as progress:
        num_images = sum([len(prod.slide_urls) for prod in prod_list])
        task = progress.add_task("Downloading images...", total=num_images, start=True)

        for i, product in enumerate(prod_list):
            img_path = os.path.join(full_path, f"{i:02}_{product.sku}")
            os.makedirs(img_path)

            product_json = product.to_json()

            #Download images
            request_image(product_json['img_url']).save(os.path.join(img_path, f"{product.sku}_thumbnail.jpg"), "JPEG")

            for j, slide in enumerate(product_json['slide_urls']):
                request_image(slide).save(os.path.join(img_path, f"{product.sku}_slide_{j:02}.jpg"), "JPEG")
                progress.update(task, advance=1)

            #Remove links from JSON and add to list
            del product_json['img_url']
            del product_json['slide_urls']

            json_list.append(product_json)

    #Write JSON for all the products of this category
    #The products as written in order of appearance in the webpage
    print("Writing products.json...")
    with open(os.path.join(full_path, "products.json"), "w") as f:
        json.dump(json_list, f, indent="\t", ensure_ascii=False)

#=========================================================================================

def request_product(process_id: int, work, full_path, message_queue: Queue):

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

            prod.sku = soup.select_one("meta[itemprop='sku']")['content']

            slides = soup.select("div[class='slide']") # This ensures that we only select the non-customer slides

            prod.slide_urls = ["https:" + slide.img['src'] for slide in slides]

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
            descr = descr.select("p, li")

            prod.description = ""

            for elem in descr:
                if elem.name == "p":
                    prod.description += elem.text + "\n"
                elif elem.name == "li":
                    prod.description += "- " + elem.text + "\n"

            prod.description = prod.description.strip()

            prod.manuf = soup.select_one("div.manufacturer meta")['content']
            prod.has_variations = soup.select_one("div.variations") is not None

            break
        except KeyboardInterrupt:
            message_queue.put(Message(Message.Type.INFO, "Failed"))
            sys.exit()
        except:
            message_queue.put_nowait(Message(Message.Type.INFO, "Retrying..."))


    message_queue.put_nowait(Message(Message.Type.INFO, f"Created product with SKU {prod.sku}"))
    
    #message_queue.put_nowait(Message(Message.Type.END, f"Done {process_id:02}"))

    #Downloading images
    #--------------------------------------------------------------------------------------------
    img_path = os.path.join(full_path, f"{process_id:02}_{prod.sku}")
    os.makedirs(img_path)

    product_json = prod.to_json()

    

    #Download thumbnail
    message_queue.put_nowait(Message(Message.Type.INFO, "Requesting thumbnail..."))
    request_image(product_json['img_url']).save(os.path.join(img_path, f"{prod.sku}_thumbnail.jpg"), "JPEG")
    #message_queue.put_nowait(Message(Message.Type.INFO, "Got thumbnail"))

    #message_queue.put_nowait(Message(Message.Type.MAKE_PROGRESS_BARS, len(product_json['slide_urls'] + 1)))

    #Download slides
    for j, slide in enumerate(product_json['slide_urls']):
        request_image(slide).save(os.path.join(img_path, f"{prod.sku}_slide_{j:02}.jpg"), "JPEG")
        message_queue.put_nowait(Message(Message.Type.ADVANCE, {'cur': j, 'max': len(product_json['slide_urls'])}))
        #message_queue.put_nowait(Message(Message.Type.ADVANCE))

    #Remove links from JSON and add to list
    del product_json['img_url']
    del product_json['slide_urls']

    message_queue.put_nowait(Message(Message.Type.END, f"Done {process_id:02}"))

    return prod

    '''
    #Write JSON for all the products of this category
    #The products as written in order of appearance in the webpage
    print("Writing products.json...")
    with open(os.path.join(full_path, "products.json"), "w") as f:
        json.dump(json_list, f, indent="\t", ensure_ascii=False)
    '''

#=============================================================================================================

success = [False]*5

def on_success(result):
    success[result[0]] = True

def request_category(category: Category):

    #global success
    #success = fail_mask

    full_path = os.path.join("result", category.path)
    os.makedirs(full_path, exist_ok=True)

    print(f"Created directory {full_path}...")

    print(f"Requesting page {category.url}...")
    soup = request_page(category.url)
    workload = soup.select("ol#sku-list > li")[:5]
    print("Page retrieved successfully")

    processes: list[Process] = []

    queues = [Queue() for _ in range(5)]

    for i, w in enumerate(workload):
        p = Process(target=request_product, args=(i, w.prettify(), full_path, queues[i]))
        p.start()
        processes.append(p)

    print("Created workers")

    #result = pool.map(create_product, map(methodcaller("prettify"), work[:5]))

    finished = [False]*5

    layout = Layout()
    console = Console()

    panel_size = 8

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

    with Live(layout, console=console, refresh_per_second=10) as live:
        try:
            while not all(finished):
                for i in range(5):
                    if not queues[i].empty():
                        msg: Message = queues[i].get()

                        #---------------------------------------------------------
                        def append_line(line: str):
                            if len(layout_lines[i]) == panel_size - 2:
                                layout_lines[i] = layout_lines[i][1:] + [line]
                            else:
                                layout_lines[i].append(line)
                        #---------------------------------------------------------
                        
                        if msg.type == Message.Type.ADVANCE:
                            if msg.contents['cur'] == 0:
                                append_line(f"Downloaded image {msg.contents['cur']+1}/{msg.contents['max']}")
                            else:
                                layout_lines[i] = layout_lines[i][:-1]
                                append_line(f"Downloaded image {msg.contents['cur']+1}/{msg.contents['max']}")
                        else:
                            append_line(msg.contents)

                        if msg.type == Message.Type.END:
                            processes[i].join()
                            finished[i] = True

                        update_layout(i)
                    
        except KeyboardInterrupt:
            pass
#==================================================================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser("Skroutz scraper")
    parser.add_argument("url", action="store", type=str, help="The URL to scrape")
    parser.add_argument("-path", action="store", type=str, required=True, help="Full category path e.g. football/balls. Maps directly to the filesystem, creating any folders if needed")
    args = parser.parse_args()

    if os.path.exists("result"):
        shutil.rmtree("result")

    request_category(Category(args.url, args.path))