import os
import json

def get_products():
    '''
    Yields
    ----------
    product: dict
        The product

    path: str
        The product's category path

    index: int
        The product's index in its subcategory
    '''
    for dir, subdirs, files in os.walk("../result"):
        for file in files:
            if file == "products.json":
                with open(os.path.join(dir, file), "r") as f:
                    products = json.load(f)

                for i, product in enumerate(products):
                    yield (product, "/".join(dir.split(os.sep)[2:]), i) #product and its category path 