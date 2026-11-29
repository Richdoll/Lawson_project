"""Command-line scraping.
Examples:
  python run_scraping.py --source all
  python run_scraping.py --source motos --motos-end 3
  python run_scraping.py --source bulletins --pdf-folder data/bulletins
"""
import argparse
from pathlib import Path

import database as db
from scrapers.driver import get_driver
from scrapers.books import scrape_books, clean_books
from scrapers.gaaraas import scrape_gaaraas, clean_gaaraas
from scrapers.motos import scrape_motos, clean_motos
from scrapers.bulletins import scrape_bulletins, clean_bulletins, clean_bulletin_tables

p = argparse.ArgumentParser()
p.add_argument("--source", choices=["books", "gaaraas", "motos", "bulletins", "all"], default="all")
p.add_argument("--books-end", type=int, default=50)
p.add_argument("--cars-end", type=int, default=100)
p.add_argument("--motos-end", type=int, default=100)
p.add_argument("--pdf-folder", default="data/bulletins")
p.add_argument("--show-browser", action="store_true")
a = p.parse_args()

Path("data/clean").mkdir(parents=True, exist_ok=True)
Path("data/raw").mkdir(parents=True, exist_ok=True)
db.init_db()
want = lambda s: a.source in (s, "all")

if any(want(s) for s in ("books", "gaaraas", "motos")):
    driver = get_driver(headless=not a.show_browser)
    try:
        if want("books"):
            clean = clean_books(scrape_books(driver, 1, a.books_end, lambda pg, i, n: print(f"books p.{pg} {i}/{n}")))
            clean.to_csv("data/clean/books_clean.csv", index=False)
            print("books :", db.save_df("books", clean), "rows")
        if want("gaaraas"):
            clean = clean_gaaraas(scrape_gaaraas(driver, 1, a.cars_end, lambda pg, i, n: print(f"gaaraas p.{pg}: {i} listings")))
            clean.to_csv("data/clean/gaaraas_clean.csv", index=False)
            print("gaaraas :", db.save_df("cars", clean), "rows")
        if want("motos"):
            raw = scrape_motos(driver, 1, a.motos_end, lambda pg, i, n: print(f"motos p.{pg}: {i} listings"))
            raw.to_csv("data/raw/motos_scraped_raw.csv", index=False)
            clean = clean_motos(raw)
            clean.to_csv("data/clean/motos_clean.csv", index=False)
            print("motos :", db.save_df("motos", clean), "rows")
    finally:
        driver.quit()

if want("bulletins"):
    pdfs = sorted(Path(a.pdf_folder).glob("*.pdf"))
    if not pdfs:
        print(f"No PDF found in {a.pdf_folder}")
    else:
        raw_pages, raw_tables = scrape_bulletins(pdfs)
        raw_pages.to_csv("data/raw/bulletins_raw.csv", index=False)
        clean = clean_bulletins(raw_pages)
        clean.to_csv("data/clean/bulletins_clean.csv", index=False)
        if not raw_tables.empty:
            raw_tables.to_csv("data/raw/bulletin_tables_raw.csv", index=False)
            clean_bulletin_tables(raw_tables).to_csv("data/clean/bulletin_tables_clean.csv", index=False)
        print("bulletins :", db.save_df("bulletins", clean), "pages")
