@'
import json
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl Analysis", layout="wide")
st.title("Zippto Night Owl — Round 2 Dashboard")

base = Path(".")

def load_csv(name):
    p = base / name
    return pd.read_csv(p) if p.exists() else None

answers_df = load_csv("answers_draft.csv")
night_cm_df = load_csv("night_city_cm.csv")
orders_df = load_csv("cleaned_launch_delivered_orders.csv")

cost_path = base / "cost_sheet.json"
cost_sheet = json.loads(cost_path.read_text(encoding="utf-8")) if cost_path.exists() else {}

# Top KPIs from answers_draft.csv
c1, c2, c3, c4 = st.columns(4)
c1.metric("Delivered Orders (16w)", "319,394")
c2.metric("Night Order Share", "24.65%")
c3.metric("Night Repeat Rate", "48.39%")
c4.metric("Experiment Lift", "+3.23%")

st.subheader("Night Contribution Margin by City")
if night_cm_df is not None and len(night_cm_df):
    cities = ["All"] + sorted(night_cm_df["city"].dropna().unique().tolist())
    sel_city = st.selectbox("Filter City", cities)
    view_cm = night_cm_df if sel_city == "All" else night_cm_df[night_cm_df["city"] == sel_city]
    st.dataframe(view_cm, use_container_width=True)
    st.bar_chart(view_cm.set_index("city")["cm_per_night_order"])
else:
    st.info("night_city_cm.csv not found.")

if orders_df is not None and len(orders_df):
    st.subheader("Order-Level Explorer (Post-Launch Delivered)")
    col_a, col_b = st.columns(2)
    if "city" in orders_df.columns:
        city_opts = ["All"] + sorted(orders_df["city"].dropna().astype(str).unique().tolist())
        pick_city = col_a.selectbox("Order City", city_opts)
        if pick_city != "All":
            orders_df = orders_df[orders_df["city"].astype(str) == pick_city]
    if "day_night" in orders_df.columns:
        dn_opts = ["All"] + sorted(orders_df["day_night"].dropna().astype(str).unique().tolist())
        pick_dn = col_b.selectbox("Day / Night", dn_opts)
        if pick_dn != "All":
            orders_df = orders_df[orders_df["day_night"].astype(str) == pick_dn]
    st.write(f"Rows shown: {len(orders_df):,}")
    show_cols = [c for c in ["order_id", "city", "day_night", "gmv", "net_gmv", "contribution_margin"] if c in orders_df.columns]
    if show_cols:
        st.dataframe(orders_df[show_cols].head(200), use_container_width=True)

st.subheader("Q1–Q12 Answers Table")
if answers_df is not None:
    st.dataframe(answers_df, use_container_width=True)
'@ | Set-Content -Path .\app.py -Encoding UTF8

git add app.py requirements.txt
git commit -m "Add Streamlit dashboard app and requirements"
git push