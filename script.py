from category_crawler import request_category, error_recovery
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

#=========================================================================================

if __name__ == "__main__":
    
    with open("categories.json", "r") as f:
        categories = json.load(f)

    for category in categories:

        #Check if there are previous errors that need to be addressed
        if os.path.isfile(os.path.join("result", category['path'], "errors.json")):
            print(f"Error recovery for category {category['path']}\n" + "="*50)

            with open(os.path.join("result", category['path'], "errors.json"), "r") as f:
                errors = json.load(f)

            for error in errors:
                request_category(Category(category['url'], category['path']), error)

        #Check if category has already been parsed
        elif os.path.isfile(os.path.join("result", category['path'], "products.json")):
            print(f"Skipping category {category['path']}")
        else:
            print(f"Parsing category {category['path']}\n" + "="*50)
            request_category(Category(category['url'], category['path']))