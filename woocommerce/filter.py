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
import pprint
import mysql.connector as mysql
from mysql.connector.pooling import PooledMySQLConnection
from mysql.connector.abstracts import MySQLConnectionAbstract, MySQLCursorAbstract
from dotenv import load_dotenv
import os
from rich import pretty
from rich.console import Console
import argparse
import json

console = Console()

#==========================================================================================================

def load_filters(cur: MySQLCursorAbstract):
    cur.execute("SELECT option_id, option_value FROM wp_options WHERE option_name='woof_by_category_settings' LIMIT 1")
    res = cur.fetchall()

    assert res

    data = {
        'id': res[0][0],
        'filters': phpserialize.loads(res[0][1].encode(), decode_strings=True)
    }

    with open("woof_by_category.json", "w") as f:
        json.dump(data, f, indent="\t")

    return data

#==========================================================================================================

def store_filters(cur: MySQLCursorAbstract):
    with open("woof_by_category.json", "r") as f:
        data = json.load(f)

    serialized = phpserialize.dumps(data['filters']).decode()
    console.print(serialized)

    cur.execute("UPDATE wp_options SET option_value=%s WHERE option_name = 'woof_by_category_settings' AND option_id=%s", (serialized, data['id']))
    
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
        json.dump(data, f, indent="\t")

    return data

#==========================================================================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--load", action="store_true", default=False)
    group.add_argument("--store", action="store_true", default=False)
    group.add_argument("--load_husky", action="store_true", default=False)
    args = parser.parse_args()

    load_dotenv("credentials.env")

    conn = mysql.connect(
        host=os.getenv("WP_HOST"),
        user=os.getenv("WP_DB_USER"),
        password=os.getenv("WP_DB_PASSWORD"),
        database=os.getenv("WP_DATABASE")
    )

    cur = conn.cursor()

    if args.load:
        data = load_filters(cur)
        console.print(data)
    elif args.load_husky:
        data = load_husky(cur)
        console.print(data)
    elif args.store:
        store_filters(cur)
        conn.commit()

    cur.close()
    conn.close()
