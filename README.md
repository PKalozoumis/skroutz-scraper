# 📦 Skroutz Scraper

This project is about scraping products from the [Skroutz](https://www.skroutz.gr/) Greek e-commerce platform, for the initial purpose of inserting them into a private WooCommerce website.

It was created to aid with the **10th semester** undergraduate elective course **"e-Business"** of the **Computer Engineering & Informatics Department, University of Patras**. The goal of that project was to create an e-shop selling athletic equipment using WordPress + WooCommerce . For the sake of variety, we were asked to include at least 25 products scattered across categories and subcategories.

I, of course, found the prospect of inserting 25 products manually rather stressful. What if I didn't like what I chose? What if there was a step I missed? What if my requirements changed? I'd have to do it all over again! So I spent an entire week writing a program to do it all for me. 

This repository technically has two parts:
- The **Skroutz scraper**, which takes a list of product categories and extracts their products
- The **WordPress/WooCommerce** part, which provides code for inserting categories, products, images, brands, attributes and WOOF / HUSKY filters, through the REST API, and, if necessary, into the database directly
> [!NOTE]
> The WordPress part is on a separate branch, as it has not been tested since April 2025, and I don't want to go anywhere near it. This repository is primarily about the scraper.

This eventually helped me scrape 100 products, spread across 20 categories. And yes, I did, in fact, have to drop and insert the products multiple times...

# Features
- Describe the **categories** you want to extract in a **JSON file** and let the scraper do its thing!

- The program scrapes the **first five products** of each category, using parallel processes

- For each product, we keep its SKU, name, manufacturer, price, description, URL and attributes, as well as its thumbnail and slides. We also track which products have variations

- A **Rich-based command-line interface** displays the progress of each process in real time, inside dedicated panels

- Messages are passed from the workers to the main process through **multiprocessing queues**, allowing it to respond to various events, track progress and create the UI.

<p align="center">
  <img src="README_ASSETS/example.png" alt="screenshot" width="90%" />
</p>

- Do not worry about timeouts or exceptions, as **every error is tracked** into a separate file and the scraping process continues safely

- If you rerun the scraper with errors from a previous execution, it will first attempt error recovery for the missing products. It retries at all the failed pages from the exact point where each failed, whether it is at the full page, the thumbnail download or the slide downloads. For partially downloaded slides, it recovers some of them from cache. Rerunning also skips completed categories entirely

<p align="center">
  <img src="README_ASSETS/error.png" alt="screenshot" width="90%" />
</p>

- Every successfully retrieved page is **cached**, in case you need to extract the products again

# Setup

First, clone this repository and enter the directory:
```shell
git clone https://github.com/PKalozoumis/skroutz-scraper.git

cd skroutz-scraper
```

### Python 
This project uses uv for Python dependencies. It is highly recommended that you install it first by following the [official instructions](https://docs.astral.sh/uv/getting-started/installation/#__tabbed_1_1).

Once installed, create the virtual environment. This will download Python 3.12, if you don't have it already, and install all the required packages:
```shell
uv sync
```

Remember to activate the environment:
```shell
source .venv/bin/activate
```

### Installing Chrome
If Chrome is missing, and especially if you're inside WSL, you first need to install it for Selenium to work:
```shell
wget https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
sudo apt install ./google-chrome-stable_current_amd64.deb
```

# How to Run

First, open the `categories.json` file and describe the categories you want to extract. It is a list of the following JSON objects:
```json
{
    "path": "<category path or subpath e.g football/shinguards>",
    "url": "<category_url>"
}
```

The path can be anything you want, and is mapped directly to a directory tree under `result`.

To start the scraper:
```shell
python main.py
```

> [!TIP]
> Most of the time, the scraper works really well. But sometimes, the page gets stuck for no reason. A second execution usually fixes these issues
>
>As a last resort, you can use `--head` mode, as you may need to pass the Cloudflare challenge

By default, no browser window is visible. To make it visible:
```shell
python main.py --head
```

Enable debug mode, which shows more descriptive exceptions per process, displays cache information for images and shows each category's filename on the panels:
```shell
python main.py --debug
```

You can also clear cached pages and products before a new execution:
```shell
#Clears page cache
python main.py --clear cache

#Clears products
python main.py --clear data

#Clears everything
python main.py --clear all
```

To avoid using the cache (but also prevent storing to the cache):
```shell
python main.py --no-cache
```
