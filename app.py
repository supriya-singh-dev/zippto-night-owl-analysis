import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
st.title("Zippto Night Owl: does night delivery make money?")
st.caption("Since 28 Sep 2026, cleaned delivered orders. Night = 00:00 to 04:00 IST.")

d = pd.read_csv("dashboard_daily.csv", parse_dates=["date"])
stores = pd.read_csv("night_stores.csv").set_index("city").night_stores

cities = st.sidebar.multiselect("City", sorted(d.city.unique()), default=sorted(d.city.unique()))
start = st.sidebar.date_input("From", d.date.min(), min_value=d.date.min(), max_value=d.date.max())
end = st.sidebar.date_input("To", d.date.max(), min_value=d.date.min(), max_value=d.date.max())
d = d[d.city.isin(cities) & d.date.between(pd.Timestamp(start), pd.Timestamp(end))]
if d.empty:
    st.warning("No data for these filters.")
    st.stop()

nights = d.date.nunique()
store_cost = stores.reindex(cities).dropna() * nights * 2300
night, day = d[d.day_night == "Night"], d[d.day_night == "Day"]
night_cm = (night.cm_before_store.sum() - store_cost.sum()) / night.orders.sum()

a, b, c, e = st.columns(4)
a.metric("Night order share", f"{night.orders.sum() / d.orders.sum():.2%}")
b.metric("Night margin / order", f"Rs {night_cm:.2f}")
c.metric("Day margin / order", f"Rs {day.cm_before_store.sum() / day.orders.sum():.2f}")
e.metric("Total night profit/loss", f"Rs {night_cm * night.orders.sum():,.0f}")

left, right = st.columns(2)
left.subheader("Night margin per order by city")
left.bar_chart((night.groupby("city").cm_before_store.sum() - store_cost)
               / night.groupby("city").orders.sum())
right.subheader("Net GMV by city")
right.bar_chart((d.gmv - d.refund).groupby(d.city).sum())

g = d.groupby("day_night")[["orders", "on_time", "gmv", "refund"]].sum()
left.subheader("On-time %")
left.bar_chart(g.on_time / g.orders * 100)
right.subheader("Refund rate %")
right.bar_chart(g.refund / g.gmv * 100)

st.subheader("Night orders per week")
st.line_chart(night.groupby([pd.Grouper(key="date", freq="W-SUN"), "city"]).orders.sum().unstack())

st.subheader("Free-delivery experiment (all cities, full period)")
x = pd.read_csv("experiment_summary.csv").set_index("experiment_group")
st.metric("Lift in night orders per user",
          f"{x['mean']['free_delivery'] / x['mean']['control'] - 1:.2%}")
st.dataframe(x)
