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
import traceback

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
        PRODUCT = 5

    type: Type = None
    contents: Any = None
    
#=======================================================================================

def request_page(url: str, *, caching: bool = True) -> BeautifulSoup:

    if caching:
        if not os.path.isdir("page_cache"):
            os.makedirs("page_cache", exist_ok=True)

        m = re.match("^.*/c/\d+/(([\w\-]+)/f/[\d_]+/)?([\w\-]+\.html)", url)
        filename = (m.group(2) + "-" if m.group(2) else "") + m.group(3)
    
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

def get_product_info(work):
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
        attempts = 1
        max_attempts = 5
        
        while True:
            try:
                soup = selenium_request(prod.url, 'Chrome')

                #Product unique identifier
                prod.sku = soup.select_one("meta[itemprop='sku']")['content']

                #Get URLs for the product's slides
                slides = soup.select("div[class='slide']") # This ensures that we only select the non-customer slides
                prod.slide_urls = ["https:" + slide.img['src'] for slide in slides]

                #Product attributes
                # (body > div[data-hypernova-key='SkuPage'] > main.scrollable > div.specs-container > div.specs-container div.specs-details)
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
                # (body > div[data-hypernova-key='SkuPage'] > main.scrollable > div.specs-container > div.manufacturer)
                manuf_element = soup.select_one("div.manufacturer meta")
                if manuf_element:
                    prod.manuf = manuf_element['content']

                #See if product has variations
                prod.has_variations = soup.select_one("div.variations") is not None

                #message_queue.put_nowait(Message(Message.Type.INFO, f"Created product with SKU {prod.sku}"))
                yield Message(Message.Type.PRODUCT, {
                    'msg': f"Created product with SKU {prod.sku}",
                    'product': prod
                })
                break
            except KeyboardInterrupt:
                raise KeyboardInterrupt
            except:
                if attempts < max_attempts:
                    yield Message(Message.Type.INFO, f"Retrying... ({attempts+1}/{max_attempts})")
                    attempts += 1
                else:
                    raise BaseException
    except:
        yield Message(Message.Type.ERROR, {
            'type': "product",
            'msg': "Failed at product creation stage",
            'data': {}
        })
    '''
    except KeyboardInterrupt:
        raise KeyboardInterrupt(Message(Message.Type.ERROR, {
            'type': "product",
            'msg': "Failed at product creation stage",
            'data': {}
        }))
    '''

#=========================================================================================

# The image download stages are separate functions
# because we need to be able to run them individually if they failed

def get_product_thumbnail(thumbnail_url: str, product_sku: str, img_folder_path: str):
    try:
        yield Message(Message.Type.INFO, "Requesting thumbnail...")
        request_image(thumbnail_url).save(os.path.join(img_folder_path, f"{product_sku}_thumbnail.jpg"), "JPEG")

    except:
        yield Message(Message.Type.ERROR, {
            'type': "thumbnail",
            'msg': "Failed at thumbnail stage",
            'data': {}
        })
    '''
    except KeyboardInterrupt:
        #The keyboard interrupt is something that can happen anywhere
        #It needs to be controller by outer code
        raise KeyboardInterrupt(Message(Message.Type.ERROR, {
            'type': "thumbnail",
            'msg': "Failed at thumbnail stage",
            'data': {}
        }))
    '''
    

#=========================================================================================

def get_product_slides(slide_urls: list[str], product_sku: str, img_folder_path: str, start: int = 0):
    try:
        first = True
        for j, slide in list(enumerate(slide_urls))[start:]:
            request_image(slide).save(os.path.join(img_folder_path, f"{product_sku}_slide_{j:02}.jpg"), "JPEG")
            yield Message(Message.Type.ADVANCE, {'cur': j, 'max': len(slide_urls), 'first': first})
            first = False
    except:
        yield Message(Message.Type.ERROR,{
            'type': "slide",
            'msg': f"Failed at slide stage ({j}/{len(slide_urls)} downloaded)",
            'data': {'start': j}
        })
    '''
    except KeyboardInterrupt:
        #The keyboard interrupt is something that can happen anywhere
        #It needs to be controller by outer code
        raise KeyboardInterrupt(Message(Message.Type.ERROR,{
            'type': "slide",
            'msg': f"Failed at slide stage ({j}/{len(slide_urls)} downloaded)",
            'data': {'start': j}
        }))
    '''
    

#=========================================================================================

def work_function(product_index: int, work, full_path, message_queue: Queue, checkpoint: dict = {'value': 0, 'start': 0, 'product_json': None}):
    try:
        if checkpoint['value'] == 0:
            #Product info
            #--------------------------------------------------------------------------------------------
            for msg in get_product_info(work):
                if msg.type == Message.Type.PRODUCT:
                    message_queue.put_nowait(msg)
                    prod = msg.contents['product']
                elif msg.type == Message.Type.INFO:
                    message_queue.put_nowait(msg)
                elif msg.type == Message.Type.ERROR:
                    raise BaseException(msg)
            
            product_json = prod.to_json()

        if checkpoint['value'] <= 1:
            if checkpoint['value'] == 1:
                message_queue.put_nowait(Message(Message.Type.INFO, "Recovering from thumbnail stage"))
                product_json = checkpoint['product_json']

            #Image directory
            #--------------------------------------------------------------------------------------------
            img_path = os.path.join(full_path, f"{product_index:02}_{product_json['sku']}")
            os.makedirs(img_path, exist_ok=True)

            #Thumbnail
            #--------------------------------------------------------------------------------------------
            for msg in get_product_thumbnail(product_json['img_url'], product_json['sku'], img_path):
                if msg.type == Message.Type.ERROR:
                    msg.contents['data']['img_url'] = product_json['img_url']
                    msg.contents['data']['slide_urls'] = product_json['slide_urls']
                    del product_json['img_url']
                    del product_json['slide_urls']
                    msg.contents['data']['product'] = product_json

                    raise BaseException(msg)

                message_queue.put(msg)

        if checkpoint['value'] <= 2:
            if checkpoint['value'] == 2:
                product_json = checkpoint['product_json']
                img_path = os.path.join(full_path, f"{product_index:02}_{product_json['sku']}")
                os.makedirs(img_path, exist_ok=True)
                message_queue.put(Message(Message.Type.INFO, "Recovering from slides stage"))
                #message_queue.put_nowait(Message(Message.Type.INFO, str(checkpoint)))

            #Slides
            #--------------------------------------------------------------------------------------------
            for msg in get_product_slides(product_json['slide_urls'], product_json['sku'], img_path, checkpoint['start']):
                if msg.type == Message.Type.ERROR:
                    msg.contents['data']['slide_urls'] = product_json['slide_urls'][msg.contents['data']['start']:]
                    del product_json['img_url']
                    del product_json['slide_urls']
                    msg.contents['data']['product'] = product_json

                    raise BaseException(msg)

                message_queue.put(msg)

        #Remove links from JSON and add to list
        #--------------------------------------------------------------------------------------------
        del product_json['img_url']
        del product_json['slide_urls']

        message_queue.put_nowait(Message(Message.Type.END, product_json))
    except BaseException as e:
        if e.args:
            message_queue.put_nowait(e.args[0])
        else:
            message_queue.put_nowait(Message(Message.Type.ERROR,{
            'type': "unknown",
            'msg': f"Unknown failure",
            'data': {}
        }))

        sys.exit()

#=============================================================================================================

def request_category(category: Category, error = None):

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

    #Error recovery mode
    #--------------------------------------------------------------------------
    if error is not None:
        if os.path.isfile(os.path.join(full_path, "products.json")):
            with open(os.path.join(full_path, "products.json"), "r") as f:
                products = json.load(f)
        else:
            products = [None]*5

        processes: list[Process] = []
        queues = [Queue()]
        finished = [False]

        i = error['product_index']
        w = soup.select("ol#sku-list > li")[i]

        #Determine checkpoint
        match error['error_type']:
            case 'product': checkpoint = {'value': 0, 'start': 0}
            case 'thumbnail':
                product_json = products[i]
                product_json['img_url'] = error['img_url']
                product_json['slide_urls'] = error['slide_urls']
                checkpoint = {'value': 1, 'product_json': products[i], 'start': 0}
            case 'slide':
                product_json = products[i]
                product_json['img_url'] = None
                product_json['slide_urls'] = [None]*error['start'] + error['slide_urls']
                checkpoint = {'value': 2, 'start': error['start'], 'product_json': products[i]}

        p = Process(target=work_function, args=(i, w.prettify(), full_path, queues[0], checkpoint))
        p.start()
        processes.append(p)

        product_index_mapping = [error['product_index']]

        print("Created error recovery process")

    #Create workers
    #--------------------------------------------------------------------------
    else:
        products = [None]*5

        processes: list[Process] = []
        queues = [Queue() for _ in range(5)]
        finished = [False]*5

        workload = soup.select("ol#sku-list > li")[:5]

        for i, w in enumerate(workload):
            p = Process(target=work_function, args=(i, w.prettify(), full_path, queues[i]))
            p.start()
            processes.append(p)

        product_index_mapping = list(range(5))

        print("Created workers")

    nprocs = len(processes)

    #Create layout
    #--------------------------------------------------------------------------
    panel_size = 8

    layout = Layout()
    console = Console()

    layout.split_column(*[Layout(name=str(i), size=panel_size) for i in range(nprocs)])
    layout_lines = [[] for _ in range(nprocs)]

    def update_layout(i: int):
        layout[str(i)].update(Panel("\n".join(layout_lines[i]),
            title=f"Product {product_index_mapping[i]:02} of {category.path}{ ' (error recovery)' if error is not None else ''}",
            title_align="left"
        ))

    for i in range(nprocs):
        update_layout(i)

    #--------------------------------------------------------------------------
    def append_line(lines: str, i: int):

        for line in lines.split("\n"):
            if len(layout_lines[i]) == panel_size - 2:
                layout_lines[i] = layout_lines[i][1:] + [line]
            else:
                layout_lines[i].append(line)
    
    #-------------------------------------------------------------------------------
    errors = []

    def message_handler(msg: Message, i: int):
        try:
            match msg.type:
                case Message.Type.ERROR:
                    append_line(msg.contents['msg'], i)

                    error_state = {}
                    error_state['product_index'] = product_index_mapping[i]
                    error_state['message'] = msg.contents['msg']

                    assert(isinstance(msg, Message))

                    match msg.contents['type']:
                        case 'product':
                            error_state['error_type'] = 'product'
                        case 'thumbnail':
                            error_state['error_type'] = 'thumbnail' 
                            error_state['img_url'] = msg.contents['data']['img_url']
                            error_state['start'] = 0
                            error_state['slide_urls'] = msg.contents['data']['slide_urls']
                            products[product_index_mapping[i]] = msg.contents['data']['product']
                        case 'slide':
                            try:
                                error_state['error_type'] = 'slide'
                                error_state['start'] = msg.contents['data']['start']
                                error_state['slide_urls'] = msg.contents['data']['slide_urls']
                                products[product_index_mapping[i]] = msg.contents['data']['product']
                            except:
                                print(msg.contents)
                        case 'unknown':
                            error_state['error_type'] = 'product'

                    errors.append(error_state)
                    finished[i] = True

                case Message.Type.ADVANCE:
                    if msg.contents['first']:
                        append_line(f"Downloaded image {msg.contents['cur']+1}/{msg.contents['max']}", i)
                    else:
                        layout_lines[i] = layout_lines[i][:-1]
                        append_line(f"Downloaded image {msg.contents['cur']+1}/{msg.contents['max']}", i)
                case Message.Type.END:
                    append_line("Done", i)
                    processes[i].join()
                    finished[i] = True
                    products[product_index_mapping[i]] = msg.contents
                case Message.Type.PRODUCT:
                    append_line(msg.contents['msg'], i)
                case _:
                    append_line(msg.contents, i)

        except BaseException as e:
            traceback.print_exc()
    #-------------------------------------------------------------------------------

    #Main loop
    with Live(layout, console=console, refresh_per_second=10) as live:
        while not all(finished):
            try:
                for i in range(nprocs):
                    if not queues[i].empty():
                        msg = queues[i].get()
                        assert(isinstance(msg, Message))
                        message_handler(msg, i)
                        update_layout(i)
                
            except KeyboardInterrupt:
                for i in range(nprocs):
                    if not finished[i]:
                        msg = queues[i].get()
                        assert(isinstance(msg, Message))
                        message_handler(msg, i)
                        update_layout(i)
                break

    #Once everything is done, write products and errors to files
    #--------------------------------------------------------------------------------------

    #Remove the handled error from the error file
    if error is not None:
        with open(os.path.join(full_path, "errors.json"), "r") as f:
            error_file = json.load(f)
        
        errors = error_file[1:] + errors

        if len(errors) == 0:
            os.remove(os.path.join(full_path, "errors.json"))

    if len(errors) > 0:
        with open(os.path.join(full_path, "errors.json"), "w") as f:
            json.dump(errors, f, indent="\t", ensure_ascii=False)

    with open(os.path.join(full_path, "products.json"), "w") as f:
        json.dump(products, f, indent="\t", ensure_ascii=False)

#==================================================================================================

def error_recovery(category: Category):
    pass
    '''
    try:
        full_path = os.path.join("result", category.path)

        print(f"Requesting page {category.url}...")
        soup = request_page(category.url)
        print("Page retrieved successfully")

        workload = soup.select("ol#sku-list > li")[:5]

        with open(os.path.join(full_path, "errors.json"), "r") as f:
            errors = json.load(f)

        products_file = open(os.path.join(full_path, "products.json", "rw"))
        products = products_file.read()

        for error in errors:
            i = error['product_index']
            w = workload[i]
            queue = Queue()
            p = Process(target=work_function, args=(i, w.prettify(), full_path, queue))
            p.start()     

        json.dump(products, products_file)
        products_file.close()
    except:
        pass
    '''

#==================================================================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser("Skroutz scraper")
    parser.add_argument("url", action="store", type=str, help="The URL to scrape")
    parser.add_argument("-path", action="store", type=str, required=True, help="Full category path e.g. football/balls. Maps directly to the filesystem, creating any folders if needed")
    args = parser.parse_args()

    if os.path.exists("result"):
        shutil.rmtree("result")

    request_category(Category(args.url, args.path))