from category_crawler import request_category
import json
import os
import shutil
import argparse
import sys
from rich.console import Console
from helper import Category
from rich.rule import Rule
from rich.prompt import Confirm

console = Console()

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
    #parser.add_argument("-s", "--serial", help="Use serial execution", action="store_true", default=False)
    parser.add_argument("-n", "--no-cache", help="Do not use page caching", action="store_true", default=False)
    parser.add_argument("-c", "--clear", nargs="?", const="all", choices=["cache", "data", "all"], help="Delete cached pages and/or downloaded data. Defaults to all", action="store", default=None)
    parser.add_argument("--debug", action="store_true", default=False)
    parser.add_argument("-a", "--attempts", help="Number of max attempts when requesting product pages", action="store", type=int, default=5)
    parser.add_argument("--head", help="Disable headless mode", action="store_true", default=False)
    args = parser.parse_args()

    if args.clear == "data" or args.clear == "all":
        if not Confirm.ask("\nWARNING: [yellow]Are you sure you want to [red]delete[/red] your data?", default=False):
            console.print("\n[yellow]Aborted.[/yellow]")
            raise SystemExit(0)
        console.print("[cyan]Clearing data...[/cyan]")
        shutil.rmtree("result", ignore_errors=True)
    if args.clear == "cache" or args.clear == "all":
        if not Confirm.ask("\nWARNING: [yellow]Are you sure you want to [red]delete[/red] the page cache?", default=False):
                console.print("\n[yellow]Aborted.[/yellow]")
                raise SystemExit(0)
        console.print("[cyan]Clearing cache...[/cyan]")
        shutil.rmtree("page_cache", ignore_errors=True)

    console.print("")

    request_args = {
        #'parallel': not args.serial,
        'caching': not args.no_cache,
        'debug': args.debug,
        'max_attempts': args.attempts,
        'headless': not args.head
    }
    
    with open("categories.json", "r") as f:
        categories = json.load(f)

    for category in categories:

        cat = Category(category['url'], category['path'])
        errpath = os.path.join("result", category['path'], "errors.json")
        errors = check_for_errors(errpath)

        if len(errors) == 0 or (len(errors) == 5 and all(x['error_type'] == 'product' for x in errors)):
            if os.path.exists(errpath): os.remove(errpath)
            console.print(f"[green]Parsing category {category['path']}")
            console.print(Rule(style="green"))
            request_category(cat, **request_args)

        # Address each error individually
        # An error refers to a specific product of this category
        elif len(errors) > 0:
            console.print(f"[yellow]Error recovery for category {category['path']}")
            console.print(Rule(style="yellow"))
            for error in errors:
                request_category(cat, error, **request_args)

        #Check if category has already been parsed, then skip it
        elif os.path.isfile(os.path.join("result", category['path'], "products.json")):
            print(f"[yellow]Skipping category {category['path']}")