from wc_helper import get_products

for product, path, _ in get_products():
    if product['variations']:
        print(path + ": " + product['name'])