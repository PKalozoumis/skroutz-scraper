from category_crawler import request_category, error_recovery
import json
import os
import shutil
import argparse
import sys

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

def check_for_errors(errpath):
    errors = []

    #Check if there are previous errors that need to be addressed
    if os.path.isfile(errpath):
        with open(errpath, "r") as f:
            errors = json.load(f)
    
    if len(errors) > 5:
        print("This is impossible")
        sys.exit()

    return errors

#=========================================================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument("-s", "--serial", help="Use serial execution", action="store_true", default=False)
    parser.add_argument("-n", "--no-cache", help="Do not use page caching", action="store_true", default=False)
    parser.add_argument("-c", "--clear", help="Delete cached pages and downloaded data", action="store_true", default=False)
    args = parser.parse_args()

    if args.clear:
        shutil.rmtree("result", ignore_errors=True)
        shutil.rmtree("page_cache", ignore_errors=True)


    request_args = {
        'parallel': not args.serial,
        'caching': not args.no_cache
    }
    
    with open("categories.json", "r") as f:
        categories = json.load(f)

    for category in categories:

        cat = Category(category['url'], category['path'])
        errpath = os.path.join("result", category['path'], "errors.json")
        errors = check_for_errors(errpath)

        #If all failed at the first stage, then might as well run the scraper like normal
        if len(errors) == 5 and all(x['error_type'] == 'product' for x in errors):
            os.remove(errpath)
            print(f"Parsing category {category['path']}\n" + "="*50)
            request_category(cat, **request_args)

        # Address each error individually
        # An error refers to a specific product of this category
        elif len(errors) > 0:
            print(f"Error recovery for category {category['path']}\n" + "="*50)
            for error in errors:
                request_category(cat, error, **request_args)

        #Check if category has already been parsed, then skip it
        elif os.path.isfile(os.path.join("result", category['path'], "products.json")):
            print(f"Skipping category {category['path']}")

        #Golden path
        else:
            print(f"Parsing category {category['path']}\n" + "="*50)
            request_category(cat, **request_args)