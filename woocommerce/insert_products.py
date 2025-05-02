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

category_mapping = {
    "basketball": "Μπάσκετ",
    "basketball/balls": "Μπάλες Μπάσκετ",
    "basketball/socks": "Κάλτσες Μπάσκετ",
    "basketball/shoes": "Μπασκετικά Παπούτσια",
    "basketball/shirts": "Φανέλες Μπάσκετ",
    "basketball/shorts": "Σορτς Μπάσκετ",
  
    "football": "Ποδόσφαιρο",
    "football/balls": "Μπάλες Ποδοσφαίρου",
    "football/gloves": "Γάντια Τερματοφύλακα",
    "football/shinguards": "Επικαλαμίδες",
    "football/socks": "Κάλτσες Ποδοσφαίρου",
    "football/shoes": "Ποδοσφαιρικά Παπούτσια",
    "football/shirts": "Ποδοσφαιρικές Φανέλες",
    "football/shorts": "Σορτς Ποδοσφαίρου",
  
    "fitness": "Εξοπλισμός Γυμναστικής",
    "fitness/weights": "Βαράκια",
    "fitness/mats": "Στρώματα",
    "fitness/shoes": "Αθλητικά Παπούτσια",
    "fitness/sweatshirts": "Φούτερ",
    "fitness/tracksuits": "Φόρμες",

    "tennis": "Τένις",
    "tennis/balls": "Μπαλάκια Τένις",
    "tennis/rackets": "Ρακέτες Τένις",
    "tennis/shoes": "Παπούτσια Τένις"
}

csv_data = []

for dir, subdirs, files in os.walk("../result"):
    for file in files:
        if file == "products.json":

            #Get the category name
            #---------------------------------------------------------------------------
            p = dir.split(os.sep)[2:]

            top_level_cat = category_mapping[p[0]]
            full_cat = category_mapping["/".join(p)]

            cat = top_level_cat + ", " + top_level_cat + " > " + full_cat

            #Open file
            #---------------------------------------------------------------------------
            with open(os.path.join(dir, file), "r") as f:
                products = json.load(f)

            for i, product in enumerate(products):
                data = {
                    'Type': 'simple',
                    'SKU': None,
                    'Name': None,
                    'Published': 1,
                    'Short description': '',
                    'Stock': random.randint(2, 28),
                    'Regular price': None,
                    'Images': None,
                    'Categories': cat
                }
                
                data['SKU'] = product['sku']
                data['Name'] = product['name']
                data['Short description'] = product['description']
                data['Regular price'] = product['price'].translate(str.maketrans(',', '.', '€')).strip()

                #Get product images
                #-------------------------------------------------------------------------------
                images = sorted(os.listdir(os.path.join(dir, f"{i:02}_{product['sku']}")))

                #http://localhost/wordpress/wp-content/uploads/2025/04/36150950_slide_04.jpg

                url_prefix = "http://localhost/wordpress/wp-content/uploads/2025/04/"

                data['Images'] = ", ".join([url_prefix + img for img in images[-1:] + images[0:-1]])
                csv_data.append(data)


pd.DataFrame(csv_data).to_csv("res.csv")
