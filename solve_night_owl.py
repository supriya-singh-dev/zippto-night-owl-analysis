import json
from pathlib import Path
import numpy as np
import pandas as pd

CITY_MAP = {
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
}


def clean_city(val: object) -> str:
    text = str(val).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return "Unknown"
    return CITY_MAP.get(text.lower(), text.title())


def parse_bool_series(series: pd.Series) -> pd.Series:
    return series.fillna(False).astype(str).str.strip().str.lower().isin(["true", "1", "yes"])


base = Path(".")
orders = pd.read_csv(base / "orders.csv")
stores = pd.read_csv(base / "stores.csv")
riders = pd.read_csv(base / "riders.csv")
exp = pd.read_csv(base / "experiment_assignment.csv")
rider_cost = pd.read_csv(base / "cost_rider_by_hour.csv")

with open(base / "cost_sheet.json", "r", encoding="utf-8") as f:
    cost_sheet = json.load(f)

print("=== Quick Sanity Checks ===")
print("statuses:", orders["status"].value_counts(dropna=False).to_dict())
print("is_test:", orders["is_test"].value_counts(dropna=False).to_dict())
print("source_system:", orders["source_system"].value_counts(dropna=False).to_dict())
print("created_at samples:", orders["created_at"].dropna().astype(str).head(10).tolist())
print("rider_cost cols:", list(rider_cost.columns))
print("exp groups:", exp["experiment_group"].value_counts(dropna=False).to_dict())

# Q10: Exact duplicate rows removed
exact_dups_removed = int(orders.duplicated().sum())
df = orders.drop_duplicates().copy()

oid_dups_after = int(df["order_id"].duplicated().sum())
print(f"exact_dups_removed={exact_dups_removed}, order_id_dups_after={oid_dups_after}")
if oid_dups_after > 0:
    print(
        "sample_dup_order_ids:",
        df[df.duplicated("order_id", keep=False)]
        .sort_values("order_id")
        .head(6)[["order_id", "created_at", "status", "gmv"]]
        .to_dict(orient="records"),
    )

# Filter out test orders if present
if "is_test" in df.columns:
    df = df[~parse_bool_series(df["is_test"])].copy()

# Normalize city names early so Q2, Q6, Q7, and store merges all use canonical cities
if "city" in df.columns:
    df["city"] = df["city"].apply(clean_city)
if "city" in stores.columns:
    stores["city"] = stores["city"].apply(clean_city)

# Q11: UTC vs IST detection (mixed formats safe)
s = df["created_at"].astype(str).str.strip()
has_z_or_utc = (
    s.str.endswith("Z")
    | s.str.contains("UTC", case=False, na=False)
    | s.str.contains(r"[+-]00:00$", regex=True, na=False)
)
utc_rows = int(has_z_or_utc.sum())

ts_parsed = pd.to_datetime(s, format="ISO8601", utc=True, errors="coerce")
df["created_at_ist"] = ts_parsed.dt.tz_convert("Asia/Kolkata")
df["hour_ist"] = df["created_at_ist"].dt.hour
df["date_ist"] = df["created_at_ist"].dt.date
df["is_night"] = df["hour_ist"].between(0, 3)  # 00:00 to 04:00 IST
df["day_night"] = np.where(df["is_night"], "Night", "Day")

print("null_timestamps_after_parse:", int(df["created_at_ist"].isna().sum()))
print(
    "utc_by_source_system:",
    df.groupby("source_system")["created_at"]
    .apply(lambda x: int(x.astype(str).str.strip().str.endswith("Z").sum()))
    .to_dict(),
)

launch_ist = pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
df["since_launch"] = df["created_at_ist"] >= launch_ist

# Delivered orders (all 16 weeks for Q1)
delivered = df[df["status"].astype(str).str.strip().str.lower() == "delivered"].copy()
q1_delivered_all_16w = int(len(delivered))

# Refunds: check refund status rows AND/OR refund columns if present
refund_cols = [c for c in df.columns if "refund" in c.lower()]
print("refund_cols_in_orders:", refund_cols)
refund_mask = df["status"].astype(str).str.strip().str.lower().str.contains("refund", na=False)
refund_by_order_id = df[refund_mask].groupby("order_id")["gmv"].sum()
delivered["refund_gmv"] = delivered["order_id"].map(refund_by_order_id).fillna(0.0)
delivered["net_gmv"] = delivered["gmv"] - delivered["refund_gmv"]

launch_del = delivered[delivered["since_launch"]].copy()

# Q2: Net GMV by city since launch, ranked (canonicalized)
q2_net_gmv_city = (
    launch_del.groupby("city", as_index=False)["net_gmv"]
    .sum()
    .sort_values("net_gmv", ascending=False)
)
q2_net_gmv_city["net_gmv"] = q2_net_gmv_city["net_gmv"].round(2)

# Q3: Share of orders since launch that are night (%)
q3_night_share_pct = float(launch_del["is_night"].mean() * 100) if len(launch_del) else 0.0

# Q4: AOV (GMV) night vs day since launch
q4_aov = launch_del.groupby("day_night")["gmv"].mean().to_dict()

# Q5: On-time % night vs day since launch
launch_del["on_time"] = launch_del["delivered_minutes"] <= launch_del["promised_minutes"]
q5_ontime_pct = (launch_del.groupby("day_night")["on_time"].mean() * 100).to_dict()

# Q6 & Q7: Contribution margin per order
gross_margin_rate = float(cost_sheet.get("gross_margin_on_goods", 0.22))
packaging_cost = float(cost_sheet.get("packaging_cost_per_order", 7.0))
night_store_cost_per_night = float(cost_sheet.get("night_store_cost_per_store_per_night_inr", 2300.0))

rc = rider_cost.copy()
hour_col = "hour" if "hour" in rc.columns else rc.columns[0]
cost_col = "rider_cost_per_order" if "rider_cost_per_order" in rc.columns else rc.columns[1]
rc[hour_col] = pd.to_numeric(rc[hour_col], errors="coerce")
rc_map = rc.set_index(hour_col)[cost_col].to_dict()

launch_del["rider_cost"] = launch_del["hour_ist"].map(rc_map).fillna(0.0)
launch_del["packaging_cost"] = packaging_cost
launch_del["net_revenue"] = (
    gross_margin_rate * (launch_del["gmv"] - launch_del["discount"].fillna(0.0))
    + launch_del["delivery_fee"].fillna(0.0)
    - launch_del["refund_gmv"]
)

# Night store-nights grid (including 0-order store-nights)
night_enabled_stores = stores[parse_bool_series(stores["night_enabled"])].copy()
night_dates = sorted(launch_del["date_ist"].dropna().unique())
store_night_grid = pd.MultiIndex.from_product(
    [night_enabled_stores["store_id"].unique(), night_dates],
    names=["store_id", "date_ist"],
).to_frame(index=False)
store_night_grid = store_night_grid.merge(
    night_enabled_stores[["store_id", "city"]].drop_duplicates("store_id"),
    on="store_id",
    how="left",
)
store_night_grid["city"] = store_night_grid["city"].apply(clean_city)
store_night_grid["night_store_cost"] = night_store_cost_per_night

night_orders_per_sn = (
    launch_del[launch_del["is_night"]]
    .groupby(["store_id", "date_ist"], as_index=False)["order_id"]
    .nunique()
    .rename(columns={"order_id": "night_orders"})
)
store_night_grid = store_night_grid.merge(night_orders_per_sn, on=["store_id", "date_ist"], how="left")
store_night_grid["night_orders"] = store_night_grid["night_orders"].fillna(0)

total_night_store_cost_all = float(store_night_grid["night_store_cost"].sum())
total_night_orders = int(launch_del["is_night"].sum())
night_store_cost_per_order = (total_night_store_cost_all / total_night_orders) if total_night_orders else 0.0

launch_del["cm_before_store"] = (
    launch_del["net_revenue"]
    - launch_del["rider_cost"]
    - launch_del["packaging_cost"]
)
launch_del["store_cost_alloc"] = np.where(launch_del["is_night"], night_store_cost_per_order, 0.0)
launch_del["contribution_margin"] = launch_del["cm_before_store"] - launch_del["store_cost_alloc"]

q6_cm_per_order = launch_del.groupby("day_night")["contribution_margin"].mean().to_dict()

night_city_cm = (
    launch_del[launch_del["is_night"]]
    .groupby("city", as_index=False)
    .agg(
        night_orders=("order_id", "nunique"),
        cm_before_store=("cm_before_store", "sum"),
    )
)
city_store_cost = (
    store_night_grid.groupby("city", as_index=False)["night_store_cost"]
    .sum()
    .rename(columns={"night_store_cost": "city_night_store_cost"})
)
night_city_cm = night_city_cm.merge(city_store_cost, on="city", how="left")
night_city_cm["city_night_store_cost"] = night_city_cm["city_night_store_cost"].fillna(0.0)
night_city_cm["cm_per_night_order"] = (
    (night_city_cm["cm_before_store"] - night_city_cm["city_night_store_cost"])
    / night_city_cm["night_orders"].replace(0, np.nan)
)
night_city_cm = night_city_cm.sort_values("cm_per_night_order", ascending=True)
q7_worst_city = str(night_city_cm.iloc[0]["city"]) if len(night_city_cm) else "N/A"

# Q8: Night repeat rate
night_cust = launch_del[launch_del["is_night"]].groupby("customer_id")["order_id"].nunique()
q8_night_repeat_pct = float((night_cust >= 2).mean() * 100) if len(night_cust) else 0.0

# Q9: Refund rate (%)
q9_refund = {
    k: float((g["refund_gmv"].sum() / g["gmv"].sum() * 100) if g["gmv"].sum() else 0.0)
    for k, g in launch_del.groupby("day_night")
}

# Q12: Experiment night orders per assigned user & % lift
launch_night_cust_cnt = launch_del[launch_del["is_night"]].groupby("customer_id")["order_id"].nunique()
exp_users = exp[["customer_id", "experiment_group"]].drop_duplicates("customer_id").copy()
exp_users["night_orders"] = exp_users["customer_id"].map(launch_night_cust_cnt).fillna(0)
exp_rates = exp_users.groupby("experiment_group")["night_orders"].mean().to_dict()
free_rate = exp_rates.get("free_delivery", 0.0)
ctrl_rate = exp_rates.get("control", 0.0)
exp_lift_pct = ((free_rate - ctrl_rate) / ctrl_rate * 100) if ctrl_rate else 0.0

results = [
    ("Q1", "Delivered orders (all 16w, cleaned)", q1_delivered_all_16w, "COUNT(*) WHERE status='delivered' after exact dedup & is_test filter"),
    ("Q2", "Net GMV by city (since launch)", q2_net_gmv_city.to_dict(orient="records"), "SUM(gmv - refund_gmv) GROUP BY normalized city ORDER BY DESC"),
    ("Q3", "Night order share % (since launch)", round(q3_night_share_pct, 2), "AVG(is_night)*100"),
    ("Q4", "AOV GMV night/day (since launch)", {k: round(v, 2) for k, v in q4_aov.items()}, "AVG(gmv) GROUP BY day_night"),
    ("Q5", "On-time % night/day (since launch)", {k: round(v, 2) for k, v in q5_ontime_pct.items()}, "AVG(delivered_minutes <= promised_minutes)*100"),
    ("Q6", "Contribution margin/order night/day", {k: round(v, 2) for k, v in q6_cm_per_order.items()}, "net_rev - rider_cost - 7 - night_store_cost/order (incl 0-order nights)"),
    ("Q7", "Most negative CM/night order city", q7_worst_city, "MIN(cm_per_night_order) across normalized cities"),
    ("Q8", "Night repeat rate % (>=2 orders)", round(q8_night_repeat_pct, 2), "Share of night customers with nunique(order_id) >= 2"),
    ("Q9", "Refund rate % night/day", {k: round(v, 2) for k, v in q9_refund.items()}, "SUM(refund_gmv)/SUM(gmv)*100"),
    ("Q10", "Exact duplicate rows removed", exact_dups_removed, "COUNT(*) - COUNT(DISTINCT *)"),
    ("Q11", "UTC rows detected", utc_rows, "Rows ending in Z / UTC / +00:00 converted to Asia/Kolkata"),
    ("Q12", "Experiment night orders/user & lift %", {"rates": {k: round(v, 4) for k, v in exp_rates.items()}, "lift_pct": round(exp_lift_pct, 2)}, "LEFT JOIN experiment_assignment -> AVG(night_orders)"),
]

out_df = pd.DataFrame(results, columns=["q_id", "metric", "value", "query_note"])
out_df.to_csv(base / "answers_draft.csv", index=False)
night_city_cm.to_csv(base / "night_city_cm.csv", index=False)
launch_del.to_csv(base / "cleaned_launch_delivered_orders.csv", index=False)

print("\n=== FINAL ANSWERS ===")
print(out_df.to_string(index=False))
print("\n=== NIGHT CITY CM ===")
print(night_city_cm.to_string(index=False))