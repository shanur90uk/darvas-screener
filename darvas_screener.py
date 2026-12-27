import pandas as pd
import streamlit as st
import yfinance as yf


def current_box(df, days=3):
    """Return (top, bottom) of the Darvas box the price is still inside, else None."""
    high, low, close = df["High"].values, df["Low"].values, df["Close"].values
    top_i, bot_i, top, bottom = 0, None, high[0], None
    for i in range(1, len(df)):
        if bottom is not None:
            # Box is complete: a close outside it starts a new one
            if close[i] > top or close[i] < bottom:
                top_i, top, bot_i, bottom = i, high[i], None, None
        elif high[i] > top:
            top_i, top, bot_i = i, high[i], None
        elif i - top_i >= days:
            # Top has held; now wait for a low that holds
            if bot_i is None or low[i] < low[bot_i]:
                bot_i = i
            elif i - bot_i >= days:
                bottom = low[bot_i]
    return None if bottom is None else (top, bottom)


@st.cache_data(ttl=86400)
def us_symbols():
    """Stocks on Nasdaq, NYSE and other US exchanges (no ETFs or OTC)."""
    base = "https://www.nasdaqtrader.com/dynamic/SymDir/"
    found = set()
    for name, col in [("nasdaqlisted.txt", "Symbol"), ("otherlisted.txt", "ACT Symbol")]:
        t = pd.read_csv(base + name, sep="|", keep_default_na=False)
        t = t[(t["Test Issue"] == "N") & (t["ETF"] == "N")]
        t = t[~t["Security Name"].str.contains("Warrant| Right| Unit|Preferred|Notes", case=False)]
        found.update(s.replace(".", "-") for s in t[col] if "$" not in s)
    return sorted(found)


st.title("Darvas box screener")
near = st.slider("How close to the box top (%)", 0.5, 10.0, 2.0, 0.5)
min_price = st.number_input("Minimum price (US$)", value=5.0)
min_volume = st.number_input("Minimum average daily volume", value=500000, step=100000)

if st.button("Scan all US stocks"):
    symbols = us_symbols()
    rows, loaded = [], 0
    bar = st.progress(0.0, "Scanning. This takes several minutes.")
    for start in range(0, len(symbols), 100):
        batch = symbols[start:start + 100]
        try:
            data = yf.download(batch, period="1y", group_by="ticker",
                               auto_adjust=True, progress=False, threads=4)
        except Exception:
            data = None
        for t in batch:
            try:
                df = data[t].dropna()
                if len(df) < 60:
                    continue
                loaded += 1
                price = df["Close"].iloc[-1]
                average = df["Volume"].iloc[-21:-1].mean()
                if price < min_price or average < min_volume:
                    continue
                box = current_box(df)
                if box is None:
                    continue
                top, bottom = box
                gap = (top - price) / top * 100
                if 0 <= gap <= near:
                    rows.append({
                        "Stock": t,
                        "Price": round(price, 2),
                        "Box top": round(top, 2),
                        "Box bottom": round(bottom, 2),
                        "% below top": round(gap, 2),
                        "Volume vs average": round(df["Volume"].iloc[-1] / average, 2),
                        "% below 52-week high": round((1 - price / df["High"].max()) * 100, 1),
                    })
            except Exception:
                pass
        bar.progress(min((start + 100) / len(symbols), 1.0))

    st.caption(f"Got enough data for {loaded} of {len(symbols)} symbols.")
    if rows:
        st.dataframe(pd.DataFrame(rows).sort_values("% below top"), hide_index=True)
    else:
        st.info("No matches. If few symbols loaded, Yahoo may be limiting requests; try later.")
