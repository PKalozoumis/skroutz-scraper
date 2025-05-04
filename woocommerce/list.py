import requests
from dotenv import load_dotenv
import os
import sys
from wc_helper import get_products, Session
import re
import json
import argparse

#==========================================================================================================

def list_images(sess: Session):
    url = sess.url + "/wp-json/wp/v2/media"
    page = 1
    res = {}

    while True:
        resp = requests.get(url, auth=sess.auth.wp_auth, verify=False, params={'per_page':100, 'page':page})

        for data in resp.json():
            fname = data['media_details']['file'].split('/')[-1]

            if re.match(r"productimage_\d+_(slide_\d\d|thumbnail).jpg", fname):
                print(f"{fname} -> {data['id']}")
                res[fname] = data['id']

        match = re.search(r'<([^>]+)>;\s*rel="next"', resp.headers.get("link") or "")
        if match:
            page += 1
        else:
            break

    sess.mapping.image_mapping = res
    sess.mapping.save()

#==========================================================================================================

def list_brands(sess: Session):
    page = 1
    res = {}

    while True:
        resp = sess.wc.get("products/brands", params={'per_page':100, 'page':page})
        json_data = resp.json()

        if resp.ok:
            for data in json_data:
                print(f"{data['name']} -> {data['id']}")
                res[data['name']] = data['id']

        match = re.search(r'<([^>]+)>;\s*rel="next"', resp.headers.get("link") or "")
        if match:
            page += 1
        else:
            break

    sess.mapping.brand_mapping = res
    sess.mapping.save()

#==========================================================================================================

def list_categories(sess: Session):
    page = 1
    res = {}

    while True:
        resp = sess.wc.get("products/categories", params={'per_page':100, 'page':page})
        json_data = resp.json()

        if resp.ok:
            for data in json_data:
                print(f"{data['name']} -> {data['id']}")
                res[data['name']] = data['id']

        match = re.search(r'<([^>]+)>;\s*rel="next"', resp.headers.get("link") or "")
        if match:
            page += 1
        else:
            break
    
    #Categories are a bit different
    #We don't want to map the name to the id
    #We want to map the path to the id
    #So first, let's map names to paths

    with open("categories.json", "r") as f:
        data = json.load(f)

    for cat in data:
        if cat['name'] in res: res[cat['path']] = res.pop(cat['name'])
        for child_cat in cat['children']:
            if child_cat['name'] in res: res[child_cat['path']] = res.pop(child_cat['name'])
    
    sess.mapping.category_mapping = res
    sess.mapping.save()

#==========================================================================================================

def list_products(sess: Session):
    page = 1
    res = {}

    while True:
        resp = sess.wc.get("products", params={'per_page':100, 'page':page})
        json_data = resp.json()

        if resp.ok:
            for data in json_data:
                print(f"{data['sku']} -> {data['id']}")
                res[data['sku']] = data['id']

        match = re.search(r'<([^>]+)>;\s*rel="next"', resp.headers.get("link") or "")
        if match:
            page += 1
        else:
            break
    
    sess.mapping.product_mapping = res
    sess.mapping.save()

#==========================================================================================================

def list_attributes(sess: Session):
    page = 1
    res = {}

    while True:
        resp = sess.wc.get("products/attributes", params={'per_page':100, 'page':page})
        json_data = resp.json()

        if resp.ok:
            for data in json_data:
                print(f"{data['slug']} -> {data['id']}")
                res[data['slug']] = data['id']

        match = re.search(r'<([^>]+)>;\s*rel="next"', resp.headers.get("link") or "")
        if match:
            page += 1
        else:
            break
    
    sess.mapping.attribute_mapping = res
    sess.mapping.save()

#==========================================================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", action="store_true", default=False)
    parser.add_argument("--brands", action="store_true", default=False)
    parser.add_argument("--categories", action="store_true", default=False)
    parser.add_argument("--products", action="store_true", default=False)
    parser.add_argument("--attributes", action="store_true", default=False)
    args = parser.parse_args()

    actions = [
        (args.images, list_images),
        (args.brands, list_brands),
        (args.categories, list_categories),
        (args.products, list_products),
        (args.attributes, list_attributes)
    ]

    if all([not t[0] for t in actions]):
        print("But, there was nothing to list")
    else:
        sess = Session.load("credentials.env")

        for cond, func in actions:
            if cond: func(sess)