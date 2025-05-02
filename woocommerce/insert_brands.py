#I'll be using the woocommerce API
#https://woocommerce.github.io/woocommerce-rest-api-docs
#https://github.com/woocommerce/woocommerce/blob/trunk/docs/rest-api/getting-started.md
#Brands are not documented in the woocommerce API, because they're treated as categories for some fucking reason (stupid)

import os
import json
import requests
from dotenv import load_dotenv
import sys
import urllib3
from multiprocessing import Pool

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv("credentials.env")

endpoint = "/wp-json/wc/v3/products/brands"
url = os.getenv('WP_URL') + endpoint

username = os.getenv('WP_CONSUMER_KEY')
password = os.getenv('WP_CONSUMER_SECRET')
auth = (username, password)

def get_products():
    for dir, subdirs, files in os.walk("../result"):
        for file in files:
            if file == "products.json":
                with open(os.path.join(dir, file), "r") as f:
                    products = json.load(f)

                yield from products

manufs = set()

for product in get_products():
    manufs.add(product['manufacturer'])
    
manufs -= {None}

def worker(brand: str):
    resp = requests.post(url, auth=auth, data={'name': brand}, verify=False)
    if resp.ok:
        print(f"Added brand \"{brand}\" successfully")
        return (brand, resp.json()['id'])
    else:
        #Brand id: data['data']['resource_id']
        print(f"Failed to create brand \"{brand}\": {resp.json()['message']}")
        return None


with Pool(processes=len(list(manufs))) as pool:
    res = pool.map(worker, manufs)

mapping_list = [x for x in res if x is not None]

if mapping_list:
    mapping = dict(mapping_list)
    print(mapping)
    with open("brand_mapping.json", "w") as f:
        json.dump(mapping, f, indent="\t", ensure_ascii=False)