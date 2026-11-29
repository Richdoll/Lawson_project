"""Shows what Chrome sees on Dakar-Auto. Run: python debug_motos.py  (add --show-browser to watch)"""
import sys
from scrapers.driver import get_driver
from scrapers.motos import BASE_URL, JS_CARDS, LINK_CSS, parse_card
from selenium.webdriver.common.by import By

d = get_driver(headless="--show-browser" not in sys.argv)
try:
    d.get(BASE_URL.format(1))
    import time; time.sleep(5)
    print("Page title :", d.title)
    print("Title links:", len(d.find_elements(By.CSS_SELECTOR, LINK_CSS)))
    cards = d.execute_script(JS_CARDS)
    print("Cards      :", len(cards))
    for c in cards[:2]:
        print("--- text ---->", repr(c["text"][:300]))
        print("--- parsed -->", parse_card(c["text"], c["href"]))
    # helps to build the Web Scraper selector: tag and class of the card
    print(d.execute_script("""
      const a = document.querySelector("h2 a[href*='/annonce-']"); let el = a;
      while (el.parentElement && !/Ref\\./.test(el.innerText || "")) el = el.parentElement;
      return el.tagName + '.' + el.className;"""))
finally:
    d.quit()
