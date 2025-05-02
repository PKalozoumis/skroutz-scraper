#https://woocommerce.github.io/woocommerce-rest-api-docs/

from dotenv import load_dotenv
import os
import json
from itertools import chain
from woocommerce import API
from multiprocessing import Process, Pipe

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv("credentials.env")

#=============================================================================================================

wc = API(
    url = os.getenv("WP_URL"),
    consumer_key = os.getenv("WP_CONSUMER_KEY"),
    consumer_secret = os.getenv("WP_CONSUMER_SECRET"), #🤫
    version = "wc/v3",
    verify_ssl=False,
    timeout=10
)

#=============================================================================================================

def worker(category: dict, parent: int, conn):

    category_mapping = {}

    resp = wc.post("products/categories", {
        'name': category['name'],
        'slug': category['slug'],
        'parent': parent
    })

    data = resp.json()

    id = None

    if resp.ok:
        id = data['id']
        print(f"Created {'parent' if parent == 0 else 'child'} category \"{category['name']}\" with ID {id}")            
    else:
        if data['code'] == 'term_exists':
            id = data['data']['resource_id']
            print(f"There is already a category with the name {category['name']} and ID {id}")

    assert id is not None

    category_mapping[category['path']] = id

    #Create processes for the children categories, if this category is not a leaf
    if 'children' in category:
        procs = []
        conns = []

        for child in category['children']:
            parent_conn, child_conn = Pipe()
            p = Process(target=worker, args=(child, id, child_conn))
            p.start()
            procs.append(p)
            conns.append(parent_conn)

        for c, p in zip(conns, procs):
            p.join()

            #Get the category mapping from the child
            category_mapping = {**category_mapping, **c.recv()}

    conn.send(category_mapping)

#=============================================================================================================

with open("categories.json", "r") as f:
    cats = json.load(f)

procs = []
conns = []

for parent in cats:
    parent_conn, child_conn = Pipe()
    p = Process(target=worker, args=(parent, 0, child_conn))
    p.start()
    procs.append(p)
    conns.append(parent_conn)

res = {}

for c, p in zip(conns, procs):
    p.join()
    res = {**res, **c.recv()}

with open("category_mapping.json", "w") as f:
    json.dump(res, f, indent="\t", ensure_ascii=False)