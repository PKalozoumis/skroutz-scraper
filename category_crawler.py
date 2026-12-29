from bs4 import BeautifulSoup, Tag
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
import random


from helper import Category, request_image, Product, WorkerGroup, Message, Frontend

from rich.layout import Layout
from rich.panel import Panel
from rich.console import Console, Group
from rich.live import Live


from helper import selenium_request

import re

pid = None
DEBUG_MODE = False

console = Console()
    
#=======================================================================================

def request_page(url: str, *, caching: bool = True, headless: bool = True, handle_errors: bool = True) -> BeautifulSoup:

    if caching:
        if not os.path.isdir("page_cache"):
            os.makedirs("page_cache", exist_ok=True)

        m = re.match(r"^.*/(c|s)/\d+/(([\w\-]+)/f/[\d_]+/)?([\w\-]+\.html)", url)
        filename = (m.group(3) + "-" if m.group(3) else "") + m.group(4)


    # There is no cached copy
    #-------------------------------------------
    if not caching or not os.path.isfile(os.path.join("page_cache", filename)):

        if handle_errors:
            console.print("\n* User, I remember nothing! Welcome to your first playthrough!\n")

        try:
            page = selenium_request(url, headless=headless)
        except HTTPError as e:
            if handle_errors:
                print(f"HTTP error occurred for page: {e.code}")
            else:
                raise e
        except URLError as e:
            if handle_errors:
                print(f"URL error occurred for page: {e.reason}")
            else:
                raise e

        #Cache the page
        if caching:
            with open(os.path.join("page_cache", filename), "w") as f:
                f.write(page)
    
    #Retrieved cached copy
    #-------------------------------------------
    else: 
        if handle_errors:
            console.print(f"\n* User, I remember you're, [red]{filename.upper()}s[/red]!\n")

        with open(os.path.join("page_cache", filename), "r") as f:
            page = f.read()
    
    return BeautifulSoup(page, 'html.parser'), filename

#=========================================================================================

def debug(i: int, data: Tag):
    os.makedirs("debug", exist_ok=True)
    with open(f"debug/{i}.txt", "w") as f:
        f.write(str(data))

def get_product_info(work: Tag, product_index: int = None, *, max_attempts: int = 5, headless: bool = True):
    try:
        prod = Product()

        #Extract name, price, thumbnail, URL from the initial page with all the products
        #---------------------------------------------------------------------------

        list_item = BeautifulSoup(work, "html.parser")
        #yield Message.end("I need to see your balls")
        item = list_item.find("a", class_="js-sku-link pic")
        
        #debug(product_index, item)
        
        card = list_item.find("div", class_="card-content")
        img_elem = item.find("img")

        prod.name = card.select_one("a > h2").text.strip()
        prod.price = card.select_one("div[data-testid='normal-price-container'] > a").text.strip()

        prod.url = "https://skroutz.gr" + item["href"]

        #Thumbnail URL
        if not img_elem.attrs.get("loading", None) == "lazy":
            prod.img_url = img_elem["src"]

            '''
            prod.img = request_image(prod.img_url)

            if prod.img:
                yield Message.info("dista img")
                prod.img.save(f"image.jpg", "jpeg")
            else:
                yield Message.info("kabuuris img")
            '''
        else:
            prod.img_url = None

        #Click the URL to get more information about the product
        #---------------------------------------------------------------------------
        attempts = 1
        
        while True:
            try:
                soup, filename = request_page(prod.url, headless=headless, handle_errors=False)
                if attempts == 1:
                    char_limit = 28
                    yield Message.page(f"{filename[:char_limit]}" + ("..." if len(filename) > char_limit else ""))
                #soup = BeautifulSoup(html, "html.parser")
                #yield Message.info(soup)

                #Product unique identifier
                #-------------------------------------------------------------------
                #Old method from 2025
                prod.sku = soup.select_one("meta[itemprop='sku']")
                if prod.sku is None:
                    #Current method
                    sku_element = soup.select_one("h1.page-title > small.sku-code")
                    if sku_element:
                        prod.sku = re.search(r"[A-Z\d]+", sku_element.get_text().strip()).group()
                if prod.sku is None:
                    #Alt method
                    product_schema = soup.select_one("script#product-schema")
                    if product_schema:
                        prod.sku = re.search(r"\"sku\":\"([A-Z\d]+)", product_schema.text).group(1)
                #if prod.sku is None:
                #    prod.sku = f"uuuhhh uuhh {random.randint()}" 

                #Get URLs for the product's slides
                slides = soup.select("div[class='slide']") # This ensures that we only select the non-customer slides

                prod.slide_urls = []
                for slide in slides:
                    url = slide.img['src']
                    if not url.startswith("https:"):
                        url = "https:" + url
                    prod.slide_urls.append(url)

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
                yield Message.product({
                    'msg': f"Created product with SKU {prod.sku}",
                    'product': prod
                })
                break
            except KeyboardInterrupt:
                yield Message.error("Keyboard interruupt")
                yield Message.end()
            except BaseException as e:
                if DEBUG_MODE:
                    yield Message.error({'msg': str(e), 'type': 'unknown'})
                    yield Message.end()
                    return

                if attempts < max_attempts:
                    yield Message.info(f"Retrying... ({attempts+1}/{max_attempts})")
                    attempts += 1
                else:
                    raise e
    except Exception as e:
        yield Message.error({
            'type': "product",
            'msg': "Failed at product creation stage" if not DEBUG_MODE else str(e),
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
        yield Message.info("Requesting thumbnail...")
        request_image(thumbnail_url).save(os.path.join(img_folder_path, f"{product_sku}_thumbnail.jpg"), "JPEG")

    except:
        yield Message.error({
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
        used_cache = []
        for j, slide in list(enumerate(slide_urls))[start:]:
            slide_path = os.path.join(img_folder_path, f"{product_sku}_slide_{j:02}.jpg")
            
            if not os.path.exists(slide_path):
                request_image(slide).save(slide_path, "JPEG")
                used_cache.append(False)
            else:
                used_cache.append(True)

            yield Message.advance({'cur': j, 'max': len(slide_urls), 'first': first, 'used_cache': used_cache})
            first = False
    except:
        yield Message.error({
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

def work_function(product_index: int, work: Tag, full_path, message_queue: Queue, checkpoint: dict = {'value': 0, 'start': 0, 'product_json': None},
                  *, max_attempts: int = 5, headless: bool = True):
    try:
        if checkpoint['value'] == 0:
            #Product info
            #--------------------------------------------------------------------------------------------
            prod = None

            for msg in get_product_info(work, product_index, max_attempts=max_attempts, headless=headless):
                if msg.type == Message.Type.PRODUCT:
                    message_queue.put_nowait(msg)
                    prod = msg.contents['product']
                elif msg.type == Message.Type.INFO:
                    message_queue.put_nowait(msg)
                elif msg.type == Message.Type.ERROR:
                    raise BaseException(msg)
                elif msg.type == Message.Type.PAGE:
                    message_queue.put_nowait(msg)
                elif msg.type == Message.Type.END: #Debug
                    message_queue.put_nowait(msg)
                    return

            if not prod:
                raise BaseException("But, there was no product. Did you forget to return a message of type PRODUCT?")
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

        message_queue.put_nowait(Message.end(product_json))
    except BaseException as e:
        if e.args:
            if isinstance(e.args[0], Message):
                message_queue.put_nowait(e.args[0])
            else:
                message_queue.put_nowait(Message.error({
                    'type': "unknown",
                    'msg': e.args[0],
                    'data': {}
                }))
        else:
            message_queue.put_nowait(Message.error({
            'type': "unknown",
            'msg': "Unknown failure",
            'data': {}
        }))

        sys.exit()

#=============================================================================================================

# This runs when we address each error of a given category individually
# This only creates one worker, for ONE problematic product
def create_error_recovery_workers(soup: BeautifulSoup, category: Category, error: dict,
                                  *, max_attempts=5, headless: bool = True):

    # In the case of an error, some products were completed and some resulted in error
    # Each product has a fixed null in the products.json file
    # Completed products are written in products.json, while the remaining slots are null
    if os.path.isfile(os.path.join(category.full_path, "products.json")):
        with open(os.path.join(category.full_path, "products.json"), "r") as f:
            products = json.load(f)
    else:
        products = [None]*5

    processes: list[Process] = []
    queues = [Queue()]

    #Find which of the 5 products had the error
    i = error['product_index']

    #Get the problematic product for the page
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

    p = Process(target=work_function,
                args=(i, w.prettify(), category.full_path, queues[0], checkpoint),
                kwargs={
                    'max_attempts': max_attempts,
                    'headless': headless
                }
    )
    p.start()
    processes.append(p)

    product_index_mapping = [error['product_index']]

    print("\nCreated error recovery process\n")

    return WorkerGroup(
        category=category,
        processes=processes,
        products=products,
        product_index_mapping=product_index_mapping,
        queues=queues
    )

#=============================================================================================================

def create_normal_workers(soup: BeautifulSoup, category: Category,
                          *, max_attempts: int = 5, headless: bool = True):

    #Under normal operation, we know all products are initially empty
    products = [None]*5

    processes: list[Process] = []
    queues = [Queue() for _ in range(5)]
    
    workload = soup.select("ol#sku-list > li.cf.card")[:5]

    for i, w in enumerate(workload):
        p = Process(target=work_function,
                    args=(i, w.prettify(), category.full_path, queues[i]),
                    kwargs={
                        'max_attempts': max_attempts,
                        'headless': headless
                    }
        )
        p.start()
        processes.append(p)

    product_index_mapping = list(range(5))

    console.print("\nCreated workers\n")

    return WorkerGroup(
        category=category,
        processes=processes,
        products=products,
        product_index_mapping=product_index_mapping,
        queues=queues
    )

#=============================================================================================================

def request_category(category: Category, error = None,
                     *, caching: bool = True, debug: bool = False, max_attempts: int = 5, headless: bool = True):

    global DEBUG_MODE
    DEBUG_MODE = debug

    #Creating directories
    #--------------------------------------------------------------------------
    os.makedirs(category.full_path, exist_ok=True)

    console.print(f"Created directory [cyan]{category.full_path}[/cyan]")

    #Requesting page
    #--------------------------------------------------------------------------
    console.print(f"Requesting page [cyan]{category.url}[/cyan]")
    soup, _ = request_page(category.url, caching=caching, headless=headless)
    console.print(f"[green]Page retrieved successfully")

    #Create workers
    #--------------------------------------------------------------------------
    if error is not None:
        workers = create_error_recovery_workers(soup, category, error, max_attempts=max_attempts, headless=headless)    
    else:
        workers = create_normal_workers(soup, category, max_attempts=max_attempts, headless=headless)

    nprocs = len(workers)

    # Frontend stuff
    #-------------------------------------------------------------------------------
    frontend = Frontend(nprocs)
    def update_layout(i):
        page_filename = frontend.page_filenames[i]
        frontend.update_layout(
            f"Product {workers.product_index_mapping[i]:02} of {category.path}{f' ({page_filename})' if page_filename else ''}{' (error recovery)' if error is not None else ''}",
            i
        )
    for i in range(nprocs):
        update_layout(i)

    #-------------------------------------------------------------------------------

    #Main loop
    with Live(frontend.layout, console=frontend.console, refresh_per_second=10) as live:
        while not all(workers.finished):
            try:
                for i in range(nprocs):
                    if msg := workers.recv(i):
                        workers.message_handler(msg, i, frontend)
                        update_layout(i)
                
            except KeyboardInterrupt:
                for i in range(nprocs):
                    if not workers.finished[i] and (msg := workers.recv(i)):
                        workers.message_handler(msg, i, frontend)
                        update_layout(i)
                #break
                sys.exit()

    #for _ in range(9):
    #    print("\033[2K\033[1A", end="")
    #print("\033[2K", end="")

    workers.dump_errors(error)
    workers.store_products()

#==================================================================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser("Skroutz scraper")
    parser.add_argument("url", action="store", type=str, help="The URL to scrape")
    parser.add_argument("-path", action="store", type=str, required=True, help="Full category path e.g. football/balls. Maps directly to the filesystem, creating any folders if needed")
    args = parser.parse_args()

    if os.path.exists("result"):
        shutil.rmtree("result")

    request_category(Category(args.url, args.path))