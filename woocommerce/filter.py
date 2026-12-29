#WOOF By Category stores its filters in the wp_options table
#...under the option with option_name='woof_by_category_settings'
#Filters look like this:
#{
#    'id': 7116,
#    'filters': {
#        0: {'category': '/', 'filters': {0: 'product_cat'}},
#        1: {'category': 'basketball', 'filters': {0: 'pa_dista'}},
#        2: {'category': '', 'filters': {}}
#    }
#}
#"/" means "the entire shop"
#The category name comes from its slug
#Possible values for filter are:
#   product_cat: Categories and subcategories
#   pa_{attribute_slug}: On the example above, there was an attribure named MyAttr with the slug 'dista'
#   product_tag
#You want to insert attributes/tags first before creating these filters (probably the last thing you'll create)
#Also, keep in mind that attributes must be registered to be used as filters in the HUSKY settings

#HUSKY SETTINGS
#Same table, but option_name=woof_settings
#For the new attribute to be added to all the lists, you need to trigger a save in the page
#   It basically takes the form from the page and stores it in the database
#   Whatever, just press save manually bro after you add all attributes. It's not that fucking difficult
#Once added, the attribure has default options
#   For example, under 'custom_tax_label' you can set the filter's label, which by defualt is ''
#   You can also set the tax_type, which by default is 'radio'
#Enabled filters under tax:
#   'tax': {'product_cat': '1', 'product_tag': '1', 'pa_color': '1'}
#To enable for the new attribute:
#   'tax': {'product_cat': '1', 'product_tag': '1', 'pa_color': '1', 'pa_dista': '1'}

import phpserialize
import mysql.connector as mysql
from mysql.connector.abstracts import MySQLCursorAbstract
from dotenv import load_dotenv
import os
from rich.console import Console
import argparse
import json
from itertools import chain

console = Console()

#==========================================================================================================

def load_category_filters(cur: MySQLCursorAbstract):
    cur.execute("SELECT option_id, option_value FROM wp_options WHERE option_name='woof_by_category_settings' LIMIT 1")
    res = cur.fetchall()

    assert res

    data = {
        'id': res[0][0],
        'filters': phpserialize.loads(res[0][1].encode(), decode_strings=True)
    }

    with open("woof_by_category.json", "w") as f:
        json.dump(data, f, indent="\t", ensure_ascii=False)

    return data

#==========================================================================================================

def store_category_filters(cur: MySQLCursorAbstract, cat=None):
    if cat is None:
        with open("woof_by_category.json", "r") as f:
            cat = json.load(f)

    serialized = phpserialize.dumps(cat['filters']).decode()
    #console.print(serialized)

    cur.execute("UPDATE wp_options SET option_value=%s WHERE option_name = 'woof_by_category_settings' AND option_id=%s", (serialized, cat['id']))

#==========================================================================================================

def create_category_filters(cur: MySQLCursorAbstract):
    result = load_category_filters(cur)
    id = result['id']
    result = {0: {'category': '/', 'filters': {0: 'product_cat'}}}

    with open("attributes.json", "r") as f:
        data = json.load(f)

    #-------------------------------------------------------------

    top_level_cats = set()
    category_index = 1

    for category_path, category_filters in data['filters'].items():
        top_level_cats.add(category_path.split("/")[0])

        result[category_index] = {
            'category': category_path.replace('/', '-'), 'filters': {}
        }

        #For non-top-level categories, the first filters is the brand
        result[category_index]['filters'][0] = "product_brand"

        #After that, just add the remaining filters
        result[category_index]['filters'] = {**result[category_index]['filters'], **{
            (i + 1):("pa_" + filter_['slug']) for i, filter_ in enumerate(category_filters)
        }}

        category_index +=1

    #For top-level categories, we filter by the subcategories
    for cat in top_level_cats:
        result[category_index] = {
            'category': cat, 'filters': {0: "product_cat"}
        }
        category_index +=1

    result = {
        'id': id,
        'filters': result
    }
    
    console.print(result)

    #Store the result
    store_category_filters(cur, result)

#==========================================================================================================

def delete_category_filters(cur: MySQLCursorAbstract):
    cat = load_category_filters(cur)

    cat['filters'] = {
        0: {'category': '/', 'filters': {0: 'product_cat'}},
        1: {'category': '', 'filters': {}}
    }

    store_category_filters(cur, cat)
    

#==========================================================================================================

def load_husky(cur: MySQLCursorAbstract):
    cur.execute("SELECT option_id, option_value FROM wp_options WHERE option_name='woof_settings' LIMIT 1")
    res = cur.fetchall()

    assert res

    data = {
        'id': res[0][0],
        'value': phpserialize.loads(res[0][1].encode(), decode_strings=True)
    }

    with open("woof_settings.json", "w") as f:
        json.dump(data, f, indent="\t", ensure_ascii=False)

    return data

#==========================================================================================================

def store_husky(cur: MySQLCursorAbstract, husky=None):
    if husky is None:
        with open("woof_settings.json", "r") as f:
            husky = json.load(f)

    serialized = phpserialize.dumps(husky['value']).decode()
    #console.print(serialized)
    
    cur.execute("UPDATE wp_options SET option_value=%s WHERE option_name = 'woof_settings' AND option_id=%s", (serialized, husky['id']))

#==========================================================================================================

def create_husky(cur: MySQLCursorAbstract):
    husky = load_husky(cur)

    with open("attributes.json", "r") as f:
        data = json.load(f)

    name_to_filter_type = data['default_filter_types']
    filters = data['filters']

    for f in chain.from_iterable(filters.values()):
        if 'filter_type' not in f:
            f['filter_type'] = name_to_filter_type[f['name']]
        f['slug'] = "pa_" + f['slug']

        #Set the filter type
        husky['value']['tax_type'][f['slug']] = f['filter_type']

        #Default settings
        #---------------------------------------------------------------------
        husky['value']['excluded_terms'][f['slug']] = ""
        husky['value']['tax_block_height'][f['slug']] = "0"
        husky['value']['show_toggle_button'][f['slug']] = "0"
        husky['value']['tooltip_text'][f['slug']] = ""
        husky['value']['dispay_in_row'][f['slug']] = "0"
        husky['value']['orderby'][f['slug']] = "-1"
        husky['value']['order'][f['slug']] = "ASC"
        husky['value']['comparison_logic'][f['slug']] = "OR"
        husky['value']['not_toggled_terms_count'][f['slug']] = "0"
        husky['value']['select_radio_check_type'][f['slug']] = "0"
        husky['value']['select_radio_check_height'][f['slug']] = "0"

        #Make the filter's name visible
        husky['value']['show_title_label'][f['slug']] = "1"

        #Set the name
        husky['value']['custom_tax_label'][f['slug']] = f['name']

        #Enable
        husky['value']['tax'][f['slug']] = "1"

    #Brand filter
    #---------------------------------------------------------------
    husky['value']['tax_type']['product_brand'] = 'select'
    husky['value']['show_title_label']['product_brand'] = '1'
    husky['value']['custom_tax_label']['product_brand'] = 'Κατασκευαστές'
    husky['value']['tax']['product_brand'] = '1'

    #Tag filter
    #---------------------------------------------------------------
    husky['value']['tax']['product_tag'] = '0'

    #Store in the databse
    #---------------------------------------------------------------

    console.print(husky)
    store_husky(cur, husky)

#==========================================================================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--load-cat", action="store_true", default=False)
    group.add_argument("--store-cat", action="store_true", default=False)
    group.add_argument("--create-cat", action="store_true", default=False)
    group.add_argument("--delete-cat", action="store_true", default=False)
    group.add_argument("--load-husky", action="store_true", default=False)
    group.add_argument("--store-husky", action="store_true", default=False)
    group.add_argument("--create-husky", action="store_true", default=False)
    args = parser.parse_args()

    load_dotenv("credentials.env")

    actions = [
        (args.load_cat, load_category_filters),
        (args.store_cat, store_category_filters),
        (args.create_cat, create_category_filters),
        (args.delete_cat, delete_category_filters),
        (args.load_husky, load_husky),
        (args.store_husky, store_husky),
        (args.create_husky, create_husky)
    ]

    if all([not t[0] for t in actions]):
        print("But, there was nothing to do")
    else:
        conn = mysql.connect(
            host=os.getenv("WP_HOST"),
            user=os.getenv("WP_DB_USER"),
            password=os.getenv("WP_DB_PASSWORD"),
            database=os.getenv("WP_DATABASE")
        )
        
        cur = conn.cursor()

        for cond, func in actions:
            if cond: func(cur)

        conn.commit()

        cur.close()
        conn.close()
