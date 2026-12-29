from wc_helper import Session, split_batches
import requests
from multiprocessing import Pool
import argparse
from functools import partial
import sys
import re

#==================================================================================================================

def delete_images_worker(sess: Session, id: int):
    resp = requests.delete(sess.url + f"/wp-json/wp/v2/media/{id}", auth=sess.auth.wp_auth, verify=False, params={
        'force': True
    })

    if resp.ok:
        print(f"Image {id} deleted successfully")
        return (id, True)
    else:
        print(f"Failed to delete image {id}: {resp.json()}")
        return (id, False)

#---------------------------------------------------------------------

def delete_images(sess: Session):

    print("Deleting images...")

    images = [id for name, id in sess.mapping.image_mapping.items() if re.match(r"\d+_(slide_\d\d|thumbnail).jpg", name)]

    with Pool(processes=min(100, len(images))) as pool:
        res = pool.map(partial(delete_images_worker, sess), images)

    deleted = dict(res)

    print(deleted)

    #Update mapping
    for name, id in sess.mapping.image_mapping.items():
        if id not in deleted.values() or deleted[id]:
            sess.mapping.image_mapping[name] = None

    sess.mapping.refresh()
    sess.mapping.save()

#==================================================================================================================

def delete_products(sess: Session):
    print("Deleting products...")

    keys_batches = split_batches(list(sess.mapping.product_mapping.keys()), 100)
    value_batches = split_batches(list(sess.mapping.product_mapping.values()), 100)

    for key_batch, value_batch in zip(keys_batches, value_batches):
        resp = sess.wc.post("products/batch", {
            'delete': value_batch
        })

        if resp.ok:
            for i, status in enumerate(resp.json()['delete']):
                id = status['id']
                if 'error' in status:
                    #Possible errors (status['error']['code']):
                    #   woocommerce_rest_product_invalid_id: Product did not exist

                    if status['error']['code'] == "woocommerce_rest_product_invalid_id":
                        sess.mapping.product_mapping[key_batch[i]] = None

                    print(f"Failed to delete product {id}: {status['error']['message']}")
                else:
                    print(f"Product {id} deleted successfully")
                    sess.mapping.product_mapping[key_batch[i]] = None
        else:
            print(f"Could not delete product: {resp.json()['error']['message']}")

    sess.mapping.refresh()
    sess.mapping.save()

#==================================================================================================================

def delete_categories(sess: Session):
    print("Deleting categories...")
    
    keys_batches = split_batches(list(sess.mapping.category_mapping.keys()), 100)
    value_batches = split_batches(list(sess.mapping.category_mapping.values()), 100)

    for key_batch, value_batch in zip(keys_batches, value_batches):
        resp = sess.wc.post("products/categories/batch", {
            'delete': value_batch
        })

        if resp.ok:
            for i, status in enumerate(resp.json()['delete']):
                id = status['id']
                if 'error' in status:
                    #Possible errors (status['error']['code']):
                    #   woocommerce_rest_cannot_delete: Tried to delete default category
                    #   woocommerce_rest_term_invalid: Category did not exist

                    if status['error']['code'] == "woocommerce_rest_term_invalid":
                        sess.mapping.category_mapping[key_batch[i]] = None

                    print(f"Failed to delete category {id}: {status['error']['message']}")
                else:
                    print(f"Category {id} deleted successfully")
                    sess.mapping.category_mapping[key_batch[i]] = None
        else:
            print(f"Could not delete categories: {resp.json()['error']['message']}")

    sess.mapping.refresh()
    sess.mapping.save()

#==================================================================================================================

def delete_brands(sess: Session):
    print("Deleting brands...")
    
    keys_batches = split_batches(list(sess.mapping.brand_mapping.keys()), 100)
    value_batches = split_batches(list(sess.mapping.brand_mapping.values()), 100)

    for key_batch, value_batch in zip(keys_batches, value_batches):
        resp = sess.wc.post("products/brands/batch", {
            'delete': value_batch
        })

        if resp.ok:
            for i, status in enumerate(resp.json()['delete']):
                id = status['id']
                if 'error' in status:
                    #Possible errors (status['error']['code']):
                    #   woocommerce_rest_term_invalid: Brand did not exist

                    if status['error']['code'] == "woocommerce_rest_term_invalid":
                        sess.mapping.brand_mapping[key_batch[i]] = None

                    print(f"Failed to delete brand {id}: {status['error']['message']}")
                else:
                    print(f"Brand {id} deleted successfully")
                    sess.mapping.brand_mapping[key_batch[i]] = None
        else:
            print(f"Could not delete brands: {resp.json()['error']['message']}")

    sess.mapping.refresh()
    sess.mapping.save()

#==================================================================================================================

def delete_attributes(sess: Session):
    print("Deleting attributes...")

    keys_batches = split_batches(list(sess.mapping.attribute_mapping.keys()), 100)
    value_batches = split_batches(list(sess.mapping.attribute_mapping.values()), 100)

    for key_batch, value_batch in zip(keys_batches, value_batches):
        resp = sess.wc.post("products/attributes/batch", {
            'delete': value_batch
        })

        if resp.ok:
            for i, status in enumerate(resp.json()['delete']):
                id = status['id']
                if 'error' in status:
                    print(f"Failed to delete attribute {id}: {status['error']['message']}")
                else:
                    print(f"Attribute {status['slug']} deleted successfully")

                sess.mapping.attribute_mapping[key_batch[i]] = None
        else:
            print(f"Could not delete attribute: {resp.json()['error']['message']}")

    sess.mapping.refresh()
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
        (args.images, delete_images),
        (args.categories, delete_categories),
        (args.brands, delete_brands),
        (args.products, delete_products),
        (args.attributes, delete_attributes),
    ]

    if all([not t[0] for t in actions]):
        print("But, there was nothing to delete")
    else:
        sess = Session.load("credentials.env")

        for cond, func in actions:
            if cond: func(sess)