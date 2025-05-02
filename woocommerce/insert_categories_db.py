#https://stackoverflow.com/questions/73410604/where-are-categories-and-products-stored-in-wordpress
#Categories, tags and brands are stored in the wp_terms table:

#{'term_id': 61, 'name': 'Τένις', 'slug': 'tennis', 'term_group': 0}
#{'term_id': 62, 'name': 'Μπαλάκια Τένις', 'slug': 'tennis-balls', 'term_group': 0}
#{'term_id': 63, 'name': 'Ρακέτες Τένις', 'slug': 'rackets', 'term_group': 0}
#{'term_id': 64, 'name': 'Παπούτσια Τένις', 'slug': 'tennis-shoes', 'term_group': 0}
#{'term_id': 66, 'name': 'Wilson', 'slug': 'wilson', 'term_group': 0}
#{'term_id': 67, 'name': 'Spalding', 'slug': 'spalding', 'term_group': 0}

#How do I know which of the three it is?
#Look at wp_term_taxonomy table
#We can also see parent categories here (0 means uncategorized)

#{'term_taxonomy_id': 61, 'term_id': 61, 'taxonomy': 'product_cat', 'description': '', 'parent': 0, 'count': 0}
#{'term_taxonomy_id': 62, 'term_id': 62, 'taxonomy': 'product_cat', 'description': '', 'parent': 61, 'count': 0}
#{'term_taxonomy_id': 63, 'term_id': 63, 'taxonomy': 'product_cat', 'description': '', 'parent': 61, 'count': 0}
#{'term_taxonomy_id': 64, 'term_id': 64, 'taxonomy': 'product_cat', 'description': '', 'parent': 61, 'count': 0}
#{'term_taxonomy_id': 66, 'term_id': 66, 'taxonomy': 'product_brand', 'description': '', 'parent': 0, 'count': 1}
#{'term_taxonomy_id': 67, 'term_id': 67, 'taxonomy': 'product_brand', 'description': '', 'parent': 0, 'count': 0}

#There's also: product_tag

#wp_termmeta: 3 things are stored for each category

#{'meta_id': 86, 'term_id': 61, 'meta_key': 'order', 'meta_value': '0'}
#{'meta_id': 87, 'term_id': 61, 'meta_key': 'thumbnail_id', 'meta_value': '0'}
#{'meta_id': 88, 'term_id': 61, 'meta_key': 'display_type', 'meta_value': ''}


#wp_term_relationships is for assigning products to categories

from dotenv import load_dotenv
import os

import mysql.connector
import json
from itertools import chain

load_dotenv("credentials.env")

conn = mysql.connector.connect(
    host=os.getenv("WP_HOST"),
    user=os.getenv("WP_DB_USER"),
    password=os.getenv("WP_DB_PASSWORD"),
    database=os.getenv("WP_DATABASE")
)

cur = conn.cursor(dictionary=True)

with open("categories.json", "r") as f:
    cats = json.load(f)

for parent in cats:
    #Create categories (wp_terms)
    #=================================================================================================
    cur.execute("INSERT INTO wp_terms(name, slug, term_group) VALUES (%s, %s, %s)",
        (parent['name'], parent['slug'], 0)
    )

    parent_id = cur.lastrowid
    print(f"Created parent category \"{parent['name']}\" with ID {parent_id}")

    child_ids = []

    for child in parent['children']:
        cur.execute("INSERT INTO wp_terms(name, slug, term_group) VALUES (%s, %s, %s)",
            (child['name'], child['slug'], 0)
        )

        print(f"Created child category \"{child['name']}\" with ID {cur.lastrowid}")
        child_ids.append(cur.lastrowid)

    #Assign children to parent (wp_term_taxonomy)
    #=================================================================================================
    #{'term_taxonomy_id': 61, 'term_id': 61, 'taxonomy': 'product_cat', 'description': '', 'parent': 0, 'count': 0}

    cur.executemany("INSERT INTO wp_term_taxonomy(term_id, taxonomy, description, parent) VALUES (%s, %s, %s, %s)",
        [(parent_id, 'product_cat', '', 0)] + [(cid, 'product_cat', '', parent_id) for cid in child_ids]
    )

    print("Assigned children to parent")

    #Final table (wp_termmeta)
    #=================================================================================================
    #{'meta_id': 86, 'term_id': 61, 'meta_key': 'order', 'meta_value': '0'}
    #{'meta_id': 87, 'term_id': 61, 'meta_key': 'thumbnail_id', 'meta_value': '0'}
    #{'meta_id': 88, 'term_id': 61, 'meta_key': 'display_type', 'meta_value': ''}

    ids = [parent_id] + child_ids

    cur.executemany("INSERT INTO wp_termmeta(term_id, meta_key, meta_value) VALUES (%s, %s, %s)",
        list(chain.from_iterable([(id, 'order', '0'), (id, 'thumbnail_id', '0'), (id, 'display_type', '')] for id in ids))
    )

    print("Finished\n")

conn.commit()

cur.close()
conn.close()


#...there was a REST API this entire time????
#https://woocommerce.github.io/woocommerce-rest-api-docs/#product-category-properties