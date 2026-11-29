from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import database as db

st.set_page_config(page_title="Data Collection - 4 sources", page_icon="📊", layout="wide")

try:  # optional secrets (evaluation form links)
    SECRETS = dict(st.secrets)
except Exception:
    SECRETS = {}
KOBO_URL = SECRETS.get("KOBO_URL", "https://ee.kobotoolbox.org/REPLACE_WITH_YOUR_LINK")
GFORM_URL = SECRETS.get("GFORM_URL", "https://forms.gle/REPLACE_WITH_YOUR_LINK")

db.init_db()
db.seed_from_csv_if_empty()

SOURCES = ["Books to Scrape", "Gaaraas (Dakar cars)", "Dakar-Auto (motos & scooters)", "Weather bulletins (PDF)"]
TABLE = {SOURCES[0]: "books", SOURCES[1]: "cars", SOURCES[2]: "motos", SOURCES[3]: "bulletins"}
RAW_FILES = {
    SOURCES[0]: "data/raw/books_webscraper_raw.csv",
    SOURCES[1]: "data/raw/gaaraas_webscraper_raw.csv",
    SOURCES[2]: "data/raw/dakar_auto_motos_webscraper_raw.csv",
    SOURCES[3]: "data/raw/bulletins_raw.csv",
}
MAX_PAGES = {SOURCES[0]: 50, SOURCES[1]: 100, SOURCES[2]: 100}


# ---------------------------------------------------------------- 1. Scraper
def page_scraper():
    st.header("🕷️ Scrape data")
    source = st.radio("Source", SOURCES, horizontal=True)

    if source == SOURCES[3]:
        st.write("Upload one or more weather bulletin PDFs. They are read with pdfplumber and the "
                 "**year** and **month** variables are added.")
        files = st.file_uploader("Bulletin PDFs", type="pdf", accept_multiple_files=True)
        if files and st.button("Extract data", type="primary"):
            from scrapers.bulletins import scrape_bulletins, clean_bulletins
            import io
            handles = []
            for f in files:
                b = io.BytesIO(f.getvalue())
                b.name = f.name
                handles.append(b)
            try:
                raw_pages, _ = scrape_bulletins(handles)
                st.session_state["scraped"] = (source, clean_bulletins(raw_pages))
            except Exception as exc:
                st.error(f"Error while reading the PDFs: {exc}")
    else:
        max_page = MAX_PAGES[source]
        c1, c2 = st.columns(2)
        start = c1.number_input("First page", 1, max_page, 1)
        end = c2.number_input("Last page", 1, max_page, 2)
        if source == SOURCES[0]:
            st.info("Each page holds 20 books and every book page is visited: expect ~30 s per page.")
        if end < start:
            st.error("The last page must be greater than or equal to the first page.")
            return
        if st.button("Start scraping", type="primary"):
            from scrapers.driver import get_driver
            from scrapers.books import scrape_books, clean_books
            from scrapers.gaaraas import scrape_gaaraas, clean_gaaraas
            from scrapers.motos import scrape_motos, clean_motos

            bar, info = st.progress(0.0), st.empty()
            total = int(end - start + 1)

            def progress(page, i, n):
                bar.progress(min(((page - start) + i / max(n, 1)) / total, 1.0))
                info.text(f"Page {page} - item {i}/{n}")

            driver = None
            try:
                with st.spinner("Starting headless Chrome..."):
                    driver = get_driver()
                if source == SOURCES[0]:
                    clean = clean_books(scrape_books(driver, int(start), int(end), progress))
                elif source == SOURCES[1]:
                    clean = clean_gaaraas(scrape_gaaraas(driver, int(start), int(end), progress))
                else:
                    clean = clean_motos(scrape_motos(driver, int(start), int(end), progress))
                st.session_state["scraped"] = (source, clean)
            except Exception as exc:
                st.error(f"Error while scraping: {exc}")
            finally:
                if driver:
                    driver.quit()
            bar.progress(1.0)

    if "scraped" in st.session_state:
        src, df = st.session_state["scraped"]
        st.success(f"{len(df)} cleaned rows - {src}")
        st.dataframe(df)
        c1, c2 = st.columns(2)
        if c1.button("💾 Save to SQL database"):
            st.success(f"{db.save_df(TABLE[src], df)} rows saved.")
        c2.download_button("⬇️ Download as CSV", df.to_csv(index=False).encode("utf-8"),
                           file_name="scraping_result.csv", mime="text/csv")


# ------------------------------------------- 2. Download raw (not cleaned) data
def page_raw():
    st.header("📥 Download raw data (not cleaned)")
    st.caption("Sources 1-3: exported with the Web Scraper extension. Source 4: raw pdfplumber extraction "
               "(with the year and month variables).")
    for name, path in RAW_FILES.items():
        st.subheader(name)
        if Path(path).exists():
            df = pd.read_csv(path)
            st.caption(f"{len(df)} rows x {df.shape[1]} columns")
            st.dataframe(df.head(50))
            st.download_button(f"⬇️ Download {Path(path).name}", Path(path).read_bytes(),
                               file_name=Path(path).name, mime="text/csv", key=path)
        else:
            st.warning(f"File not found: {path}")


# ----------------------------------------------------- 3. Dashboards (cleaned)
def dashboard_books():
    df = db.load_table("books")
    if df.empty:
        st.info("No Books data yet.")
        return
    cats = st.multiselect("Categories", sorted(df["category"].dropna().unique()), key="b_cat")
    if cats:
        df = df[df["category"].isin(cats)]
    k = st.columns(4)
    k[0].metric("Books", len(df))
    k[1].metric("Average price", f"£{df['price'].mean():.2f}" if len(df) else "-")
    k[2].metric("In stock", f"{(df['availability'] == 'In stock').mean() * 100:.0f} %" if len(df) else "-")
    k[3].metric("Average rating", f"{df['rating'].mean():.2f} / 5" if len(df) else "-")
    a, b = st.columns(2)
    a.plotly_chart(px.histogram(df, x="price", nbins=30, title="Price distribution (£)"))
    r = df["rating"].value_counts().sort_index().reset_index()
    r.columns = ["rating", "books"]
    b.plotly_chart(px.bar(r, x="rating", y="books", title="Rating distribution"))
    cat = df.groupby("category")["price"].agg(["mean", "count"]).reset_index().sort_values("count", ascending=False).head(15)
    c, d = st.columns(2)
    c.plotly_chart(px.bar(cat, x="category", y="count", title="Top 15 categories"))
    d.plotly_chart(px.bar(cat, x="category", y="mean", title="Average price by category (£)"))
    st.dataframe(df.drop(columns=["description"], errors="ignore"))


def dashboard_cars():
    df = db.load_table("cars")
    if df.empty:
        st.info("No Gaaraas data yet.")
        return
    brands = st.multiselect("Brands", sorted(df["brand"].dropna().unique()), key="c_brand")
    if brands:
        df = df[df["brand"].isin(brands)]
    k = st.columns(4)
    k[0].metric("Listings", len(df))
    k[1].metric("Average price", f"{df['price'].mean():,.0f} FCFA".replace(",", " ") if len(df) else "-")
    k[2].metric("Average mileage", f"{df['mileage'].mean():,.0f} km".replace(",", " ") if len(df) else "-")
    k[3].metric("Average year", f"{df['year'].mean():.0f}" if len(df) else "-")
    a, b = st.columns(2)
    a.plotly_chart(px.histogram(df, x="price", nbins=30, title="Price distribution (FCFA)"))
    top = df["brand"].value_counts().head(15).reset_index()
    top.columns = ["brand", "listings"]
    b.plotly_chart(px.bar(top, x="brand", y="listings", title="Top 15 brands"))
    c, d = st.columns(2)
    c.plotly_chart(px.scatter(df, x="year", y="price", color="gearbox", hover_data=["brand", "model"], title="Price by year"))
    d.plotly_chart(px.box(df, x="gearbox", y="price", title="Price by gearbox type"))
    st.dataframe(df)


def dashboard_motos():
    df = db.load_table("motos")
    if df.empty:
        st.info("No Dakar-Auto data yet.")
        return
    f1, f2 = st.columns(2)
    brands = f1.multiselect("Brands", sorted(df["brand"].dropna().unique()), key="m_brand")
    conds = f2.multiselect("Condition", sorted(df["condition"].dropna().unique()), key="m_cond")
    if brands:
        df = df[df["brand"].isin(brands)]
    if conds:
        df = df[df["condition"].isin(conds)]
    k = st.columns(4)
    k[0].metric("Listings", len(df))
    k[1].metric("Median price", f"{df['price'].median():,.0f} FCFA".replace(",", " ") if len(df) else "-")
    k[2].metric("Scooters", f"{(df['vehicle_type'] == 'Scooter').mean() * 100:.0f} %" if len(df) else "-")
    k[3].metric("New", f"{(df['condition'] == 'New').mean() * 100:.0f} %" if len(df) else "-")
    a, b = st.columns(2)
    a.plotly_chart(px.histogram(df[df["price"] < df["price"].quantile(0.98)], x="price", nbins=30,
                                title="Price distribution (FCFA, top 2% removed)"))
    top = df["brand"].value_counts().head(15).reset_index()
    top.columns = ["brand", "listings"]
    b.plotly_chart(px.bar(top, x="brand", y="listings", title="Top 15 brands"))
    c, d = st.columns(2)
    c.plotly_chart(px.scatter(df, x="year", y="price", color="vehicle_type", hover_data=["brand", "model"], title="Price by year"))
    d.plotly_chart(px.pie(df, names="condition", title="New vs used"))
    e, f = st.columns(2)
    pm = df.groupby("brand")["price"].median().sort_values(ascending=False).head(15).reset_index()
    e.plotly_chart(px.bar(pm, x="brand", y="price", title="Median price by brand (top 15)"))
    cities = df["city"].value_counts().head(10).reset_index()
    cities.columns = ["city", "listings"]
    f.plotly_chart(px.bar(cities, x="city", y="listings", title="Listings by city"))
    st.dataframe(df)


def dashboard_bulletins():
    df = db.load_table("bulletins")
    if df.empty:
        st.info("No bulletin data yet.")
        return
    k = st.columns(4)
    k[0].metric("Bulletins (PDF files)", df["source_file"].nunique())
    k[1].metric("Pages", len(df))
    k[2].metric("Years covered", df["year"].nunique())
    k[3].metric("Words", f"{int(df['n_words'].sum()):,}".replace(",", " "))
    a, b = st.columns(2)
    per_month = df.groupby(["year", "month"]).agg(pages=("page", "count"), words=("n_words", "sum")).reset_index()
    per_month["period"] = per_month["year"].astype(str) + "-" + per_month["month"].astype(str).str.zfill(2)
    a.plotly_chart(px.bar(per_month, x="period", y="pages", title="Pages per year-month"))
    b.plotly_chart(px.bar(per_month, x="period", y="words", title="Words per year-month"))
    tables_path = Path("data/clean/bulletin_tables_clean.csv")
    if tables_path.exists():
        t = pd.read_csv(tables_path)
        st.subheader("Extracted tables")
        num_cols = [c for c in t.select_dtypes("number").columns if c not in ("year", "month", "page", "table_no")]
        if num_cols:
            col = st.selectbox("Numeric column", num_cols)
            t["period"] = t["year"].astype("Int64").astype(str) + "-" + t["month"].astype("Int64").astype(str).str.zfill(2)
            st.plotly_chart(px.box(t, x="period", y=col, title=f"{col} by year-month"))
        st.dataframe(t)
    st.dataframe(df.drop(columns=["text"]))


def page_dashboard():
    st.header("📊 Dashboards (cleaned data) - one per source")
    tabs = st.tabs(["📚 Books", "🚗 Gaaraas", "🏍️ Dakar-Auto motos", "🌦️ Bulletins"])
    for tab, fn in zip(tabs, (dashboard_books, dashboard_cars, dashboard_motos, dashboard_bulletins)):
        with tab:
            fn()


# ------------------------------------------------------- 4. Evaluation forms
def page_forms():
    st.header("📝 Evaluate the application")
    st.write("Please fill in one of the two evaluation forms:")
    c1, c2 = st.columns(2)
    c1.link_button("Kobo form", KOBO_URL)
    c2.link_button("Google Forms form", GFORM_URL)
    if "REPLACE" in KOBO_URL or "REPLACE" in GFORM_URL:
        st.warning("Set KOBO_URL and GFORM_URL in the app secrets.")


PAGES = {"🕷️ Scraper": page_scraper, "📥 Download raw data": page_raw,
         "📊 Dashboards": page_dashboard, "📝 Evaluation forms": page_forms}
choice = st.sidebar.radio("Navigation", list(PAGES))
PAGES[choice]()
