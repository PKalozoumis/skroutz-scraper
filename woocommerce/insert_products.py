#https://woocommerce.com/document/product-csv-importer-exporter/
#Example CSV: https://github.com/woocommerce/woocommerce/blob/trunk/plugins/woocommerce/sample-data/sample_products.csv
#Schema: https://github.com/woocommerce/woocommerce/wiki/Product-CSV-Import-Schema#csv-columns-and-formatting
#https://woocommerce.com/document/product-csv-importer-exporter/#product-csv-import-schema

#If you want to use rest api: https://woocommerce.github.io/woocommerce-rest-api-docs/#products

import pandas as pd
import os
import random
import sys
import json
from wc_helper import get_products
import json
from woocommerce import API
import urllib3
from dotenv import load_dotenv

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

csv_data = []

with open("category_mapping.json", "r") as f:
    category_mapping = json.load(f)

with open("image_mapping.json", "r") as f:
    image_mapping = json.load(f)

for product, path, i in get_products():
    #Get the category name
    #---------------------------------------------------------------------------
    top_level_cat = category_mapping[path.split("/")[0]]
    full_cat = category_mapping[path]

    data = {
        'name': product['name'],
        'SKU': product['sku'],
        'short_description': product['description'],
        'regular_price': product['price'].translate(str.maketrans(',', '.', '€')).strip(),
        'type': 'simple',
        'manage_stock': True,
        'stock_quantity': random.randint(2, 28),
        'categories': [{'id': full_cat}],
        'images': [],
        'attributes': [],
        'status': 'publish',
    }

    #Attributes
    #-------------------------------------------------------------------------------
    #There are two types of attributes:
    #   Global: They have an ID. They are one of the pre-created attributes that can be used across products
    #   Non-global: They have no ID. They are specific to this product
    #Either can be (optionally) used for variations

    #For now, we're creating non-global attributes
    data['attributes'] = [{'name': attr, 'options': [value]} for attr, value in product['attributes'].items()]

    #Get product images
    #-------------------------------------------------------------------------------
    images = sorted(os.listdir(os.path.join("../result", path, f"{i:02}_{product['sku']}")))
    url_prefix = "https://localhost/wordpress/wp-content/uploads/2025/04/"

    data['images'] = [{'id': image_mapping[img]} for img in images[0:-1]] #We are skipping the thumbnail

    #Insert data
    #-------------------------------------------------------------------------------
    resp = wc.post("products", data)
    resp_data = resp.json()

    if resp.ok:
        print(f"Added product \"{product['name']}\" successfully")
        #return (product['name'], resp_data['id'])
    else:
        print(resp_data)
        #print(f"There is already a brand with the name {product['name']} and ID {resp_data['data']['resource_id']}")
        #return (product['name'], resp_data['data']['resource_id'])


