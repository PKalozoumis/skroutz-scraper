import requests
import os
import sys
from wc_helper import Session, get_products, split_batches
import random
import json
from multiprocessing import Process, Pipe, Pool
import argparse
from functools import partial
from operator import methodcaller
from itertools import chain
from rich.console import Console

console = Console()

#==========================================================================================================

def image_worker(sess: Session, image_path: str, file: str):
    with open(image_path, "rb") as img:
        fname = file if file.startswith("productimage_") else "productimage_" + file
        headers = {
            'Content-Disposition': f'attachment; filename={"productimage_" + fname}',
            'Content-Type': 'image/jpeg'
        }

        # Make the request to upload the image
        resp = requests.post(sess.url + "/wp-json/wp/v2/media", auth=sess.auth.wp_auth, data=img.read(), headers=headers, verify=False)

    # Check if the upload was successful
    if resp.ok:
        image_data = resp.json()
        id = image_data['id']
        print(f"Image {file} uploaded successfully with ID {id}!")
        return (file, id)
    else:
        print(f"Failed to upload image {file}: {resp.status_code}")
        print(resp.json())
        return (file, None)

#----------------------------------------------------------------------

def insert_images(sess: Session):

    work = []

    for dir, subdirs, files in os.walk("../result"):
        for file in files:
            if file.endswith("jpg"):
                work.append((os.path.join(dir, file), file))

    with Pool(processes=min(50, len(work))) as pool:
        res = pool.starmap(partial(image_worker, sess), work)

    sess.mapping.image_mapping = dict(res)
    sess.mapping.refresh()
    sess.mapping.save()

#==========================================================================================================

def insert_products(sess: Session):
    
    #We want to map natural attribute names to their IDs
    with open("attributes.json", "r") as f:
        attribute_data = json.load(f)['filters']

    batches = split_batches(list(get_products()), 25)

    for batch in batches:
        batch_data = []
        for product, path, i in batch:
            #Get the category name
            #---------------------------------------------------------------------------
            top_level_cat = sess.mapping.category_mapping[path.split("/")[0]]
            full_cat = sess.mapping.category_mapping[path]

            data = {
                'name': product['name'],
                'sku': product['sku'],
                'short_description': product['description'],
                'regular_price': product['price'].translate(str.maketrans(',', '.', '€')).strip(),
                'type': 'simple',
                'manage_stock': True,
                'stock_quantity': random.randint(2, 28),
                'categories': [{'id': full_cat}],
                'brands': [{'id': sess.mapping.brand_mapping[product['manufacturer']]}] if product['manufacturer'] is not None else [],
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

            category_attribute_data = dict(map(lambda dic: (dic['name'], sess.mapping.attribute_mapping["pa_" + dic['slug']]), attribute_data[path]))

            for attr, value in product['attributes'].items():

                #If this attribute is a global attribute of its category
                if attr in category_attribute_data:
                    data['attributes'].append({
                        'id': category_attribute_data[attr],
                        'options': [value],
                        'visible': True
                    })
                else:
                    data['attributes'].append({
                        'name': attr,
                        'options': [value],
                        'visible': True
                    })

            #Get product images
            #-------------------------------------------------------------------------------
            images = sorted(os.listdir(os.path.join("../result", path, f"{i:02}_{product['sku']}")))

            data['images'] = [{'id': sess.mapping.image_mapping[img]} for img in images[0:-1]] #We are skipping the thumbnail

            #Add to batch
            batch_data.append(data)

        #Send batch
        #-------------------------------------------------------------------------------
        resp = sess.wc.post("products/batch", {'create': batch_data})
        resp_data = resp.json()

        if resp.ok:
            for status in resp_data['create']:
                id = status['id']
                if 'error' in status:
                    if status['error']['code'] == "woocommerce_rest_product_not_created":
                        print(f"Could not create product: {status['error']['messafe']}")
                else:
                    print(f"Added product \"{status['name']}\" successfully with ID {id}")
                    sess.mapping.product_mapping[status['name']] = id
                #return (product['name'], resp_data['id'])
        else:
            print(resp_data)
            #print(f"There is already a brand with the name {product['name']} and ID {resp_data['data']['resource_id']}")
            #return (product['name'], resp_data['data']['resource_id'])

    sess.mapping.save()

#==========================================================================================================

def insert_categories(sess: Session):

    #START LOCAL FUNCTION
    #------------------------------------------------------------------------
    def worker(category: dict, parent: int, conn):
        category_mapping = {}

        resp = sess.wc.post("products/categories", {
            'name': category['name'],
            'slug': category['path'].replace('/', '-'),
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

    #------------------------------------------------------------------------
    #END LOCAL FUNCTION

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

    sess.mapping.category_mapping = res
    sess.mapping.save()

#==========================================================================================================

def brands_worker(sess: Session, brand: str):
    resp = sess.wc.post("products/brands", {
        'name': brand
    })

    data = resp.json()

    if resp.ok:
        print(f"Added brand \"{brand}\" successfully")
        return (brand, data['id'])
    else:
        print(f"There is already a brand with the name {brand} and ID {data['data']['resource_id']}")
        return (brand, data['data']['resource_id'])
    
#---------------------------------------------------------------------

def insert_brands(sess: Session):
    manufs = set()

    for product, path, _ in get_products():
        manufs.add(product['manufacturer'])
        
    manufs -= {None}

    with Pool(processes=len(list(manufs))) as pool:
        res = pool.map(partial(brands_worker, sess), manufs)

    mapping_list = [x for x in res if x is not None]

    if mapping_list:
        sess.mapping.brand_mapping = dict(mapping_list)
        sess.mapping.save()

#==================================================================================================================

def insert_attributes(sess: Session):

    attributes_list = []

    #Preprocess attribute data
    #---------------------------------------------------------------------------
    with open("attributes.json", "r") as f:
        attribute_data = json.load(f)['filters']

    for category_name, attributes in attribute_data.items():
        for attribute in attributes:
            attribute['name'] += f" {category_name}"
            attributes_list.append(attribute)

    #Send batch
    #-------------------------------------------------------------------------------
    for batch in split_batches(attributes_list, 100):
        resp = sess.wc.post("products/attributes/batch", {'create': batch})
        resp_data = resp.json()

        if resp.ok:
            for status in resp_data['create']:
                id = status['id']
                print(f"Added attribute \"{status['slug']}\" successfully with ID {id}")
                sess.mapping.attribute_mapping[status['slug']] = id
                #return (product['name'], resp_data['id'])
        else:
            #Possible errors
            #   woocommerce_rest_cannot_create: Slug is too long (28 characters max)
            print(resp_data)
            #print(f"There is already a brand with the name {product['name']} and ID {resp_data['data']['resource_id']}")
            #return (product['name'], resp_data['data']['resource_id'])

    sess.mapping.save()

#==================================================================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", action="store_true", default=False)
    parser.add_argument("--categories", action="store_true", default=False)
    parser.add_argument("--brands", action="store_true", default=False)
    parser.add_argument("--products", action="store_true", default=False)
    parser.add_argument("--attributes", action="store_true", default=False)
    args = parser.parse_args()

    actions = [
        (args.images, insert_images),
        (args.categories, insert_categories),
        (args.brands, insert_brands),
        (args.products, insert_products),
        (args.attributes, insert_attributes),
    ]

    if all([not t[0] for t in actions]):
        print("But, there was nothing to insert")
    else:
        sess = Session.load("credentials.env")

        for cond, func in actions:
            if cond: func(sess)