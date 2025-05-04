import os
import json
from dataclasses import dataclass, field
from dotenv import load_dotenv
from woocommerce import API
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from itertools import islice

#==================================================================================================================

@dataclass
class Auth():
    wp_user: str
    wp_app_password: str
    wc_key: str
    wc_secret: str

    @classmethod
    def load(cls, path_to_dotenv: str):
        load_dotenv(path_to_dotenv)
        return cls(os.getenv('WP_USER'), os.getenv('WP_PASSWORD'), os.getenv('WP_CONSUMER_KEY'), os.getenv('WP_CONSUMER_SECRET'))
    
    @property
    def wp_auth(self):
        return (self.wp_user, self.wp_app_password)

#==================================================================================================================

@dataclass
class Mapping():
    mapping: dict = field(default=None)

    @classmethod
    def load(cls):
        obj = cls()

        with open("mapping.json", "r") as f:
            obj.mapping = json.load(f)
        
        return obj
    
    def save(self):
        with open("mapping.json", "w") as f:
            json.dump(self.mapping, f, indent="\t", ensure_ascii=False)

    def refresh(self):
        '''
        Removes keys with None values (marked for deletion)
        '''

        for m in ['brand_mapping', 'image_mapping', 'category_mapping', 'product_mapping']:
            self.mapping[m] = {k:v for k,v in self.mapping.get(m, {}).items() if v is not None}
    
    #-------------

    @property
    def brand_mapping(self) -> dict:
        return self.mapping.get('brand_mapping', {})
    
    @brand_mapping.setter
    def brand_mapping(self, value: dict):
        self.mapping['brand_mapping'] = value
    
    #-------------
    
    @property
    def image_mapping(self) -> dict:
        return self.mapping.get('image_mapping', {})
    
    @image_mapping.setter
    def image_mapping(self, value: dict):
        self.mapping['image_mapping'] = value

    #-------------
    
    @property
    def product_mapping(self) -> dict:
        return self.mapping.get('product_mapping', {})
    
    @product_mapping.setter
    def product_mapping(self, value: dict):
        self.mapping['product_mapping'] = value

    #-------------
    
    @property
    def category_mapping(self) -> dict:
        return self.mapping.get('category_mapping', {})
    
    @category_mapping.setter
    def category_mapping(self, value: dict):
        self.mapping['category_mapping'] = value

    #-------------
    
    @property
    def attribute_mapping(self) -> dict:
        return self.mapping.get('attribute_mapping', {})
    
    @attribute_mapping.setter
    def attribute_mapping(self, value: dict):
        self.mapping['attribute_mapping'] = value

#==================================================================================================================

@dataclass
class Session():
    auth: Auth
    wc: API
    mapping: Mapping
    url: str

    @classmethod
    def load(cls, path_to_dotenv: str):
        
        auth = Auth.load(path_to_dotenv)
        mapping = Mapping.load()
        url = os.getenv("WP_URL")
        
        wc = API(
            url = url,
            consumer_key = auth.wc_key,
            consumer_secret = auth.wc_secret, #🤫
            version = "wc/v3",
            verify_ssl=False,
            timeout=60
        )

        return cls(auth, wc, mapping, url)
    
#==================================================================================================================

def get_products():
    '''
    Yields
    ----------
    product: dict
        The product

    path: str
        The product's category path

    index: int
        The product's index in its subcategory
    '''
    for dir, subdirs, files in os.walk("../result"):
        for file in files:
            if file == "products.json":
                with open(os.path.join(dir, file), "r") as f:
                    products = json.load(f)

                for i, product in enumerate(products):
                    yield (product, "/".join(dir.split(os.sep)[2:]), i) #product and its category path

#==================================================================================================================

def split_batches(lst, n):
    return [lst[i:i + n] for i in range(0, len(lst), n)]

#==================================================================================================================

def batched(iterable, n, *, strict=False):
    # batched('ABCDEFG', 3) → ABC DEF G
    if n < 1:
        raise ValueError('n must be at least one')
    iterator = iter(iterable)
    while batch := tuple(islice(iterator, n)):
        if strict and len(batch) != n:
            raise ValueError('batched(): incomplete batch')
        yield batch