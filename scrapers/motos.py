"""Source 3 - Dakar-Auto motos & scooters (https://dakar-auto.com/senegal/motos-and-scooters-3).
100% Selenium scraping + pandas cleaning. The site has ~55 pages of 20 listings.
"""
import re
import time
import pandas as pd

BASE_URL = "https://dakar-auto.com/senegal/motos-and-scooters-3?&page={}"
LINK_CSS = "h2 a[href*='/annonce-']"

# For each listing title link, climb up to the smallest block that contains "Ref." (= the listing card)
JS_CARDS = r"""
const out = [], seen = new Set();
document.querySelectorAll("h2 a[href*='/annonce-']").forEach(a => {
  if (seen.has(a.href)) return;
  seen.add(a.href);
  let el = a;
  while (el.parentElement && !/Ref\./.test(el.innerText || "")) el = el.parentElement;
  out.push({href: a.href, text: el.innerText || el.textContent || ""});
});
return out;
"""

URL_RE = re.compile(r"/motos-and-scooters/(neuf|occasion)/(motos|scooters)/([^/]+)/([^/]+)/annonce-(\d+)")
PRICE_LINE = re.compile(r"^([\d\s\u202f\xa0]+)\s*F\s*CFA$", re.I)
KM_LINE = re.compile(r"^([\d\s\u202f\xa0]+)\s*km$", re.I)
CAT_LINE = re.compile(r"^(Motos|Scooters)\s+(Neuf|Occasion)$", re.I)


def parse_card(text: str, href: str = ""):
    """Turn the text of one listing card into a raw dict (None if it is not a listing)."""
    lines = [" ".join(l.split()) for l in text.splitlines() if l.strip()]
    price = location = km = posted = seller = category = title = ""
    for i, line in enumerate(lines):
        if not price and PRICE_LINE.match(line):
            price = line
            location = lines[i + 1] if i + 1 < len(lines) else ""
        elif not km and KM_LINE.match(line):
            km = line
        elif not category and CAT_LINE.match(line):
            category = line
            title = lines[i + 1] if i + 1 < len(lines) else ""
        elif not posted and re.search(r"il y a", line, re.I):
            posted = line
        elif not seller and line.startswith("Par "):
            seller = line
    if not price:
        return None
    ref = re.search(r"Ref\.?\s*(\d+)", text)
    m = URL_RE.search(href)
    cond, typ = (m.group(1), m.group(2)) if m else (category.split()[-1].lower() if category else "",
                                                     category.split()[0].lower() if category else "")
    return {
        "ref": ref.group(1) if ref else (m.group(5) if m else ""),
        "title": title, "brand_slug": m.group(3) if m else "",
        "category_raw": category, "type_raw": typ, "condition_raw": cond,
        "price_raw": price, "location_raw": location, "mileage_raw": km,
        "posted_raw": posted, "seller_raw": seller, "url": href,
    }


def scrape_page(driver, page: int, wait: int = 10) -> list[dict]:
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.common.exceptions import TimeoutException

    driver.get(BASE_URL.format(page))
    try:
        WebDriverWait(driver, wait).until(lambda d: d.find_elements(By.CSS_SELECTOR, LINK_CSS))
    except TimeoutException:
        return []
    rows = []
    for card in driver.execute_script(JS_CARDS):
        row = parse_card(card["text"], card["href"])
        if row:
            rows.append(row)
    return rows


def scrape_motos(driver, start: int = 1, end: int = 100, progress=None, pause: float = 1.0) -> pd.DataFrame:
    """Scrape pages start..end (max 100); stops when a page is empty (the site ends at ~page 55)."""
    rows, seen = [], set()
    for page in range(start, end + 1):
        page_rows = [r for r in scrape_page(driver, page) if r["url"] not in seen]
        if not page_rows:
            break
        seen.update(r["url"] for r in page_rows)
        rows.extend(page_rows)
        if progress:
            progress(page, len(page_rows), len(page_rows))
        time.sleep(pause)
    return pd.DataFrame(rows)


def _posted_to_months(text) -> float:
    m = re.search(r"il y a\s+(\d+)\s+([a-zéû]+)", str(text), re.I)
    if not m:
        return float("nan")
    n, unit = int(m.group(1)), m.group(2).lower()
    if unit.startswith("mois"):
        return float(n)
    if unit.startswith(("an", "ann")):
        return float(12 * n)
    if unit.startswith("jour"):
        return round(n / 30, 2)
    if unit.startswith("semaine"):
        return round(n / 4.345, 2)
    return 0.0  # minutes / hours


def clean_motos(raw: pd.DataFrame) -> pd.DataFrame:
    if raw.empty:
        return raw
    d = raw.copy()
    brand_text = d["brand_slug"].str.replace("-", " ")

    def split_title(row_title, row_brand):
        t = str(row_title).strip()
        year = re.search(r"\b((?:19|20)\d{2})\s*$", t)
        base = t[:year.start()].strip() if year else t
        if row_brand and base.lower().startswith(row_brand.lower()):
            brand = base[:len(row_brand)]
            model = base[len(row_brand):].strip()
        else:
            brand = row_brand.title() if row_brand else (base.split()[0] if base else "")
            model = base[len(brand):].strip() if base.lower().startswith(brand.lower()) else base
        return brand, model, int(year.group(1)) if year else None

    parts = [split_title(t, b) for t, b in zip(d["title"], brand_text)]
    d["brand"] = [p[0] for p in parts]
    d["model"] = [p[1] for p in parts]
    d["year"] = pd.array([p[2] for p in parts], dtype="Int64")
    d["vehicle_type"] = d.pop("type_raw").str.lower().map({"motos": "Motorcycle", "scooters": "Scooter"})
    d["condition"] = d.pop("condition_raw").str.lower().map({"neuf": "New", "occasion": "Used"})
    d["price"] = pd.to_numeric(d.pop("price_raw").str.replace(r"\D", "", regex=True), errors="coerce").astype("Int64")
    d["mileage"] = pd.to_numeric(d.pop("mileage_raw").str.replace(r"\D", "", regex=True), errors="coerce").astype("Int64")
    loc = d.pop("location_raw").str.split(",")
    d["neighborhood"] = loc.str[0].str.strip()
    d["city"] = loc.str[-1].str.strip()
    d["months_since_posted"] = d.pop("posted_raw").map(_posted_to_months)
    d["seller"] = d.pop("seller_raw").str.replace(r"^Par\s+", "", regex=True).str.strip()
    d["ref"] = pd.to_numeric(d["ref"], errors="coerce").astype("Int64")
    d = d.drop_duplicates(subset="url").dropna(subset=["price"]).reset_index(drop=True)
    return d[["ref", "title", "brand", "model", "year", "vehicle_type", "condition", "price", "mileage",
              "neighborhood", "city", "months_since_posted", "seller", "url"]]
