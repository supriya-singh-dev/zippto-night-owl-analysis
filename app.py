import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
st.title("Zippto Night Owl: does night delivery make money?")
st.caption("Since 28 Sep 2026, cleaned delivered orders. Night = 00:00 to 04:00 IST. "
           "Margin includes the night store cost, spread over each store-night's orders.")

BANDS = ["00-04", "04-08", "08-12", "12-16", "16-20", "20-24"]

@st.cache_data
def load():
    d = pd.read_csv("dashboard_orders.csv.gz")
    d["band"] = d.hour.floordiv(4).map(dict(enumerate(BANDS)))
    return d

d = load()

def pick(label, col):
    options = sorted(d[col].unique())
    return st.sidebar.multiselect(label, options, default=options)

city, band = pick("City", "city"), pick("Hour band (IST)", "band")
week, group = pick("Week since launch", "week"), pick("Experiment group", "group")
d = d[d.city.isin(city) & d.band.isin(band) & d.week.isin(week) & d.group.isin(group)]
if d.empty:
    st.warning("No data for these filters.")
    st.stop()

def summary(x):
    per_customer = x.groupby("customer_id").size()
    return {"Orders": len(x), "GMV": x.gmv.sum(), "Net GMV": x.gmv.sum() - x.refund.sum(),
            "AOV": x.gmv.mean(), "Margin / order": x.cm.mean(),
            "Repeat rate %": (per_customer >= 2).mean() * 100, "On-time %": x.on_time.mean() * 100}

def table(by):
    return pd.DataFrame({k: summary(v) for k, v in d.groupby(by)}).T.round(2)

def show(name, value):
    if "GMV" in name:
        return f"{value / 1e7:.2f} Cr"
    if name == "Orders":
        return f"{value:,.0f}"
    return f"{value:,.2f}"

t = summary(d)
for col, (name, value) in zip(st.columns(len(t)), t.items()):
    col.metric(name, show(name, value))

night = d[d.hour < 4]
if len(night):
    a, b, c = st.columns(3)
    a.metric("Night margin / order", f"Rs {night.cm.mean():.2f}")
    b.metric("Total night profit/loss", f"Rs {night.cm.sum():,.0f}")
    c.metric("Night repeat rate", f"{(night.groupby('customer_id').size() >= 2).mean():.2%}")

left, right = st.columns(2)
left.subheader("Margin per order by hour band")
left.bar_chart(d.groupby("band").cm.mean())
right.subheader("Margin per order by city")
right.bar_chart(d.groupby("city").cm.mean())
left.subheader("Orders per week")
left.line_chart(d.groupby(["week", "city"]).size().unstack())
right.subheader("Margin per order per week")
right.line_chart(d.groupby(["week", "city"]).cm.mean().unstack())

st.subheader("Experiment groups (current filters)")
st.dataframe(table("group"))

st.subheader("Drill down: city, then store")
st.dataframe(table("city"))
chosen = st.selectbox("Open a city", sorted(d.city.unique()))
d = d[d.city == chosen]
st.dataframe(table("store_id"))