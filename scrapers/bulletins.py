"""Source 4 - Weather bulletins (PDF files) read with pdfplumber.
Every row gets a `year` and a `month` variable, detected from the file name (or the first page text).
"""
import re
import urllib.request
from pathlib import Path
import pandas as pd

MONTHS = {
    "janvier": 1, "january": 1, "fevrier": 2, "février": 2, "february": 2, "mars": 3, "march": 3,
    "avril": 4, "april": 4, "mai": 5, "may": 5, "juin": 6, "june": 6, "juillet": 7, "july": 7,
    "aout": 8, "août": 8, "august": 8, "septembre": 9, "september": 9, "octobre": 10, "october": 10,
    "novembre": 11, "november": 11, "decembre": 12, "décembre": 12, "december": 12,
}
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]


def detect_year_month(*texts):
    """Find (year, month) in file names / text. Handles '2024-05', '05_2024', 'mai 2024', 'May-2024'."""
    for t in texts:
        t = str(t).lower()
        m = re.search(r"(20\d{2})[-_/. ](0?[1-9]|1[0-2])(?!\d)", t)
        if m:
            return int(m.group(1)), int(m.group(2))
        m = re.search(r"(?<!\d)(0?[1-9]|1[0-2])[-_/. ](20\d{2})", t)
        if m:
            return int(m.group(2)), int(m.group(1))
        for name, num in MONTHS.items():
            m = re.search(rf"{name}\W*(20\d{{2}})", t) or re.search(rf"(20\d{{2}})\W*{name}", t)
            if m:
                return int(m.group(1)), num
    return None, None


def download_pdf(url: str, folder: str = "data/bulletins") -> str:
    Path(folder).mkdir(parents=True, exist_ok=True)
    dest = Path(folder) / url.split("/")[-1].split("?")[0]
    urllib.request.urlretrieve(url, dest)
    return str(dest)


def extract_bulletin(pdf, name: str = ""):
    """Read one PDF (path or file-like object). Returns (pages_df, tables_df) with year and month columns."""
    import pdfplumber
    name = name or str(getattr(pdf, "name", pdf))
    pages, tables = [], []
    with pdfplumber.open(pdf) as doc:
        first_text = (doc.pages[0].extract_text() or "") if doc.pages else ""
        year, month = detect_year_month(Path(name).stem, first_text[:600])
        for number, page in enumerate(doc.pages, 1):
            page_tables = page.extract_tables() or []
            pages.append({"source_file": Path(name).name, "year": year, "month": month, "page": number,
                          "n_tables": len(page_tables), "text": page.extract_text() or ""})
            for t_no, table in enumerate(page_tables, 1):
                rows = [[(c or "").strip() for c in row] for row in table if row]
                if not rows:
                    continue
                header_ok = all(rows[0]) and len(set(rows[0])) == len(rows[0])
                cols = rows[0] if header_ok else [f"col_{i}" for i in range(len(rows[0]))]
                body = rows[1:] if header_ok else rows
                df = pd.DataFrame(body, columns=cols[:len(body[0])] if body else cols)
                df.insert(0, "table_no", t_no)
                df.insert(0, "page", number)
                df.insert(0, "month", month)
                df.insert(0, "year", year)
                df.insert(0, "source_file", Path(name).name)
                tables.append(df)
    return pd.DataFrame(pages), (pd.concat(tables, ignore_index=True) if tables else pd.DataFrame())


def scrape_bulletins(pdf_paths) -> tuple:
    """Read many PDFs. Returns raw (pages_df, tables_df)."""
    all_pages, all_tables = [], []
    for p in pdf_paths:
        pg, tb = extract_bulletin(p)
        all_pages.append(pg)
        if not tb.empty:
            all_tables.append(tb)
    pages = pd.concat(all_pages, ignore_index=True) if all_pages else pd.DataFrame()
    tables = pd.concat(all_tables, ignore_index=True) if all_tables else pd.DataFrame()
    return pages, tables


def clean_bulletins(pages: pd.DataFrame) -> pd.DataFrame:
    if pages.empty:
        return pages
    d = pages.copy()
    d["text"] = d["text"].fillna("").str.replace(r"[ \t]+", " ", regex=True).str.strip()
    d["year"] = pd.to_numeric(d["year"], errors="coerce").astype("Int64")
    d["month"] = pd.to_numeric(d["month"], errors="coerce").astype("Int64")
    d["month_name"] = d["month"].map(lambda m: MONTH_NAMES[int(m) - 1] if pd.notna(m) else None)
    d["n_words"] = d["text"].str.split().str.len()
    d["key"] = d["source_file"] + "#p" + d["page"].astype(str)
    return d[["key", "source_file", "year", "month", "month_name", "page", "n_tables", "n_words", "text"]]


def clean_bulletin_tables(tables: pd.DataFrame) -> pd.DataFrame:
    """Strip cells and convert numeric-looking columns (comma decimals accepted)."""
    if tables.empty:
        return tables
    d = tables.copy()
    for c in d.columns:
        if c in ("source_file", "year", "month", "page", "table_no"):
            continue
        s = d[c].astype(str).str.strip().replace({"": None, "None": None})
        num = pd.to_numeric(s.str.replace(",", ".", regex=False).str.replace(r"[^\d.\-]", "", regex=True), errors="coerce")
        d[c] = num if num.notna().mean() > 0.6 else s
    return d
