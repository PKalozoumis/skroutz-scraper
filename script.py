from category_crawler import request_category
import json
import os
import shutil

from helper import Category

class Failure():
    def __init__(self, failed_category_index: int, fail_mask: list[int]):
        self.failed_category_index = failed_category_index
        self.fail_mask = fail_mask

    def retry(self):

        #Identify the failed category
        with open("categories.json", "r") as f:
            category = Category.from_json(json.load(f)[self.failed_category_index])

        with open(os.path.join(category['path'], "products.json"), "rw") as f:
            data = json.load(f)

            request_category()


class CrawlerState():
    def __init__(self, next_category_index: int, failures: list[Failure]):
        self.next_category_index = next_category_index
        self.failures = failures

if __name__ == "__main__":
    
    with open("categories.json", "r") as f:
        categories = json.load(f)

    if os.path.exists("result"):
        shutil.rmtree("result")

    failures = []


    for category in categories:
        print(f"Parsing category {category['path']}\n" + "="*50)
        try:
            request_category(Category(category['url'], category['path']))
        except KeyboardInterrupt as e:
            print(e.args[0])
            
        print()