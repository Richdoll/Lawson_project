"""Builds data_collection_notebook.ipynb (self-contained) from the project modules."""
import json
from pathlib import Path

cells = []
def md(t): cells.append({"cell_type": "markdown", "metadata": {}, "source": t.strip().splitlines(True)})
def code(t): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": t.strip().splitlines(True)})
src = lambda p: Path(p).read_text()

md("# Data Collection - Final project\nFour sources: **Books to Scrape**, **Gaaraas** (Dakar cars), **Dakar-Auto** (motos & scooters) and **weather bulletins** (PDF, pdfplumber). "
   "Each section: scraping (Selenium) -> cleaning (pandas) -> SQL storage.\n\nInstall once: `pip install selenium pandas pdfplumber`")
md("## 0. Parameters")
code('''# Number of pages to scrape (small values = quick test; max 100 allowed)
BOOKS_PAGES = 2      # site has 50 pages
GAARAAS_PAGES = 3    # account has ~13 pages
MOTOS_PAGES = 3      # site has ~55 pages
PDF_FOLDER = "data/bulletins"   # put the weather bulletin PDFs here
HEADLESS = True
import os
os.makedirs("data/raw", exist_ok=True); os.makedirs("data/clean", exist_ok=True); os.makedirs(PDF_FOLDER, exist_ok=True)''')
md("## 1. Selenium driver")
code(src("scrapers/driver.py"))
code("driver = get_driver(headless=HEADLESS)")

md("## 2. Source 1 - Books to Scrape\nList pages give the book links, then each book page is visited. Cleaning: price/tax to numbers, availability to In stock/Out of stock, rating word to 1-5.")
code(src("scrapers/books.py"))
code('''raw_books = scrape_books(driver, 1, BOOKS_PAGES)
books = clean_books(raw_books)
books.to_csv("data/clean/books_clean.csv", index=False)
books.head()''')

md("## 3. Source 2 - Gaaraas (Dakar cars)\nEach listing is a link whose text is parsed with regular expressions (year, brand/model, price, mileage, gearbox).")
code(src("scrapers/gaaraas.py"))
code('''raw_cars = scrape_gaaraas(driver, 1, GAARAAS_PAGES)
cars = clean_gaaraas(raw_cars)
cars.to_csv("data/clean/gaaraas_clean.csv", index=False)
cars.head()''')

md("## 4. Source 3 - Dakar-Auto motos & scooters\nA small JavaScript snippet returns the text of each listing card; the brand/model come from the URL and title.")
code(src("scrapers/motos.py"))
code('''raw_motos = scrape_motos(driver, 1, MOTOS_PAGES)
raw_motos.to_csv("data/raw/motos_scraped_raw.csv", index=False)
motos = clean_motos(raw_motos)
motos.to_csv("data/clean/motos_clean.csv", index=False)
motos.head()''')
code("driver.quit()")

md("## 5. Source 4 - Weather bulletins (pdfplumber)\nEach PDF page becomes a row, with the **year** and **month** variables detected from the file name (or the first page).")
code(src("scrapers/bulletins.py"))
code('''from pathlib import Path
pdfs = sorted(Path(PDF_FOLDER).glob("*.pdf"))
print(len(pdfs), "PDF file(s) found")
raw_pages, raw_tables = scrape_bulletins(pdfs)
raw_pages.to_csv("data/raw/bulletins_raw.csv", index=False)
bulletins = clean_bulletins(raw_pages)
bulletins.to_csv("data/clean/bulletins_clean.csv", index=False)
if not raw_tables.empty:
    raw_tables.to_csv("data/raw/bulletin_tables_raw.csv", index=False)
    clean_bulletin_tables(raw_tables).to_csv("data/clean/bulletin_tables_clean.csv", index=False)
bulletins.drop(columns=["text"]).head()''')

md("## 6. SQL database (SQLite)\nOne table per source; rows are inserted or updated using the listing URL / page key.")
code(src("database.py"))
code('''init_db()
print("books", save_df("books", books), "| cars", save_df("cars", cars), "| motos", save_df("motos", motos),
      "| bulletins", save_df("bulletins", bulletins))
{t: len(load_table(t)) for t in ("books", "cars", "motos", "bulletins")}''')

md("## 7. Streamlit application\nThe app (`app.py`) reuses these same functions: scraping with a chosen number of pages, download of raw data, one dashboard per source (cleaned data) and the Kobo / Google Forms evaluation links.")
nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
      "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
json.dump(nb, open("data_collection_notebook.ipynb", "w"), indent=1)
print("notebook written,", len(cells), "cells")
