from bs4 import BeautifulSoup
import re
import random

class Selector:
    soup: BeautifulSoup

    def __init__(self, soup: BeautifulSoup):
        self.soup = soup

    #----------------------------------------------------------------------

    def sku(self):
        #Old method
        result = self.soup.select_one("meta[itemprop='sku']")
        if result is None:
            #Current method
            if sku_element := self.soup.select_one("h1.page-title > small.sku-code"):
                result = re.search(r"[A-Z\d-]+", sku_element.get_text().strip()).group()
        if result is None:
            #Alt method
            if product_schema := self.soup.select_one("script#product-schema"):
                result = re.search(r"\"sku\":\"([A-Z\d-]+)", product_schema.text).group(1)
        #if prod.sku is None:
        #    prod.sku = f"uuuhhh uuhh {random.randint()}"
        return result

    #----------------------------------------------------------------------

    def slides(self):
        return self.soup.select("div[class='slide']") # This ensures that we only select the non-customer slides

    #----------------------------------------------------------------------

    def description(self):
        result = None
        descr = self.soup.select_one("div.summary div.description")
        if descr:
            #If this description is short, try to find the long one instead
            if "short" in descr['class']:
                descr = self.soup.select_one("div.summary > div.description.long")

            #After we find the description div, we need to extract all text from p, as well as bullet points
            #...and concatenate it
            descr = descr.select("p, li")

            result = ""

            for elem in descr:
                if elem.name == "p":
                    result += elem.text + "\n"
                elif elem.name == "li":
                    result += "- " + elem.text + "\n"

            result = result.strip()

        return result

    #----------------------------------------------------------------------

    def manufacturer(self):
        manuf_element = self.soup.select_one("div.manufacturer meta")
        result = None
        if manuf_element:
            result = manuf_element['content']
        if not result:
            if manuf_elem := self.soup.select_one("div.manufacturer a"):
                result = manuf_elem.text
        if not result:
            if product_schema := self.soup.select_one("script#product-schema"): 
                if temp := re.search(r"\"manufacturer\":\"([A-Z\d]+)", product_schema.text):
                    result = temp.group(1)
        if not result:
            if manuf_elem := self.soup.select_one("div.manufacturer h3"):
                result = manuf_elem.text
        #else:
        #    result = "OEM"

        return result

    #----------------------------------------------------------------------