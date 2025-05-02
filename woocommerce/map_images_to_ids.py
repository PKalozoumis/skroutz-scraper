import requests
from dotenv import load_dotenv
import os
import sys
from wc_helper import get_products
import re
import json

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv("credentials.env")

endpoint = "/wp-json/wp/v2/media"

url = os.getenv('WP_URL') + endpoint

username = os.getenv('WP_USER')
app_password = os.getenv('WP_PASSWORD')
auth = (username, app_password)

page = 1

res = {}

while url:
    resp = requests.get(url, auth=auth, verify=False, params={'per_page':100, 'page':page})

    for data in resp.json():
        fname = data['media_details']['file'].split('/')[-1]
        print(f"{fname} -> {data['id']}")
        res[fname] = data['id']

    match = re.search(r'<([^>]+)>;\s*rel="next"', resp.headers.get("link") or "")
    if match:
        page += 1
    else:
        break

with open("image_mapping.json", "w") as f:
    json.dump(res, f, indent="\t", ensure_ascii=False)