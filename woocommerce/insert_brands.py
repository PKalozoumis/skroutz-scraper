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
from woocommerce import API
from wc_helper import get_products

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv("credentials.env")

wc = API(
    url = os.getenv("WP_URL"),
    consumer_key = os.getenv("WP_CONSUMER_KEY"),
    consumer_secret = os.getenv("WP_CONSUMER_SECRET"), #🤫
    version = "wc/v3",
    verify_ssl=False,
    timeout=10
)

manufs = set()

for product, path, _ in get_products():
    manufs.add(product['manufacturer'])
    
manufs -= {None}

def worker(brand: str):
    resp = wc.post("products/brands", {
        'name': brand
    })

    data = resp.json()

    if resp.ok:
        print(f"Added brand \"{brand}\" successfully")
        return (brand, data['id'])
    else:
        print(f"There is already a brand with the name {brand} and ID {data['data']['resource_id']}")
        return (brand, data['data']['resource_id'])


with Pool(processes=len(list(manufs))) as pool:
    res = pool.map(worker, manufs)

mapping_list = [x for x in res if x is not None]

if mapping_list:
    mapping = dict(mapping_list)
    with open("brand_mapping.json", "w") as f:
        json.dump(mapping, f, indent="\t", ensure_ascii=False)